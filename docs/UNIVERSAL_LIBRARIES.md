# Universal libraries and the bloodweb application

This document defines the boundary between the reusable, general-purpose Blood
libraries and the `bloodweb` CLI application. The universal libraries are intended
for any Blood project: they expose configuration structs, structured results and
English diagnostics, and do not depend on `bloodweb`, its `Ctx`, `web.py` parity
formats, Turkish diagnostics or `WEBPY_*` environment variables.

The `bloodweb` application remains the reference product built on top of these
libraries. Application-side compatibility adapters preserve all historical CLI
output, JSON key order, Turkish messages, provider fallbacks and the 40-case
golden harness.

## Packages

| Package | Responsibility | Dependencies |
|---|---|---|
| `bloodtext` | text compatibility helpers | — |
| `bloodjson` | ordered JSON model/codec | — |
| `bloodhtml` | HTML parser/selectors/links/charset | `bloodtext` |
| `bloodurl` | URL canonicalization, site matching, query normalization | — |
| `bloodextract` | general HTML content extraction | `bloodhtml`, `bloodjson`, `bloodtext` |
| `bloodtransport` | transport request/response types and HTTP service | `http` |
| `bloodpreflight` | URL safety and robots.txt policy | `bloodtransport` |
| `bloodcache` | TTL file cache with gzip/JSON, quota, prune and stats | `bloodjson` |
| `bloodbatch` | ordered dedupe/planning/chunking/worker/result helpers | — (optional `bloodjson`) |
| `bloodpdftext` | PDF bytes to plain text | `pdf` |
| `bloodfetch` | reusable single-URL fetch/extract/link/ETag cache core | `bloodtransport`, `bloodpreflight`, `bloodextract`, `bloodpdftext`, `bloodcache`, `bloodhtml`, `bloodjson`, `bloodtext` |
| `bloodweb` (application) | CLI, search/providers/remote/doctor, challenge handling, compat adapters | all libraries + `regex`, `http`, `pdf` |

## Universal API contracts (v0.1.0)

### bloodurl

General URL utilities only. Search-engine result filtering moves to the
application's `bloodweb.url_search` adapter.

```text
url_key(url: str) -> str                       # canonical dedupe key
normalize_site(site: str) -> str               # lowercased host/domain
url_matches_site(url: str, site: str) -> bool  # host or subdomain match
normalize_query(q: str) -> str                 # stable query normalization
url_host(url: str) -> str                      # lowercased hostname
```

`bloodurl` must not depend on JSON or regex; `search_terms`, `validate`,
`filter_site`, `bing_decode` are application-specific.

### bloodpreflight

```text
PreflightConfig {
    allow_private: bool = false
    check_robots: bool = false
    user_agent: str = "bloodpreflight/0.1"
    robots_timeout_ms: u64 = 5000
    robots_headers: Vec<(str, str)> = []
}
PreflightDenial { InvalidUrl, UnsupportedScheme, PrivateAddress, RobotsDisallowed }
PreflightResult { allowed: bool, denial: Option<PreflightDenial>, detail: str, host: str }

preflight(url: str, cfg: PreflightConfig) -> PreflightResult
robots_permits(robots_text: str, url: str, ua: str) -> bool
robots_allowed(url: str, cfg: PreflightConfig) -> bool
host_is_private(host: str) -> bool
```

`preflight` performs scheme, private-host and optional robots checks. Transport
errors and non-200 robots statuses other than 401/403 allow fetching, matching
the existing policy. The library never reads environment variables.

### bloodextract

```text
ExtractOptions {
    selector: Option<str> = Option.None
    raw: bool = false
    include_metadata: bool = true
    max_chars: Option<u64> = Option.None
}
Extracted {
    title: str
    text: str
    metadata: bloodjson.JVal
    selector_found: bool
}

extract(html: str, url: str, options: ExtractOptions) -> Extracted
```

The library extracts a clean document title, raw or Markdown text, structured
metadata and optional char truncation. Historical `web.py`/trafilatura parity
(metadata key order, title promotion at 200 chars, selector metadata shape) is
reconstructed by the application adapter `bloodweb.extract_compat`.

### bloodcache

