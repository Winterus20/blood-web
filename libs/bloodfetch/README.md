# bloodfetch

`bloodfetch` is a reusable single-URL fetch core for Blood: it combines a
generic preflight policy, an injectable HTTP transport, charset-aware content
dispatch and extraction (HTML, PDF, JSON, XML and plain text), optional link
collection, character-budget truncation and an ETag/Last-Modified-aware file
cache backed by `bloodcache`. It is pure English, configuration-driven and
application-agnostic: it has no CLI state, no environment variables, no
application cache-key layout, no challenge classification and no remote
provider stages.

- **Package name:** `bloodfetch` (version `0.1.0`)
- **Public namespace:** `bloodfetch`
- **Example namespace:** `bloodfetch.examples`
- **Dependencies:** `bloodtransport`, `bloodpreflight`, `bloodcache`,
  `bloodextract`, `bloodpdftext`, `bloodhtml`, `bloodjson`, `bloodtext`
- **Services:** `bloodtransport.Transport` and `std.sys.Dns` for `fetch_url`;
  `std.sys.Fs` and `std.sys.Clock` are added for `fetch_cached`. The pure
  content pipeline and serialization helpers need no services.

## Features

- **Structured configuration and results.** `FetchOptions` controls selector
  scoping, raw text, links, character and byte budgets, timeout, private-host
  and robots policy, user agent, headers, charset hint and redirects.
  `FetchResult` carries the requested and final URL, HTTP status, normalized
  content type, `ContentKind`, title, text, ordered metadata, links,
  `selector_found`, ETag/Last-Modified validators, a structured `FetchError`,
  cache flags and a truncation flag.
- **Pure content pipeline.** `process_response` turns response bytes into a
  `FetchResult` without I/O: charset decoding through `bloodhtml.charset`,
  PDF text through `bloodpdftext.extract_text`, pretty-printed JSON through
  `bloodjson`, HTML extraction through `bloodextract.extract`, link extraction
  through `bloodhtml.links`, and structured errors for unsupported binary
  types.
- **Policy-aware fetch.** `fetch_url` runs `bloodpreflight.preflight` using
  options mapped onto `PreflightConfig`, performs a GET through
  `bloodtransport.Transport` with merged headers and the configured timeout,
  byte cap, private-host policy, redirect flag and charset hint, and converts
  transport, preflight and HTTP status failures into `FetchError` values.
- **ETag/Last-Modified cache.** `fetch_cached` stores encoded `FetchResult`
  values in a `bloodcache.CacheConfig` directory under a generic `cache_key`.
  Fresh entries return without network access, expired entries drive
  conditional requests, `304` revalidations touch the cache and successful
  responses replace the entry.
- **Safe serialization.** `encode_result` / `decode_result` round-trip every
  result field through `bloodjson.JVal`; malformed, wrong-shape and corrupt
  cache entries decode to `None` and are treated as cache misses.
- **Deterministic offline tests.** Every test uses in-memory fake transports,
  in-memory DNS tables and temporary directories; no test touches the network.

## Installation and workspace use

Inside this repository, `libs/bloodfetch` is a workspace member. A consumer
package declares the dependency and the capabilities its own calls need:

```blood
Package {
    name: "my-app"
    entry: "myapp.main"
    version: "0.1.0"
    deps: [
        Dep { name: "bloodfetch", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
}
```

The library manifest itself is:

```blood
Package {
    name: "bloodfetch"
    version: "0.1.0"
    entry: "bloodfetch.fetch"
    deps: [
        Dep { name: "bloodtransport", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "bloodpreflight", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "bloodcache", caps: [.Clock, .Fs] }
        Dep { name: "bloodextract" }
        Dep { name: "bloodpdftext" }
        Dep { name: "bloodhtml" }
        Dep { name: "bloodjson" }
        Dep { name: "bloodtext" }
    ]
}
```

`bloodtransport` and `bloodpreflight` carry the HTTP transport capability set;
`bloodcache` needs only filesystem and clock access. The extraction, parsing and
text libraries are pure. Tests provide `std.sys.Dns.Memory`, a fake
`bloodtransport.Transport` layer and `std.sys.Host` for temporary directories.

