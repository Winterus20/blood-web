# blood-web

A pure-Blood (0.0.22) port of the Python `web.py` v11 search and browserless
fetch tool. `blood-web` ships a native `bloodweb` CLI whose subcommands,
JSON/text output shapes, exit codes, cache layout and fetch/search pipeline
mirror the Python original, organized as a Blood workspace of reusable
universal libraries and one application package.

The eleven libraries under `libs/` are clean, configuration-driven and written
in English with no dependency on the `bloodweb` application, its `Ctx`,
`WEBPY_*` environment variables or Turkish diagnostics. Application parity
(historical output shapes, Turkish messages, cache keys and provider behavior)
lives in the `packages/bloodweb` compatibility adapters. See
[docs/UNIVERSAL_LIBRARIES.md](docs/UNIVERSAL_LIBRARIES.md) for the boundary,
dependency overview and actual public APIs.

## Workspace layout

The root `workspace.blood` lists `packages/*` and `libs/*` as members and pins
toolchain `0.0.22` with HTTP grants.

| Package | Namespace(s) | Depends on | Role |
|---|---|---|---|
| [`libs/bloodtext`](libs/bloodtext) | `bloodtext` | — | Python-compatible md5 keys, character lengths, truncation, strip/whitespace collapsing, HTML stripping and Turkish-aware text folding. |
| [`libs/bloodjson`](libs/bloodjson) | `bloodjson` | — | Ordered JSON value model with Python-compatible parse/dump formatting, sorting, duplicate keys and NaN/Infinity handling. |
| [`libs/bloodhtml`](libs/bloodhtml) | `bloodhtml`, `bloodhtml.links`, `bloodhtml.charset` | `bloodtext` | HTML tokenizer/tree builder, entities, CSS selector subset, link extraction and charset detection. |
| [`libs/bloodurl`](libs/bloodurl) | `bloodurl` | — | Pure URL utilities: canonical dedupe keys, query normalization, site normalization, host extraction and site matching. |
| [`libs/bloodextract`](libs/bloodextract) | `bloodextract` | `bloodhtml`, `bloodjson`, `bloodtext` | General readability-style HTML content extraction, metadata/JSON-LD recovery, boilerplate pruning and Markdown/text rendering. |
| [`libs/bloodtransport`](libs/bloodtransport) | `bloodtransport` | `http` | Transport service types plus the live streaming HTTP transport. |
| [`libs/bloodpreflight`](libs/bloodpreflight) | `bloodpreflight` | `bloodtransport` | Config-driven URL scheme checks, private/link-local IP and DNS classification, and robots.txt evaluation. |
| [`libs/bloodcache`](libs/bloodcache) | `bloodcache` | `bloodjson` | TTL file cache with JSON/gzip entries, MD5 keys, quota eviction, pruning, stats and low-level path helpers. |
| [`libs/bloodbatch`](libs/bloodbatch) | `bloodbatch` | — | Deterministic batch planning: ordered dedupe, worker caps, chunk ranges, stats and result expansion. |
| [`libs/bloodpdftext`](libs/bloodpdftext) | `bloodpdftext` | `pdf` | In-memory PDF bytes to plain text, one page at a time. |
| [`libs/bloodfetch`](libs/bloodfetch) | `bloodfetch` | `bloodtransport`, `bloodpreflight`, `bloodcache`, `bloodextract`, `bloodpdftext`, `bloodhtml`, `bloodjson`, `bloodtext` | Universal single-URL fetch core: preflight, transport, content dispatch, link extraction, truncation and ETag/Last-Modified cache. |
| [`packages/bloodweb`](packages/bloodweb) | `bloodweb.*` | all 11 libraries + `regex`, `http`, `pdf` | Application package: CLI, search/providers, fetch/remote/batch, cache, PDF wrapper, preflight/extraction/url adapters and doctor. |

### Dependency overview

- `bloodtext`, `bloodjson`, `bloodurl` and `bloodbatch` are dependency-free
  (Blood standard library only).
- `bloodhtml` depends on `bloodtext`; `bloodextract` composes `bloodhtml`,
  `bloodjson` and `bloodtext`.
- `bloodtransport` wraps the Blood `http` package; `bloodpreflight` depends on
  `bloodtransport`; `bloodpdftext` uses Blood `pdf`; `bloodcache` depends on
  `bloodjson`.
- `bloodfetch` composes `bloodtransport`, `bloodpreflight`, `bloodcache`,
  `bloodextract`, `bloodpdftext`, `bloodhtml`, `bloodjson` and `bloodtext`.
- `packages/bloodweb` composes all eleven libraries plus `regex`, `http` and
  `pdf`; `workspace.blood` grants the HTTP/clock/filesystem capabilities those
  stacks declare.

### Consuming individual libraries

Local workspace use needs no package add: the root `workspace.blood` already
lists `packages/*` and `libs/*` as members, so `blood check` and `blood test`
from the repository root build and test every library in place, and the
application package references the libraries through local workspace
dependencies.

