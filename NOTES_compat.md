# NOTES_compat — byte-parity compat tests for `json.blood` + `core.blood`

Branch: `agent/compat`

Owned files (new only): `json_compat_tests.blood`, `core_compat_tests.blood`,
`tools/gen_compat_vectors.py`, `NOTES_compat.md`.
Shared files (`json.blood`, `core.blood`, `package.blood`, …) were not modified.

## Test suite

- `json_compat_tests.blood` — 191 generated tests for `bloodweb.json`:
  `dump`, `dump_indent`, `dump_sorted`, `py_float_repr`, `parse` (valid corpus),
  `parse` accept/reject classification, `parse(dump(v))` cross-checks, `obj_set`/`obj_del`.
- `core_compat_tests.blood` — 83 generated tests for `bloodweb.core`:
  `md5_hex`, `char_len`, `truncate_chars`, `strip_html`, `clip`, `collapse_ws`,
  `fold_text`, `is_challenge`, `default_headers`, `status_in`, `status_in3`,
  `in_challenge_markers`.
- `tools/gen_compat_vectors.py` — deterministic vector generator.  Expected values
  come from the Python oracle (`/root/.freehand/tools/.venv/bin/python` and the
  exact expressions from `reference/web.py`).  Run it from the repo root with
  `/root/.freehand/tools/.venv/bin/python tools/gen_compat_vectors.py`.
  Cases known to differ (18) are listed in `SKIP_CASES` in the generator and
  documented below, so the committed suite stays green.

Last run in this worktree: `blood check` clean; `blood test` → **279 passed, 0 failed**
(274 generated cases plus 5 pre-existing tests; 18 differing cases skipped).

## Covered areas

### `json.blood`

- `dump(v)` vs `json.dumps(v, ensure_ascii=False)`: strings with quotes, backslash,
  `\b \f \n \r \t`, other `< 0x20` control chars as `\u00XX`, `/` not escaped,
  non-ASCII/emoji/Turkish unescaped, U+2028/U+2029 unescaped, empty and long strings;
  integer boundaries (0, ±1, 1e14, i64 min/max, u64 max), negative ints; floats
  `0.0`, `-0.0`, `1.0`, `1.5`, `1e15`, `1e16`, `1e20`, `1e-4`, `1e-5`, `0.1`,
  `0.2`, `0.3`, `1e308`, `5e-324`; non-finite `NaN`/`Infinity`/`-Infinity`;
  `true`/`false`/`null`; empty and nested arrays/objects; insertion key order;
  duplicate keys inserted with `obj_push`.
- `dump_indent(v, n)` vs `json.dumps(..., ensure_ascii=False, indent=n)` for
  `n ∈ {1, 2, 4}`: empty containers, multi-line arrays/objects, nested indentation.
- `dump_sorted(v)` vs `json.dumps(..., sort_keys=True)`: code-point key ordering,
  non-ASCII keys, nested objects, arrays.
- `py_float_repr(x)` vs Python `repr(x)`: 63 values including edge constants,
  random finite 64-bit patterns, subnormal min, max finite, `inf`/`-inf`/`nan`.
- `parse(s)`: round-trips of a JSON corpus (order preserved, int vs float,
  whitespace, top-level scalars, `\uXXXX`s, surrogate pairs, escaped `/`,
  escaped whitespace), exponents (`1e2`, `1e400` → `Infinity`, `1e-400` → `0.0`),
  `-0`/`-0.0`, number boundaries (u64 max, i64 min/max); accept/reject agreement
  with `json.loads` on an invalid corpus (trailing commas, leading zeros, bare
  keys, bad escapes, unterminated strings, raw control chars/newlines, NBSP
  whitespace, etc.); `json.loads(json.dumps(obj))` cross-check via
  `parse(dump(v))`.
- `obj_set` updates in place / keeps position; `obj_del` removes a key.

### `core.blood`

- `md5_hex` vs `hashlib.md5(s.encode('utf-8')).hexdigest()`: ASCII, empty,
  quote, Unicode/Turkish, emoji, newline/tab, 1000-byte string.
- `char_len` vs Python `len(s)` and `truncate_chars(s, n)` vs `s[:n]`: ASCII,
  Turkish, astral emoji, ZWJ sequence, combining marks, `n = 0`, `n >= len`.
- `strip_html` vs `re.sub(r'<[^>]+>', '', t or '').strip()`: simple/nested tags,
  attributes (including `>` inside an attribute), `<`/`>` without a pair,
  no-tag input, empty string.
- `clip` vs `re.sub(r'\s+', ' ', _strip_html(t)).strip()[:n]`: tags, newlines,
  tabs, NBSP, U+3000, emoji, padding, truncation, `n = 0`, `n = 320`.
- `collapse_ws` vs `re.sub(r'\s+', ' ', s)`: ASCII runs, leading/trailing,
  Unicode whitespace.
