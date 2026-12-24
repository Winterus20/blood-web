# blood-textcompat

Python-compatible text helpers for Blood: Unicode whitespace handling, HTML
tag stripping and snippet clipping, Turkish-aware case folding, code-point
length and truncation, and MD5 hex digests. The package is a small, dependency
free library (namespace `bloodtext`) that reproduces the behavior of the
Python string/regex/`hashlib` helpers used by the `blood-web` pipeline so
cache keys, snippets and search folding match byte for byte.

- Package: `blood-textcompat` (`package.blood` name, version `0.1.0`)
- Namespace: `bloodtext` (example namespace: `bloodtext.examples`)
- Requirements: Blood 0.0.22, standard library only
- Capabilities: none — every function is pure, deterministic and offline
  (no `needs`, no services, no failures and no I/O)

## Features and behavior

- **Python whitespace set.** `py_strip` and `collapse_ws` use the exact
  Unicode code points matched by Python `re` `\s` / `str.isspace`:
  U+0009–U+000D, U+001C–U+0020, U+0085, U+00A0, U+1680, U+2000–U+200A,
  U+2028, U+2029, U+202F, U+205F and U+3000. This includes the two separators
  U+001C–U+001F that are whitespace in Python but not in every Unicode
  whitespace table, and it excludes zero-width characters such as U+200B.
- **Code-point semantics.** `char_len` and `truncate_chars` count Unicode
  scalar values (code points), not grapheme clusters and not UTF-8 bytes.
  Combining marks and emoji sequences therefore count as separate code
  points, exactly like Python indexing and slicing. `str` is always valid
  UTF-8 in Blood, so unpaired surrogates cannot occur.
- **HTML stripping.** `strip_html` removes tags with the same left-to-right
  `<` … next `>` scan as Python's `re.sub(r'<[^>]+>', '', t)` and then applies
  `py_strip`. It does not decode HTML entities (`&amp;` stays literal) and
  does not understand quoted `>` inside attributes, matching the regex.
- **Snippet clipping.** `clip(t, n)` is the normal pipeline
  `strip_html` → `collapse_ws` → `trim` → `truncate_chars(..., n)`. It returns
  at most `n` code points with tags removed, whitespace runs collapsed to one
  ASCII space, and both ends trimmed.
- **Turkish-aware folding.** `fold_text` first translates the 13 Turkish and
  dotted/dotless-i characters (`İ I ı Ş ş Ğ ğ Ç ç Ö ö Ü ü`) to ASCII
  (`i i i s s g g c c o o u u`), lowercases the result, and applies a fixed
  183-entry table of Python `str.casefold()` special cases beyond lowercase
  (for example `ß`→`ss`, `ẞ`→`ss`, `ς`→`σ`, `µ`→`μ`, ligatures `ﬁ`→`fi`,
  `ﬄ`→`ffl`, Greek polytonic expansions and Cherokee/Georgian/Armenian
  mappings). Diacritics are *not* stripped (`Café`→`café`,
  `Ångström`→`ångström`) and no Unicode normalization is performed.
- **MD5 hex.** `md5_hex(s)` returns the 32-character lowercase hex digest of
  the UTF-8 bytes of `s`, matching Python
  `hashlib.md5(s.encode('utf-8')).hexdigest()`. MD5 is used for legacy cache
  keys only and is not a security primitive.

### Differences from Python

- `strip_html` also removes an empty tag pair `<>`, while Python's
  `<[^>]+>` regex requires at least one non-`>` character between the
  brackets and leaves `<>` unchanged. All other tag runs (including
  unclosed `<` at the end of input) match the regex behavior.
- Blood `str` values are valid UTF-8 and cannot hold lone surrogates, so
  surrogate-containing Python strings are not representable.
- `fold_text` covers the Unicode case-fold mappings present in the compiler's
  0.0.22 Unicode tables plus the 183-entry special table; it is verified
  against Python 3.12 case folding for all code points in the port report.

## Installation and use

Consume the package from this monorepo with a pinned Git tag and the package
subdirectory path:

```sh
blood pkg add github:<owner>/blood-web@v0.1.0 --path libs/blood-textcompat
```

`<owner>` is a placeholder for the GitHub user or organization hosting this
repository (or your fork); replace it with the real account name — do not
copy it literally. Keep the tag or commit pinned for reproducible builds.

Local workspace use: `libs/blood-textcompat` is already a member of the root
`workspace.blood`. A package inside this workspace declares its dependency in
its manifest and calls the namespace directly:

```blood
// package.blood (adjust the relative path to the consumer package)
Package {
    name: "my-app"
    deps: [
        Dep { name: "blood-textcompat", source: .Path { path: "../../libs/blood-textcompat" } }
    ]
}
```

