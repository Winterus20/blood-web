# blood-pyjson

An ordered JSON value model with Python-compatible formatting for Blood.
`bloodjson` provides a small `JVal` tree (ordered objects, arrays, signed and
unsigned 64-bit integers, floats, strings, booleans and null) plus parsers and
printers that match Python's `json` module defaults: insertion order
preservation, `", "` / `": "` separators, `indent` layouts, `sort_keys=True`
sorting, duplicate-key behavior, `repr(float)` formatting and the non-standard
`NaN` / `Infinity` tokens.

- Package: `blood-pyjson` (`package.blood` name, version `0.1.0`)
- Namespace: `bloodjson` (example namespace: `bloodjson.examples`)
- Requirements: Blood 0.0.22, standard library only (`std.json`, `std.num`,
  `std.bytes`, `std.text`, `std.crypto` not needed)
- Capabilities: none — all operations are pure, deterministic in-memory
  transformations with no `needs` or services. Only `parse` can fail, with
  `std.json.Bad`.

## Features and behavior

- **Ordered JSON model.** Objects are `Vec<JField>` and arrays are
  `Vec<JVal>`, so field order is preserved exactly as inserted or parsed.
  `dump` / `dump_indent` / `dump_sorted` never reorder fields except
  `dump_sorted`, which recursively sorts object keys.
- **Constructors and helpers.** `null`, `boolv`, `u64v`, `i64v`, `f64v`,
  `strv`, `arr`, `arrv`, `obj`, `objv`; mutation via `arr_push`, `obj_push`,
  `obj_set` and `obj_del`; typed access via `get_*`, `as_*`, `as_text`,
  `*_or` fallbacks, `len`, `has`, `at` and `clone`.
- **Python-compatible printing.** `dump` emits compact Python
  `json.dumps(..., ensure_ascii=False)` output: `", "` between elements/fields,
  `": "` after keys, `"` / `\` / `\b` / `\f` / `\n` / `\r` / `\t` escaped,
  other control bytes below U+0020 as `\u00xx` (lowercase hex), and all
  non-ASCII UTF-8 text (including U+2028/U+2029) left raw. `dump_indent`
  matches `json.dumps(..., indent=n, ensure_ascii=False)`: one field/element
  per line, `n` spaces per depth, empty arrays/objects inline as `[]` / `{}`;
  `indent = 0` still emits newlines with no indentation. `dump_sorted` matches
  `json.dumps(..., sort_keys=True)` by sorting keys recursively with
  `std.text.cmp` (UTF-8 byte order, which equals Unicode code-point order for
  valid UTF-8); equal keys keep their relative order and duplicate keys are
  retained.
- **Python float formatting.** `py_float_repr` matches `repr(float)`:
  `NaN`, `Infinity`, `-Infinity` for non-finite values, `-0.0` for negative
  zero, ordinary decimal forms such as `1.0`, and exponent forms with a
  lowercase `e`, explicit sign and at least two exponent digits (`1e+20`,
  `1e-05`). `dump` uses this function for every `F64`.
- **Non-finite values.** Like Python's default `json.dumps` (with
  `allow_nan=True`), `dump` writes bare `NaN`, `Infinity` and `-Infinity` —
  not strict RFC 8259 — and `parse` accepts those same bare tokens outside
  strings (with token boundary checks), while rejecting `+Infinity` and
  malformed inputs with `std.json.Bad`. `parse_or_null` wraps `parse` and
  returns `null` on `std.json.Bad`.
- **Unicode and escapes.** Parsing uses the strict JSON grammar of
  `std.json.Value.parse`: `\uXXXX` escapes including surrogate pairs, standard
  escapes (`\"`, `\\`, `\/`, `\b`, `\f`, `\n`, `\r`, `\t`), raw UTF-8 text, and
  rejection of raw control characters, trailing commas, leading zeros, single
  quotes and non-JSON whitespace.
- **Object-key policy.** `obj_push` appends fields and therefore permits
  duplicate keys (which `dump` prints in order). `obj_set` updates the first
  matching key in place (keeping its position) or appends a new key. Parsing a
  JSON object with duplicate keys uses `obj_set`, so the last value wins and
  the key keeps its first position — exactly like a Python `dict`. `obj_del`
  removes the first occurrence of a key while preserving the order of the
  remaining fields.

### Limits and deviations

