# blood-url

`blood-url` is a small, dependency-light library of URL and search-query
helpers for Blood programs. It canonicalizes URLs into stable deduplication
keys, normalizes and matches site/domain filters, extracts Turkish-aware search
terms, validates search result relevance, and decodes Bing redirect URLs.

- **Package:** `blood-url` (`0.1.0`)
- **Public namespace:** `bloodurl`
- **Source:** `urls.blood`
- **Dependencies:** `blood-textcompat` (`bloodtext`), `blood-pyjson`
  (`bloodjson`), and the Blood `regex` package.
- **Services / capabilities:** none. Every function is pure computation with no
  `needs` clause, no capability grant and no I/O.

## Features and behavior

### URL dedupe normalization — `url_key`

`url_key` produces a canonical key for deduplicating URLs while preserving the
parts that identify a distinct resource.

1. Input is trimmed.
2. A URL must contain `scheme://` with a non-empty authority. Anything else
   (relative URLs, `mailto:`, bare hosts, or `https:///path`) is returned
   trimmed but otherwise unchanged.
3. The scheme and the whole authority are lowercased. The authority ends at the
   first `/`, `?` or `#`; it may contain userinfo and a port, which are kept
   (lowercased as part of the authority).
4. The fragment is always dropped.
5. Trailing `/` characters are removed from the path; an empty path becomes `/`.
6. The query is split on `&` and empty segments are skipped. Each segment is
   split at the first `=`; missing values become empty. Keys and values are
   percent-decoded (`+` becomes a space, `%XX` becomes a byte, decoded as UTF-8
   with replacement characters for malformed sequences), then these tracking
   parameters are removed case-insensitively:
   `utm_*`, `fbclid`, `gclid`, `msclkid`, `mc_cid`, `mc_eid`.
   Remaining pairs are re-encoded as `application/x-www-form-urlencoded`: a
   space becomes `+`, unreserved bytes (`A-Z a-z 0-9 - . _ ~`) stay literal, and
   all other bytes become uppercase `%XX`.
7. Surviving pairs keep their original order and duplicates; a key without a
   value is emitted as `key=`. The query is appended only when at least one pair
   survives, so no trailing `?` is emitted.

Important properties and limits:

- Query parameters are **not sorted**: order and duplicates are significant and
  preserved. `?b=2&a=1` stays `?b=2&a=1`.
- Path case and path escapes are preserved; `.`/`..` segments, default ports and
  scheme aliases are not normalized.
- Malformed percent-escapes are decoded literally and then re-encoded as text
  (`%` becomes `%25`).
- Fragments are intentionally discarded even when they identify page state;
  `url_key` is a dedupe key, not a fetch URL.

### Site normalization, matching and filtering

`normalize_site` turns a site/domain string into a bare lowercase authority: it
trims, removes an optional `scheme://` prefix, cuts at the first `/`, `?` or `#`,
lowercases with `std.text.lower`, and strips any leading `*` or `.` characters
(so `*.example.com` and `..example.com` both become `example.com`). An input
that reduces to nothing (for example `*.`) normalizes to `""`.

`url_matches_site` compares a URL host against a site:

- The site is first passed through `normalize_site`. If the normalized site is
  empty, every URL matches (`true`).
- The URL is trimmed; a `scheme://` prefix or a leading `//` (protocol-relative
  URL) is removed, and the authority ends at the first `/`, `?` or `#`. A
  scheme-less value is treated as `host/path`.
- The hostname is extracted by removing userinfo before the first `@`, keeping
  an IPv6 literal including its brackets when it starts with `[`, and otherwise
  cutting at the first `:` (port). It is then lowercased.
- A match succeeds when the host equals the normalized site or ends with
  `.` + site. Subdomains of a site match; parent domains and look-alike suffixes
  such as `notexample.com` or `example.com.evil.test` do not.

Ports and userinfo on the URL side are ignored. Ports are retained by
`normalize_site`, so pass a bare hostname as the site (do not include `:443`);
IPv6 literal sites include brackets, for example `[::1]`.