Each library can also be added to another Blood project on its own with
`blood pkg add` using the repository remote `github:Winterus20/blood-web` and
the library path (`libs/<name>`), pinned to a commit or tag that contains that
library. The existing `v0.1.0` tag predates the universal-library extraction
and does not contain the newer library directories; replace the owner for your
own fork and keep the revision pinned for reproducible builds.

## Requirements

- **Blood 0.0.22** toolchain (the workspace pins `0.0.22`).
- **Clang 16+** on `PATH` (or set `BLOOD_CC`) for native builds.
- A supported host: Linux x86-64-v3, Linux arm64, or macOS 15+ on Apple
  Silicon.
- For the differential harness's golden-only mode: Python 3 with only the
  standard library.
- For the optional Python oracle mode: a Python 3.12 virtual environment with
  the packages listed in [harness/README.md](harness/README.md).

## Build, check and test

Run these from the workspace root:

```sh
blood check
blood test                  # 637 tests
blood build bloodweb.main -o bloodweb
./bloodweb doctor --json
python3 harness/run_diff.py --golden-only --all --blood-bin ./bloodweb
```

The package store (`.blood/`) and built binary are ignored by git. See
[docs/DESIGN.md](docs/DESIGN.md) for the architecture and
[docs/PORT_REPORT.md](docs/PORT_REPORT.md) for parity evidence and
deviations.

## CLI usage

```sh
./bloodweb search "query" [-n 8] [--engine auto|all|brave|serper|exa|tavily|querit|linkup|firecrawl|ddgs|searxng|ddg-http|bing]
                         [--time day|week|month|year] [--site DOMAIN] [--country CC] [--lang LL]
                         [--deadline N] [--json] [--debug]
./bloodweb fetch URL... [--json] [--links] [--links-limit N] [--no-cache] [--selector CSS] [--raw]
                        [--max-chars N] [--no-remote] [--workers N] [--deadline N] [--async]
                        [--robots] [--allow-private] [-o FILE] [--debug]
./bloodweb doctor [--json] [--live]
./bloodweb cache stats [--json]
./bloodweb cache clear [all|search|fetch|browse|providers] [--expired] [--json]
./bloodweb render ...   # delegates to an external browser-use script (see below)
```

- **Search** runs the configured provider chain (Brave, Serper, Exa, Tavily,
  Querit, Linkup, Firecrawl, optional SearXNG, HTML DDG/Bing), validates
  results, and merges all engines with reciprocal rank fusion when
  `--engine all` is used.
- **Fetch** applies SSRF/robots preflight, streaming HTTP with redirects,
  content-type extraction (HTML, PDF, JSON, text, XML), selector/raw modes,
  link extraction, ETag revalidation and stale-cache fallback. Multiple URLs
  are deduplicated while preserving order.
- **Cache** stores gzip JSON entries and legacy plain JSON with TTL, quota
  pruning and provider breaker state. Exit codes: `0` success, `2` no results /
  all failed, `3` partial batch, `4` write failure.
- **Environment**: `BLOODWEB_CACHE_DIR` overrides the cache root (default
  `.cache` next to the binary). `WEBPY_*` tuning variables (`WEBPY_API_ORDER`,
  `WEBPY_ALLOW_PRIVATE`, `WEBPY_MAX_MB`, `WEBPY_CACHE_MAX_MB`, timeout
  variables, Firecrawl/Tavily options) and provider API keys (`BRAVE_API_KEY`,
  `SERPER_API_KEY`, `EXA_API_KEY`, `TAVILY_API_KEY`, `QUERIT_API_KEY`,
  `LINKUP_API_KEY`, `FIRECRAWL_API_KEY`) are read from the environment;
  `SEARXNG_URL` enables a SearXNG fallback. Keys are never written to disk.
- **`render`** delegates to an external Python browser-use script (not bundled
  with this repository). The default script path is `browser_use.py` (resolved
  as a file path) and the default interpreter is `python3`; override them with
  `BLOODWEB_BROWSER_USE_SCRIPT` and `BLOODWEB_BROWSER_USE`.

## Compatibility adapters

The application preserves historical v11 behavior through narrow adapters on
top of the universal libraries:

| Application module | Responsibility |
|---|---|
| `bloodweb.url_search` | Search-term extraction, result validation, site filtering and Bing redirect decoding over `bloodurl`. |
| `bloodweb.preflight_compat` | `WEBPY_ALLOW_PRIVATE`, Turkish/ordered JSON preflight errors and browser robots headers/user agent. |
| `bloodweb.extract_compat` | Legacy metadata key order/truncation, title promotion, selector metadata shape and extraction result shape. |
| `bloodweb.cache` | Historical cache keys/paths, gzip fetch preference with legacy plain-JSON fallback, fetch eligibility and stats/clear JSON over `bloodcache`. |
| `bloodweb.batch` | Fetch batch pipeline, error shapes, cache integration and sequential/async entry points using `bloodbatch` planning. |
| `bloodweb.pdftext` | Historical `pdf_text` wrapper around `bloodpdftext.extract_text`. |
| `bloodweb.fetch` | Historical CLI fetch pipeline, attempts, remote fallback and challenge/tiny/truncation handling. |