- **64-bit integers only.** `JVal` has 64-bit `U64` and `I64` payloads
  (`0..u64::MAX`, `i64::MIN..i64::MAX`) and an `f64` payload. A JSON integer
  outside those ranges (for example `18446744073709551616` or
  `-99999999999999999999`) is parsed as `F64`, losing precision and printing
  in float form (`1.8446744073709552e+19`); Python keeps arbitrary precision.
  Integers within range round-trip exactly. Any number containing `.`, `e` or
  `E` is parsed as `F64`; exponent overflow/underflow follows `f64`
  (`1e400` becomes `Infinity`, `1e-400` becomes `0.0`, matching Python's
  `json` float result).
- **Numeric accessor conversions.** `get_u64` / `as_u64` accept `U64`, a
  non-negative `I64`, or `F64` (truncated toward zero and saturated to the
  `u64` range; `NaN` and negative values give `0`). `get_i64` / `as_i64`
  accept `I64`, `U64` or `F64`; `F64` truncates toward zero and saturates to
  the `i64` range, while `U64` → `I64` keeps the low 64 bits (a value above
  `i64::MAX` can become negative). `get_f64` / `as_f64` widen `U64`/`I64` to
  `f64` (large integers may lose precision). Getters never parse strings as
  numbers. `get_str` returns `Str` directly and converts any other non-null
  value through `as_text`.
- **NaN sentinel caveat.** To relay `NaN` through `std.json`, `parse` maps
  the bare token to an internal sentinel string. A literal JSON string whose
  value is exactly `"__BLOODWEB_NONFINITE_NAN_0x9f3c2b71e6a4d8__"` therefore
  decodes as `F64` `NaN` instead of a string.
- **Non-finite output is not standard JSON.** Consumers expecting strict
  RFC 8259 must reject or sanitize bare `NaN` / `Infinity` / `-Infinity`
  tokens; Python's default dumper has the same caveat.
- **Memory and depth.** `dump_indent` allocates `indent * depth` spaces per
  line and there is no output-size cap; deeply nested values are limited by
  the process stack. `parse` surfaces only `std.json.Bad` without line/column
  detail.

## Installation and use

Consume the package from this monorepo with a pinned Git tag and the package
subdirectory path:

```sh
blood pkg add github:<owner>/blood-web@v0.1.0 --path libs/blood-pyjson
```

`<owner>` is a placeholder for the GitHub user or organization hosting this
repository (or your fork); replace it with the real account name — do not
copy it literally. Keep the tag or commit pinned for reproducible builds.

Local workspace use: `libs/blood-pyjson` is already a member of the root
`workspace.blood`. A package inside this workspace declares its dependency in
its manifest and calls the namespace directly:

```blood
// package.blood (adjust the relative path to the consumer package)
Package {
    name: "my-app"
    deps: [
        Dep { name: "blood-pyjson", source: .Path { path: "../../libs/blood-pyjson" } }
    ]
}
```

```blood
let o = bloodjson.obj()
bloodjson.obj_push(mut o, "ok", bloodjson.boolv(true))
let parsed = bloodjson.parse("{\"a\": 1}") ?? bloodjson.null()
let text = bloodjson.dump_indent(o, 2u64)
```

For a project outside this repository, `blood pkg add ../blood-web/libs/blood-pyjson`
adds the same local checkout path.

## Usage example

The compiled example lives at
[`examples/pyjson_example.blood`](examples/pyjson_example.blood) (namespace
`bloodjson.examples`):

```blood
namespace bloodjson.examples

// Build an ordered JSON object for a search result.
pub fn search_result(title: str, url: str, score: f64) -> bloodjson.JVal {
    let o = bloodjson.obj()
    bloodjson.obj_push(mut o, "title", bloodjson.strv(title.clone()))
    bloodjson.obj_push(mut o, "url", bloodjson.strv(url.clone()))
    bloodjson.obj_push(mut o, "score", bloodjson.f64v(score))
    let tags = bloodjson.arr()
    bloodjson.arr_push(mut tags, bloodjson.strv("example"))
    bloodjson.obj_push(mut o, "tags", tags)
    o
}

// Parse a JSON document and read its title with a Python-style fallback.
pub fn title_of(doc: str) -> str {
    let parsed = bloodjson.parse_or_null(doc)
    bloodjson.str_or(parsed, "title", "untitled")
}

// Round-trip an object through Python-compatible compact output and sort keys.
pub fn roundtrip() -> str {
    let doc = search_result("Example", "https://example.com/", 2.0f64)
    let parsed = bloodjson.parse(bloodjson.dump(doc)) ?? bloodjson.null()
    bloodjson.dump_sorted(parsed)
}

test "pyjson example" {
    let doc = search_result("Example", "https://example.com/", 2.0f64)
    assert bloodjson.dump(doc) == r#"{"title": "Example", "url": "https://example.com/", "score": 2.0, "tags": ["example"]}"#
    assert roundtrip() == r#"{"score": 2.0, "tags": ["example"], "title": "Example", "url": "https://example.com/"}"#
    assert title_of(r#"{"title": "Parsed"}"#) == "Parsed"
    assert title_of("not json") == "untitled"
    let n = bloodjson.get_u64(bloodjson.parse(r#"{"n": 7}"#) ?? bloodjson.null(), "n") ?? 0u64
    assert n == 7u64
    assert bloodjson.py_float_repr(1e20f64) == "1e+20"
    let nan = bloodjson.f64v(std.f64.from_bits(0x7FF8000000000000u64))
    assert bloodjson.dump(nan) == "NaN"
    let nonfinite = bloodjson.parse(r#"{"n": NaN, "inf": Infinity}"#) ?? bloodjson.null()
    assert bloodjson.dump(nonfinite) == r#"{"n": NaN, "inf": Infinity}"#
    let pretty = bloodjson.dump_indent(search_result("x", "u", 1.5f64), 2u64)
    assert pretty == "{\n  \"title\": \"x\",\n  \"url\": \"u\",\n  \"score\": 1.5,\n  \"tags\": [\n    \"example\"\n  ]\n}"
}
```