```blood
let opts = bloodfetch.FetchOptions { raw: true, links: true }
let res = bloodfetch.fetch_url("https://example.test/page", opts)
if res.error is .None {
    // use res.title, res.text, res.metadata, res.links
}
```

A fake transport for offline tests implements the service directly:

```blood
priv layer FakeTransport(move body: Vec<u8>): bloodtransport.Transport {
    fn request(req: bloodtransport.HttpRequest) -> bloodtransport.HttpResponse {
        bloodtransport.HttpResponse {
            status: 200u64,
            headers: [("Content-Type", "text/html; charset=utf-8")],
            body: body.clone(),
            final_url: req.url.clone(),
        }
    }
}
```

## Behavior and limits

### Content dispatch in `process_response`

1. **Empty body.** `content.len() == 0` returns `ContentKind.Empty`, empty
   text, empty metadata and no error, regardless of `content_type`; the
   normalized content type and status are still recorded.
2. **PDF.** A response is treated as PDF when the normalized content type
   contains `pdf`, the URL path (query and fragment removed) ends in `.pdf`, or
   the bytes start with `%PDF`. Text comes from
   `bloodpdftext.extract_text`; invalid or unsupported PDFs yield `Pdf` with
   empty text and no error.
3. **HTML.** `text/html`, `application/xhtml+xml` or an empty content type
   selects HTML extraction. `bloodextract.extract` runs with
   `ExtractOptions { selector, raw, include_metadata: true, max_chars: None }`.
   `FetchResult.title` is the document `<title>` text (empty when the document
   has no `<title>`); derived metadata `title` values remain in `metadata`.
   Metadata is the ordered `bloodjson.JVal` object produced by `bloodextract`, with the keys
   `title`, `author`, `published_date`, `sitename`, `language` and `image`
   when available. `selector_found` is `ex.selector_found`.
4. **JSON.** `application/json`, `text/json` and `*+json` decode the bytes and
   pretty-print valid JSON with `bloodjson.dump_indent(value, 2)`. Invalid
   JSON text is kept as decoded text, with the same `Json` kind and no error.
5. **XML.** `application/xml`, `text/xml` and `*+xml` (after HTML handles
   `application/xhtml+xml`) decode bytes to text with `ContentKind.Xml`.
6. **Text.** Every other `text/*` type (`text/plain`, `text/markdown`,
   `text/csv`, `text/tab-separated-values`, and other text types) decodes bytes
   to text with `ContentKind.Text`.
7. **Unsupported.** All remaining content types, including images, audio,
   video, archives, `application/octet-stream` and unknown application types,
   return `ContentKind.Unsupported`, empty text and a structured
   `FetchError { kind: .Unsupported, message: "unsupported content type: <type>", status }`.
   An empty content type is treated as HTML, not unsupported.

Charset decoding follows `bloodhtml.charset.decode_bytes`: an explicit
`FetchOptions.charset_hint` wins, then a `charset` parameter in the
`Content-Type` header, then UTF-8, then lossy UTF-8. Supported decoders are
UTF-8/ASCII, Latin-1, Windows-1252 and UTF-16 LE/BE; unsupported charset names
fall through to the remaining order.

Links are extracted from the full HTML document with
`bloodhtml.links.extract_links(html, url)` only when `opts.links` is true. Each
item becomes `Link { text, url }`; resolved absolute HTTP(S) URLs are
deduplicated and capped by `bloodhtml.links`, fragments are skipped, and both
selector scoping and raw mode still collect links from the whole document.

`max_chars` is a code-point budget applied to the final text of every kind
(`0` means unlimited). When the text is longer, it is truncated with
`bloodtext.truncate_chars` and `truncated` is set. Title, metadata, links and
`selector_found` are unaffected. `process_response` never sets `etag`,
`last_modified`, `error` (except unsupported), `from_cache` or `revalidated`.

### `fetch_url` behavior