`filter_site` normalizes the site and, when it is empty, returns the input
vector unchanged. Otherwise it scans results in order, reads each result's
`"url"`, and returns clones of the matching results (non-matching entries and
entries without a usable URL are dropped). The input vector is consumed
(`move res`).

### Turkish-aware search terms — `search_terms`

`search_terms` prepares a query for relevance checks:

1. Removes search operators `site:`, `intitle:`, `inurl:`, `filetype:` and
   `ext:` together with their non-whitespace argument, case-insensitively,
   replacing each match with a space. `site:"example.com"` is removed because
   the quoted argument has no whitespace; `sitemap:guide` is left intact.
2. Folds the remaining text with `bloodtext.fold_text`: Turkish characters are
   mapped (`İ`, `I`, `ı` → `i`; `Ş`/`ş` → `s`; `Ğ`/`ğ` → `g`; `Ç`/`ç` → `c`;
   `Ö`/`ö` → `o`; `Ü`/`ü` → `u`), followed by Unicode lowercase and common
   case-fold replacements such as `ß` → `ss` and ligatures (`ﬁ` → `fi`).
3. Extracts maximal runs of three or more Unicode word characters, excluding
   underscores (`[^\W_]{3,}`), and removes duplicate tokens while keeping the
   first-seen order. Digits count as word characters; punctuation, whitespace
   and underscores split tokens; tokens shorter than three characters are
   ignored.

The result is a `Vec<str>` in source order. If a fixed regular expression ever
fails to compile, the function degrades to an empty vector instead of raising.

### Result validation — `validate`

`validate` decides whether a result list is plausibly relevant to a query:

- An empty result list always returns `false`, even for an empty query.
- **`site:` branch.** If the query contains one or more `site:<non-space>`
  tokens (case-insensitive), their arguments are lowercased and stripped of
  leading/trailing `/`. Only the first four results are inspected; each result
  counts as a hit when its lowercased `"url"` contains any of those domains as a
  substring anywhere in the URL. Validation succeeds when
  `hits >= min(2, number of inspected results)`: a single result must match, and
  otherwise at least two of the first four must match. Phrase and term checks
  are skipped in this branch. Because matching is a substring test on the whole
  URL, a domain appearing in a path or query also counts.
- **Phrase and term branch.** Quoted phrases of at least two characters
  (`"..."`) are folded with `bloodtext.fold_text`; search terms come from
  `search_terms(q)`. If there are no phrases and no terms, validation returns
  `true` (for a non-empty result list).
- The text of the first four results is built by concatenating each result's
  `bloodtext.fold_text("title snippet url")` separated by spaces. Missing
  fields contribute an empty string.
- If phrases exist, at least one folded phrase must occur as a substring of the
  combined text, otherwise validation fails.
- If there are no search terms after a phrase match, validation succeeds.
  Otherwise it counts terms appearing as substrings in the combined text and
  requires `hits >= max(1, (n + 2) / 3)` for `n` terms (integer division, i.e.
  at least one third of the terms, rounded up, and never less than one).

Validation is substring-based (no stemming, token boundaries or host parsing),
inspects only the first four results, and deliberately tolerates a low ratio of
unmatched terms.

### Bing redirect decoding — `bing_decode`

If the input contains the exact lowercase substring `bing.com/ck/a`, the first
`?u=a1...` or `&u=a1...` payload is extracted up to the next `&`, padded with
`=` to a multiple of four characters, decoded as strict URL-safe Base64
(`A-Z a-z 0-9 - _` and padding), and decoded from UTF-8 with replacement
characters for invalid sequences. Any input that does not match, lacks a
payload, or fails Base64 decoding is returned unchanged. The captured payload
is not percent-decoded and nested redirects are not followed.

### JSON result expectations (`bloodjson`)

Functions that accept or return search results use `bloodjson.JVal` from the
`blood-pyjson` package. Expected input is a JSON array of result objects; the
keys read are lowercase snake_case strings:

- `"url"` — used by `filter_site` and `validate`; also included in validation
  text.