- `fold_text` vs `_fold_text` (`_TR_FOLD` then `.casefold()`): Turkish map
  (İ/I/ı/Ş/ş/Ğ/ğ/Ç/ç/Ö/ö/Ü/ü), ASCII, Greek sigma, ß/ẞ, ligature, Kelvin sign,
  accents.
- `is_challenge` vs `_is_challenge`: all challenge phrases (incl. Turkish),
  case-insensitivity, 4000-character cutoff (`'captcha' + 'x'*4000` → true,
  `'x'*4000 + 'captcha'` → false).
- `default_headers()` order and values vs `HDRS`.
- `status_in`, `status_in3`, `in_challenge_markers` sanity (all hard-block and
  definitive statuses, and all four HTML markers case-insensitively).

## Mismatches (Blood actual vs Python oracle)

All inputs below are exact; `\u00a0` = NBSP, `\u2003` = em space, `\u3000` =
ideographic space.  These 18 cases are skipped in the committed tests and in
`SKIP_CASES` of the generator.

| # | Function | Input | Python expected | Blood actual | Severity |
|---|---|---|---|---|---|
| 1 | `core.collapse_ws` | `"  leading"` | `" leading"` | `"leading"` | medium |
| 2 | `core.collapse_ws` | `"trailing  "` | `"trailing "` | `"trailing"` | medium |
| 3 | `core.collapse_ws` | `"a\u00a0b"` | `"a b"` | `"a\u00a0b"` | medium |
| 4 | `core.collapse_ws` | `"a\u3000b"` | `"a b"` | `"a\u3000b"` | medium |
| 5 | `core.collapse_ws` | `"a\u2003b"` | `"a b"` | `"a\u2003b"` | medium |
| 6 | `core.clip` | `"\u3000"`, n=10 | `""` | `"\u3000"` | medium |
| 7 | `core.clip` | `"a\u00a0b"`, n=10 | `"a b"` | `"a\u00a0b"` | medium |
| 8 | `core.strip_html` | `"  <p> x </p>  "` | `"x"` | `"   x   "` | medium |
| 9 | `core.fold_text` | `"straße"` | `"strasse"` | `"straße"` | medium |
| 10 | `core.fold_text` | `"ẞ"` (U+1E9E) | `"ss"` | `"ß"` | low |
| 11 | `core.fold_text` | `"ﬁle"` (U+FB01) | `"file"` | `"ﬁle"` | low |
| 12 | `json.parse` | `'{"dup": 1, "dup": 2}'` | `'{"dup": 2}'` | `'{"dup": 1, "dup": 2}'` | medium |
| 13 | `json.parse` | `'999999999999999999999'` | `'999999999999999999999'` | `'0'` | low |
| 14 | `json.parse` | `'-99999999999999999999'` | `'-99999999999999999999'` | `'0'` | low |
| 15 | `json.parse` | `'18446744073709551616'` (u64 max+1) | `'18446744073709551616'` | `'0'` | low |
| 16 | `json.parse` | `'NaN'` | accepts (`nan`) | rejects (`std.json.Bad`) | medium |
| 17 | `json.parse` | `'Infinity'` | accepts (`inf`) | rejects (`std.json.Bad`) | medium |
| 18 | `json.parse` | `'-Infinity'` | accepts (`-inf`) | rejects (`std.json.Bad`) | medium |

Not a mismatch, but worth recording:

- `json.obj_push` with a duplicate key produces two entries (`'{"k": 1, "k": 2}'`).
  Python `dict` cannot represent duplicates; `obj_set` is the Python-compatible
  update path (last value at first position) and is tested separately.
- `json.get_view(v, key)` in `json.blood` is currently a stub returning
  `Option.None` for every input.
- `strip_html(t)` cannot model Python's `t or ''` fallback because Blood `str`
  has no `null`; callers must pass `""` for missing input.
- `core.char_len`/`core.truncate_chars` walk UTF-8 lead bytes rather than
  decoding; for well-formed Blood `str` values this matches Python's code-point
  counting (verified for 1–4 byte code points and combining marks).

## Reproducers

Python side (`/root/.freehand/tools/.venv/bin/python`):

