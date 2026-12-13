from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from phone_normalizer import (  # noqa: E402
    ISSUE_CODES,
    PHONE_MASKED,
    PhoneResult,
    normalize_phone,
)

CASES = list(csv.DictReader((Path(__file__).resolve().parents[1] / "test_cases.csv").open(encoding="utf-8")))


def _split(value: str) -> list[str]:
    return [part for part in value.split("|") if part]


@pytest.mark.parametrize("case", CASES, ids=[case["case_id"] for case in CASES])
def test_table_case(case: dict[str, str]) -> None:
    result = normalize_phone(case["raw"])
    assert isinstance(result, PhoneResult)
    assert result.national == case["national"]
    assert result.e164 == case["e164"]
    assert result.kind == case["kind"]
    assert result.alternates == _split(case["alternates"])
    assert result.issues == _split(case["issues"])
    if case["case_id"] == "multi_clean_masked":
        assert result.deduplicable is True
    expected_extension = case["extension"] or None
    assert result.extension == expected_extension


def test_table_has_at_least_40_fictional_cases() -> None:
    assert len(CASES) >= 40


def test_table_covers_four_valid_kinds_and_six_issue_codes() -> None:
    kinds = {case["kind"] for case in CASES}
    assert {"mobile", "landline", "landline_ext", "intl"} <= kinds
    issues = {issue for case in CASES for issue in _split(case["issues"])}
    assert set(ISSUE_CODES) <= issues


def test_masked_number_is_preserved_and_not_deduplicable() -> None:
    result = normalize_phone("138****8000")
    assert result.national == "138****8000"
    assert result.e164 == ""
    assert result.kind == "masked"
    assert result.issues == [PHONE_MASKED]
    assert result.deduplicable is False


def test_scientific_notation_returns_empty_national_and_hint() -> None:
    result = normalize_phone("1.38E+10")
    assert result.national == ""
    assert result.kind == "invalid"
    assert result.issues == ["PHONE_SCIENTIFIC_NOTATION"]
    assert result.hint


def test_none_and_blank_are_placeholders() -> None:
    for raw in (None, "", "   ", "-", "0", "无", "暂无", "不详"):
        result = normalize_phone(raw)
        assert result.national == ""
        assert result.issues == ["PHONE_PLACEHOLDER"]


def test_never_fills_missing_digits() -> None:
    result = normalize_phone("1380013800")
    assert result.national == "1380013800"
    assert result.e164 == ""
    assert result.kind == "invalid"
    assert "PHONE_LENGTH" in result.issues