## API reference

All items are in namespace `bloodjson`. No public constants are exported.

### Types

```blood
@derive(Copy, Eq)
pub enum JKind { Null, Bool, U64, I64, F64, Str, Arr, Obj }

pub struct JField {
    pub key: str,
    pub val: JVal,
}

pub struct JVal {
    pub kind: JKind = .Null,
    pub b: bool = false,
    pub u: u64 = 0u64,
    pub i: i64 = 0i64,
    pub f: f64 = 0.0f64,
    pub s: str = "",
    pub arr: Vec<JVal> = [],
    pub obj: Vec<JField> = [],
}
```

- `JKind`: discriminant tag for the active payload (`Copy`, `Eq`).
- `JField`: one ordered object entry (`key`, `val`).
- `JVal`: tagged value record; `kind` selects which payload field is active
  (`b`, `u`, `i`, `f`, `s`, `arr` or `obj`). All fields have defaults and are
  public; construct new values with the constructors below. `JVal` is affine
  (contains `Vec`/`str`), not `Copy`; `clone` makes an independent deep copy.

### Constructors

| Signature | Description |
|---|---|
| `pub fn null() -> JVal` | `JVal` with `kind == .Null` (also `JVal {}`). |
| `pub fn boolv(b: bool) -> JVal` | Boolean value. |
| `pub fn u64v(n: u64) -> JVal` | Unsigned 64-bit integer value. |
| `pub fn i64v(n: i64) -> JVal` | Signed 64-bit integer value. |
| `pub fn f64v(x: f64) -> JVal` | Double-precision float value (may be `NaN`/infinite). |
| `pub fn strv(move s: str) -> JVal` | String value owning `s`. |
| `pub fn arr() -> JVal` | Empty array. |
| `pub fn arrv(move xs: Vec<JVal>) -> JVal` | Array initialized from `xs`. |
| `pub fn obj() -> JVal` | Empty object. |
| `pub fn objv(move xs: Vec<JField>) -> JVal` | Object initialized from ordered fields `xs`. |

### Object and array mutation

| Signature | Description |
|---|---|
| `pub fn arr_push(mut a: JVal, move v: JVal)` | Append `v` when `a.kind == .Arr`; no-op for other kinds. |
| `pub fn obj_push(mut o: JVal, key: str, move v: JVal)` | Append a cloned `key` and `v` when `o.kind == .Obj`; duplicates are allowed; no-op otherwise. |
| `pub fn obj_set(mut o: JVal, key: str, move v: JVal)` | Replace the first field with `key` in place (preserving position), or append it; no-op for non-objects. |
| `pub fn obj_del(mut o: JVal, key: str)` | Remove the first field with `key`, preserving the order of the remaining fields; no-op if missing or non-object. |

### Object queries and typed field getters