- `"title"` and `"snippet"` — used in validation text.

Fields are read with `bloodjson.str_or(r, key, "")` (via `bloodjson.get_str`):
string values are used as-is, other non-null values are converted with
`bloodjson.as_text` (numbers and booleans to scalar text, arrays and objects to
compact JSON), and missing keys or `null` fall back to `""`. Additional keys are preserved untouched on clones returned by
`filter_site`, and `validate` never mutates its input.

## Installation and use

### From this monorepo

Add the package to another Blood project with `blood pkg add`:

```sh
blood pkg add github:<owner>/blood-web@v0.1.0 --path libs/blood-url
```

`<owner>` is a placeholder for the GitHub user or organization that hosts this
repository (or your fork); replace it with the real account name, for example
`github:acme/blood-web@v0.1.0`. Pin a tag or commit for reproducible builds.
The package manifest declares its dependencies on the sibling libraries
`../blood-textcompat` and `../blood-pyjson` in this repository plus the Blood
`regex` package; keep the repository's `libs/` layout intact so those relative
paths resolve, then run `blood pkg lock` if your project pins dependencies.

### Local workspace use

This repository's `workspace.blood` already lists `libs/*`, so the library is
available immediately as `bloodurl`. To depend on a local checkout from another
workspace or package, reference it by path:

```blood
Package {
    name: "my-app"
    deps: [
        Dep { name: "blood-url", source: .Path { path: "../blood-web/libs/blood-url" } }
    ]
}
```

All items live in the `bloodurl` namespace and are called with their full name,
for example `bloodurl.url_key(url)`; there is no import statement.

## API reference

The package exposes seven public functions and no public structs, enums, or
constants.

```blood
pub fn url_key(url: str) -> str
pub fn normalize_site(site: str) -> str
pub fn url_matches_site(url: str, site: str) -> bool
pub fn filter_site(move res: Vec<bloodjson.JVal>, site: str) -> Vec<bloodjson.JVal>
pub fn search_terms(q: str) -> Vec<str>
pub fn validate(q: str, res: Vec<bloodjson.JVal>) -> bool
pub fn bing_decode(u: str) -> str
```

### URL and site normalization

#### `bloodurl.url_key(url: str) -> str`

Returns the canonical deduplication key for `url`: lowercase scheme and
authority, no fragment, trailing slashes trimmed (empty path becomes `/`),
tracking query parameters removed, and remaining query pairs normalized to form
encoding in original order. Non-absolute inputs are returned trimmed and
unchanged. Does not sort query parameters or normalize default ports, dot
segments or path case.

#### `bloodurl.normalize_site(site: str) -> str`

Normalizes a site/domain or URL string to its lowercase authority: strips an
optional `scheme://` prefix, cuts at `/`, `?` or `#`, lowercases, and removes
leading `*` and `.` wildcard characters. Returns `""` for empty or
wildcard-only input. Retains userinfo, ports and IPv6 brackets.

#### `bloodurl.url_matches_site(url: str, site: str) -> bool`

Returns `true` when the URL host equals the normalized `site` or is a subdomain
of it (`host == site || host.ends_with("." + site)`). Empty/whitespace sites
match every URL. URL userinfo and ports are ignored; scheme-less and
protocol-relative URLs are accepted; URL authority boundaries are `/`, `?` and
`#`. The `site` argument is normalized before matching, including wildcard
prefixes.

### Result filtering

#### `bloodurl.filter_site(move res: Vec<bloodjson.JVal>, site: str) -> Vec<bloodjson.JVal>`

Consumes a result vector and returns clones of entries whose `"url"` matches
`site`, preserving order. If `site` normalizes to empty, the input vector is
returned unchanged. Entries without a string-usable `"url"` are dropped by a
non-empty site filter.

### Query analysis and validation

#### `bloodurl.search_terms(q: str) -> Vec<str>`

Extracts deduplicated search terms in first-seen order: strips `site:`,
`intitle:`, `inurl:`, `filetype:` and `ext:` operators with their arguments,
folds Turkish characters and Unicode case, keeps runs of three or more Unicode
word characters excluding underscores, and ignores shorter tokens.

