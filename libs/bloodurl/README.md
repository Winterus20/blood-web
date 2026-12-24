# bloodurl

`bloodurl` is a small, dependency-free library of general-purpose URL helpers
for Blood programs. It canonicalizes URLs into stable deduplication keys,
normalizes query strings, extracts lowercased hostnames and normalizes and
matches site or domain filters.

- **Package name:** `bloodurl` (`0.1.0`)
- **Public namespace:** `bloodurl`
- **Example namespace:** `bloodurl.examples`
- **Source:** `urls.blood`
- **Dependencies:** none — standard library only.
- **Services / capabilities:** none. Every function is pure computation with no
  `needs` clause, no capability grant and no I/O.

## Features and behavior

### URL dedupe normalization — `url_key`

`url_key` produces a canonical key for deduplicating URLs while preserving the
parts that identify a distinct resource:

1. Input is trimmed.
2. A URL must contain `scheme://` with a non-empty authority. Anything else
   (relative URLs, `mailto:`, bare hosts or `https:///path`) is returned
   trimmed but otherwise unchanged.
3. The scheme and the whole authority are lowercased. The authority ends at the
   first `/`, `?` or `#`; it may contain userinfo and a port, which are kept
   (lowercased as part of the authority).
4. The fragment is always dropped.
5. Trailing `/` characters are removed from the path; an empty path becomes `/`.
6. The query is normalized with `normalize_query` (tracking parameters removed,
   remaining pairs form-encoded in their original order).
7. The normalized query is appended only when at least one pair survives, so no
   trailing `?` is emitted.

Important properties and limits:

- Query parameters are **not sorted**: order and duplicates are significant and
  preserved. `?b=2&a=1` stays `?b=2&a=1`.
- Path case and path escapes are preserved; `.`/`..` segments, default ports and
  scheme aliases are not normalized.
- Fragments are intentionally discarded even when they identify page state;
  `url_key` is a dedupe key, not a fetch URL.
- The whole authority is lowercased, including userinfo.

### Query normalization — `normalize_query`

`normalize_query(q)` normalizes a raw query string (without the leading `?`):

1. The string is split on `&`; empty segments are skipped.
2. Each segment is split at the first `=`; a missing value becomes empty
   (`flag` becomes `flag=`).
3. Keys and values are percent-decoded as `application/x-www-form-urlencoded`
   (`+` becomes a space, `%XX` becomes a byte, decoded as UTF-8 with replacement
   characters for malformed sequences). Malformed `%` escapes are kept as
   literal characters at this stage.
4. Keys are lowercased to test against tracking parameters; matching pairs are
   dropped: `utm_*` and the exact names `fbclid`, `gclid`, `msclkid`, `mc_cid`,
   `mc_eid`. The original key casing is otherwise preserved.
5. Surviving keys and values are re-encoded as
   `application/x-www-form-urlencoded`: a space becomes `+`, unreserved bytes
   (`A-Z a-z 0-9 - . _ ~`) stay literal, and all other bytes become uppercase
   `%XX`. As a result malformed escapes become percent-encoded text (`%` becomes
   `%25`).
6. The remaining `key=value` pairs are joined with `&` in original order,
   including duplicates.

The function does not add a leading `?` and does not accept a full URL; pass the
query substring only. If a leading `?` is passed it is treated as part of the
first key and percent-encoded.

### Site normalization, host extraction and matching

`normalize_site(site)` turns a site/domain string into a lowercase authority: it
trims, removes an optional `scheme://` prefix, cuts at the first `/`, `?` or `#`,
lowercases with `std.text.lower`, and strips any leading `*` or `.` characters
(so `*.example.com` and `..example.com` both become `example.com`). An input that
reduces to nothing (for example `*.`) normalizes to `""`. Userinfo, ports and
IPv6 brackets are retained as part of the authority.

`url_host(url)` extracts the lowercased hostname from a URL or bare authority:

- The input is trimmed. A `scheme://` prefix is removed at its first occurrence;
  otherwise a leading `//` (protocol-relative URL) is removed; otherwise the
  input is treated as an authority with an optional path.