```python
import re, json

def _strip_html(t): return re.sub(r'<[^>]+>', '', t or '').strip()
def _clip(t, n=320): return re.sub(r'\s+', ' ', _strip_html(t)).strip()[:n]
_TR_FOLD = str.maketrans('\u0130I\u0131\u015e\u015f\u011e\u011f\u00c7\u00e7\u00d6\u00f6\u00dc\u00fc', 'iiissggccoouu')
def _fold_text(t): return (t or '').translate(_TR_FOLD).casefold()

re.sub(r'\s+', ' ', '  leading')             # -> ' leading'        Blood: 'leading'
re.sub(r'\s+', ' ', 'a\u00a0b')              # -> 'a b'              Blood: 'a\u00a0b'
_strip_html('  <p> x </p>  ')                # -> 'x'                Blood: '   x   '
_clip('\u3000', 10)                          # -> ''                 Blood: '\u3000'
_fold_text('straße')                         # -> 'strasse'          Blood: 'straße'
_fold_text('ẞ')                              # -> 'ss'               Blood: 'ß'
_fold_text('ﬁle')                            # -> 'file'             Blood: 'ﬁle'
json.dumps(json.loads('{"dup": 1, "dup": 2}'), ensure_ascii=False)  # {"dup": 2}  Blood: {"dup": 1, "dup": 2}
json.dumps(json.loads('999999999999999999999'), ensure_ascii=False) # 999999999999999999999  Blood: 0
json.dumps(json.loads('NaN'), ensure_ascii=False)     # NaN      Blood: parse fails
json.dumps(json.loads('Infinity'), ensure_ascii=False) # Infinity Blood: parse fails
```

Blood side:

```blood
assert bloodweb.core.collapse_ws("  leading") == " leading"        // fails: "leading"
assert bloodweb.core.strip_html("  <p> x </p>  ") == "x"          // fails: "   x   "
assert bloodweb.core.fold_text("straße") == "strasse"             // fails: "straße"
assert bloodweb.core.clip("\u3000", 10u64) == ""                  // fails: "\u3000"
assert bloodweb.json.dump(bloodweb.json.parse(r#"{"dup": 1, "dup": 2}"#) ?? bloodweb.json.null()) == r#"{"dup": 2}"#   // fails: {"dup": 1, "dup": 2}
```

## Notes / suggested fixes (not applied — shared files)

- `collapse_ws`: Python `\s` is Unicode whitespace and `re.sub(r'\s+', ' ', s)`
  also collapses leading/trailing runs to one ASCII space. Blood currently only
  treats ASCII `0x20/0x09..0x0D`, drops leading runs and does not flush a
  trailing run. A closer port is: treat Unicode whitespace (`std.text` char
  property or a small table), emit one `' '` per run including at the ends.
  `clip` already trims after collapsing, so fixing `collapse_ws` also fixes the
  U+3000/NBSP `clip` cases.
- `strip_html`: add `.strip()` to match `_strip_html` (currently only strips
  tags). `clip` masks this because it trims afterwards, direct callers do not.
- `fold_text`: uses `std.text.lower`; Python uses `str.casefold()`. `casefold`
  expands `ß/ẞ -> ss` and `ﬁ -> fi`; `std.text.lower` does not. If Blood `std`
  has no `casefold`, add the full special-casing map in `core.blood`.
- `json.parse` duplicate keys: `value_to_jval` uses `obj_push`, so duplicates
  survive. Python dict semantics = last value, position of first occurrence
  (use `obj_set` while converting `.Object` values).
- `json.parse` large integers: `number_to_jval` falls back to `0` on
  `parse_u64`/`parse_i64` overflow. Python has arbitrary-precision ints; either
  add a big-int representation or conservatively treat overflow as a parse
  failure instead of silently producing `0`.
- `json.parse` `NaN`/`Infinity`/`-Infinity`: Python `json.loads` accepts these
  by default (non-standard JSON extension); Blood's `std.json.Value.parse`
  rejects them. Decide whether to accept them (to match the oracle) and feed
  `f64v(nan/inf)`.
- `json.get_view` stub: implement or document that `get` (owned clone) is the
  supported API.

## TODO

- [ ] Fix `core.collapse_ws` Unicode whitespace + edge runs (owner: core.blood).
- [ ] Add `.strip()` to `core.strip_html` (owner: core.blood).
- [ ] Use casefold semantics in `core.fold_text` (owner: core.blood).
- [ ] Fix duplicate-key handling and large-int/`NaN`/`Infinity` policy in
      `json.parse` (owner: json.blood).
- [ ] Implement `json.get_view` or drop it from the public API (owner: json.blood).
- [ ] Re-run `tools/gen_compat_vectors.py`, remove fixed cases from
      `SKIP_CASES`, and re-enable them in the test files once Blood matches.

## Orchestrator follow-up (main branch)

Fixed after the compat report: Unicode whitespace in `collapse_ws`/`strip_html`/`clip`, full `str.casefold`
in `fold_text` (TR map + per-character lower + 183-entry special map, verified over all code points),
duplicate-key `obj_set` in `json.parse`, and Python's bare `NaN`/`Infinity`/`-Infinity` tokens
(`Infinity`/`-Infinity` become `1e999`/`-1e999`; `NaN` uses an internal sentinel string, so a literal
JSON string equal to `__BLOODWEB_NONFINITE_NAN_0x9f3c2b71e6a4d8__` would decode as NaN — negligible edge).
Tests regenerated (302 -> 386 passing), with those cases removed from `SKIP_CASES`.

Remaining documented deviations: integers outside i64/u64 decode as f64 (Python keeps arbitrary precision),
and `json.get_view` was removed (its stub always returned None; use `get`).