- Builds request headers as `User-Agent: opts.user_agent` (when non-empty)
  merged case-insensitively with `opts.headers`; caller headers replace the
  default by name.
- Builds `PreflightConfig { allow_private: opts.allow_private,
  check_robots: opts.check_robots, user_agent: opts.user_agent,
  robots_timeout_ms: opts.timeout_ms, robots_headers: <merged request headers> }`
  and calls `bloodpreflight.preflight`. A denial becomes
  `FetchError { kind: .Preflight, message: <preflight detail>, status: 0 }`
  with an empty result and no transport request. The message is the English
  detail from `bloodpreflight` (for example `private address blocked`,
  `unsupported URL scheme: file`, `robots.txt disallowed`).
- Sends a `GET` request with the merged headers, `timeout_ms`, `max_bytes`,
  `allow_private`, `follow_redirects` and `charset_hint` copied from options,
  empty body, and returns `final_url` from the response when non-empty, else
  the requested URL.
- `resp.error` being set or `resp.status == 0` returns
  `FetchError { kind: .Network, message: <collapsed and 160-char-capped error text>, status: resp.status }`.
- `status == 304` returns an otherwise empty `Empty` result with status `304`,
  `final_url`, and any response `etag`/`last_modified` validators, without an
  error.
- Any other status outside `200..299` returns an empty result with the
  response status, normalized content type, `final_url`, validators and
  `FetchError { kind: .Status, message: "HTTP status <n>", status: <n> }`.
- `200..299` responses feed `process_response` using the response
  `Content-Type`, status and an effective charset hint (`opts.charset_hint`
  when present, otherwise `resp.charset_hint`). Non-empty response `ETag` and
  `Last-Modified` headers populate `etag` and `last_modified`.
  `resp.size_capped` sets `truncated` in addition to any `max_chars`
  truncation.

### Limits and non-goals

- **Single GET only.** There are no retries, POST bodies, cookies, retry
  budgets or provider fallbacks. Redirect following is delegated to the
  provided `Transport`; `bloodtransport.Transport.Live` always follows its
  fixed redirect policy and ignores the request hint, while fakes may honor
  `follow_redirects`.
- **No streaming or decompression.** The whole response is processed in
  memory; `max_bytes` is a transport request hint.
- **Extraction heuristics.** HTML text and metadata quality is bounded by
  `bloodextract` (fixed fallback roots, simple `<meta>` scans and stopword
  language guessing). PDF extraction is bounded by `bloodpdftext` (no Unicode
  font mapping, OCR or form XObjects).
- **Simple unsupported table.** Only the recognized JSON, XML, HTML, PDF and
  `text/*` families are processed as content; every other media type is an
  unsupported-content error.
- **Charset support.** Only the decoders in `bloodhtml.charset` are used; other
  labels fall back to UTF-8 then lossy UTF-8.
- **HTML `max_chars` is post-extraction.** Extraction runs without an internal
  cap and `process_response` truncates the final text, so the truncation flag
  is exact.

### Cache semantics (`cache_key`, `fetch_cached`)

`cache_key(url, opts)` builds a canonical `bloodjson` object from the URL and
the content-affecting options (`selector`, `raw`, `links`, `max_chars`,
`max_bytes`, `charset_hint`, `user_agent`, ordered `headers`,
`follow_redirects`, `allow_private`, `check_robots`; `timeout_ms` is
excluded), hashes its compact dump with `bloodcache.md5_hex`, and returns
`"bloodfetch:v1:<32 hex chars>"`. It does not depend on any application key
scheme.

`fetch_cached(url, opts, cfg, allow_stale)` stores encoded `FetchResult` JSON
values in `cfg.dir` through `bloodcache.get`/`put`/`touch`:

1. **Fresh entry.** If `bloodcache.get(cfg, key, false)` returns data that
   `decode_result` accepts, the result is returned immediately with
   `from_cache = true`, `revalidated = false` and no network/preflight call.
   A fresh entry that fails to decode is removed and treated as missing.
