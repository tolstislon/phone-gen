import os
import random
import re
from dataclasses import dataclass, field
from functools import lru_cache
from threading import local

from string_gen import StringGen

from .alt_patterns import ALT_PATTERNS
from .country_name import COUNTRY_NAME
from .iso3 import ISO3
from .patterns import PATTERNS

ALTERNATIVE_FILE: dict[str, dict[str, str]] = {}
MAX_GENERATION_ATTEMPTS = 100
_BUILTIN_PATTERNS = frozenset(
    country[key] for country in PATTERNS["data"].values() for key in ("pattern", "mobile") if key in country
)


class _Generators(local):
    """Keep the last two generators (typically fixed-line and mobile) per thread."""

    def __init__(self) -> None:
        self.for_pattern = lru_cache(maxsize=2)(StringGen)

    def clear(self) -> None:
        self.for_pattern.cache_clear()


_generators = _Generators()
if hasattr(os, "register_at_fork"):
    # A forked worker needs its own random sequences.
    os.register_at_fork(after_in_child=_generators.clear)


def clean_alt_patters() -> None:
    load_alt_patters({})


def load_alt_patters(patters: dict[str, dict[str, str]]) -> None:
    """Replace the custom patterns used by new PhoneNumber instances."""
    global ALTERNATIVE_FILE  # noqa: PLW0603
    replacement = {}
    for region, entry in patters.items():
        country = entry.copy()
        for key in ("code", "pattern"):
            if key not in country:
                raise ValueError(f"{region}: missing required field {key!r}")
        replacement[region] = country
    ALTERNATIVE_FILE = replacement


class PhoneNumberNotFound(Exception):
    """Not found country."""


@dataclass
class PhoneNumber:
    code: str
    _country: dict[str, str] | None = field(default=None, init=False, repr=False)

    def __str__(self) -> str:
        return f"<{type(self).__name__}({self.info()})>"

    def __post_init__(self) -> None:
        self.code = re.sub(r"\W", "", self.code).upper()
        if (country := self._find(self.code, ALTERNATIVE_FILE)) is None:
            raise PhoneNumberNotFound(f'Not found country "{self.code}"')
        self._country = country

    def _find(self, value: str, alternatives: dict[str, dict[str, str]]) -> dict[str, str] | None:
        if country := alternatives.get(value) or PATTERNS["data"].get(value):
            return country
        if alt_country := ALT_PATTERNS.get(value):
            return alt_country if "pattern" in alt_country else self._find(alt_country["ref"], alternatives)
        if country_name := COUNTRY_NAME.get(value):
            return self._find(country_name["code"], alternatives)
        if ico3 := ISO3.get(value):
            return self._find(ico3["code"], alternatives)
        return None

    @staticmethod
    def info() -> str:
        return PATTERNS["info"]

    def get_code(self) -> str:
        return self._country["code"]

    def get_number(self, full: bool = True) -> str:
        return self.get_national(full) if random.randint(0, 1) else self.get_mobile(full)

    def get_mobile(self, full: bool = True) -> str:
        return self._generate(self._country.get("mobile", self._country["pattern"]), full)

    def get_national(self, full: bool = True) -> str:
        return self._generate(self._country["pattern"], full)

    def _generate(self, pattern: str, full: bool) -> str:
        # Custom patterns may depend on the current string_gen.configure() settings.
        generator = _generators.for_pattern(pattern) if pattern in _BUILTIN_PATTERNS else StringGen(pattern)
        general_pattern = self._country.get("general")
        for _ in range(MAX_GENERATION_ATTEMPTS):
            number = generator.render()
            if not general_pattern or re.fullmatch(general_pattern, number):
                return f"+{self._country['code']}{number}" if full else number

        message = f'Could not generate a phone number matching the general pattern for "{self.code}"'
        raise RuntimeError(message)
