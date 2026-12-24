# Universal libraries and the bloodweb application

This document defines the boundary between the eleven reusable,
general-purpose Blood libraries and the `bloodweb` CLI application under
`packages/bloodweb`. The libraries are published in standalone public GitHub
repositories at tag `v0.1.0` and are consumed by this app-only repository as
pinned Git dependencies; their sources are not vendored here. The universal
libraries expose configuration structs, structured results and English
diagnostics; they are configuration-driven and do not depend on `bloodweb`,
its `Ctx`, `web.py` parity formats, Turkish diagnostics or `WEBPY_*`
environment variables.

The `bloodweb` application remains the reference CLI product built on top of
these libraries. Application-side compatibility adapters preserve historical
CLI output, JSON key order, Turkish messages, cache keys, provider fallbacks
and the 40-case golden harness.

All eleven universal libraries are wired into the `bloodweb` application
through the compatibility adapters described below. In particular,
`bloodweb.fetch` delegates content dispatch, charset decoding,
PDF/JSON/XML/text/HTML extraction, links and truncation to
`bloodfetch.process_response` while retaining historical result JSON,
attempts, remote stages, challenge/tiny flags and cache policy.

## Packages and dependencies

| Package | Standalone source | Responsibility | Dependencies |
|---|---|---|---|
| `bloodtext` | [`github:Winterus20/bloodtext@v0.1.0`](https://github.com/Winterus20/bloodtext) | text compatibility helpers | — (stdlib only) |
| `bloodjson` | [`github:Winterus20/bloodjson@v0.1.0`](https://github.com/Winterus20/bloodjson) | ordered JSON model/codec | — (stdlib only) |
| `bloodhtml` | [`github:Winterus20/bloodhtml@v0.1.0`](https://github.com/Winterus20/bloodhtml) | HTML parser/selectors/links/charset | `bloodtext` |
| `bloodurl` | [`github:Winterus20/bloodurl@v0.1.0`](https://github.com/Winterus20/bloodurl) | URL canonicalization, query/site normalization, host matching | — (stdlib only) |
| `bloodextract` | [`github:Winterus20/bloodextract@v0.1.0`](https://github.com/Winterus20/bloodextract) | general HTML content extraction | `bloodhtml`, `bloodjson`, `bloodtext` |
| `bloodtransport` | [`github:Winterus20/bloodtransport@v0.1.0`](https://github.com/Winterus20/bloodtransport) | transport request/response types and HTTP service | `http` |
| `bloodpreflight` | [`github:Winterus20/bloodpreflight@v0.1.0`](https://github.com/Winterus20/bloodpreflight) | URL safety and robots.txt policy | `bloodtransport` |
| `bloodcache` | [`github:Winterus20/bloodcache@v0.1.0`](https://github.com/Winterus20/bloodcache) | TTL file cache with gzip/JSON, quota, prune, stats and path helpers | `bloodjson` |
| `bloodbatch` | [`github:Winterus20/bloodbatch@v0.1.0`](https://github.com/Winterus20/bloodbatch) | ordered dedupe/planning/chunking/worker/stats/result helpers | — (stdlib only) |
| `bloodpdftext` | [`github:Winterus20/bloodpdftext@v0.1.0`](https://github.com/Winterus20/bloodpdftext) | PDF bytes to plain text | `pdf` |
| `bloodfetch` | [`github:Winterus20/bloodfetch@v0.1.0`](https://github.com/Winterus20/bloodfetch) | reusable single-URL fetch/extract/link/ETag cache core | `bloodtransport`, `bloodpreflight`, `bloodcache`, `bloodextract`, `bloodpdftext`, `bloodhtml`, `bloodjson`, `bloodtext` |
| `bloodweb` (application) | this repository (`packages/bloodweb`) | CLI, search/providers/remote/doctor, historical fetch pipeline, compat adapters | all 11 libraries + `regex`, `http`, `pdf` |

## Public APIs

Signatures below match the actual `pub` declarations in the standalone library repositories at tag `v0.1.0`.

### bloodurl

Pure URL utilities with no dependencies, services or failures.

```blood
pub fn url_key(url: str) -> str
pub fn normalize_query(q: str) -> str
pub fn normalize_site(site: str) -> str
pub fn url_host(url: str) -> str
pub fn url_matches_site(url: str, site: str) -> bool
```

- `url_key` builds a canonical dedupe key: lowercase scheme/authority, fragment
  dropped, trailing path slashes trimmed, tracking query parameters
  (`utm_*`, `fbclid`, `gclid`, `msclkid`, `mc_cid`, `mc_eid`) removed and the
  remaining query form-encoded in original order. Query parameter order is not
  sorted.
- `normalize_query` normalizes a query substring (no leading `?`).
- `normalize_site` lowercases a domain/URL authority and strips wildcard
  prefixes; `url_host` extracts a lowercase host; `url_matches_site` matches a
  host or subdomain (empty sites match everything).

`bloodurl` intentionally contains no JSON or regex code. Application-specific
search validation, site result filtering, search-term extraction and Bing URL
decoding live in `bloodweb.url_search`.

### bloodpreflight

Config-driven preflight policy. The library never reads environment variables.

```blood
pub struct PreflightConfig {
    pub allow_private: bool = false,
    pub check_robots: bool = false,
    pub user_agent: str = "bloodpreflight/0.1",
    pub robots_timeout_ms: u64 = 5000u64,
    pub robots_headers: Vec<(str, str)> = [],
}

pub enum PreflightDenial { InvalidUrl, UnsupportedScheme, PrivateAddress, RobotsDisallowed }

pub struct PreflightResult {
    pub allowed: bool,
    pub denial: Option<PreflightDenial>,
    pub detail: str,
    pub host: str,
}

pub fn host_is_private(host: str) -> bool needs { std.sys.Dns }
pub fn robots_permits(robots_text: str, url: str, ua: str) -> bool
pub fn robots_allowed(url: str, cfg: PreflightConfig) -> bool needs { bloodtransport.Transport }
pub fn preflight(url: str, cfg: PreflightConfig) -> PreflightResult
    needs { bloodtransport.Transport, std.sys.Dns }
```

`preflight` runs URL parse/scheme checks, private-host classification (unless
`allow_private`) and optional robots evaluation (when `check_robots`) in that
order. `robots_permits` implements CPython 3.12 `robotparser` semantics;
`robots_allowed` fetches `<origin>/robots.txt` through
`bloodtransport.Transport` using `cfg.robots_headers` when non-empty, otherwise
a single `User-Agent` header from `cfg.user_agent`. Transport errors and
robots statuses other than `200`/`401`/`403` allow fetching; `401`/`403` deny.
`detail` is empty when allowed, otherwise an English reason such as
`invalid URL`, `unsupported URL scheme: file`, `private address blocked` or
`robots.txt disallowed`.

### bloodextract

Pure, offline HTML extraction.

```blood
pub struct ExtractOptions {
    pub selector: Option<str> = Option.None,
    pub raw: bool = false,
    pub include_metadata: bool = true,
    pub max_chars: Option<u64> = Option.None,
}

pub struct Extracted {
    pub title: str,
    pub text: str,
    pub metadata: bloodjson.JVal,
    pub selector_found: bool,
}

pub fn extract(html: str, url: str, options: ExtractOptions) -> Extracted
```

`extract` returns the `<title>` text (never promoted from metadata), Markdown
or raw plain text, an ordered metadata object with `title`, `author`,
`published_date`, `sitename`, `language` and `image` keys when available, and
a `selector_found` flag. `include_metadata` and `max_chars` are optional;
`selector` scopes extraction with a fallback root when nothing matches.
Historical `web.py`/trafilatura parity (metadata key order and truncation,
title promotion when extracted text is at least 200 characters, selector
metadata shape and the legacy `{title, text, meta}` result) is reconstructed
by the application adapter `bloodweb.extract_compat`.

### bloodcache

File-backed JSON cache with MD5 filenames, optional gzip, TTL-by-mtime,
oldest-first quota eviction, age pruning and directory statistics.

```blood
pub struct CacheConfig {
    pub dir: str = "",
    pub ttl_secs: u64 = 3600u64,
    pub max_bytes: u64 = 0u64,
    pub compress: bool = false,
}

pub struct CacheStats {
    pub files: u64 = 0u64,
    pub bytes: u64 = 0u64,
    pub fresh: u64 = 0u64,
    pub expired: u64 = 0u64,
    pub empty: u64 = 0u64,
    pub oldest_age_s: Option<u64> = Option.None,
    pub newest_age_s: Option<u64> = Option.None,
}
```

Key API:

```blood
pub fn md5_hex(s: str) -> str
pub fn key_path(cfg: CacheConfig, key: str) -> str
pub fn get(cfg: CacheConfig, key: str, allow_expired: bool) -> Option<bloodjson.JVal>
    needs { std.sys.Fs, std.sys.Clock }
pub fn put(cfg: CacheConfig, key: str, move value: bloodjson.JVal) -> bool
    needs { std.sys.Fs }
pub fn remove(cfg: CacheConfig, key: str) -> bool needs { std.sys.Fs }
pub fn touch(cfg: CacheConfig, key: str) -> bool needs { std.sys.Fs }
pub fn list(cfg: CacheConfig) -> Vec<str> needs { std.sys.Fs }
pub fn stats(cfg: CacheConfig) -> CacheStats needs { std.sys.Fs, std.sys.Clock }
pub fn prune(cfg: CacheConfig) -> u64 needs { std.sys.Fs, std.sys.Clock }
pub fn enforce_quota(cfg: CacheConfig) -> u64 needs { std.sys.Fs }
pub fn clear(cfg: CacheConfig) -> u64 needs { std.sys.Fs }
```

`get` takes an explicit `allow_expired` boolean: pass `false` for fresh-only
reads, `true` to return expired entries. `put` does not enforce quota
implicitly; callers invoke `enforce_quota`. `CacheConfig.compress` selects
`.json.gz` versus `.json` key paths; low-level helpers select gzip by a `.gz`
path suffix.

Low-level path helpers for adapters with their own key/path policy:

```blood
pub fn read_json(path: str) -> Option<bloodjson.JVal> needs { std.sys.Fs }
pub fn write_json(path: str, move v: bloodjson.JVal) -> bool needs { std.sys.Fs }
pub fn read_entry(path: str) -> Option<bloodjson.JVal> needs { std.sys.Fs }
pub fn write_entry(path: str, move v: bloodjson.JVal) -> bool needs { std.sys.Fs }
pub fn is_fresh(path: str, ttl_secs: u64) -> bool needs { std.sys.Fs, std.sys.Clock }
pub fn list_entry_names(dir: str) -> Vec<str> needs { std.sys.Fs }
pub fn prune_dir(dir: str, cutoff_secs: f64) -> u64 needs { std.sys.Fs }
pub fn enforce_dir_quota(dir: str, max_bytes: u64) -> u64 needs { std.sys.Fs }
pub fn dir_stats(dir: str, ttl_secs: u64) -> CacheStats needs { std.sys.Fs, std.sys.Clock }
pub fn remove_dir_entries(dir: str, expired_only: bool, ttl_secs: u64) -> u64
    needs { std.sys.Fs, std.sys.Clock }
```

Entries are plain `*.json` or gzip `*.json.gz` (64 MiB decompression cap).
The application adapter `bloodweb.cache` keeps historical cache keys
(`[url, opts, "v11"]` MD5), gzip fetch preference, legacy plain-JSON fallback,
fetch-result eligibility rules and stats/clear JSON while delegating storage
operations to `bloodcache`.

### bloodbatch

Pure, fetcher-independent batch planning helpers. The package does not depend
on `bloodjson` or any I/O service.

```blood
pub struct DedupePlan {
    pub unique: Vec<str> = [],
    pub groups: Vec<Vec<u64>> = [],
    pub duplicate_count: u64 = 0u64,
}

pub struct BatchConfig {
    pub workers: u64 = 1u64,
    pub max_workers: u64 = 16u64,
}

pub struct BatchStats {
    pub total: u64 = 0u64,
    pub unique: u64 = 0u64,
    pub duplicates: u64 = 0u64,
    pub processed: u64 = 0u64,
    pub failed: u64 = 0u64,
}

pub fn plan_dedupe(items: Vec<str>) -> DedupePlan
pub fn effective_workers(requested: u64, unique_items: u64, max_workers: u64) -> u64
pub fn chunk_ranges(total: u64, chunk_size: u64) -> Vec<(u64, u64)>
pub fn plan_stats(total: u64, plan: DedupePlan, processed: u64, failed: u64) -> BatchStats
pub fn expand_indices(plan: DedupePlan, total: u64) -> Vec<Option<u64>>
pub fn expand_results<T: std.Clone>(plan: DedupePlan, unique_results: Vec<Option<T>>) -> Vec<Option<T>>
```

`plan_dedupe` preserves first-seen order in `unique` and records every
original input index in `groups`; `duplicate_count` is
`items.len() - unique.len()`. `effective_workers` treats a zero request as `1`,
caps at `max_workers` (zero cap treated as `1`) and clamps to `unique_items`
(returning `0` for an empty batch). `chunk_ranges` yields half-open
`(start, end)` ranges covering `0..total`; `chunk_size == 0` is treated as `1`.
`expand_indices` maps original slots to unique indices; `expand_results` clones
each unique result back into all of its original slots. There is no fetch,
cache, network, worker scheduling or `Ctx` knowledge in the library.
`bloodweb.batch` uses these planners while keeping the application fetch
pipeline, error shapes and cache integration.

### bloodpdftext

Pure, deterministic PDF byte extraction built on Blood `pdf`.

```blood
pub fn extract_text(data: Vec<u8>) -> str
```

`extract_text` parses the document, extracts each page independently, joins
page texts with `\n\n` and trims the result. Invalid, empty, encrypted or
corrupt input returns `""`; the function does not declare `fails`. The
application wrapper keeps the historical name
`bloodweb.pdftext.pdf_text`.

### bloodfetch

Universal single-URL fetch core. It does not know `Ctx`, `web.py`, challenge
or tiny-shell classification, remote provider fallback, Turkish messages or
application cache keys.

Options and result types:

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

pub enum ContentKind { Html, Pdf, Json, Text, Xml, Unsupported, Empty }
pub enum FetchErrorKind { Network, Status, Preflight, Unsupported }

pub struct Link { pub text: str = "", pub url: str = "" }

pub struct FetchError {
    pub kind: FetchErrorKind = .Network,
    pub message: str = "",
    pub status: u64 = 0u64,
}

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

Functions:

```blood
pub fn merge_headers(base: Vec<(str, str)>, extra: Vec<(str, str)>) -> Vec<(str, str)>
pub fn cache_key(url: str, opts: FetchOptions) -> str
pub fn encode_result(res: FetchResult) -> bloodjson.JVal
pub fn decode_result(v: bloodjson.JVal) -> Option<FetchResult>
pub fn process_response(url: str, content: Vec<u8>, content_type: str, status: u64,
                        opts: FetchOptions) -> FetchResult
pub fn fetch_url(url: str, opts: FetchOptions) -> FetchResult
    needs { bloodtransport.Transport, std.sys.Dns }
pub fn fetch_cached(url: str, opts: FetchOptions, cfg: bloodcache.CacheConfig,
                    allow_stale: bool) -> FetchResult
    needs { bloodtransport.Transport, std.sys.Dns, std.sys.Fs, std.sys.Clock }
```

Behavior:

- `merge_headers` merges headers case-insensitively, replacing matching base
  names in place and appending new headers.
- `process_response` is the pure content pipeline: empty bodies become
  `ContentKind.Empty`; PDFs (content type, `.pdf` URL path or `%PDF` magic)
  use `bloodpdftext.extract_text`; HTML/XHTML (and empty content type) decode
  charset via `bloodhtml.charset`, extract via `bloodextract.extract`,
  optionally collect links via `bloodhtml.links`; JSON is pretty-printed via
  `bloodjson`; XML and other `text/*` are decoded; remaining types become
  `Unsupported` with a structured error. `max_chars` (0 = unlimited) truncates
  text and sets `truncated`.
- `fetch_url` runs `bloodpreflight.preflight` with options mapped onto
  `PreflightConfig`, performs one GET through `bloodtransport.Transport` with
  merged headers, timeout, byte cap, private-host/redirect flags and charset
  hint, and returns structured `FetchError` values for preflight, network and
  non-2xx status failures. `304` returns an empty result with validators and no
  error; `2xx` responses run `process_response` and record validators.
- `cache_key` returns `"bloodfetch:v1:<md5>"` over a canonical option document
  (timeout excluded). `encode_result`/`decode_result` round-trip `FetchResult`
  through `bloodjson.JVal`; malformed entries decode to `None`.
- `fetch_cached` uses `bloodcache` for fresh hits, expired conditional requests
  (`If-None-Match`/`If-Modified-Since`), `304` cache touches, stale returns when
  `allow_stale` is true, and storage of fresh successful results. It does not
  prune or enforce `cfg.max_bytes` itself.

`bloodweb.fetch` delegates its local content pipeline to
`bloodfetch.process_response` (HTML/PDF/JSON/XML/text dispatch, charset,
extraction, links and truncation) and maps the structured result back to the
historical JSON shape, info flags, metadata order, challenge/tiny heuristics,
attempts, remote fallback and historical cache eligibility. The generic
`merge_headers` helper is case-insensitive; the app keeps its historical
case-sensitive merge separately.

## Application compatibility adapters

| Application module | Owns |
|---|---|
| `bloodweb.url_search` | `search_terms`, `validate`, `filter_site`, `bing_decode` over `bloodurl` helpers |
| `bloodweb.preflight_compat` | `WEBPY_ALLOW_PRIVATE` flag, exact Turkish/ordered JSON `preflight_info`, browser robots headers and `web.py` robots user agent |
| `bloodweb.extract_compat` | legacy metadata key order/truncation, title promotion at 200 chars, selector metadata shape and exact `{title, text, meta}` result |
| `bloodweb.cache` | historical keys/paths, gzip fetch preference, legacy plain JSON fallback, fetch eligibility, stats/clear JSON; low-level wrappers over `bloodcache` |
| `bloodweb.batch` | fetch pipeline, error shapes, cache integration, sequential/async API using `bloodbatch` planning |
| `bloodweb.pdftext` | `pdf_text` alias/wrapper delegating to `bloodpdftext.extract_text` |
| `bloodweb.fetch` | CLI fetch JSON result, info/metadata mapping, attempts, remote fallback, challenge/tiny/truncation flags; delegates content pipeline to `bloodfetch.process_response` |

## Verification invariants

- Universal library sources contain no `bloodweb` references, `Ctx`,
  `WEBPY_*`, `web.py` parity text or Turkish diagnostics.
- Application CLI behavior is unchanged: 40/40 golden harness cases pass.
- The application test suite passes 178/178 tests, covering the compatibility
  adapters and application package; universal library suites run in their
  standalone repositories.
- Every library has English README/API docs, a compiled example, and
  deterministic offline tests. Existing test coverage is preserved or moved to
  the corresponding application compat test file, never silently dropped.
