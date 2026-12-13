# Phone Normalizer (3058)

Pure, dependency-free normalization for historical phone columns. It turns one
cell into a `PhoneResult` and never invents missing digits.

```python
from phone_normalizer import normalize_phone

result = normalize_phone("＋８６ １３８ ００１３ ８０００")
# PhoneResult(
#   national="13800138000",
#   e164="+8613800138000",
#   kind="mobile",
#   alternates=[],
#   issues=[],
#   extension=None,
#   hint=None,
# )
```

## Files

| Path | Purpose |
|---|---|
| `phone_normalizer/normalize.py` | `normalize_phone`, `PhoneResult`, issue constants |
| `phone_normalizer/__init__.py` | Public exports |
| `test_cases.csv` | 78 fictional parameterized cases |
| `tests/test_normalize_phone.py` | Pytest suite over the table plus mechanism tests |
| `requirements.txt` | Runtime: no third-party dependencies |
| `requirements-dev.txt` | Test-only: pytest |

## API

```python
normalize_phone(raw: str | None) -> PhoneResult
```

`PhoneResult` fields:

| Field | Meaning |
|---|---|
| `national` | Mainland number without country code; landline keeps its leading 0. Intl keeps the input's `+` or `00` prefix. Empty for placeholder or scientific input; wrong-length/fake inputs keep the cleaned digits for operator review. |
| `e164` | `+86...` for mainland; `+...` for intl; empty for invalid, masked, or placeholder. |
| `kind` | `mobile`, `landline`, `landline_ext`, `intl`, `invalid`, or `masked`. |
| `alternates` | National forms of the other numbers in the same cell. |
| `issues` | Zero or more issue codes; see below. |
| `extension` | Extension digits when the cell contains a landline extension. |
| `hint` | Operator hint for scientific-notation input; otherwise `None`. |
| `deduplicable` | Property; `False` for masked numbers, so they never participate in deduplication. |

## Fixed processing order

1. Convert full-width digits and symbols to half-width (Unicode NFKC) and trim.
2. On the whole cell, detect empty/placeholder values and scientific notation.
3. Split a multi-number cell on `/`, `、`, `,`, `，`, `;`, `；`, or `或`.
4. For each number, detect a mask before any cleanup; a masked segment keeps its
   original NFKC text (including spaces and a country-code prefix).
5. For a non-masked number, remove spaces, hyphens, dots, and parentheses, then
   strip `+86`, `0086`, or `86` when the remainder is an 11-digit mobile.
6. Parse an extension, then classify and report issues; never fill missing digits.

## Classification rules

| Kind | Rule | Example |
|---|---|---|
| `mobile` | 11 digits, starts with 1, second digit 3-9 | `13800138000` |
| `landline` | `0` + 2-3 digit area code + 7-8 digit number | `010-88886666` |
| `landline_ext` | Landline followed by `转`, `分机`, `ext`, `x`, or `#` and digits | `010-88886666转123` |
| `intl` | Non-mainland number starting with `+` or `00`; preserved as entered | `+1 415 555 2671` |
| `invalid` | Placeholder, fake, scientific, wrong length, or unparsable | `1.38E+10` |
| `masked` | Contains `*`; original text preserved | `138****8000` |

Mainland landline E.164 removes the area code's trunk `0`:
`01088886666` -> `+861088886666`. For a country-code form such as
`+86 10 8888 6666`, the trunk `0` is restored for storage
(`01088886666`) before the same E.164 rule is applied. Restoration is
limited to a plausible landline base: area code `10` with eight
subscriber digits, `2x` with seven or eight, and `3xx`-`9xx` with seven
or eight. A mobile-shaped or truncated base such as `+86 1380013800` is
returned as `invalid` with `PHONE_LENGTH`; no digit is added.

## Issue codes

| Code | Trigger | Handling |
|---|---|---|
| `PHONE_PLACEHOLDER` | Empty, whitespace, `-`, `0`, `无`, `暂无`, `不详` | Empty national; no digits guessed |
| `PHONE_FAKE` | 7+ identical digits, a 7+ repeated run, or the whole number is an ascending run (`12345678901`) | `kind=invalid`; original digits kept |
| `PHONE_MASKED` | Contains `*` | Original text kept in `national`; `deduplicable=False` |
| `PHONE_SCIENTIFIC_NOTATION` | Contains `E+` / `e+` style exponent | `national=""`, `kind=invalid`, `hint` asks to change the source column to text |
| `PHONE_LENGTH` | Digit count or shape does not match a known kind | `kind=invalid`; missing digits are not filled |
| `MULTIPLE_PHONES` | More than one number in the cell | Primary in `national`; others in `alternates` |

A masked value is checked per number before noise removal, so its
NFKC-normalized text (including spaces and the country-code prefix) is
preserved; it is not deduplicable. A cell that contains more than one
number is split first; the first segment is the primary and the rest become
`alternates`, with `MULTIPLE_PHONES` appended. Only the primary number
determines `kind`, `issues`, and `deduplicable`: a clean primary stays
deduplicable even when an alternate is masked, and a masked primary stays
non-deduplicable even when an alternate is clean. A masked alternate does not
add `PHONE_MASKED` to a clean primary.

## Multiple numbers

The first number is the primary; the remainder become `alternates` and are
normalized with the same rules. Empty or placeholder alternates are skipped.
`MULTIPLE_PHONES` is appended to the primary's issues.

```python
normalize_phone("13800138000/13900139000")
# national="13800138000", alternates=["13900139000"],
# issues=["MULTIPLE_PHONES"]
```

## Fake-number heuristic

The ticket requires `PHONE_FAKE` but gives no threshold. This implementation
uses conservative, documented rules:

- 7 or more identical digits (`13800000000`);
- a run of 7 or more identical digits;
- the **whole** digit string is ascending modulo 10 (`12345678901`).

A short ascending run inside a legitimate number is not flagged
(`01012345678` is a valid landline). If the client supplies false positives,
tune `_is_fake` rather than removing the check.

## International numbers

`national` keeps the input's `+` or `00` prefix; `e164` always starts
with `+`. `+1 415 555 2671` -> national `+14155552671`, e164
`+14155552671`. `00852 9123 4567` -> national `0085291234567`, e164
`+85291234567`. If downstream deduplication needs a bare digit string, use
`e164` and remove the `+`, rather than assuming `national` is digits-only.

## Run and test

Runtime:

```bash
python -c "from phone_normalizer import normalize_phone; print(normalize_phone('+86 138 0013 8000'))"
```

Tests (from this directory):

```bash
python -m pytest -q
```

Expected: 84 passed (78 table cases + 6 mechanism/coverage tests).

## Boundaries

- Pure function only: no database, HTTP API, file IO, environment reads, or
  third-party runtime packages.
- The test data is entirely fictional; no customer phone numbers are included.
- `extension` is an additive field; the five fields required by the ticket are
  unchanged.
- A mobile number followed by an extension is reported as `PHONE_LENGTH`,
  because the ticket only defines extensions for landlines.
- A number starting with `+86` or `0086` is handled by the mainland branch
  after the prefix is stripped; other `+`/`00` prefixes are intl.
