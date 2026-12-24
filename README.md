# blood-web

A pure-Blood (0.0.22) port of the Python `web.py` v11 search and browserless
fetch tool. `blood-web` ships a native `bloodweb` CLI whose subcommands,
JSON/text output shapes, exit codes, cache layout and fetch/search pipeline
mirror the Python original, organized as a Blood workspace of reusable
libraries and one application package.

## Workspace layout

The root `workspace.blood` lists `packages/*` and `libs/*` as members and pins
toolchain `0.0.22` with HTTP grants.

| Package | Namespace(s) | Role |
|---|---|---|
| [`libs/blood-textcompat`](libs/blood-textcompat) | `bloodtext` | Python-compatible md5 keys, character lengths, truncation, strip/whitespace collapsing, HTML stripping and Turkish-aware text folding. |
| [`libs/blood-pyjson`](libs/blood-pyjson) | `bloodjson` | Ordered JSON value model with Python-compatible parse/dump formatting, sorting, duplicate keys and NaN/Infinity handling. |
| [`libs/blood-html`](libs/blood-html) | `bloodhtml`, `bloodhtml.links`, `bloodhtml.charset` | HTML tokenizer/tree builder, entities, CSS selector subset, link extraction and charset detection. |
| [`libs/blood-extract`](libs/blood-extract) | `bloodextract` | Readability-style main-content extraction, metadata/JSON-LD recovery, boilerplate pruning and Markdown/text rendering. |
| [`libs/blood-transport`](libs/blood-transport) | `bloodtransport` | Transport service types plus the live streaming HTTP transport used by fetch and search. |
| [`libs/blood-preflight`](libs/blood-preflight) | `bloodpreflight` | URL scheme checks, private/link-local IP and DNS classification, and robots.txt evaluation. |
| [`libs/blood-url`](libs/blood-url) | `bloodurl` | URL normalization, site filtering, search query helpers and result deduplication. |
| [`packages/bloodweb`](packages/bloodweb) | `bloodweb.*` | Application package: `bloodweb.main` entry point, CLI, cache, search/providers, fetch/remote/batch, PDF text and doctor. |

### Consuming individual libraries

Each library can be added to another Blood project on its own:

```sh
blood pkg add github:<owner>/blood-web@v0.1.0 --path libs/blood-html
```

`<owner>` is a placeholder for the GitHub user or organization hosting this
repository (or your fork); replace it with the real account name, for example
`github:acme/blood-web@v0.1.0`. Keep the tag or revision pinned for
reproducible builds, and change the `--path` to select a different workspace
member (for example `libs/blood-pyjson`, `libs/blood-extract` or the
application package at `packages/bloodweb`).

Local workspace use needs no package add: the root `workspace.blood` already
lists `packages/*` and `libs/*` as members, so `blood check` and `blood test`
from the repository root build and test every library in place, and the
application package references the libraries through local path dependencies.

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
blood test                  # 536 tests
blood build bloodweb.main -o bloodweb
./bloodweb doctor --json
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

Golden-only mode requires no Python oracle or third-party packages. The
optional Python oracle comparison adds `--oracle /path/to/web.py` (or
`WEBPY_REFERENCE`, with a `reference/web.py` fallback if you keep one locally)
and `--check`, `--python-only` or `--record`; see
[harness/README.md](harness/README.md).

## Documentation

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
usage example and test instructions. The workspace suite currently has 536
passing tests (445 ported parity baseline + 91 package/example tests).

- [`libs/blood-textcompat/README.md`](libs/blood-textcompat/README.md) — `bloodtext` text compatibility helpers.
- [`libs/blood-pyjson/README.md`](libs/blood-pyjson/README.md) — `bloodjson` ordered JSON model and Python-compatible codec.
- [`libs/blood-html/README.md`](libs/blood-html/README.md) — `bloodhtml`, `bloodhtml.links`, `bloodhtml.charset` HTML parsing, selectors, links and charset detection.
- [`libs/blood-extract/README.md`](libs/blood-extract/README.md) — `bloodextract` main-content extraction and Markdown/text rendering.
- [`libs/blood-transport/README.md`](libs/blood-transport/README.md) — `bloodtransport` transport service types and live HTTP client.
- [`libs/blood-preflight/README.md`](libs/blood-preflight/README.md) — `bloodpreflight` URL safety preflight and robots.txt evaluation.
- [`libs/blood-url/README.md`](libs/blood-url/README.md) — `bloodurl` URL normalization, site filtering, query helpers and deduplication.
- [`packages/bloodweb/README.md`](packages/bloodweb/README.md) — `bloodweb.*` CLI application, providers, cache, fetch/batch, PDF text and doctor.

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