```text
CacheConfig {
    dir: str = ""
    ttl_secs: u64 = 3600
    max_bytes: u64 = 0            # 0 means unlimited
    compress: bool = false
}
CacheStats {
    files: u64, bytes: u64, fresh: u64, expired: u64, empty: u64
    oldest_age_s: Option<u64>, newest_age_s: Option<u64>
}

get(cfg, key, allow_expired=false) -> Option<JVal>
put(cfg, key, value) -> bool
remove(cfg, key) -> bool
touch(cfg, key) -> bool
list(cfg) -> Vec<str>
stats(cfg) -> CacheStats
prune(cfg) -> u64
enforce_quota(cfg) -> u64
clear(cfg) -> u64
```

Low-level path helpers (`read_entry`, `write_entry`, `is_fresh`,
`list_entry_names`, `prune_dir`, `enforce_dir_quota`, `dir_stats`,
`remove_dir_entries`) support adapters that keep their own key/path policy.
Entries are JSON (`*.json`) or gzip JSON (`*.json.gz`). The application adapter
keeps historical cache keys, gzip preference, legacy plain fallback and
fetch-result eligibility rules.

### bloodbatch

Fetcher-independent planning helpers: preserve input order while deduplicating,
report duplicate occurrences, compute effective worker counts within a cap,
chunk ranges, merge per-unique results back into the original order, and compute
batch statistics (`total`, `unique`, `duplicates`, `processed`, `failed`).
No fetch, cache, network or `Ctx` knowledge.

### bloodpdftext

```text
extract_text(data: Vec<u8>) -> str
```

Extracts each page independently and joins page text with `\n\n`; invalid input
returns an empty string. The application wrapper keeps the historical name
`bloodweb.pdftext.pdf_text`.

### bloodfetch

General single-URL fetch core. It must not know `Ctx`, `web.py`, challenge/tiny
shell classification, remote provider fallback, Turkish messages or application
cache keys.

Core types (names may be refined, but the capabilities are required):

```text
FetchOptions {
    selector: Option<str>, raw: bool, links: bool
    max_chars: u64, max_bytes: u64, timeout_ms: u64
    allow_private: bool, check_robots: bool
    user_agent: str, headers: Vec<(str, str)>
    charset_hint: Option<str>, follow_redirects: bool
}
Link { text: str, url: str }
FetchError { kind: FetchErrorKind, message: str, status: u64 }
FetchResult {
    url, final_url, status, content_type, title, text
    metadata: JVal, links: Vec<Link>, selector_found: bool
    etag: Option<str>, last_modified: Option<str>
    error: Option<FetchError>, from_cache: bool, revalidated: bool
}
```

Required capabilities:

- preflight check (optional) and transport request with configured headers,
  timeout, max bytes and redirect policy;
- content-type/charset dispatch for HTML, PDF, JSON, plain text, XML and
  unsupported binary types;
- HTML extraction through `bloodextract`, PDF through `bloodpdftext`, JSON
  pretty printing through `bloodjson`, links through `bloodhtml.links`;
- optional max-char truncation and structured network/preflight/status errors;
- ETag/Last-Modified conditional requests backed by `bloodcache`, including
  304 revalidation and stale/expired handling.

Application adapter `bloodweb.fetch` keeps the exact historical JSON shape,
attempt list, remote provider stages, challenge/tiny heuristics, cache
eligibility and stale-cache behavior.

## Application compatibility adapters

| Application module | Owns |
|---|---|
| `bloodweb.url_search` | `search_terms`, `validate`, `filter_site`, `bing_decode` |
| `bloodweb.preflight_compat` | `WEBPY_ALLOW_PRIVATE`, exact Turkish/JSON `preflight_info`, browser robots headers |
| `bloodweb.extract_compat` | metadata key order, title promotion, selector metadata, exact `Extracted` shape |
| `bloodweb.cache` | historical keys/paths, legacy plain JSON fallback, fetch eligibility, stats/clear JSON |
| `bloodweb.batch` | fetch pipeline, error shapes, cache integration, sequential/async API |
| `bloodweb.pdftext` | `pdf_text` alias/wrapper |
| `bloodweb.fetch` | CLI fetch JSON result, attempts, remote fallback, challenge/tiny/truncation flags |

## Verification invariants

- Universal library sources contain no `bloodweb` references, `Ctx`,
  `WEBPY_*`, `web.py` parity text or Turkish diagnostics.
- Application CLI behaviour is unchanged: 40/40 golden harness cases pass in
  golden-only and oracle modes.
- Every library has English README/API docs, a compiled example, and
  deterministic offline tests. Existing test coverage is preserved or moved to
  the corresponding application compat test file, never silently dropped.