2. **Expired entry.** If a fresh lookup misses, `bloodcache.get(cfg, key,
   true)` is checked for an expired entry. Undecodable data is removed.
   - With `allow_stale = true`, the decoded expired result is returned
     immediately with `from_cache = true`, `revalidated = false` and no
     network access.
   - With `allow_stale = false`, the expired result supplies conditional
     headers: `If-None-Match` from a non-empty cached `etag` and
     `If-Modified-Since` from a non-empty cached `last_modified`, merged over
     `opts.headers`. If the cached result has no validators, a normal fetch is
     performed.
3. **Revalidation.** If the fetched status is `304` (and no error was
   produced) and an expired cached result exists, `bloodcache.touch` refreshes
   the entry mtime and the cached result is returned with `from_cache = true`
   and `revalidated = true`. A `304` without a cached result returns the empty
   `304` result from `fetch_url`.
4. **Fresh result storage.** When the fetch result has `error = None` (and is
   not a handled revalidation), `encode_result` is written with
   `bloodcache.put(cfg, key, ...)`. Preflight, network, status and unsupported
   errors are not stored. Stored results carry `from_cache = false` and
   `revalidated = false`; a cache hit overrides them to `true`/`false` (or
   `true`/`true` for a `304`).
5. **Safe failures.** Missing cache directories, empty `cfg.dir`, missing
   files and corrupt or wrong-shape JSON are treated as misses without
   failing. `fetch_cached` does not enforce `cfg.max_bytes` or prune expired
   files automatically; callers can run `bloodcache.enforce_quota` / `prune`
   on the same config.

## API reference

All items below are declared in namespace `bloodfetch`.

### `FetchOptions`

```blood
pub struct FetchOptions {
    pub selector: Option<str> = Option.None,
    pub raw: bool = false,
    pub links: bool = false,
    pub max_chars: u64 = 0u64,
    pub max_bytes: u64 = 0u64,
    pub timeout_ms: u64 = 30000u64,
    pub allow_private: bool = false,
    pub check_robots: bool = false,
    pub user_agent: str = "bloodfetch/0.1",
    pub headers: Vec<(str, str)> = [],
    pub charset_hint: Option<str> = Option.None,
    pub follow_redirects: bool = true,
}
```

| Field | Default | Meaning |
|---|---|---|
| `selector` | `Option.None` | CSS selector passed to `bloodextract.extract`. |
| `raw` | `false` | Plain-text extraction instead of Markdown. |
| `links` | `false` | Collect HTML links through `bloodhtml.links`. |
| `max_chars` | `0u64` | Final text code-point cap; `0` is unlimited. |
| `max_bytes` | `0u64` | Response body cap hint passed to the transport; `0` keeps transport default. |
| `timeout_ms` | `30000u64` | Request timeout and robots.txt timeout passed to preflight/transport. |
| `allow_private` | `false` | Allows private destinations and skips the private-host preflight block. |
| `check_robots` | `false` | Enables the robots.txt preflight check. |
| `user_agent` | `"bloodfetch/0.1"` | Default `User-Agent` header and robots matching user agent. |
| `headers` | `[]` | Extra request headers merged case-insensitively over the default. |
| `charset_hint` | `Option.None` | Explicit charset override for decoding and transport hint. |
| `follow_redirects` | `true` | Redirect policy hint passed to the transport. |

### Enums

```blood
@derive(Copy, Eq, Show)
pub enum ContentKind { Html, Pdf, Json, Text, Xml, Unsupported, Empty }

@derive(Copy, Eq, Show)
pub enum FetchErrorKind { Network, Status, Preflight, Unsupported }
```

`ContentKind` classifies the processed payload. `FetchErrorKind` classifies a
`FetchError`: transport/zero-status failure, non-2xx HTTP status, preflight
denial, or unsupported binary content.

### `Link`

```blood
@derive(Eq, Show)
pub struct Link {
    pub text: str = "",
    pub url: str = "",
}
```

Visible link text and resolved absolute URL.

### `FetchError`

```blood
@derive(Eq, Show)
pub struct FetchError {
    pub kind: FetchErrorKind = .Network,
    pub message: str = "",
    pub status: u64 = 0u64,
}
```

