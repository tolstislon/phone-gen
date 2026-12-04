import ast
import io
import subprocess
import tarfile
from pathlib import Path
from unittest.mock import Mock, call
from xml.etree import ElementTree as ET

import pytest
import requests

from dev_tools import patterns_generator, update

TAG = "v9.0.45"
OLD_PATTERNS = 'PATTERNS = {\n    "info": "libphonenumber v9.0.44",\n    "data": {},\n}\n'
OLD_PROJECT = '[dependency-groups]\ndev = ["phonenumbers==9.0.44"]\n'
METADATA = rb"""
<phoneNumberMetadata>
  <territories>
    <territory id="GB" countryCode="44">
      <fixedLine><nationalNumberPattern> 1\d{9} </nationalNumberPattern></fixedLine>
      <mobile><nationalNumberPattern /></mobile>
      <generalDesc><nationalNumberPattern> [17]\d{9} </nationalNumberPattern></generalDesc>
    </territory>
    <territory id="001" countryCode="800" />
  </territories>
</phoneNumberMetadata>
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    output = tmp_path / patterns_generator.PATTERNS_PATH
    output.parent.mkdir()
    output.write_text(OLD_PATTERNS, encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(OLD_PROJECT, encoding="utf-8")
    monkeypatch.setattr(patterns_generator, "get_latest_tag", Mock(return_value=TAG))
    monkeypatch.setattr(update, "phonenumbers_release_exists", Mock(return_value=True))
    return tmp_path


def test_generator_reads_archive_and_renders_identical_source(project: Path, monkeypatch: pytest.MonkeyPatch):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        member = tarfile.TarInfo("libphonenumber-9.0.45/resources/PhoneNumberMetadata.xml")
        member.size = len(METADATA)
        archive.addfile(member, io.BytesIO(METADATA))

    def get_archive(*_args: str, **_kwargs: object) -> requests.Response:
        response = requests.Response()
        response.status_code = 200
        response.raw = io.BytesIO(buffer.getvalue())
        return response

    monkeypatch.setattr(patterns_generator.requests, "get", get_archive)
    monkeypatch.setattr(patterns_generator, "ROOT_DIR", project)
    output = project / patterns_generator.PATTERNS_PATH

    patterns_generator.main(["-t", TAG])
    source = output.read_text(encoding="utf-8")
    generated = ast.literal_eval(source.partition("PATTERNS = ")[2])
    assert generated == {
        "info": f"libphonenumber {TAG}",
        "data": {"GB": {"code": "44", "pattern": r"1\d{9}", "general": r"[17]\d{9}"}},
    }
    assert source.endswith('            "general": "[17]\\\\d{9}",\n        },\n    },\n}\n')

    patterns_generator.main(["--tag", TAG])
    assert output.read_text(encoding="utf-8") == source


def test_latest_tag_checks_http_status(monkeypatch: pytest.MonkeyPatch):
    response = requests.Response()
    response.status_code = 503
    response.url = "https://github.com/google/libphonenumber/releases/latest"
    response.raw = io.BytesIO()
    monkeypatch.setattr(patterns_generator.requests, "get", Mock(return_value=response))

    with pytest.raises(requests.HTTPError, match="503"):
        patterns_generator.get_latest_tag()


def test_tag_must_match_the_full_release_version():
    assert patterns_generator.version_from_tag("v123.0.45") == "123.0.45"
    with pytest.raises(ValueError, match=r"prefix9\.0\.45suffix"):
        patterns_generator.version_from_tag("prefix9.0.45suffix")


def test_invalid_metadata_stops_before_updating_dependency(project: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(patterns_generator, "download_metadata", Mock(return_value=b"<broken"))
    command = Mock()
    monkeypatch.setattr(update, "run_uv", command)

    with pytest.raises(ET.ParseError, match="unclosed token"):
        update.run(update.parse_args([]), project)

    command.assert_not_called()
    assert (project / "pyproject.toml").read_text(encoding="utf-8") == OLD_PROJECT
    assert (project / patterns_generator.PATTERNS_PATH).read_text(encoding="utf-8") == OLD_PATTERNS


def test_formatter_failure_stops_before_updating_dependency(project: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(patterns_generator, "download_metadata", Mock(return_value=METADATA))
    command = Mock(side_effect=subprocess.CalledProcessError(1, ["ruff", "format"]))
    monkeypatch.setattr(update, "run_uv", command)
    output = project / patterns_generator.PATTERNS_PATH

    with pytest.raises(subprocess.CalledProcessError, match=r"ruff.*format"):
        update.run(update.parse_args([]), project)

    command.assert_called_once()
    assert command.call_args.args[:-1] == (project, "run", "--locked", "ruff", "format")
    assert list(output.parent.iterdir()) == [output]
    assert output.read_text(encoding="utf-8") == OLD_PATTERNS


def test_dependency_failure_preserves_existing_patterns(project: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(patterns_generator, "download_metadata", Mock(return_value=METADATA))
    command = Mock(side_effect=subprocess.CalledProcessError(1, ["uv", "add"]))
    monkeypatch.setattr(update, "run_uv", command)
    output = project / patterns_generator.PATTERNS_PATH

    with pytest.raises(subprocess.CalledProcessError, match=r"uv.*add"):
        update.run(update.parse_args(["-b"]), project)

    command.assert_called_once_with(project, "add", "--dev", "phonenumbers==9.0.45")
    assert list(output.parent.iterdir()) == [output]
    assert output.read_text(encoding="utf-8") == OLD_PATTERNS


def test_update_formats_only_candidate_and_checks_without_fixes(project: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(patterns_generator, "download_metadata", Mock(return_value=METADATA))
    command = Mock()
    monkeypatch.setattr(update, "run_uv", command)
    output = project / patterns_generator.PATTERNS_PATH

    assert update.run(update.parse_args([]), project) == 0

    candidate = Path(command.call_args_list[0].args[-1])
    assert candidate.name == output.name
    assert candidate.parent.parent == output.parent
    assert command.call_args_list == [
        call(project, "run", "--locked", "ruff", "format", str(candidate)),
        call(project, "add", "--dev", "phonenumbers==9.0.45"),
        call(project, "run", "--locked", "ruff", "check"),
        call(project, "run", "--locked", "pytest"),
    ]
    assert update.patterns_match_tag(output, TAG)


def test_update_repairs_outdated_dependency_with_current_patterns(project: Path, monkeypatch: pytest.MonkeyPatch):
    output = project / patterns_generator.PATTERNS_PATH
    output.write_text(OLD_PATTERNS.replace("v9.0.44", TAG), encoding="utf-8")
    generate = Mock()
    command = Mock()
    monkeypatch.setattr(patterns_generator, "generate_source", generate)
    monkeypatch.setattr(update, "run_uv", command)

    assert update.run(update.parse_args(["-b", "-f", "-t"]), project) == 0
    generate.assert_not_called()
    command.assert_called_once_with(project, "add", "--dev", "phonenumbers==9.0.45")


@pytest.mark.parametrize(("flags", "regenerate"), (((), False), (("-u",), True), (("--update",), True)))
def test_force_flag_regenerates_current_patterns(
    project: Path, monkeypatch: pytest.MonkeyPatch, flags: tuple[str, ...], *, regenerate: bool
):
    output = project / patterns_generator.PATTERNS_PATH
    output.write_text(OLD_PATTERNS.replace("v9.0.44", TAG), encoding="utf-8")
    (project / "pyproject.toml").write_text(OLD_PROJECT.replace("9.0.44", "9.0.45"), encoding="utf-8")
    download = Mock(return_value=METADATA)
    monkeypatch.setattr(patterns_generator, "download_metadata", download)

    args = update.parse_args(["-b", "-f", "-t", *flags])
    assert update.run(args, project) == 0
    assert download.called == regenerate


@pytest.mark.parametrize(("flags", "exit_code"), (((), -1), (("-p",), 0), (("--ignore-phonenumbers",), 0)))
def test_missing_phonenumbers_release_respects_ignore_flag(
    project: Path, monkeypatch: pytest.MonkeyPatch, flags: tuple[str, ...], exit_code: int
):
    monkeypatch.setattr(update, "phonenumbers_release_exists", Mock(return_value=False))
    monkeypatch.setattr(patterns_generator, "download_metadata", Mock(return_value=METADATA))
    command = Mock()
    monkeypatch.setattr(update, "run_uv", command)

    args = update.parse_args(["--no-black", "--no-flake", "--no-tests", *flags])
    assert update.run(args, project) == exit_code
    assert update.patterns_match_tag(project / patterns_generator.PATTERNS_PATH, TAG) == (exit_code == 0)
    command.assert_not_called()
