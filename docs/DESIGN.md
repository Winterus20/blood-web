# Design

`blood-web` is a pure-Blood 0.0.22 port of the Python `web.py` v11 search and
browserless-fetch CLI. The code is a Blood workspace: seven reusable libraries
under `libs/` and the application package under `packages/bloodweb`. The root
`workspace.blood` declares `packages/*` and `libs/*` members, pins toolchain
`0.0.22`, and grants the HTTP capability used by the live transport.

## Workspace packages

| Package | Namespace(s) | Responsibility |
|---|---|---|
| `libs/blood-textcompat` | `bloodtext` | Python-compatible md5 keys, character lengths, truncation, `strip`, whitespace collapsing, HTML stripping and Turkish-aware folding. |
| `libs/blood-pyjson` | `bloodjson` | Ordered JSON value model with Python-compatible parse/dump, indentation, key sorting, float repr and NaN/Infinity handling. |
| `libs/blood-html` | `bloodhtml`, `bloodhtml.links`, `bloodhtml.charset` | Quote-aware HTML tokenizer and tolerant tree builder, entity decoding, CSS selector subset, link extraction and charset detection. |
| `libs/blood-extract` | `bloodextract` | Readability-style main-content extraction, metadata/JSON-LD recovery, boilerplate pruning and Markdown/text rendering. |
| `libs/blood-transport` | `bloodtransport` | Transport service types and the live HTTP client used by fetch/search (streaming cap, redirects, headers, errors). |
| `libs/blood-preflight` | `bloodpreflight` | URL scheme checks, private/link-local IP and DNS classification, and robots.txt evaluation with Python 3.12 semantics. |
| `libs/blood-url` | `bloodurl` | URL normalization, site filtering, query helpers and search-result URL deduplication. |
| `packages/bloodweb` | `bloodweb.*` | Application: `bloodweb.main` entry, CLI, cache, search/providers, fetch/remote/batch, PDF text and doctor. |

Each library is independently consumable with
`blood pkg add github:Winterus20/blood-web@v0.1.0 --path libs/<name>`; the app
package composes them. Every member has a README with its full public API
reference, a compiled example and test instructions; the complete list is in
the [Library documentation](../README.md#library-documentation) section of the
root README.

## Data flow

### CLI and context

`bloodweb.main` parses arguments, builds a per-invocation context from the
environment (cache root, timeouts, provider order, allow-private, API keys),
and dispatches `search`, `fetch`, `doctor`, `cache` or `render`. Commands are
stateless: persistent state lives only in the cache directory and provider
breaker file. Exit codes are `0` success, `2` no results / all failed, `3`
partial batch success and `4` output-file write failure.

### Search

A query flows through cache lookup, then the configured provider chain:
Brave, Serper, Exa, Tavily, Querit, Linkup, Firecrawl, optional SearXNG, HTML
DDG and Bing. Provider-specific parameters (freshness, country, language,
site, result count, deadline) are enriched per request. Results are validated
for site/term coverage with Turkish character folding; `--engine all` merges
validated results with Reciprocal Rank Fusion and URL deduplication. Provider
failures update the persisted breaker/backoff state (`providers.json`), and
non-empty results are cached for six hours under a key of
`(engine, n, query, options)`.

### Fetch

Batch fetch normalizes and deduplicates URLs, preserving input order. Each URL
goes through:

1. **Preflight** – scheme allowlist, DNS resolution and private/link-local IP
   rejection (unless `--allow-private` / `WEBPY_ALLOW_PRIVATE=1`), and optional
   `robots.txt` enforcement.
2. **Cache** – lookup in `cache/fetch` by `(url, options, version)`; fresh
   entries return immediately. Expired entries trigger conditional requests
   (`If-None-Match` / `If-Modified-Since`), refresh on `304`, and may fall back
   to stale content on transient failures.
3. **Transport** – the live `bloodtransport` HTTP client streams the response
   with a size cap (`WEBPY_MAX_MB`), follows redirects, records the final URL,
   status, content type, validators and charset, and returns structured errors.
4. **Extraction** – content-type dispatch: HTML gets charset detection,
   tokenizer/tree parsing, optional selector scoping, boilerplate pruning,
   metadata/JSON-LD extraction, readability-style text or raw text, Markdown
   rendering and link extraction; PDFs go through the PDF text extractor;
   JSON is pretty-printed; plain text and XML are preserved; binary types are
   rejected. `--max-chars` truncates with `truncated` metadata.
5. **Fallbacks** – optional remote extraction APIs (Firecrawl, Tavily, Exa)
   run for HTML when local extraction is blocked or too short (unless
   `--no-remote`, `--raw` or a selector is used). If all local/remote options
   fail, the result reports `needs_browser`; `render` delegates to an external
   browser-use script (default `browser_use.py` run with `python3`, overridable
   through `BLOODWEB_BROWSER_USE_SCRIPT` and `BLOODWEB_BROWSER_USE`).

Successful, non-empty, non-challenge results are stored as gzip JSON (legacy
plain JSON remains readable). The cache is quota-pruned and periodically
pruned by age.

### Cache and doctor

The cache root defaults to `.cache` next to the binary and is overridden by
`BLOODWEB_CACHE_DIR`. Subdirectories are `search`, `fetch` and `browse`, with
`providers.json` for breaker state. `cache stats` and `cache clear` inspect or
remove entries by area and expiry. `doctor` is offline and reports runtime,
capability/dependency status, provider configuration/cooldowns and cache
statistics; `--live` optionally probes configured providers.

## Key design decisions

- **Pure Blood, no external HTML stack.** The port implements its own HTML
  tokenizer/tree builder, selector engine, text extractor, JSON codec and
  text-compat helpers. This keeps the build self-contained and gives large
  startup and small-page speedups, at the cost of heuristic non-raw extraction
  parity on complex pages.
- **Python data compatibility.** Ordered JSON output, Python-compatible float
  formatting, duplicate-key handling, Unicode whitespace/folding, md5 cache
  keys, gzip/legacy cache files and Python 3.12 `robotparser` semantics are
  preserved so cache entries and CLI output remain comparable with the Python
  implementation.
- **Service-oriented libraries.** `bloodtransport` defines the transport
  service types and a live implementation; `bloodpreflight` has no context
  dependency, so the libraries can be reused and tested independently.
- **Safety by default.** Private and link-local destinations are blocked after
  DNS resolution; unsupported URL schemes are rejected; response size is
  capped; API keys are read only from the environment and never written to the
  cache.
- **Deterministic differential testing.** The fixture server uses fixed
  content and ephemeral localhost ports; recorded goldens normalize ports,
  timings and Python-runtime-only doctor fields so CI can validate the native
  binary without Python packages.

## Known deviations

See [PORT_REPORT.md](PORT_REPORT.md#documented-deviations) for the full list.
The major ones are heuristic non-raw extraction instead of
BeautifulSoup/trafilatura/markdownify, no bundled `ddgs` package, no
`curl_cffi` TLS impersonation, sequential batch workers, 64-bit JSON integer
decoding, Blood-native doctor dependency fields, and an external
`browser_use.py` script for `render` (run with `python3` by default, overridable
via `BLOODWEB_BROWSER_USE_SCRIPT` / `BLOODWEB_BROWSER_USE`).