Structured failure with a short English message and the relevant HTTP status
(`0` for network and preflight failures).

### `FetchResult`

```blood
pub struct FetchResult {
    pub url: str,
    pub final_url: str,
    pub status: u64,
    pub content_type: str,
    pub kind: ContentKind,
    pub title: str,
    pub text: str,
    pub metadata: bloodjson.JVal,
    pub links: Vec<Link>,
    pub selector_found: bool,
    pub etag: Option<str>,
    pub last_modified: Option<str>,
    pub error: Option<FetchError>,
    pub from_cache: bool,
    pub revalidated: bool,
    pub truncated: bool,
}
```

| Field | Description |
|---|---|
| `url` | Requested URL. |
| `final_url` | Final URL from the transport response, falling back to `url`; `process_response` sets it to `url`. |
| `status` | HTTP status code (or `0` for a failed/preflight request). |
| `content_type` | Normalized lowercase media type without parameters (for example `text/html`). |
| `kind` | Content classification. |
| `title` | Document `<title>` for HTML (empty when missing), empty otherwise. |
| `text` | Extracted/decoded/pretty-printed text, possibly truncated by `max_chars`. |
| `metadata` | Ordered `bloodjson.JVal` object; HTML extraction metadata or `{}`. |
| `links` | Resolved links when `opts.links` is true and content is HTML; otherwise empty. |
| `selector_found` | `true` when no selector was requested or the selector matched; `false` when a selector was supplied and missed (or processing was skipped). |
| `etag` | Non-empty response `ETag` validator when available. |
| `last_modified` | Non-empty response `Last-Modified` validator when available. |
| `error` | Structured failure for network, HTTP status, preflight or unsupported content. |
| `from_cache` | `true` when returned from a `bloodcache` entry. |
| `revalidated` | `true` when a conditional request received `304` and reused the cache entry. |
| `truncated` | `true` when `max_chars` cut the text or a `fetch_url` response reported `size_capped`. |

### Functions

#### `merge_headers`

```blood
pub fn merge_headers(base: Vec<(str, str)>, extra: Vec<(str, str)>) -> Vec<(str, str)>
```

Copies `base` and applies `extra`: a matching header name (case-insensitive)
is replaced in place, preserving the original position; unmatched extra
headers are appended in order.

#### `cache_key`

```blood
pub fn cache_key(url: str, opts: FetchOptions) -> str
```

