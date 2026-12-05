import random
from collections.abc import Iterator

import phonenumbers
import pytest

from phone_gen import PhoneNumber, clean_alt_patters, load_alt_patters
from phone_gen.patterns import PATTERNS


def test_loaded_patterns_are_isolated_from_caller():
    patterns = {"DE": {"code": "49", "pattern": "123"}}
    try:
        load_alt_patters(patters=patterns)
        original = PhoneNumber("DE")
        patterns["DE"].clear()
        assert original.get_national() == "+49123"
        assert PhoneNumber("DE").get_mobile() == "+49123"

        load_alt_patters({"DE": {"code": "49", "pattern": "456"}})
        assert PhoneNumber("DE").get_national() == "+49456"
        clean_alt_patters()
        assert original.get_national() == "+49123"
    finally:
        clean_alt_patters()


@pytest.mark.parametrize("missing", ("code", "pattern"))
def test_invalid_replacement_preserves_active_patterns(missing: str):
    invalid = {"code": "33", "pattern": "789"}
    del invalid[missing]
    try:
        load_alt_patters({"DE": {"code": "49", "pattern": "123"}})
        with pytest.raises(ValueError, match=rf"FR.*{missing}"):
            load_alt_patters({"DE": {"code": "49", "pattern": "456"}, "FR": invalid})
        assert PhoneNumber("DE").get_national() == "+49123"
    finally:
        clean_alt_patters()


@pytest.fixture(params=random.sample(tuple(PATTERNS["data"].keys()), 20))
def load_fixture(request: pytest.FixtureRequest) -> Iterator[str]:
    load_alt_patters({request.param: {"code": "0", "pattern": "[2]{7}", "mobile": "[1]{9}"}})
    yield request.param
    clean_alt_patters()


@pytest.mark.phonenumbers
def test_load_alt_patterns(load_fixture: str):
    phone_number = PhoneNumber(load_fixture)
    assert phone_number.get_national() == "+0{}".format("2" * 7)
    assert phone_number.get_mobile() == "+0{}".format("1" * 9)
    clean_alt_patters()
    phone_number = PhoneNumber(load_fixture)
    num_obj = phonenumbers.parse(phone_number.get_national(), load_fixture)
    assert phonenumbers.is_valid_number_for_region(num_obj, load_fixture)
    num_obj = phonenumbers.parse(phone_number.get_mobile(), load_fixture)
    assert phonenumbers.is_valid_number_for_region(num_obj, load_fixture)
