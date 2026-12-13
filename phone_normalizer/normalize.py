"""Phone number normalization for historical data cleansing.

Pure function: no IO, no database, no environment, no third-party SDK.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

PHONE_PLACEHOLDER = "PHONE_PLACEHOLDER"
PHONE_FAKE = "PHONE_FAKE"
PHONE_MASKED = "PHONE_MASKED"
PHONE_SCIENTIFIC_NOTATION = "PHONE_SCIENTIFIC_NOTATION"
PHONE_LENGTH = "PHONE_LENGTH"
MULTIPLE_PHONES = "MULTIPLE_PHONES"

ISSUE_CODES = (
    PHONE_PLACEHOLDER,
    PHONE_FAKE,
    PHONE_MASKED,
    PHONE_SCIENTIFIC_NOTATION,
    PHONE_LENGTH,
    MULTIPLE_PHONES,
)

_MOBILE_RE = re.compile(r"^1[3-9]\d{9}$")
_LANDLINE_RE = re.compile(r"^0\d{2,3}\d{7,8}$")
_EXT_RE = re.compile(r"(?:转|分机|ext\.?|x|#)(\d+)$", re.IGNORECASE)
_SCIENTIFIC_RE = re.compile(r"[Ee][+-]?\d+")
_MULTI_RE = re.compile(r"\s*(?:[/、,;，；]|或)\s*")
_NOISE_RE = re.compile(r"[\s\-.\(\)–—]")


@dataclass
class PhoneResult:
    """Normalized result for one cell.

    national: mainland number with no country code (landline keeps its leading 0);
              for intl it keeps the input's + or 00 prefix.
    e164:     +86... for mainland, +... for intl, empty when invalid/masked.
    kind:     mobile | landline | landline_ext | intl | invalid | masked.
    alternates: national forms of the other numbers found in the same cell.
    issues:   zero or more issue codes; see ISSUE_CODES.
    extension: landline extension digits, when present.
    hint:     short operator hint for data-entry errors (scientific notation).
    """

    national: str = ""
    e164: str = ""
    kind: str = "invalid"
    alternates: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    extension: str | None = None
    hint: str | None = None

    @property
    def deduplicable(self) -> bool:
        """Masked numbers must not participate in deduplication."""
        return bool(self.national) and self.kind != "masked"


def normalize_phone(raw: str | None) -> PhoneResult:
    """Normalize one cell containing a mobile, landline, extension, or intl number.

    The processing order is fixed by the ticket: full-width -> half-width,
    remove noise, strip +86/0086/86-mobile, then classify.  Invalid inputs are
    reported, never repaired by guessing missing digits.
    """

    if raw is None:
        return _placeholder()

    text = unicodedata.normalize("NFKC", str(raw)).strip()
    if not text or text in {"-", "0", "无", "暂无", "不详"}:
        return _placeholder()

    if _SCIENTIFIC_RE.search(text):
        return PhoneResult(
            kind="invalid",
            issues=[PHONE_SCIENTIFIC_NOTATION],
            hint=(
                "Return to the source file, change this column to text format, "
                "and re-export. Do not retype digits from the scientific display."
            ),
        )

    parts = [part for part in _MULTI_RE.split(text) if part]
    if len(parts) > 1:
        primary = _single(parts[0])
        alternates = []
        for part in parts[1:]:
            result = _single(part)
            if result.national:
                alternates.append(result.national)
        if MULTIPLE_PHONES not in primary.issues:
            primary.issues.append(MULTIPLE_PHONES)
        primary.alternates = alternates
        return primary

    return _single(text)


def _single(raw: str) -> PhoneResult:
    value = raw.strip()
    if "*" in value:
        return PhoneResult(national=value, kind="masked", issues=[PHONE_MASKED])

    value = _strip_noise(value)
    if not value or value in {"-", "0", "无", "暂无", "不详"}:
        return _placeholder()

    had_country_code = value.startswith("+86") or value.startswith("0086")
    value = _strip_mainland_prefix(value)
    if not value:
        return _placeholder()

    # Intl is preserved as entered (after width/space cleanup).  Do this before
    # extension parsing so an intl string is not mistaken for a landline.
    if value.startswith("+") or value.startswith("00"):
        digits = value[1:] if value.startswith("+") else value[2:]
        if not digits.isdigit():
            return PhoneResult(kind="invalid", issues=[PHONE_LENGTH])
        return PhoneResult(national=value, e164="+" + digits, kind="intl")

    base, extension = _split_extension(value)
    if not base:
        return _placeholder()

    # +86 10 8888 6666 uses the area code without its trunk 0.  Restore the
    # trunk only when the country code was present and the result is a valid
    # landline; never do this to a mobile, and never fill any other digit.
    if had_country_code and _needs_trunk(base):
        base = "0" + base

    if not base.isdigit():
        return PhoneResult(kind="invalid", issues=[PHONE_LENGTH])

    if _is_fake(base):
        return PhoneResult(national=base, kind="invalid", issues=[PHONE_FAKE])

    if extension is not None:
        if _LANDLINE_RE.fullmatch(base) and 10 <= len(base) <= 12:
            return PhoneResult(
                national=base,
                e164="+86" + base[1:],
                kind="landline_ext",
                extension=extension,
            )
        return PhoneResult(national=base, kind="invalid", issues=[PHONE_LENGTH])

    if _MOBILE_RE.fullmatch(base):
        return PhoneResult(national=base, e164="+86" + base, kind="mobile")

    if _LANDLINE_RE.fullmatch(base) and 10 <= len(base) <= 12:
        return PhoneResult(national=base, e164="+86" + base[1:], kind="landline")

    return PhoneResult(national=base, kind="invalid", issues=[PHONE_LENGTH])


def _needs_trunk(base: str) -> bool:
    """True only for a plausible mainland landline written without its trunk 0.

    Area code 10 uses 8 subscriber digits; 2x uses 7-8; 3xx-9xx use 7-8.
    Bases that look like a mobile or a truncated mobile (1[0-9] other than 10)
    are rejected, so no digit is fabricated.
    """

    if base.startswith("10"):
        return len(base) == 10
    if base[0] == "2":
        return len(base) in (9, 10) and _LANDLINE_RE.fullmatch("0" + base) is not None
    if base[0] in "3456789":
        return len(base) in (10, 11) and _LANDLINE_RE.fullmatch("0" + base) is not None
    return False


def _placeholder() -> PhoneResult:
    return PhoneResult(kind="invalid", issues=[PHONE_PLACEHOLDER])


def _strip_noise(value: str) -> str:
    return _NOISE_RE.sub("", value)


def _strip_mainland_prefix(value: str) -> str:
    if value.startswith("+86"):
        return value[3:]
    if value.startswith("0086"):
        return value[4:]
    if value.startswith("86") and _MOBILE_RE.fullmatch(value[2:]):
        return value[2:]
    return value


def _split_extension(value: str) -> tuple[str, str | None]:
    match = _EXT_RE.search(value)
    if not match:
        return value, None
    return value[: match.start()], match.group(1)


def _is_fake(digits: str) -> bool:
    """Conservative fake detector.

    Flags only obvious patterns: 7+ identical digits, a run of 7 identical
    digits, or a whole-number ascending run.  Thresholds are documented in
    README and can be tuned if the client supplies false positives.
    """

    if len(digits) < 7:
        return False
    if len(set(digits)) == 1:
        return True
    if re.search(r"(\d)\1{6,}", digits):
        return True
    # Only a whole-number ascending run is unambiguous (12345678901).  A run
    # inside a number can be a legitimate tail such as 01012345678.
    if all(
        (int(digits[index + 1]) - int(digits[index])) % 10 == 1
        for index in range(len(digits) - 1)
    ):
        return True
    return False