Returns the canonical generic cache key `"bloodfetch:v1:<md5>"` described in
[Cache semantics](#cache-semantics-cache_key-fetch_cached).

#### `process_response`

```blood
pub fn process_response(url: str, content: Vec<u8>, content_type: str, status: u64,
                        opts: FetchOptions) -> FetchResult
```

Pure content pipeline with no services or failures. Performs the dispatch,
decoding, extraction, link collection, metadata recovery and truncation
described above, and returns a result with `final_url = url`, no validators,
`error` only for unsupported content, and cache flags false.

#### `fetch_url`

```blood
pub fn fetch_url(url: str, opts: FetchOptions) -> FetchResult
    needs { bloodtransport.Transport, std.sys.Dns }
```

Runs preflight, performs one GET through the `bloodtransport.Transport`
service and processes a successful response. Network, status, preflight and
unsupported-content failures are returned in `FetchResult.error`. Redirects
and body caps follow the transport contract.

#### `fetch_cached`

```blood
pub fn fetch_cached(url: str, opts: FetchOptions, cfg: bloodcache.CacheConfig,
                    allow_stale: bool) -> FetchResult
    needs { bloodtransport.Transport, std.sys.Dns, std.sys.Fs, std.sys.Clock }
```

Fresh cache hit, expired-entry conditional revalidation or stale return,
`304` cache touch, and fresh-result storage as described in
[Cache semantics](#cache-semantics-cache_key-fetch_cached). Missing and
corrupt entries are safe misses.

#### `encode_result`

```blood
pub fn encode_result(res: FetchResult) -> bloodjson.JVal
```

Serializes a result into a JSON-ready object. Always writes `url`,
`final_url`, `status`, `content_type`, `kind` (`html`, `pdf`, `json`, `text`,
`xml`, `unsupported`, `empty`), `title`, `text`, `metadata`, `links`
(array of `{ text, url }`), `selector_found`, `from_cache`, `revalidated` and
`truncated`. `etag` and `last_modified` are written only when non-empty;
`error` is written as `{ kind, message, status }` only when present, with
error kinds `network`, `status`, `preflight` and `unsupported`.

#### `decode_result`

```blood
pub fn decode_result(v: bloodjson.JVal) -> Option<FetchResult>
```

Inverse of `encode_result`. Returns `None` for non-objects, missing or
wrong-type required fields (`url`, `status`, `kind`, `text`), and unknown
`kind` names. Missing optional fields fall back to safe defaults: empty
`content_type`/`title`, empty `metadata` object, empty `links`, false flags,
and `final_url = url`. Malformed metadata or error objects are ignored rather
than raising.

### Example module

`bloodfetch.examples` exports the compiled example helpers
`html_options() -> FetchOptions`, `extract_html(url, html) -> FetchResult`,
`format_json(url, payload) -> FetchResult` and
`merge_extra_headers(base, extra) -> Vec<(str, str)>`.

## Example

The compiled example lives at
[`examples/fetch_example.blood`](examples/fetch_example.blood) (namespace
`bloodfetch.examples`) and runs as part of the package test suite. It exercises
the pure HTML/JSON pipeline, metadata, links, header merging, cache keys and
`encode_result`/`decode_result` round-tripping without services or network:

```blood
namespace bloodfetch.examples

/// Default options for an HTML page preview with links enabled.
pub fn html_options() -> bloodfetch.FetchOptions {
    bloodfetch.FetchOptions {
        links: true,
        max_chars: 240u64,
    }
}

/// Run an HTML document through the pure content pipeline.
pub fn extract_html(url: str, html: str) -> bloodfetch.FetchResult {
    bloodfetch.process_response(url, std.bytes.of_str(html), "text/html; charset=utf-8", 200u64, html_options())
}

test "fetch example: pure HTML and JSON pipeline, header merge and cache roundtrip" {
    let html = r#"<html lang="en"><head><title>Example Page</title><meta name="author" content="Ada"></head><body><article><h1>Example Page</h1><p>Hello <a href="/docs">docs</a>.</p></article></body></html>"#
    let res = extract_html("https://example.test/page", html)
    assert res.kind == bloodfetch.ContentKind.Html
    assert res.title == "Example Page"
    assert res.links.len() == 1u64
    assert res.links[0].url == "https://example.test/docs"
    assert bloodjson.str_or(res.metadata.clone(), "author", "") == "Ada"
}
```

## Testing

From the repository root:

```sh
blood check libs/bloodfetch
blood test libs/bloodfetch
```

The package tests live in
[`fetch_tests.blood`](fetch_tests.blood) and
[`examples/fetch_example.blood`](examples/fetch_example.blood). They are
deterministic and offline, covering:

- pure `process_response` for HTML extraction, selector/raw modes, link
  collection, JSON pretty printing, text/XML kinds, PDF dispatch by content
  type/path/magic, unsupported binary errors, charset decoding, `max_chars`
  truncation, empty bodies and metadata propagation;
- `merge_headers`, generic `cache_key` stability and option sensitivity, and
  `encode_result`/`decode_result` round-trips with corrupt-shape rejection;
- `fetch_url` with fake transports for success, header merging, redirect
  `final_url` handling, content-type dispatch, network/status errors, `304`
  handling, preflight denial, `allow_private`, robots configuration wiring,
  charset hints and size-cap truncation;
- `fetch_cached` with temporary cache directories for fresh hits, fresh
  fetch/store, expired `304` revalidation and cache touch, expired refresh on
  `200`, `allow_stale`, and missing/corrupt/wrong-shape entries.

## License

MIT — see [LICENSE](../../LICENSE).