- The authority ends at the first `/`, `?` or `#`.
- Userinfo before the first `@` is removed.
- If the remaining authority starts with `[`, an IPv6 literal including its
  brackets is returned up to the first `]` (inclusive). Otherwise the hostname
  is cut at the first `:` (port separator).
- The resulting hostname is lowercased. Hostless or empty input yields `""`.

`url_host` does not validate hostnames or resolve IDNs. IPv6 literals must be
bracketed (`http://[::1]:8080/x` yields `[::1]`); an unbracketed value such as
`::1` is cut at its first colon and yields `""` because the colon is treated as
a port separator. The returned IPv6 form keeps brackets, matching the site form
accepted by `url_matches_site`.

`url_matches_site(url, site)` compares a URL host against a site:

- The site is first passed through `normalize_site`. If the normalized site is
  empty, every URL matches (`true`).
- The URL hostname is obtained with `url_host(url)`.
- A match succeeds when the host equals the normalized site or ends with `.` +
  site. Subdomains of a site match; parent domains and look-alike suffixes such
  as `notdocs.python.org` or `docs.python.org.evil.test` do not.

Ports and userinfo on the URL side are ignored. Ports are retained by
`normalize_site`, so pass a bare hostname as the site (do not include `:443`);
IPv6 literal sites include brackets, for example `[::1]`.

## Installation and use

### From this monorepo

Add the package to another Blood project with `blood pkg add`:

```sh
blood pkg add github:Winterus20/blood-web@v0.1.0 --path libs/bloodurl
```

The upstream repository is `github:Winterus20/blood-web`; replace the owner for
your own fork. Keep the tag or revision pinned for reproducible builds.

### Local workspace use

This repository's `workspace.blood` already lists `libs/*`, so the library is
available immediately as `bloodurl`. Packages in the same workspace declare it
by name:

```blood
Package {
    name: "my-app"
    deps: [
        Dep { name: "bloodurl" }
    ]
}
```

`bloodurl` depends only on the standard library, so there are no transitive
package dependencies to declare. All items live in the `bloodurl` namespace and
are called with their full name, for example `bloodurl.url_key(url)`; there is
no import statement.

## API reference

The package exposes five public functions and no public structs, enums, or
constants.

```blood
pub fn url_key(url: str) -> str
pub fn normalize_query(q: str) -> str
pub fn normalize_site(site: str) -> str
pub fn url_host(url: str) -> str
pub fn url_matches_site(url: str, site: str) -> bool
```

### `bloodurl.url_key(url: str) -> str`

Returns the canonical deduplication key for `url`: lowercase scheme and
authority, fragment dropped, trailing slashes trimmed (empty path becomes `/`),
tracking query parameters removed, and remaining query pairs normalized to form
encoding in original order. Non-absolute inputs are returned trimmed and
unchanged. Does not sort query parameters or normalize default ports, dot
segments or path case.

### `bloodurl.normalize_query(q: str) -> str`

Normalizes a raw query string: skips empty segments, splits each pair at the
first `=`, percent-decodes keys and values, removes `utm_*`, `fbclid`, `gclid`,
`msclkid`, `mc_cid` and `mc_eid` case-insensitively, and re-encodes surviving
pairs as `application/x-www-form-urlencoded` in original order. Bare keys are
emitted with `=`. Returns `""` when no pairs survive.

### `bloodurl.normalize_site(site: str) -> str`

Normalizes a site/domain or URL string to its lowercase authority: trims,
strips an optional `scheme://` prefix, cuts at `/`, `?` or `#`, lowercases, and
removes leading `*` and `.` wildcard characters. Returns `""` for empty or
wildcard-only input. Retains userinfo, ports and IPv6 brackets.

### `bloodurl.url_host(url: str) -> str`

