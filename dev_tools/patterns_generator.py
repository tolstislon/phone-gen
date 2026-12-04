"""Generate phone-gen patterns from libphonenumber metadata."""

from __future__ import annotations

import argparse
import json
import re
import tarfile
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Final
from urllib.parse import urlsplit
from xml.etree import ElementTree

import requests

if TYPE_CHECKING:
    from collections.abc import Iterator

ROOT_DIR: Final = Path(__file__).resolve().parents[1]
PATTERNS_PATH: Final = Path("phone_gen", "patterns.py")
SOURCE_URL: Final = "https://github.com/google/libphonenumber"
HTTP_TIMEOUT: Final = 60
PATTERN_KEYS: Final = (("fixedLine", "pattern"), ("mobile", "mobile"), ("generalDesc", "general"))
TEMPLATE: Final = '''\
"""
Auto-generated file (v3).
Resource: {source_url} {tag}.
"""

PATTERNS = {{
    "info": {info},
    "data": {{
{territories}
    }},
}}
'''


def version_from_tag(tag: str) -> str:
    if match := re.fullmatch(r"v([0-9]+\.[0-9]+\.[0-9]+)", tag):
        return match[1]
    raise ValueError(f"Invalid libphonenumber tag {tag!r}: expected vMAJOR.MINOR.PATCH")


def get_latest_tag() -> str:
    with requests.get(f"{SOURCE_URL}/releases/latest", timeout=HTTP_TIMEOUT) as response:
        response.raise_for_status()
        return urlsplit(response.url).path.rstrip("/").rsplit("/", 1)[-1]


def download_metadata(tag: str) -> bytes:
    version = version_from_tag(tag)
    member_path = f"libphonenumber-{version}/resources/PhoneNumberMetadata.xml"
    with requests.get(f"{SOURCE_URL}/archive/{tag}.tar.gz", stream=True, timeout=HTTP_TIMEOUT) as response:
        response.raise_for_status()
        response.raw.decode_content = True
        with tarfile.open(fileobj=response.raw, mode="r|gz") as archive:
            for member in archive:
                if member.name == member_path and member.isfile():
                    with archive.extractfile(member) as metadata:
                        return metadata.read()
    raise FileNotFoundError(f"{tag}: missing regular metadata file {member_path}")


def parse_metadata(source: bytes) -> dict[str, dict[str, str]]:
    data = {}
    for territory in ElementTree.fromstring(source).iter("territory"):
        region = territory.get("id", "")
        if not region or region.isdigit():
            continue

        patterns = {"code": territory.get("countryCode", "")}
        for category, key in PATTERN_KEYS:
            pattern = territory.findtext(f"{category}/nationalNumberPattern", default="")
            if normalized := "".join(pattern.split()):
                patterns[key] = normalized

        if not patterns["code"] or "pattern" not in patterns:
            raise ValueError(f"{region}: missing countryCode or fixedLine nationalNumberPattern")
        data[region] = patterns

    if not data:
        message = "The metadata contains no geographic territories"
        raise ValueError(message)
    return data


def render_patterns(tag: str, data: dict[str, dict[str, str]]) -> str:
    territories = []
    for region, fields in data.items():
        territories.append(f"        {json.dumps(region)}: {{")
        territories.extend(f"            {json.dumps(key)}: {json.dumps(pattern)}," for key, pattern in fields.items())
        territories.append("        },")
    return TEMPLATE.format(
        source_url=SOURCE_URL,
        tag=tag,
        info=json.dumps(f"libphonenumber {tag}"),
        territories="\n".join(territories),
    )


def generate_source(tag: str) -> str:
    return render_patterns(tag, parse_metadata(download_metadata(tag)))


@contextmanager
def stage_patterns(output: Path, source: str) -> Iterator[Path]:
    with TemporaryDirectory(dir=output.parent, prefix=".patterns-") as directory:
        candidate = Path(directory) / output.name
        candidate.write_text(source, encoding="utf-8", newline="\n")
        yield candidate


def publish_patterns(candidate: Path, output: Path) -> None:
    with suppress(FileNotFoundError):
        if candidate.read_bytes() == output.read_bytes():
            return
    candidate.replace(output)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="pattern_generator", description="Generate phone-gen patterns")
    parser.add_argument("-t", "--tag", help="libphonenumber tag or latest", default="latest")
    args = parser.parse_args(argv)
    tag = get_latest_tag() if args.tag == "latest" else args.tag
    output = ROOT_DIR / PATTERNS_PATH
    with stage_patterns(output, generate_source(tag)) as candidate:
        publish_patterns(candidate, output)


if __name__ == "__main__":
    main()
