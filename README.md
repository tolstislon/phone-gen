# Phone Gen

[![PyPI](https://img.shields.io/pypi/v/phone-gen?color=%2301a001&label=pypi&logo=version)](https://pypi.org/project/phone-gen/)
[![Downloads](https://pepy.tech/badge/phone-gen)](https://pepy.tech/project/phone-gen)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/phone-gen.svg)](https://pypi.org/project/phone-gen/)
[![PyPI - Implementation](https://img.shields.io/pypi/implementation/phone-gen)](https://github.com/tolstislon/phone-gen)  

[![Tests status](https://github.com/tolstislon/phone-gen/workflows/tests/badge.svg)](https://github.com/tolstislon/phone-gen/actions/workflows/python-package.yml)

Phone Gen generates random international phone numbers for test data. Use it from Python or generate a number directly from the command line.

## Installation

Phone Gen requires Python 3.10 or later. Choose the command for your environment.

With pip, install the package in your active Python environment.

```bash
pip install phone-gen
```

With uv, add the package to your project.

```bash
uv add phone-gen
```

## Python usage

Pass a two-letter ISO country code, a three-letter ISO country code, or a country name in English to `PhoneNumber`. Generated numbers include the international calling code by default.

```python
from phone_gen import PhoneNumber

germany = PhoneNumber("DE")
france = PhoneNumber("FRA")
japan = PhoneNumber("Japan")

print(germany.get_number())    # German number starting with +49
print(france.get_national())   # French fixed-line number starting with +33
print(japan.get_mobile())      # Japanese mobile number starting with +81
print(japan.get_code())        # "81" as a string
```

To omit the calling code, use `germany.get_number(full=False)`. The same option works with `get_mobile()` and `get_national()`.

## Using the CLI

Run `phone-gen [options] <country>` to generate a number for any supported country. For `<country>`, use a two-letter or three-letter ISO country code, or a country name in English.

```bash
phone-gen DE                       # German number with +49
phone-gen --mobile "Great Britain" # UK mobile number with +44
phone-gen --national FRA           # French fixed-line number with +33
phone-gen --mobile --not-full JP   # Japanese mobile number without +81
```

In a uv project, run `uv run phone-gen DE`. Run `phone-gen --help` to see all options and their short forms.

## Using Phone Gen with pytest

This fixture generates a fresh German mobile number for each test that requests it.

```python
import pytest
from phone_gen import PhoneNumber


@pytest.fixture
def mobile_number():
    return PhoneNumber("DE").get_mobile()


def test_german_calling_code(mobile_number):
    assert mobile_number.startswith("+49")
```

## Resources

* [Google's libphonenumber](https://github.com/google/libphonenumber)

## Changelog

* [Releases](https://github.com/tolstislon/phone-gen/releases)

## Contributing

Contributions are welcome. You can help in several ways.

* Fix spelling errors
* Improve documentation
* Add tests for untested code
* Add new features
* Fix bugs

### Development setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run the following commands to set up Python 3.12 for development.

```bash
git clone https://github.com/tolstislon/phone-gen.git
cd phone-gen
uv python pin 3.12
uv sync --locked
uv run ruff format
uv run ruff check --fix
uv run pytest
```