Returns the lowercased hostname from a URL or bare authority/path. Strips a
`scheme://` prefix or leading `//`, cuts the authority at `/`, `?` or `#`,
removes userinfo before the first `@`, keeps a bracketed IPv6 literal including
its brackets, and otherwise cuts a `:port` suffix. Returns `""` when no host is
present.

### `bloodurl.url_matches_site(url: str, site: str) -> bool`

Returns `true` when `url_host(url)` equals the normalized `site` or is a
subdomain of it (`host == site || host.ends_with("." + site)`). Empty or
wildcard-only sites match every URL. URL userinfo and ports are ignored;
scheme-less and protocol-relative URLs are accepted. The `site` argument is
normalized before matching.

## Example

The compiled example lives at
[`examples/urls_example.blood`](examples/urls_example.blood) (namespace
`bloodurl.examples`). It exercises every public function and includes a test
that checks its rendered output:

```blood
namespace bloodurl.examples

pub enum TestErr { Failed { msg: str } }

priv fn assert_eq(a: str, b: str) fails { TestErr } {
    if a != b { fail TestErr.Failed { msg: "expected ${b} got ${a}" } }
}

priv fn append_line(mut out: std.bytes.Bytes, key: str, value: str) {
    out.push_str(key)
    out.push_str(": ")
    out.push_str(value)
    out.push_byte(10u8)
}

/// Render example output exercising every public URL helper.
pub fn demo() -> str {
    let raw_url = "HTTPS://User:Pass@Docs.Python.org:443/3/library/asyncio.html/?utm_source=feed&a=hello%20world#top"
    let key = bloodurl.url_key(raw_url)
    let query = bloodurl.normalize_query("utm_source=feed&q=hello%20world&fbclid=z&flag")
    let site = bloodurl.normalize_site("https://Docs.Python.org/3/")
    let host = bloodurl.url_host(raw_url)
    let ipv6 = bloodurl.url_host("http://[2001:DB8::1]:8080/index")
    let matches = if bloodurl.url_matches_site("https://sub.docs.python.org/guide", "*.docs.python.org") { "true" } else { "false" }
    let no_match = if bloodurl.url_matches_site("https://evil.test/docs.python.org", site) { "true" } else { "false" }

    let out = std.bytes.Bytes.new()
    append_line(mut out, "url_key", key)
    append_line(mut out, "query", query)
    append_line(mut out, "site", site)
    append_line(mut out, "host", host)
    append_line(mut out, "ipv6", ipv6)
    append_line(mut out, "matches", matches)
    append_line(mut out, "no_match", no_match)
    out.to_str() ?? ""
}

/// Write the rendered example output to stdout.
pub fn main() -> u8 needs { std.sys.Stdio } {
    let out = demo()
    let written = try {
        std.sys.Stdio.write_out(std.bytes.of_str(out))?
        true
    } catch {
        std.sys.IoError { .. } => false,
    }
    if written { 0u8 } else { 4u8 }
}

test "urls example" {
    assert_eq(demo(), "url_key: https://user:pass@docs.python.org:443/3/library/asyncio.html?a=hello+world\nquery: q=hello+world&flag=\nsite: docs.python.org\nhost: docs.python.org\nipv6: [2001:db8::1]\nmatches: true\nno_match: false\n")?
}
```

When run with the standard host `Stdio` service it writes:

```text
url_key: https://user:pass@docs.python.org:443/3/library/asyncio.html?a=hello+world
query: q=hello+world&flag=
site: docs.python.org
host: docs.python.org
ipv6: [2001:db8::1]
matches: true
no_match: false
```

## Testing

Package tests live in [`urls_tests.blood`](urls_tests.blood) and
[`examples/urls_example.blood`](examples/urls_example.blood); they are
deterministic and offline, covering URL canonicalization, query normalization,
fragments, trailing slashes, tracking parameters, site normalization, hostname
extraction including userinfo/ports/IPv6, and exact/subdomain matching.

From the workspace root:

```sh
blood check
blood test libs/bloodurl
blood test
```

Inside this package directory:

```sh
blood check
```

## License

MIT — see [LICENSE](../../LICENSE).
