# Task: byte-parity compat tests for `json.blood` + `core.blood` (`json_compat_tests.blood`, `core_compat_tests.blood`, `tools/gen_compat_vectors.py`, `NOTES_compat.md`)

Read `docs/PORT_SPEC.md`, `json.blood`, `core.blood`, `reference/web.py` lines 94–116 & 300–350.
You own ONLY new files: `json_compat_tests.blood`, `core_compat_tests.blood`, `tools/gen_compat_vectors.py`
(optional generator), `NOTES_compat.md`. Do NOT modify `json.blood`, `core.blood`, or other files — report any
mismatch you find in NOTES_compat.md with a minimal reproducer and the Python-expected value.

Goal: aggressively compare the Blood implementations against the Python oracle
(`/root/.freehand/tools/.venv/bin/python`) and encode the comparisons as offline `blood test` cases that stay
green for all correct inputs. Generate vectors with Python and embed expected values as Blood literals (or a
generated .blood file, kept reasonably sized, a few hundred cases max).

`json.blood`:
- `dump(v)` == `json.dumps(v, ensure_ascii=False)` for objects/arrays/strings (escaping: quotes, backslash,
  control chars \b \f \n \r \t \u00XX, no escaping of '/' or non-ASCII; emoji, Turkish, U+2028/U+2029),
  numbers (integers u64/i64 ranges, negative, floats incl. 0.0, -0.0, 1.0, 1e15, 1e16, 1e20, 1e-4, 1e-5,
  tiny/huge finite values), bool/null, empty arr/obj, nested, duplicate insertion keys.
- `dump_indent(v, n)` == `json.dumps(v, ensure_ascii=False, indent=n)` for n in {1,2,4} (empty containers,
  multiline arrays/objects, nested indentation, separators exact).
- `dump_sorted(v)` == `json.dumps(v, ensure_ascii=False, sort_keys=True)` (key ordering by Unicode code
  point, nested objects, arrays).
- `py_float_repr(x)` == Python `repr(x)` over many finite f64 bit patterns (random + edge: subnormals,
  min/max, powers of ten boundaries 1e15/1e16/1e-4/1e-5, 0.1/0.2/0.3, large ints exactly representable,
  1e308, 5e-324; use `struct.pack/unpack` to enumerate). Also `dump(f64v(x))` == `json.dumps(x)` (Python
  json uses repr for floats) and non-finite behavior (NaN/Infinity → Python "NaN"/"Infinity"/"-Infinity").
- `parse`: round-trips on the JSON corpus (order preserved, numbers int vs float, whitespace, top-level
  scalars, escapes incl. \uXXXX surrogate pairs, duplicate keys behavior = last value at first position like
  Python dict), invalid inputs produce the same accept/reject classification as Python `json.loads` where
  practical (list cases; note deviations for huge integers outside i64/u64 or implementation limits).
- Cross-checks: `json.loads(json.dumps(obj)) == obj`; parse(dump(v)) preserves object order and values.

`core.blood`:
- `md5_hex` == `hashlib.md5(s.encode()).hexdigest()` for ASCII/Unicode/empty/long strings.
- `char_len(s)` == `len(s)` and `truncate_chars(s,n)` == `s[:n]` for ASCII, Turkish, emoji (astral chars),
  combining marks, n=0, n>=len.
- `strip_html` == `re.sub(r'<[^>]+>', '', t or '').strip()` (note Python `or ''`), `clip(t,n)` ==
  `re.sub(r'\s+', ' ', _strip_html(t)).strip()[:n]` for tags, newlines/tabs, NBSP (U+00A0), ideographic
  space (U+3000), emoji, empty.
- `collapse_ws` == `re.sub(r'\s+', ' ', s)` (Python `\s` is Unicode whitespace! check what std.text/collapse_ws
  does for NBSP/U+3000/U+2003; report).
- `fold_text` == Python `_fold_text` (read web.py 312–316: exact replacement map + `.casefold()`/`.lower()`
  — check 'ß', 'ẞ', 'İ', 'I', 'ı', Greek sigma, accents).
- `is_challenge` == Python `_is_challenge`: lowercase (Unicode) + first 4000 chars + CHALLENGE tuple.
- `default_headers()` order/values equal HDRS.
- `status_in`, `status_in3`, `in_challenge_markers` sanity.

For every mismatch: keep a failing-free test only for expected-correct cases? No: if Blood is wrong, the test
would fail; do NOT commit failing tests. Instead record mismatches in `NOTES_compat.md` with reproducer +
expected/actual, and commit only currently-passing tests (so main stays green). Prioritize finding real
mismatches over volume. Make tests deterministic and fast (loop over in-test case lists).

Acceptance: `blood check` clean, `blood test` green (all committed tests pass), commit on branch `agent/compat`.
NOTES_compat.md: table of mismatches (function, input, Python expected, Blood actual, severity) + list of
covered areas. Report summary.