The universal `bloodfetch` core is declared by `bloodweb`. `bloodweb.fetch`
delegates content dispatch, charset decoding, PDF/JSON/XML/text/HTML
extraction, links and truncation to `bloodfetch.process_response`, while keeping
the historical result JSON, attempts, remote fallback, challenge/tiny flags and
cache policy in the application adapter.

## Differential harness

`harness/` contains a deterministic localhost fixture server, 40 recorded
golden cases and a stdlib-only runner.

```sh
# CI / golden-only mode: compare the Blood binary directly to goldens
python3 harness/run_diff.py --golden-only --all --blood-bin ./bloodweb

# list cases, filter one or more globs, show detailed diffs
python3 harness/run_diff.py --list
python3 harness/run_diff.py --golden-only --all --case 'fetch_*' --blood-bin ./bloodweb --verbose
```

Golden-only mode requires no Python oracle or third-party packages. Optional
Python oracle comparison modes (`--check`, `--python-only`, `--record`) require
a separate Python oracle copy and are documented in
[harness/README.md](harness/README.md).

## Documentation

- [docs/UNIVERSAL_LIBRARIES.md](docs/UNIVERSAL_LIBRARIES.md) — universal
  library boundary, actual merged APIs, dependency overview and compatibility
  adapters.
- [docs/DESIGN.md](docs/DESIGN.md) — workspace architecture, data flow and
  design decisions.
- [docs/PORT_REPORT.md](docs/PORT_REPORT.md) — parity results and documented
  deviations.
- [docs/BENCHMARK.md](docs/BENCHMARK.md) — Python vs Blood benchmarks.
- [harness/README.md](harness/README.md) — harness modes, flags, oracle setup
  and normalisations.
- [CHANGELOG.md](CHANGELOG.md) — release notes.

### Library documentation

Each workspace member has a README with a complete API reference, a compiled
usage example and test instructions. The workspace suite currently has 637
passing tests.

- [`libs/bloodtext/README.md`](libs/bloodtext/README.md) — `bloodtext` text compatibility helpers.
- [`libs/bloodjson/README.md`](libs/bloodjson/README.md) — `bloodjson` ordered JSON model and Python-compatible codec.
- [`libs/bloodhtml/README.md`](libs/bloodhtml/README.md) — `bloodhtml`, `bloodhtml.links`, `bloodhtml.charset` HTML parsing, selectors, links and charset detection.
- [`libs/bloodurl/README.md`](libs/bloodurl/README.md) — `bloodurl` URL canonical keys, query/site normalization and host matching.
- [`libs/bloodextract/README.md`](libs/bloodextract/README.md) — `bloodextract` main-content extraction and Markdown/text rendering.
- [`libs/bloodtransport/README.md`](libs/bloodtransport/README.md) — `bloodtransport` transport service types and live HTTP client.
- [`libs/bloodpreflight/README.md`](libs/bloodpreflight/README.md) — `bloodpreflight` URL safety preflight and robots.txt evaluation.
- [`libs/bloodcache/README.md`](libs/bloodcache/README.md) — `bloodcache` TTL JSON/gzip file cache, quota/prune/stats and path helpers.
- [`libs/bloodbatch/README.md`](libs/bloodbatch/README.md) — `bloodbatch` dedupe plans, worker/chunk planning, stats and result expansion.
- [`libs/bloodpdftext/README.md`](libs/bloodpdftext/README.md) — `bloodpdftext` PDF bytes to plain text.
- [`libs/bloodfetch/README.md`](libs/bloodfetch/README.md) — `bloodfetch` universal single-URL fetch/extract/link/ETag-cache core.
- [`packages/bloodweb/README.md`](packages/bloodweb/README.md) — `bloodweb.*` CLI application, providers, cache, fetch/batch, PDF text, adapters and doctor.

## Known deviations

- Non-raw HTML extraction is a native heuristic rather than
  BeautifulSoup/trafilatura/markdownify; it matches fixtures and is close on
  real pages, but complex pages can differ in length/metadata.
- The Python `ddgs` package is not bundled (`ddgs` reports not installed);
  SearXNG, HTML DDG and Bing scrapers are implemented.
- `curl_cffi` TLS fingerprint impersonation is not implemented; the stage uses
  the native transport with the same labels/order.
- Batch workers run sequentially (result order, dedupe and cache semantics are
  preserved); `--async` delegates to the sequential path.
- JSON integers beyond 64-bit decode as floating point.
- `doctor` reports Blood runtime/dependency capabilities instead of Python
  package versions.
- `render` requires an external `browser_use.py` script (default interpreter
  `python3`; override with `BLOODWEB_BROWSER_USE_SCRIPT` / `BLOODWEB_BROWSER_USE`).

The full list is in
[docs/PORT_REPORT.md](docs/PORT_REPORT.md#documented-deviations).

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 blood-web contributors.

## Contributing

Issues and pull requests are welcome. Keep `blood check`, `blood test` and the
golden-only harness green, document behavioural changes and parity deviations,
and update `CHANGELOG.md` for user-visible changes. Do not commit API keys,
local caches or a private Python oracle copy.
