"""Update libphonenumber patterns and their test dependency."""

from __future__ import annotations

import argparse
import logging
import re
import subprocess
import sys
from contextlib import ExitStack
from typing import TYPE_CHECKING

import requests

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

if __package__:
    from . import patterns_generator
else:
    import patterns_generator

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="update", description="Update phone-gen patterns")
    parser.add_argument("-u", "--update", help="Regenerate patterns even when the tag matches", action="store_true")
    parser.add_argument(
        "-p",
        "--ignore-phonenumbers",
        help="Continue if the matching phonenumbers release is unavailable",
        action="store_true",
    )
    parser.add_argument("-b", "--no-black", help="Skip Ruff formatting", action="store_true")
    parser.add_argument("-f", "--no-flake", help="Skip Ruff linting", action="store_true")
    parser.add_argument("-t", "--no-tests", help="Skip pytest", action="store_true")
    return parser.parse_args(argv)


def patterns_match_tag(path: Path, tag: str) -> bool:
    try:
        source = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    pattern = rf'^[ \t]*"info": "libphonenumber {re.escape(tag)}",?$'
    return re.search(pattern, source, flags=re.MULTILINE) is not None


def phonenumbers_is_pinned(path: Path, requirement: str) -> bool:
    with path.open("rb") as project_file:
        project = tomllib.load(project_file)
    dependencies = project.get("dependency-groups", {}).get("dev", [])
    return any(
        isinstance(dependency, str) and "".join(dependency.split()) == requirement for dependency in dependencies
    )


def phonenumbers_release_exists(version: str) -> bool:
    with requests.get("https://pypi.org/pypi/phonenumbers/json", timeout=patterns_generator.HTTP_TIMEOUT) as response:
        response.raise_for_status()
        return version in response.json()["releases"]


def run_uv(root: Path, *args: str) -> None:
    subprocess.run(["uv", *args], cwd=root, check=True)


def run(args: argparse.Namespace, root: Path) -> int:
    tag = patterns_generator.get_latest_tag()
    version = patterns_generator.version_from_tag(tag)
    requirement = f"phonenumbers=={version}"
    output = root / patterns_generator.PATTERNS_PATH
    update_patterns = args.update or not patterns_match_tag(output, tag)
    update_dependency = not phonenumbers_is_pinned(root / "pyproject.toml", requirement)

    if update_dependency and not phonenumbers_release_exists(version):
        if not args.ignore_phonenumbers:
            logger.error("phonenumbers %s is unavailable", version)
            return -1
        logger.warning("phonenumbers %s is unavailable, keeping the existing dependency", version)
        update_dependency = False

    if not update_patterns and not update_dependency:
        logger.info("No update required")
        return 0

    with ExitStack() as stack:
        candidate = None
        if update_patterns:
            logger.info("Generate patterns for %s", tag)
            source = patterns_generator.generate_source(tag)
            candidate = stack.enter_context(patterns_generator.stage_patterns(output, source))
            if not args.no_black:
                run_uv(root, "run", "--locked", "ruff", "format", str(candidate))

        if update_dependency:
            logger.info("Update phonenumbers to %s", version)
            run_uv(root, "add", "--dev", requirement)

        if candidate is not None:
            patterns_generator.publish_patterns(candidate, output)

    if not args.no_flake:
        run_uv(root, "run", "--locked", "ruff", "check")
    if not args.no_tests:
        run_uv(root, "run", "--locked", "pytest")
    logger.info("Done")
    return 0


def main() -> int:
    logging.basicConfig(format="[%(asctime)s] %(levelname)s:%(message)s", level=logging.INFO)
    return run(parse_args(), patterns_generator.ROOT_DIR)


if __name__ == "__main__":
    sys.exit(main())