#### `bloodurl.validate(q: str, res: Vec<bloodjson.JVal>) -> bool`

Checks whether `res` is relevant to `q`. Returns `false` for an empty result
list. With `site:` operators it requires matching domains (as lowercase URL
substrings) in at least `min(2, n)` of the first four results. Otherwise it
requires any quoted phrase to appear and at least `max(1, ceil(n_terms / 3))`
search terms to appear in the folded `title`, `snippet` and `url` text of the
first four results. Queries with no phrases and no terms accept any non-empty
result list. Does not mutate `res`.

### Redirect decoding

#### `bloodurl.bing_decode(u: str) -> str`

Decodes a Bing `/ck/a` redirect URL of the form `...?u=a1<payload>...` by
padding and Base64-URL-decoding the payload and decoding it as UTF-8 lossily.
Returns `u` unchanged when it does not contain `bing.com/ck/a`, has no `u=a1`
payload, or fails to decode.

## Example

The compiled example in [`examples/urls.blood`](examples/urls.blood) parses a
small JSON result list, filters it by site, and exercises every public helper:

```blood
namespace bloodurl.examples

priv fn append_line(mut out: std.bytes.Bytes, key: str, value: str) {
    out.push_str(key)
    out.push_str(": ")
    out.push_str(value)
    out.push_byte(10u8)
}

/// Canonicalize, site-filter and validate a small list of search results.
pub fn main() -> u8 needs { std.sys.Stdio } {
    let raw = r#"{"items":[{"title":"Python asyncio docs","url":"https://docs.python.org/3/library/asyncio.html?utm_source=feed","snippet":"asyncio timeout docs"},{"title":"Cooking blog","url":"https://recipes.example/asyncio","snippet":"recipes"}]}"#
    let payload = bloodjson.parse(raw) ?? bloodjson.obj()
    let results = bloodjson.get_arr(payload, "items")
    let site = "https://Docs.Python.org/3/"
    let kept = bloodurl.filter_site(results, site)

    let key = bloodurl.url_key("HTTPS://Docs.Python.org/3/library/asyncio.html/?utm_source=feed#top")
    let terms = std.text.join(bloodurl.search_terms("site:docs.python.org Python asyncio timeout"), ", ")
    let valid = if bloodurl.validate("site:docs.python.org python asyncio", kept) { "true" } else { "false" }
    let matches = if bloodurl.url_matches_site(key, site) { "true" } else { "false" }
    let bing = "https://www.bing.com/ck/a?!&&u=a1aHR0cHM6Ly9leGFtcGxlLmNvbS94&ntb=1"

    let out = std.bytes.Bytes.new()
    append_line(mut out, "url_key", key)
    append_line(mut out, "site", bloodurl.normalize_site(site))
    append_line(mut out, "matches", matches)
    append_line(mut out, "terms", terms)
    append_line(mut out, "kept", "${kept.len()}")
    append_line(mut out, "valid", valid)
    append_line(mut out, "bing", bloodurl.bing_decode(bing))

    let written = try {
        std.sys.Stdio.write_out(out.view_of())?
        true
    } catch {
        std.sys.IoError { .. } => false,
    }
    if written { 0u8 } else { 4u8 }
}
```

When run with the standard host `Stdio` service it writes:

```text
url_key: https://docs.python.org/3/library/asyncio.html
site: docs.python.org
matches: true
terms: python, asyncio, timeout
kept: 1
valid: true
bing: https://example.com/x
```

## Testing

The package tests live in [`urls_tests.blood`](urls_tests.blood) and run offline
and deterministically, covering all public functions and edge cases (query
normalization, fragments, trailing slashes, tracking parameters, Turkish
folding, subdomain matching, validation thresholds, and Bing redirects).

From the workspace root:

```sh
blood check
blood test libs/blood-url
blood test
```

Inside this package directory:

```sh
blood check
```

## License

MIT — see [../../LICENSE](../../LICENSE).