```blood
let snippet = bloodtext.clip("<p>Hello <b>world</b></p>", 320u64)
let key = bloodtext.md5_hex(bloodtext.fold_text("İstanbul"))
```

For a project outside this repository, `blood pkg add ../blood-web/libs/blood-textcompat`
adds the same local checkout path.

## Usage example

The compiled example lives at
[`examples/textcompat_example.blood`](examples/textcompat_example.blood)
(namespace `bloodtext.examples`):

```blood
namespace bloodtext.examples

// Normalize an HTML snippet the way the web pipeline prepares text.
pub fn index_text(html: str, max_chars: u64) -> str {
    bloodtext.clip(html, max_chars)
}

// Build a stable cache key from a query with Turkish-aware folding and MD5.
pub fn query_key(query: str) -> str {
    bloodtext.md5_hex(bloodtext.fold_text(query))
}

pub fn demo() -> str {
    let trimmed = bloodtext.py_strip("  hello\t\n")
    let plain = bloodtext.strip_html("<p>Hello   <b>world</b></p>")
    let spaced = bloodtext.collapse_ws(plain)
    let clipped = index_text("<b>Hello</b> <i>world</i>", 11u64)
    let short = bloodtext.truncate_chars("İstanbul", 3u64)
    let folded = bloodtext.fold_text("İstanbul Şehri")
    let key = query_key("Hello")
    let chars = bloodtext.char_len(folded)
    "$trimmed|$spaced|$clipped|$short|$folded|$key|${chars}"
}

test "textcompat example" {
    assert demo() == "hello|Hello world|Hello world|İst|istanbul sehri|5d41402abc4b2a76b9719d911017c592|14"
    assert query_key("Hello") == "5d41402abc4b2a76b9719d911017c592"
    assert index_text("<p>one</p><p>two</p>", 6u64) == "onetwo"
}
```

`demo()` returns
`hello|Hello world|Hello world|İst|istanbul sehri|5d41402abc4b2a76b9719d911017c592|14`.

## API reference

All items are `pub` functions in namespace `bloodtext`. There are no public
structs, enums or constants, and no function declares `needs` or `fails`.

| Signature | Description |
|---|---|
| `pub fn char_len(s: str) -> u64` | Count Unicode code points in `s` (UTF-8 lead-byte widths). Combining marks and emoji sequences count per code point; empty string is `0`. |
| `pub fn truncate_chars(s: str, n: u64) -> str` | Return the prefix of `s` containing at most `n` code points, like Python `s[:n]`. `n == 0` yields the empty string; `n >= char_len(s)` returns a copy of the whole string. Never splits a UTF-8 sequence. |
| `pub fn py_strip(s: str) -> str` | Python `str.strip()` using the Python Unicode whitespace set described above. Returns an owned substring (empty if `s` is all whitespace or empty). |
| `pub fn strip_html(t: str) -> str` | Remove `<` … next `>` runs (regex `<[^>]+>` behavior, except an empty `<>` pair is also removed), then apply `py_strip`. Does not decode entities; an unclosed `<` is kept. |
| `pub fn collapse_ws(s: str) -> str` | Python `re.sub(r'\s+', ' ', s)`: every run of one or more Python-whitespace code points becomes a single ASCII space `U+0020`. Leading/trailing runs are also collapsed to a space (the result is not trimmed); empty input yields empty output. |
| `pub fn clip(t: str, n: u64) -> str` | Pipeline `strip_html(t)`, `collapse_ws`, `.trim()`, then `truncate_chars(..., n)`: clean HTML snippet clipped to at most `n` code points. |
| `pub fn fold_text(t: str) -> str` | Python `_fold_text`: translate the 13 Turkish/dotted-i characters, lowercase, then apply the 183-entry `str.casefold()` special table. Returns lowercase/search-normalized text without diacritic stripping. |
| `pub fn md5_hex(s: str) -> str` | Lowercase 32-character hex MD5 of the UTF-8 bytes of `s`, matching `hashlib.md5(s.encode('utf-8')).hexdigest()`. |

## Tests

- From the package directory: `cd libs/blood-textcompat && blood check`
- From the repository root: `blood check` and `blood test`
- The package tests include generated Python-oracle vectors for every function
  (MD5, code-point length/truncation, HTML stripping, clipping, whitespace
  collapse, folding, plus challenge/header app vectors under
  `packages/bloodweb`) and hand-written edge tests.
- `python3 tools/gen_compat_vectors.py` (run from the repository root)
  refreshes only the block between `// BEGIN GENERATED` and
  `// END GENERATED` in `textcompat_tests.blood`; hand-written tests below the
  end marker are preserved byte for byte. The script uses only the Python
  standard library and never writes outside the three test files.

## License

MIT — see [LICENSE](../../LICENSE).
