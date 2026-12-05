import random
from concurrent.futures import ThreadPoolExecutor

import phonenumbers
import pytest
from string_gen import StringGen

from phone_gen import PhoneNumber, PhoneNumberNotFound
from phone_gen.patterns import PATTERNS


def test_generators_reused_only_within_thread(monkeypatch: pytest.MonkeyPatch):
    seen = []
    render = StringGen.render

    def track(generator: StringGen) -> str:
        seen.append(generator)
        return render(generator)

    monkeypatch.setattr(StringGen, "render", track)
    phone = PhoneNumber("GB")
    phone.get_mobile()
    mobile = seen[-1]
    phone.get_national()
    assert seen[-1] is not mobile
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(phone.get_mobile).result()
        assert seen[-1] is not mobile
    phone.get_mobile()
    assert seen[-1] is mobile


@pytest.mark.phonenumbers
@pytest.mark.parametrize("count", range(15))
@pytest.mark.parametrize("country", PATTERNS["data"].keys())
def test_patterns(country: str, count: int):  # noqa: ARG001
    phone_number = PhoneNumber(country)
    number = phone_number.get_number()
    num_obj = phonenumbers.parse(number, country)
    assert phonenumbers.is_valid_number_for_region(num_obj, country)


@pytest.mark.phonenumbers
@pytest.mark.parametrize("count", range(15))
@pytest.mark.parametrize("country", PATTERNS["data"].keys())
def test_national(country: str, count: int):  # noqa: ARG001
    phone_number = PhoneNumber(country)
    number = phone_number.get_national()
    num_obj = phonenumbers.parse(number, country)
    assert phonenumbers.is_valid_number_for_region(num_obj, country)


@pytest.mark.parametrize(
    ("country", "candidates", "expected"),
    (
        ("AT", ("4351674", "4352674"), "+434352674"),
        ("DE", ("4940123456", "4912345678"), "+494912345678"),
    ),
)
def test_national_number_matches_general_pattern(
    monkeypatch: pytest.MonkeyPatch, country: str, candidates: tuple[str, str], expected: str
):
    numbers = iter(candidates)
    monkeypatch.setattr(StringGen, "render", lambda _: next(numbers))

    assert PhoneNumber(country).get_national() == expected


def test_mobile_number_requires_matching_general_pattern(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(PATTERNS["data"]["AT"], "mobile", "4351674")

    with pytest.raises(RuntimeError, match="matching the general pattern"):
        PhoneNumber("AT").get_mobile()


@pytest.mark.phonenumbers
@pytest.mark.parametrize("count", range(15))
@pytest.mark.parametrize("country", PATTERNS["data"].keys())
def test_mobile(country: str, count: int):  # noqa: ARG001
    phone_number = PhoneNumber(country)
    number = phone_number.get_mobile()
    num_obj = phonenumbers.parse(number, country)
    assert phonenumbers.is_valid_number_for_region(num_obj, country)


def test_info():
    phone_number = PhoneNumber("gb")
    assert phone_number.info().startswith("libphonenumber")


def test_get_code():
    country = random.choice(tuple(PATTERNS["data"].keys()))
    phone_number = PhoneNumber(country)
    assert phone_number.get_code() == PATTERNS["data"][country]["code"]


def test_invalid_country():
    with pytest.raises(PhoneNumberNotFound):
        PhoneNumber("qwe")


def test_str_method():
    phone_number = PhoneNumber("GB")
    assert str(phone_number).startswith("<PhoneNumber(libphonenumber")