| Signature | Description |
|---|---|
| `pub fn len(v: JVal) -> u64` | Array length or object field count; `0` for scalars. |
| `pub fn get(v: JVal, key: str) -> Option<JVal>` | First cloned field value for `key` on an object, else `.None`. |
| `pub fn has(v: JVal, key: str) -> bool` | Whether an object has a field named `key` (first match). |
| `pub fn at(v: JVal, idx: u64) -> Option<JVal>` | Bounds-checked cloned array element, else `.None`. |
| `pub fn get_str(v: JVal, key: str) -> Option<str>` | String field; any other non-null field is converted via `as_text`; missing, non-object or null returns `.None`. |
| `pub fn get_u64(v: JVal, key: str) -> Option<u64>` | `U64`; non-negative `I64`; or truncated/saturated `F64` field. |
| `pub fn get_i64(v: JVal, key: str) -> Option<i64>` | `I64`, `U64` (low-bit cast) or truncated/saturated `F64` field. |
| `pub fn get_f64(v: JVal, key: str) -> Option<f64>` | `F64` or widened `U64`/`I64` field. |
| `pub fn get_bool(v: JVal, key: str) -> Option<bool>` | Boolean field only. |
| `pub fn get_arr(v: JVal, key: str) -> Vec<JVal>` | Cloned array field; missing key, non-object or non-array returns an empty vector. |
| `pub fn str_or(v: JVal, key: str, fallback: str) -> str` | `get_str` with fallback: `get_str(v, key) ?? fallback`. |
| `pub fn u64_or(v: JVal, key: str, fallback: u64) -> u64` | `get_u64` with fallback. |
| `pub fn bool_or(v: JVal, key: str, fallback: bool) -> bool` | `get_bool` with fallback. |

### Value conversions and predicates

| Signature | Description |
|---|---|
| `pub fn as_text(v: JVal) -> str` | Text rendering: strings as-is; integers decimal; floats via `py_float_repr`; booleans `true`/`false`; null `null`; arrays/objects via `dump`. |
| `pub fn as_str(v: JVal) -> Option<str>` | String value only, else `.None`. |
| `pub fn as_u64(v: JVal) -> Option<u64>` | `U64`, non-negative `I64`, or truncated/saturated `F64`, else `.None`. |
| `pub fn as_i64(v: JVal) -> Option<i64>` | `I64`, `U64` (low-bit cast), or truncated/saturated `F64`, else `.None`. |
| `pub fn as_f64(v: JVal) -> Option<f64>` | `F64` or widened `U64`/`I64`, else `.None`. |
| `pub fn as_bool(v: JVal) -> Option<bool>` | Boolean value only, else `.None`. |
| `pub fn is_null(v: JVal) -> bool` | True when `v.kind == .Null`. |
| `pub fn clone(v: JVal) -> JVal` | Deep clone of the value (`v.clone()`); nested arrays/objects are independent. |

### Parsing and dumping

| Signature | Description |
|---|---|
| `pub fn parse(s: str) -> JVal fails { std.json.Bad }` | Parse strict JSON plus bare `NaN` / `Infinity` / `-Infinity` tokens outside strings. Preserves object order, applies last-value-wins-on-first-position for duplicate keys, parses non-negative integers as `U64` and negative integers as `I64` (falling back to `F64` outside 64-bit range), and decimals/exponents as `F64`. |
| `pub fn parse_or_null(s: str) -> JVal` | `parse(s)` result, or `null()` when parsing fails with `std.json.Bad`. |
| `pub fn py_float_repr(x: f64) -> str` | Python `repr(float)` text: `NaN`, `Infinity`, `-Infinity`, `-0.0`, decimal and `e+NN`/`e-NN` exponent forms. |
| `pub fn dump(v: JVal) -> str` | Compact Python `json.dumps(..., ensure_ascii=False)` text with `", "` / `": "` separators, raw UTF-8 outside escapes, and bare `NaN`/`Infinity`/`-Infinity` for non-finite floats. |
| `pub fn dump_indent(v: JVal, indent: u64) -> str` | Python `json.dumps(..., indent=indent, ensure_ascii=False)` layout; `indent` spaces per depth, empty containers inline, newlines even for `indent = 0`. |
| `pub fn dump_sorted(v: JVal) -> str` | Compact dump with object keys recursively sorted by `std.text.cmp` (Python `sort_keys=True`); arrays keep their order and duplicate keys stay in relative order. |

## Tests

- From the package directory: `cd libs/blood-pyjson && blood check`
- From the repository root: `blood check` and `blood test`
- `json_compat_tests.blood` holds Python-oracle compatibility vectors
  (dump/dump_indent/dump_sorted, float repr bit patterns, parse accept/reject,
  round trips, duplicate keys and non-finite tokens). `json_tests.blood` holds
  hand-written API/edge tests and is never modified by the generator.
- `python3 tools/gen_compat_vectors.py` (run from the repository root)
  refreshes only the block between `// BEGIN GENERATED` and
  `// END GENERATED` in `json_compat_tests.blood`; tests and comments outside
  that block are preserved. The script uses only the Python standard library
  and never writes outside the three workspace test files it owns.

## License

MIT — see [LICENSE](../../LICENSE).
