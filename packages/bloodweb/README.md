# bloodweb

`bloodweb` is a native Blood port of the Python `web.py` v11 search and
browserless-fetch CLI. It provides one command-line application, `bloodweb`,
for web search across keyed API providers and free HTML engines, article-style
or raw page fetching with SSRF/robots preflight, PDF and structured-content
extraction, optional remote extraction APIs, cache inspection and diagnostics,
and delegation of JavaScript-heavy pages to an external browser-use script.
The command-line contract, JSON/text output shapes, cache layout, TTLs and
exit codes follow the Python v11 implementation.

- **Package:** `bloodweb` (application package, version `0.2.0`)
- **Entry point:** `bloodweb.main`
- **Public namespaces:** `bloodweb.cli`, `bloodweb.core`, `bloodweb.cache`,
  `bloodweb.search`, `bloodweb.providers`, `bloodweb.remote`,
  `bloodweb.fetch`, `bloodweb.batch`, `bloodweb.url_search`,
  `bloodweb.preflight_compat`, `bloodweb.extract_compat`, `bloodweb.doctor`,
  `bloodweb.pdftext`, `bloodweb.main`, `bloodweb.examples`

## Features

- **Search** across Brave, Serper, Exa, Tavily, Querit, Linkup and Firecrawl
  APIs plus free SearXNG, DuckDuckGo HTML and Bing HTML engines. `--engine
  auto` walks the configured provider chain until a validated result set is
  found; `--engine all` queries every configured source and merges results
  with Reciprocal Rank Fusion.
- **Browserless fetch** with scheme/private-host/robots preflight, streaming
  HTTP with redirects and a response-size cap, charset-aware decoding,
  HTML to readable text or raw text, CSS-selector scoping, link extraction,
  PDF text extraction, JSON pretty-printing, plain text/XML passthrough,
  Markdown rendering, ETag/Last-Modified revalidation and stale-cache
  fallback.
- **Remote extraction fallback** through Firecrawl, Tavily and Exa when local
  HTML extraction is blocked or too short (disabled by `--no-remote`,
  `--raw` or `--selector`).
- **Cache management** with gzip fetch entries and legacy plain-JSON
  readability, MD5 keys, per-area TTLs, quota and age pruning, provider
  breaker state, `cache stats` and `cache clear`.
- **Diagnostics** via an offline `doctor` report (with optional `--live`
  provider probes) and `--debug` tracing to stderr.
- **Browser rendering delegation** via `render`, which launches an external
  browser-use script; the script is not bundled with this repository.
- **Universal library foundation:** eleven reusable, clean English and
  configuration-driven libraries published as standalone GitHub repositories at
  tag `v0.1.0` and consumed as pinned Git dependencies; application parity
  (Turkish messages, JSON shapes, `WEBPY_*` environment handling, historical
  cache keys and extraction metadata) lives in compatibility adapters. See
  [`../../docs/UNIVERSAL_LIBRARIES.md`](../../docs/UNIVERSAL_LIBRARIES.md).

## Dependencies

`packages/bloodweb/package.blood` declares the entry point `bloodweb.main` and
depends on all eleven universal libraries plus Blood's `http`, `pdf` and
`regex` packages. The libraries are `.Git` dependencies pinned to tag
`v0.1.0` in their standalone GitHub repositories:

| Dependency | Source | Role in `bloodweb` |
|---|---|---|
| `bloodtext` | [`github:Winterus20/bloodtext@v0.1.0`](https://github.com/Winterus20/bloodtext/tree/v0.1.0) | MD5 cache keys, Unicode character lengths/truncation, whitespace and Turkish folding helpers. |
| `bloodjson` | [`github:Winterus20/bloodjson@v0.1.0`](https://github.com/Winterus20/bloodjson/tree/v0.1.0) | Ordered JSON value model and Python-compatible parse/dump formatting. |
| `bloodhtml` | [`github:Winterus20/bloodhtml@v0.1.0`](https://github.com/Winterus20/bloodhtml/tree/v0.1.0) | HTML tokenizer/tree builder, entities, CSS selectors, link extraction and charset detection. |
| `bloodurl` | [`github:Winterus20/bloodurl@v0.1.0`](https://github.com/Winterus20/bloodurl/tree/v0.1.0) | Pure URL canonical keys, query/site normalization, host extraction and site matching; search validation and filtering live in `bloodweb.url_search`. |
| `bloodextract` | [`github:Winterus20/bloodextract@v0.1.0`](https://github.com/Winterus20/bloodextract/tree/v0.1.0) | General main-content extraction, metadata/JSON-LD recovery and Markdown/text output; legacy metadata shape lives in `bloodweb.extract_compat`. |
| `bloodtransport` | [`github:Winterus20/bloodtransport@v0.1.0`](https://github.com/Winterus20/bloodtransport/tree/v0.1.0) | Transport service interface and the live streaming HTTP client. |
| `bloodpreflight` | [`github:Winterus20/bloodpreflight@v0.1.0`](https://github.com/Winterus20/bloodpreflight/tree/v0.1.0) | Config-driven URL scheme checks, private-address/DNS classification and robots.txt evaluation; app parity policy lives in `bloodweb.preflight_compat`. |
| `bloodcache` | [`github:Winterus20/bloodcache@v0.1.0`](https://github.com/Winterus20/bloodcache/tree/v0.1.0) | TTL JSON/gzip file cache, quota eviction, pruning, stats and low-level helpers; `bloodweb.cache` keeps historical keys and eligibility. |
| `bloodbatch` | [`github:Winterus20/bloodbatch@v0.1.0`](https://github.com/Winterus20/bloodbatch/tree/v0.1.0) | Dedupe planning, worker/chunk helpers, stats and result expansion used by `bloodweb.batch`. |
| `bloodpdftext` | [`github:Winterus20/bloodpdftext@v0.1.0`](https://github.com/Winterus20/bloodpdftext/tree/v0.1.0) | PDF byte-buffer text extraction; `bloodweb.pdftext.pdf_text` is a historical wrapper. |
| `bloodfetch` | [`github:Winterus20/bloodfetch@v0.1.0`](https://github.com/Winterus20/bloodfetch/tree/v0.1.0) | Universal single-URL fetch/extract/link/ETag-cache core; `bloodweb.fetch` delegates content dispatch/charset/extraction/links/truncation to `bloodfetch.process_response`. |
| `http` | Blood package (`.Blood`) | HTTP client reactor/DNS/transport primitives used by the entry point and transport stack. |
| `pdf` | Blood package (`.Blood`) | PDF document parsing used by `bloodpdftext`. |
| `regex` | Blood package (`.Blood`) | Regular expressions for search-term extraction, validation and Bing URL decoding in `bloodweb.url_search`. |

The root `package.lock` pins every fetched library and its transitive Git and
Blood dependencies to tag refs (`refs/tags/v0.1.0` for the standalone
libraries); run `blood pkg fetch` on a fresh clone to populate `.blood/` from
GitHub. Direct capability caps live on the `Dep` entries in
`packages/bloodweb/package.blood`: `http`, `bloodtransport`, `bloodpreflight`
and `bloodfetch` have clock, filesystem, net, process, random and scheduler
caps, `bloodcache` has `[.Clock, .Fs]`, and `bloodurl` has `[.Stdio]` for its
compiled example. `pdf` and `regex` have no capability caps. `workspace.blood` grants the transitive
HTTP stack (`schedule`, `tls`, `tls.io`) through toolchain `0.0.22`. The
universal libraries are clean English, configuration-driven code; application
parity lives in the compatibility adapters described in
[`../../docs/UNIVERSAL_LIBRARIES.md`](../../docs/UNIVERSAL_LIBRARIES.md).

## Installation and use

### Building from this repository

The repository root `workspace.blood` lists only `packages/*` as its member;
library sources are not vendored in this repository. Clone the repository,
fetch the pinned Git dependencies, then check, test and build from the root:

```sh
blood pkg fetch
blood check
blood test
blood build bloodweb.main -o bloodweb
./bloodweb doctor --json
```

### Consuming the CLI or libraries from another project

The CLI is built from this repository as shown above (or you can use a binary
built from a checkout). Each reusable library is published in its own standalone
GitHub repository and can be added individually to another Blood project with:

```sh
blood pkg add github:Winterus20/<name>@v0.1.0
```

Replace `<name>` with the library name and keep the tag pinned for reproducible
builds. `blood pkg add` fetches the library's own pinned Git dependencies from
their repositories. HTTP libraries (`bloodtransport`, `bloodpreflight`,
`bloodfetch`) require capability grants in the consumer workspace, as printed
by `blood pkg add` and documented in their repositories; `bloodcache` needs
clock and filesystem capabilities. The `packages/bloodweb` application package
itself is built from this repository: it composes all eleven libraries plus
`http`/`pdf`/`regex` as declared in `package.blood` and relies on the
workspace-level grants in `workspace.blood`. Each standalone library repository
has its own README with its complete API reference; the universal/application
boundary is documented in
[`../../docs/UNIVERSAL_LIBRARIES.md`](../../docs/UNIVERSAL_LIBRARIES.md).

## Build, test and verify

Run from the repository root:

```sh
blood pkg fetch                               # fetch pinned Git dependencies from GitHub (fresh clones)
blood check                                   # package type/ownership/lint check
blood test                                    # 178 application tests
blood build bloodweb.main -o bloodweb         # build the native CLI
./bloodweb doctor --json
python3 harness/run_diff.py --golden-only --all --blood-bin ./bloodweb
```

The application package currently has **178** passing tests (library tests and
examples run in their standalone repositories and are not counted by this
workspace). Inside `packages/bloodweb` itself, `blood check` checks that package
in the workspace context. The differential harness in `harness/` contains a
deterministic localhost fixture server and 40 recorded golden cases; golden
mode needs only Python 3's standard library. Optional Python oracle comparison
modes (`--check`, `--python-only`, `--record`) require a separate oracle copy;
see [`harness/README.md`](../../harness/README.md) for oracle setup and all
modes and flags.

The package tests live beside their sources:

- `cache_tests.blood` — gzip/legacy cache files through `bloodcache`,
  fetch/search keys, quota, stats, expiry, clears, pruning and touch behavior.
- `cli_tests.blood` — argument parsing, formatting, exit codes, cache/doctor
  output, CLI dispatch and render delegation/script lookup.
- `core_app_tests.blood` — generated challenge/header/status compatibility
  vectors (leave this file to its generator).
- `extract_compat_tests.blood` — legacy metadata/order, title promotion and
  selector metadata around `bloodextract`.
- `fetch_tests.blood` — fetch stages, content types, selector/challenge/tiny
  handling, remote providers, stale/304 fallbacks, robots/private preflight,
  batch dedupe/order and caching.
- `pdftext_tests.blood` — `pdf_text` wrapper behavior and invalid PDF handling.
- `preflight_compat_tests.blood` — `WEBPY_ALLOW_PRIVATE`, Turkish/ordered JSON
  preflight errors and browser robots headers.
- `search_tests.blood` — URL/site/query helpers, provider parameter mapping,
  validation, breaker/backoff, RRF merge, search cache and explicit engines.
- `url_search_tests.blood` — search terms, validation, site filtering and Bing
  redirect decoding.
- `examples/app.blood` — compiled usage example plus a test that exercises
  the example helpers offline.

## CLI reference

The CLI has five subcommands: `search`, `fetch`, `render`, `doctor` and
`cache`. Positional arguments and options are parsed by hand to match the
Python argparse behavior; `--name=value` syntax is accepted for options, `--`
ends option parsing for `search`, `fetch` and `cache clear`, and unknown
options or missing values are usage errors (exit `2`). Human-readable CLI
notes, debug lines and doctor labels are Turkish to preserve output parity
with Python v11; JSON keys and field names are English.

### `search`

```text
bloodweb search QUERY [-n N] [--engine ENGINE] [--time day|week|month|year]
                      [--site DOMAIN] [--country CC] [--lang LL]
                      [--deadline SECS] [--json] [--debug]
```

- `QUERY` is required; exactly one positional query is accepted.
- `-n N` defaults to `8`; the effective count is clamped to `1..50`.
- `--engine` accepts `auto` (default), `all`, `brave`, `serper`, `exa`,
  `tavily`, `querit`, `linkup`, `firecrawl`, `ddgs`, `searxng`, `ddg-http`
  and `bing`. `ddgs` is accepted by the parser but the Python `ddgs` library is
  not bundled, so it reports not installed and yields no results.
- `--time` limits freshness to `day`, `week`, `month` or `year` using each
  provider's own parameter vocabulary.
- `--site` normalizes the domain, appends `site:<domain>` to the query when
  not already present, and filters final results to that site.
- `--country` is trimmed and uppercased to two characters; `--lang` is
  trimmed and lowercased (up to eight characters).
- `--deadline` is the overall search budget in seconds (default `60`; `0`
  means no overall deadline). Per-provider calls also clamp to `1..12` seconds
  when a deadline is active.
- `--json` is accepted for parity; search output is always a JSON array on
  stdout (indented by one space). `--debug` writes cache/debug/attempt
  information (including the attempt summary as JSON) to stderr.
- Each result object has `title`, `url`, `snippet` and `engine` (plus
  `published_date` when the provider supplies one). `--engine all` adds an
  `engines` array and a `score`; unvalidated fallback results carry
  `validated: false`. An empty result set exits `2` with a stderr hint.

### `fetch`

```text
bloodweb fetch URL... [--json] [--links] [--links-limit N] [--no-cache]
                      [--selector CSS] [--raw] [--max-chars N]
                      [--no-remote] [--workers N] [--deadline SECS]
                      [--async] [--robots] [--allow-private]
                      [-o FILE | --output FILE] [--debug]
```

- At least one URL is required. URLs are normalized/deduplicated while
  preserving first-seen order; duplicates share one fetch and receive the same
  result. Relative/unsupported schemes and private/link-local hosts are
  rejected during preflight unless allowed.
- `--json` prints compact JSON: one object for a single URL, an array for
  multiple URLs. Without `--json`, each result is rendered as a `# Title` /
  `URL: ... | engine: ... | status: ...` block followed by extracted text,
  informational notes, optional links and debug attempts. Multi-URL text
  output separates blocks with 70 `=` characters.
- `--links` includes extracted links (array of `{text, url}` objects in JSON;
  an aligned text list without `--json`). `--links-limit N` caps displayed
  links; `0` or a negative value shows all (default `80`).
- `--selector CSS` scopes HTML extraction to a CSS selector subset; if the
  selector matches nothing, full-page text is returned and
  `info.selector_found` is `false`. Using `--selector` skips remote
  extraction.
- `--raw` uses raw HTML text extraction instead of the readability heuristic;
  it also skips remote extraction.
- `--max-chars N` truncates final text to `N` Unicode code points (default
  `20000`; `0` disables truncation). `chars` reports the pre-truncation count
  and `truncated` reports whether truncation occurred.
- `--no-cache` bypasses cache reads and writes. `--no-remote` disables
  Firecrawl/Tavily/Exa fallback. `--async` is accepted as an alias of the
  sequential batch path.
- `--workers N` is accepted (default `4`; effective clamp `1..16` and at most
  the number of unique URLs) but this port processes unique URLs
  sequentially.
- `--deadline SECS` is the overall fetch budget (default `90`; `0` means no
  overall deadline). Stage timeouts are reduced to the remaining budget.
- `--robots` fetches and evaluates `robots.txt` per call (5-second timeout,
  `web.py` user agent). There is no persistent robots cache.
- `--allow-private` permits private/link-local hosts; the environment flag
  `WEBPY_ALLOW_PRIVATE` does the same.
- `-o FILE` / `--output FILE` writes the same JSON payload as `--json` but
  indented, atomically replacing `FILE`, and prints `[kaydedildi] FILE` to
  stderr. A write failure exits `4`.
- `--debug` includes per-stage `attempts` and debug lines. In text mode,
  attempts are printed after the result when present; JSON always includes
  `attempts`.

A fetch result object contains `url`, `title`, `text`, `engine`, `info`,
`api`, `links`, `attempts`, `chars`, `truncated` and `ok`, plus optional
`meta`, `cached`, `revalidated` and `stale`. `info` carries stage details such
as `status`, `final_url`, `content_type`, `html_len`, `text_len`, `blocked`,
`tiny`, `selector_found`, `etag`, `last_modified`, `size_capped`,
`unsupported`, `error`, `needs_browser`, `challenge`, `not_found`,
`remote_skipped`, `remote`, `json`, `pdf` and `definitive` where applicable.

### `render`

```text
bloodweb render [--] ARG...
```

`render` forwards `render` plus all remaining arguments verbatim to an
external Python browser-use script (`[ARGS...]` are not parsed by
`bloodweb`). It looks up:

- **Script:** `BLOODWEB_BROWSER_USE_SCRIPT` when non-empty, otherwise
  `browser_use.py` (a relative path resolved from the current working
  directory).
- **Interpreter/program:** `BLOODWEB_BROWSER_USE` when non-empty, otherwise
  `python3`.

If the script does not exist, it prints `browser_use.py bulunamadi: <script>`
and exits `2`. If the interpreter cannot be started, it prints
`web.py: browser_use.py baslatilamadi` and exits `1`. Otherwise stdout/stderr
are inherited and the child's exit status is returned (signals map to
`128 + signal`, unknown status to `1`). The browser-use script is not
included in this repository.

### `doctor`

```text
bloodweb doctor [--json] [--live]
```

- Without `--live`, `doctor` performs no network calls and reports version,
  runtime (`python: "blood"`), dependency mapping, provider key
  configuration/cooldown state, effective provider order, SearXNG/private
  flags and cache statistics. `--json` prints the report as indented JSON;
  otherwise it prints the human-readable report matching Python v11.
- `--live` sends a small query (`"python programming language"`, two results)
  to each provider that has a key and adds a `live` object with `ok`,
  `results`/`error` and `ms`; providers without keys report `live: "no key"`.
  This mode uses the network and can take time.

### `cache`

```text
bloodweb cache stats [--json] [--debug]
bloodweb cache clear [all|search|fetch|browse|providers] [--expired] [--json] [--debug]
```

- `cache stats` reports per-area `files`, `bytes`, `fresh`, `expired`, `empty`,
  `oldest_age_s` and `newest_age_s` for `search`, `fetch` and `browse`. JSON
  output is the raw object; text output prints one aligned line per area with
  sizes in KB.
- `cache clear` removes entries for the selected area (default `all`) or only
  expired entries with `--expired`; output is JSON counts by area or the text
  line `silindi: search=..., fetch=..., browse=..., providers=...`. For
  providers, `--expired` removes breaker entries whose cooldown has ended
  while keeping active ones; without `--expired` the whole `providers.json`
  file is removed (count `1` if it existed).
- `cache --debug stats` is also accepted; `--debug` has no effect on cache
  output.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success: search returned results; all fetched URLs succeeded; `doctor`, `cache` or `render` succeeded (render returns the child's code, normally `0`). |
| `1` | `render` could not start the configured interpreter/script process. |
| `2` | Usage/argument error; `search` returned no results; all fetched URLs failed; `render` could not find the script. |
| `3` | Partial batch fetch: at least one URL succeeded and at least one failed. |
| `4` | `-o`/`--output` file could not be written. |

For `render`, the child's exit status is returned directly; a signal
termination becomes `128 + signal`, and an unknown status becomes `1`.

## Environment variables

| Variable | Default / behavior |
|---|---|
| `BLOODWEB_CACHE_DIR` | Overrides the cache root. When unset/empty, the root is `.cache` next to the running executable, falling back to `.cache` in the current working directory. |
| `BLOODWEB_BROWSER_USE_SCRIPT` | Path to the external `render` script; default `browser_use.py`. |
| `BLOODWEB_BROWSER_USE` | Interpreter/program used by `render`; default `python3`. |
| `WEBPY_MAX_MB` | Maximum response body size in MB; default `5`. Applies to fetch and provider API requests. |
| `WEBPY_CACHE_MAX_MB` | Fetch cache quota in MB; default `100`; `0` disables quota pruning. |
| `WEBPY_HTTP_TIMEOUT` | Local `httpx` stage timeout in seconds; default `20`. |
| `WEBPY_CFFI_TIMEOUT` | `curl_cffi` stage timeout in seconds; default `25`. |
| `WEBPY_API_TIMEOUT` | Default provider API request timeout in seconds; default `12` (deadline clamping can shorten per-call timeouts to `1..12`). |
| `WEBPY_REMOTE_TIMEOUT` | Remote extraction timeout budget in seconds; default `45`. |
| `WEBPY_API_ORDER` | Comma-separated provider order (unknown names ignored; empty/invalid falls back to `brave,serper,exa,tavily,querit,linkup,firecrawl`). |
| `WEBPY_ALLOW_PRIVATE` | Truthy values `1`, `true`, `yes`, `on` (trimmed, case-insensitive) allow private/link-local hosts like `--allow-private`. |
| `WEBPY_FIRECRAWL_CATEGORIES` | Comma-separated categories passed to Firecrawl search as `categories`. |
| `WEBPY_FIRECRAWL_MAX_AGE_MS` | Integer passed as `maxAge` to Firecrawl scrape (ignored if unset or not an integer). |
| `WEBPY_TAVILY_EXTRACT_DEPTH` | `extract_depth` for Tavily extraction; default `advanced`. |
| `SEARXNG_URL` | Base URL that enables SearXNG (`<base>/search` with `format=json`), both as an engine and as an `auto`/`all` fallback. |
| `BRAVE_API_KEY` / `BRAVE_SEARCH_API_KEY` | Brave Search key, checked in that order. |
| `SERPER_API_KEY` | Serper key. |
| `EXA_API_KEY` | Exa key (search and remote extraction). |
| `TAVILY_API_KEY` | Tavily key (search and remote extraction). |
| `QUERIT_API_KEY` | Querit key. |
| `LINKUP_API_KEY` | Linkup key. |
| `FIRECRAWL_API_KEY` | Firecrawl key (search and remote extraction). |

API keys are read only from the environment and are never written to cache or
breaker files; the doctor report shows only whether a key is present and the
matching environment variable name.

## Cache layout, keys and TTLs

Default root: `.cache` (see `BLOODWEB_CACHE_DIR`). Layout:

```text
<cache-root>/
  search/<md5>.json          # search results, plain JSON, 6 h TTL
  fetch/<md5>.json.gz        # fetch results, gzip JSON, 1 h TTL
  fetch/<md5>.json           # legacy plain-JSON fetch entries (readable)
  browse/                    # area tracked by stats/clear/prune, 1 h TTL
  providers.json             # provider breaker/cooldown state
  .pruned                    # mtime marks the last age/quota prune run
```

- **Search key:** MD5 of sorted JSON `[engine, n, query, extra]` where `extra`
  contains `time_range`, `site`, `country` and `lang` when present; without
  extras the key is MD5 of `"<engine>|<n>|<query>"`. Only non-empty filtered
  result arrays are written, and only fresh entries are read.
- **Fetch key:** MD5 of sorted JSON `[url, opts, "v11"]`, where `opts` is
  `{selector, raw, remote, links}`.

| Data | TTL | Notes |
|---|---|---|
| Search results | 6 h (`SEARCH_TTL`) | Non-empty results only; stale/empty entries ignored. |
| Fetch results | 1 h (`FETCH_TTL`) | Fresh entry returns immediately with `cached: true`. |
| Browse area | 1 h (`BROWSE_TTL`) | Maintained for stats/clear/prune compatibility; this port does not write browse entries. |
| Provider permanent cooldown | 6 h | Set on HTTP 401/402/403 or insufficient funds/credit responses. |
| Provider backoff | 60 s, 300 s, 900 s, 1800 s | Applied per consecutive failure; `Retry-After` is clamped to 30 s..6 h. |
| Prune gate | 6 h (`PRUNE_EVERY`) | Age pruning removes search entries older than 12 h, fetch/browse older than 2 h, and enforces the fetch quota oldest-first. |

Fetch behavior around the cache:

- Fresh entry: returned immediately, finalized with `--max-chars`, marked
  `cached: true`.
- Expired entry: used for conditional request headers (`If-None-Match`,
  `If-Modified-Since`); a `304` response reuses it with `cached: true` and
  `revalidated: true` and touches the cache mtime.
- Transient/blocked failure: the expired entry is reused as stale content
  (`stale: true`, `info.stale: true`, `needs_browser` removed) unless the
  failure is definitive (`400`, `404`, `410`, unsupported content or an
  explicit `definitive` flag).
- Cache writes skip empty text, stale results, engines ending in `error`, and
  results whose `info` has truthy `needs_browser`, `challenge` or `error`.
- Gzip entries are written atomically; legacy plain-JSON fetch entries remain
  readable and are removed when a new gzip entry replaces them.

## Search provider chain and breaker

- **Default API order:** `brave`, `serper`, `exa`, `tavily`, `querit`,
  `linkup`, `firecrawl` (override with `WEBPY_API_ORDER`). Request count caps
  are `20, 100, 100, 20, 50, 50, 50` respectively, additionally capped by the
  requested `n`.
- **Endpoints:** Brave `GET /res/v1/web/search`, Serper `POST
  https://google.serper.dev/search`, Exa `POST https://api.exa.ai/search`,
  Tavily `POST https://api.tavily.com/search`, Querit `POST
  https://api.querit.ai/v1/search`, Linkup `POST
  https://api.linkup.so/v1/search`, Firecrawl `POST
  https://api.firecrawl.dev/v2/search`. Remote extraction uses Firecrawl
  `POST https://api.firecrawl.dev/v2/scrape`, Tavily `POST
  https://api.tavily.com/extract` and Exa `POST https://api.exa.ai/contents`.
- **Free engines:** `ddgs` (stub, reports not installed), `searxng` (requires
  `SEARXNG_URL`), `ddg-http` (DuckDuckGo HTML endpoint) and `bing` (Bing HTML
  endpoint).
- **`auto`:** tries API providers in order, skipping missing keys, active
  cooldowns, deadline exhaustion, failures, empty results and results that
  fail site/term validation. The first validated non-empty result wins and
  clears that provider's breaker. If none validates, it tries the free engines
  in `ddgs, searxng, ddg-http, bing` order and returns the first raw fallback
  marked `validated: false` if present.
- **`all`:** queries all configured API and free engines, collects validated
  batches, and merges them with Reciprocal Rank Fusion (`score +=
  1 / (61 + rank)`, rounded to four decimals; ties broken by URL ascending),
  deduplicating by normalized URL key and adding an `engines` array. If no
  batch validates, raw batches are marked `validated: false` and merged.
- **Explicit API engine:** requires its key and respects cooldown; failures
  update the breaker. Explicit free engines run directly (`searxng` returns
  nothing without `SEARXNG_URL`; `ddgs` always returns nothing).
- **Breaker persistence:** `providers.json` stores per-provider `until`,
  `reason`, `at`, `fails`, `last_error`, `last_error_at` and `last_ok_at`.
  Failures increment `fails` and set the cooldown (permanent 6 h, clamped
  `Retry-After`, or exponential backoff); success resets `until`/`fails` and
  records `last_ok_at` while preserving the last error fields.
- **Validation:** API results in `auto`/`all` must pass site and query-term
  validation (with Turkish-aware folding); the query is augmented with
  `site:<domain>` when `--site` is used and final results are also filtered
  by site.
- **Remote fallback (`fetch`):** Firecrawl, Tavily and Exa are tried in that
  order only for non-definitive local failures when not disabled, and only
  when the returned markdown/text is longer than 800 characters. Remote
  success updates the same breaker state. Remote providers skip when in
  cooldown.

## Fetch pipeline

1. **Preflight:** `http`/`https` only; hostname/address classification rejects
   private, loopback, link-local and other non-global destinations unless
   allowed; optional per-call `robots.txt` evaluation uses Python 3.12
   `robotparser` semantics and the `web.py` user agent.
2. **Cache:** fresh lookup, then expired-entry revalidation or stale fallback
   as described above.
3. **Local HTTP stage (`httpx`):** live streaming transport with redirect
   following, merged default browser headers, response body cap
   (`WEBPY_MAX_MB`), final URL, status, content type, ETag, Last-Modified and
   charset recording.
4. **Content handling:** HTML (charset detection, tokenizer/tree, optional
   selector, readability-style or raw extraction, metadata/JSON-LD, challenge
   detection, links, Markdown output); PDF (per-page text joined by blank
   lines); JSON (pretty-printed when valid, otherwise left as text);
   `text/plain`, Markdown, CSV, TSV and XML (decoded and stripped); binary
   media/archive/executable types (reported as `unsupported`).
5. **Fallback stages on non-definitive failure:** a `curl_cffi`-labeled retry
   using the same native transport and `WEBPY_CFFI_TIMEOUT`, then optional
   remote extraction, then stale cache, and finally a `needs_browser: true`
   result. Every stage appends an `attempts` entry with engine, ok, timing,
   status/chars and failure reason.
6. **Finalization:** `chars` counts Unicode code points before truncation,
   `--max-chars` applies truncation and sets `truncated`, and `ok` is computed
   from non-empty text with no challenge/needs-browser/error and a non-error
   engine.

## Known deviations and limits

- **No Python `ddgs` package:** `ddgs` reports not installed in `auto`/`all`
  and explicit `--engine ddgs` returns no results. SearXNG, `ddg-http` and
  Bing HTML scrapers are implemented.
- **Heuristic non-raw HTML extraction:** without external BeautifulSoup,
  trafilatura or markdownify, non-raw extraction uses a native heuristic with
  the same root order, chrome removal, boilerplate pruning and
  Markdown conversion. It matches the reference fixtures and is close on real
  documentation pages, but complex real pages can differ in text length,
  metadata or author extraction. `--raw` is near/exact to the Python raw path.
- **No robots.txt cache:** `--robots` fetches `robots.txt` once per URL/call;
  no process-global cache is kept. The evaluation semantics match Python 3.12.
- **No TLS impersonation:** the `curl_cffi` stage uses the native
  `bloodtransport` client (same labels, headers and attempt order) rather than
  `curl_cffi` TLS fingerprint impersonation.
- **JSON integers beyond 64-bit:** integers outside signed/unsigned 64-bit
  range decode as floating point rather than arbitrary-precision Python ints.
  A literal JSON string equal to the internal NaN sentinel also decodes as
  NaN (negligible in practice).
- **Sequential batch:** `--workers` is accepted and clamped but unique URLs
  are processed sequentially; `--async` delegates to the same sequential
  batch path. Result order, deduplication and cache semantics are preserved.
- **External `render`:** `render` requires a separate browser-use script
  configured via `BLOODWEB_BROWSER_USE_SCRIPT` / `BLOODWEB_BROWSER_USE`; none
  is bundled. Defaults are the relative script `browser_use.py` and program
  `python3`.
- **Native doctor dependency fields:** `doctor` reports Blood module mappings
  and `python: "blood"` instead of Python interpreter and pip package versions;
  provider, cooldown and cache fields match the Python report.
- **Browse cache area:** `browse/` is tracked by stats/clear/prune with a 1 h
  TTL but nothing in this package writes browse entries.

## Module map (`packages/bloodweb/*.blood`)

| File | Responsibility |
|---|---|
| `main.blood` | `bloodweb.main` entry point: wires the host stack, HTTP reactor/DNS, live transport and runs the CLI with the environment context. |
| `cli.blood` | Argument parser (`Args`, `parse_args`), result/cache/doctor text formatting, exit-code mapping and `run` command dispatcher. |
| `core.blood` | Version/UA/limits/TTL constants, `Ctx` cache/timeout configuration, default headers, clock helpers and challenge/status detection. |
| `cache.blood` | Historical cache keys/paths (`[url, opts, "v11"]` MD5), gzip fetch preference, legacy plain-JSON fallback, fetch eligibility, stats/clear JSON, quota and age pruning; storage helpers delegate to `bloodcache`. |
| `search.blood` | Search cache lookup, provider chains (`auto`/`all`/explicit), site/query helpers, validation integration via `bloodweb.url_search` and RRF result merging. |
| `providers.blood` | Seven keyed search API clients, time-range/parameter mappings, key/order resolution, breaker persistence and free SearXNG/DDG/Bing engines plus the `ddgs` stub; uses `bloodurl.url_key` and `bloodweb.url_search.bing_decode`. |
| `remote.blood` | Firecrawl/Tavily/Exa remote article extraction (markdown/raw text, metadata, attempt and breaker bookkeeping). |
| `fetch.blood` | Historical CLI fetch pipeline: preflight via `preflight_compat`, local HTTP/`curl_cffi` stages, content dispatch delegated to `bloodfetch.process_response` with legacy info/metadata/challenge/tiny mapping, remote fallback, revalidation/stale fallback and finalization. |
| `batch.blood` | Batch fetch pipeline using `bloodbatch.plan_dedupe`/`expand_indices`/`expand_results`/`effective_workers` for order-preserving dedupe, cache hits/stale handoff, sequential worker loop and `*_async` alias. |
| `url_search.blood` | Historical search parity adapter: search-term extraction, result validation, site result filtering and Bing redirect decoding over `bloodurl` helpers. |
| `preflight_compat.blood` | Historical preflight adapter: `WEBPY_ALLOW_PRIVATE`, Turkish/ordered JSON `preflight_info`, browser robots headers and `web.py` robots user agent. |
| `extract_compat.blood` | Historical extraction adapter around `bloodextract`: metadata key order/truncation, title promotion at 200 chars, selector metadata and legacy `{title, text, meta}` result. |
| `pdftext.blood` | Historical `pdf_text` wrapper delegating to `bloodpdftext.extract_text`. |
| `doctor.blood` | Offline/live environment report, provider/cache inspection and exact human-readable formatting helpers. |
| `examples/app.blood` | Compiled example namespace `bloodweb.examples` exercising CLI parsing/formatting, cache round-trip and exit-code helpers. |
| `package.blood` | Package manifest, entry point and dependency declarations. |
| `*_tests.blood` | Package test suites listed under “Build, test and verify”. |

## Example

The complete compiled example lives at
[`examples/app.blood`](examples/app.blood) (namespace `bloodweb.examples`).
It uses only public APIs and compiles under `blood check`; its inline test
exercises the helpers offline:

```blood
namespace bloodweb.examples

/// Parse a sample `search` command line the same way `bloodweb.main` does.
pub fn sample_search_args() -> bloodweb.cli.Args fails { bloodweb.cli.ArgError } {
    bloodweb.cli.parse_args(["search", "blood language", "-n", "3",
        "--engine", "bing", "--time", "week", "--json"])?
}

/// Format one fetch result with the CLI text renderer (no network needed).
pub fn sample_text_output() -> str {
    let info = bloodjson.obj()
    bloodjson.obj_push(mut info, "status", bloodjson.u64v(200u64))
    let result = bloodjson.obj()
    bloodjson.obj_push(mut result, "title", bloodjson.strv("Example Domain"))
    bloodjson.obj_push(mut result, "url", bloodjson.strv("https://example.com/"))
    bloodjson.obj_push(mut result, "engine", bloodjson.strv("httpx"))
    bloodjson.obj_push(mut result, "text", bloodjson.strv("Example text for preview."))
    bloodjson.obj_push(mut result, "info", info)
    let results = Vec.new<bloodjson.JVal>()
    results.push(result)
    bloodweb.cli.format_results(results, 200u64, false,
        bloodweb.core.DEFAULT_LINKS_LIMIT, false, bloodweb.core.DEFAULT_MAX_BYTES)
}

/// Store and read back one entry in a throwaway cache directory.
pub fn sample_cache_roundtrip(cache_root: str) -> bool
    needs { std.sys.Fs, std.sys.Clock } {
    let ctx = bloodweb.core.ctx_with_cache(cache_root)
    let opts = bloodweb.cache.fetch_opts(Option.None, false, true, false)
    let info = bloodjson.obj()
    bloodjson.obj_push(mut info, "status", bloodjson.u64v(200u64))
    let result = bloodjson.obj()
    bloodjson.obj_push(mut result, "engine", bloodjson.strv("httpx"))
    bloodjson.obj_push(mut result, "text", bloodjson.strv("cached example body"))
    bloodjson.obj_push(mut result, "info", info)
    bloodweb.cache.cache_put(ctx, "https://example.com/", opts.clone(), result)
    let got = bloodweb.cache.cache_get(ctx, "https://example.com/", opts, false)
    if got is .Some(v) {
        (bloodjson.get_str(v, "text") ?? "") == "cached example body"
    } else {
        false
    }
}

/// Map one successful synthetic fetch result to the CLI exit-code convention.
pub fn sample_exit_code() -> u64 {
    let info = bloodjson.obj()
    let ok = bloodjson.obj()
    bloodjson.obj_push(mut ok, "text", bloodjson.strv("content"))
    bloodjson.obj_push(mut ok, "engine", bloodjson.strv("httpx"))
    bloodjson.obj_push(mut ok, "info", info)
    let results = Vec.new<bloodjson.JVal>()
    results.push(ok)
    bloodweb.cli.exit_code(results)
}
```

A typical CLI session:

```sh
# Search through the configured provider chain; prints a JSON array.
BLOODWEB_CACHE_DIR="$(mktemp -d)" ./bloodweb search "blood language" -n 5

# Fetch one page as JSON, request links, and save the JSON payload.
./bloodweb fetch https://example.com/ --json --links --max-chars 4000 -o page.json

# Fetch a localhost fixture with private hosts allowed and no remote APIs.
./bloodweb fetch http://127.0.0.1:8080/article --allow-private --no-remote --links

# Inspect and prune the cache.
./bloodweb cache stats --json
./bloodweb cache clear fetch --expired --json

# Diagnostics and delegated rendering.
./bloodweb doctor --json
BLOODWEB_BROWSER_USE=python3 BLOODWEB_BROWSER_USE_SCRIPT=./browser_use.py \
  ./bloodweb render https://example.com/ --scroll
```

## API reference

Signatures below are generated from the actual `pub` declarations. `needs`
lists the required services/capabilities; `fails` lists declared error types.
All APIs that accept `bloodjson.JVal` use the `bloodjson` value model from
`bloodjson`.

### `bloodweb.cli`

- `pub struct ArgError { pub msg: str }` — usage error carrying the
  human-readable message; `parse_args` and `run` map it to exit code `2`.
- `pub struct Args` — parsed invocation fields and defaults:
  `cmd: str = ""`, `query: str = ""`, `urls: Vec<str> = []`,
  `rest: Vec<str> = []`, `n: u64 = 8`, `engine: str = "auto"`,
  `time_range: Option<str> = None`, `site: Option<str> = None`,
  `country: Option<str> = None`, `lang: Option<str> = None`,
  `deadline: f64 = 0.0`, `json: bool = false`, `debug: bool = false`,
  `selector: Option<str> = None`, `remote: bool = true`, `raw: bool = false`,
  `links: bool = false`, `links_limit: u64 = 80`, `no_cache: bool = false`,
  `max_chars: u64 = 20000`, `workers: u64 = 4`, `async_mode: bool = false`,
  `robots: bool = false`, `allow_private: bool = false`,
  `output: Option<str> = None`, `live: bool = false`, `cache_cmd: str = ""`,
  `which: str = "all"`, `expired: bool = false`.
- `pub fn default_args() -> Args` — returns the struct with all default
  values above.
- `pub fn parse_args(args: Vec<str>) -> Args fails { ArgError }` — parses the
  first element as subcommand and the rest as its flags/positionals, matching
  the CLI grammar in this README.
- `pub fn exit_code(results: Vec<bloodjson.JVal>) -> u64` — returns `0` for
  empty/all-ok results, `2` when none are ok, and `3` for a mixture.
- `pub fn format_results(results: Vec<bloodjson.JVal>, max_chars: u64,
  links: bool, links_limit: u64, debug: bool, max_bytes: u64) -> str` — renders
  the text result blocks, notes, links, debug attempts and separators;
  `max_bytes` is used in the size-cap note.
- `pub fn format_cache_stats(st: bloodjson.JVal) -> str` — formats cache stats
  as one line per area (`files dosya, KB KB, taze=..., expired=..., bos=...`).
- `pub fn format_cache_clear(r: bloodjson.JVal) -> str` — formats clear counts
  as `silindi: search=..., fetch=..., browse=..., providers=...`.
- `pub fn ctx_with_debug(ctx: bloodweb.core.Ctx, dbg: bool) -> bloodweb.core.Ctx`
  — copies a context with the debug flag replaced.
- `pub fn run(args: Vec<str>, ctx: bloodweb.core.Ctx) -> u64 needs {
  std.sys.Stdio, std.sys.Env, std.sys.Fs, std.sys.Clock,
  std.sys.Process, std.sys.Dns, bloodtransport.Transport }` — parses and
  dispatches `search`, `fetch`, `render`, `doctor` or `cache`, writing output
  and returning the process exit code.

### `bloodweb.core`

Constants:

| Constant | Value | Meaning |
|---|---|---|
| `VERSION` | `"v11"` | Compatibility/version string included in fetch cache keys. |
| `UA` | Chrome-style user agent | Default browser user agent. |
| `TINY_CHARS` | `350` | Extracted text below this length is considered tiny. |
| `TINY_SHELL_MIN_HTML` | `2000` | HTML length threshold used by the tiny-content heuristic. |
| `TINY_ACCEPT_MIN` | `40` | Text length floor accepted before tiny classification. |
| `TRAFILATURA_MIN_CHARS` | `200` | Readability text threshold retained for parity. |
| `REMOTE_MIN_CHARS` | `800` | Remote extraction must exceed this many characters. |
| `DEFAULT_MAX_CHARS` | `20000` | Default fetch text truncation limit. |
| `DEFAULT_LINKS_LIMIT` | `80` | Default displayed link limit. |
| `MAX_WORKERS` | `4` | Default batch worker count. |
| `MAX_WORKERS_CAP` | `16` | Maximum accepted batch worker count. |
| `SEARCH_MAX_N` | `50` | Maximum search result count. |
| `ROBOTS_TIMEOUT` | `5.0` | Robots fetch timeout in seconds. |
| `DEFAULT_MAX_BYTES` | `5 * 1024 * 1024` | Default response body cap (5 MB). |
| `DEFAULT_CACHE_MAX_BYTES` | `100 * 1024 * 1024` | Default fetch cache quota (100 MB). |
| `DEFAULT_SEARCH_DEADLINE` | `60.0` | Default search deadline in seconds. |
| `DEFAULT_FETCH_DEADLINE` | `90.0` | Default fetch deadline in seconds. |
| `CHALLENGE_MAX_HTML` | `8000` | Maximum HTML length for challenge detection. |
| `CHALLENGE_MAX_TEXT` | `1200` | Maximum extracted text length for challenge detection. |
| `SEARCH_TTL` | `6 * 3600` | Search cache TTL in seconds. |
| `FETCH_TTL` | `3600` | Fetch cache TTL in seconds. |
| `BROWSE_TTL` | `3600` | Browse cache area TTL in seconds. |
| `PERMANENT_COOLDOWN` | `6 * 3600` | Permanent provider cooldown in seconds. |
| `PRUNE_EVERY` | `6 * 3600` | Minimum seconds between prune runs. |
| `PROVIDER_BACKOFF` | `[60, 300, 900, 1800]` | Per-failure provider backoff schedule in seconds. |
| `HARD_BLOCK_STATUSES` | `[401, 403, 429, 503]` | Statuses treated as blocked/challenge. |
| `DEFINITIVE_STATUSES` | `400, 404, 410` | Statuses treated as definitive failures. |
| `CHALLENGE_WORDS` | 15 strings | Lowercase challenge/captcha phrases (English and Turkish). |
| `CHALLENGE_HTML_MARKERS` | 4 strings | HTML markers for Cloudflare-style challenges. |

- `pub struct Ctx` — per-invocation configuration and cache paths:
  `cache_root`, `search_cache`, `fetch_cache`, `browse_cache`,
  `provider_cache`, `prune_mark`, `debug = false`,
  `max_bytes = DEFAULT_MAX_BYTES`, `cache_max_bytes =
  DEFAULT_CACHE_MAX_BYTES`, `http_timeout = 20.0`, `cffi_timeout = 25.0`,
  `api_timeout = 12.0`, `remote_timeout = 45.0`.
- `pub fn default_headers() -> Vec<(str, str)>` — returns the four default
  browser request headers (`User-Agent`, `Accept`, `Accept-Language`,
  `Upgrade-Insecure-Requests`).
- `pub fn ctx_with_cache(cache_root: str) -> Ctx` — builds a context with the
  standard subdirectory/file paths under `cache_root` and default limits.
- `pub fn default_cache_root() -> str needs { std.sys.Env, std.sys.Fs }` —
  resolves `BLOODWEB_CACHE_DIR`, else `.cache` next to the executable, else
  `.cache` under `$PWD`.
- `pub fn ctx_from_env() -> Ctx needs { std.sys.Env, std.sys.Fs }` — builds a
  context from the cache/timeout/size environment variables.
- `pub fn debug(ctx: Ctx, msg: str) needs { std.sys.Stdio }` — prints
  `[debug] <msg>` to stderr when `ctx.debug` is true.
- `pub fn now_secs() -> f64 needs { std.sys.Clock }` — wall-clock seconds.
- `pub fn now_ms() -> u64 needs { std.sys.Clock }` — wall-clock milliseconds.
- `pub fn is_challenge(text: str) -> bool` — checks the first 4000 lowercase
  characters for any `CHALLENGE_WORDS` phrase.
- `pub fn status_in(status: u64, xs: [u64; 4]) -> bool` — membership check in
  a four-element status list.
- `pub fn status_in3(status: u64, xs: [u64; 3]) -> bool` — membership check in
  a three-element status list.
- `pub fn in_challenge_markers(html: str) -> bool` — case-insensitive check for
  `CHALLENGE_HTML_MARKERS`.

### `bloodweb.cache`

`bloodweb.cache` is the historical cache compatibility layer: it keeps the
application's key/path policy, gzip fetch entries, legacy plain-JSON fallback,
fetch eligibility rules and stats/clear JSON while delegating storage and
directory helpers to `bloodcache` (`read_json`, `write_json`, `read_entry`,
`write_entry`, `is_fresh`, `list_entry_names`, `prune_dir`,
`enforce_dir_quota`, `dir_stats`, `remove_dir_entries`).

- `pub fn read_json(ctx: bloodweb.core.Ctx, path: str) -> Option<bloodjson.JVal>
  needs { std.sys.Fs }` — reads and parses a plain JSON file; `None` on
  I/O/parse errors.
- `pub fn write_json(ctx: bloodweb.core.Ctx, path: str, move v:
  bloodjson.JVal) -> bool needs { std.sys.Fs }` — creates parents, atomically
  writes compact JSON, returns success.
- `pub fn read_cache_file(ctx: bloodweb.core.Ctx, path: str) ->
  Option<bloodjson.JVal> needs { std.sys.Fs }` — reads plain JSON or
  gzip-compressed JSON when the path ends in `.gz` (64 MiB decompression cap).
- `pub fn write_cache_file(ctx: bloodweb.core.Ctx, path: str, move v:
  bloodjson.JVal) -> bool needs { std.sys.Fs }` — atomically writes plain JSON
  or gzip JSON for `.gz` paths.
- `pub fn cache_fresh(ctx: bloodweb.core.Ctx, path: str, ttl: u64) -> bool
  needs { std.sys.Fs, std.sys.Clock }` — true when the file exists and its
  mtime age is less than `ttl` seconds.
- `pub fn cache_files(ctx: bloodweb.core.Ctx, d: str) -> Vec<str> needs {
  std.sys.Fs }` — lists `.json` and `.json.gz` entry names in directory `d`.
- `pub fn prune_dir(ctx: bloodweb.core.Ctx, d: str, cutoff_secs: f64) -> u64
  needs { std.sys.Fs }` — removes entries whose mtime is before the epoch
  cutoff (seconds); returns removed count.
- `pub fn enforce_quota(ctx: bloodweb.core.Ctx, d: str, max_bytes: u64) -> u64
  needs { std.sys.Fs }` — deletes oldest entries until total bytes fit the
  quota (`0` disables); returns removed count.
- `pub fn maybe_prune(ctx: bloodweb.core.Ctx) -> u64 needs { std.sys.Fs,
  std.sys.Clock }` — runs at most every `PRUNE_EVERY` seconds: age-prunes
  search/fetch/browse, enforces fetch quota and updates `.pruned`.
- `pub fn search_cache_path(ctx: bloodweb.core.Ctx, q: str, n: u64, engine:
  str, extra: bloodjson.JVal) -> str` — computes the MD5 search cache path
  described above.
- `pub fn fetch_opts(selector: Option<str>, raw: bool, remote: bool, links:
  bool) -> bloodjson.JVal` — builds the fetch options JSON object.
- `pub fn fetch_key(url: str, opts: bloodjson.JVal) -> str` — MD5 key over
  sorted `[url, opts, VERSION]`.
- `pub fn cache_paths(ctx: bloodweb.core.Ctx, url: str, opts:
  bloodjson.JVal) -> (str, str)` — returns `(gzip_path, legacy_json_path)`.
- `pub fn cache_get(ctx: bloodweb.core.Ctx, url: str, opts: bloodjson.JVal,
  allow_expired: bool) -> Option<bloodjson.JVal> needs { std.sys.Fs,
  std.sys.Clock }` — reads a non-empty object entry (`gz` then legacy JSON),
  requiring TTL freshness unless `allow_expired`.
- `pub fn cache_put(ctx: bloodweb.core.Ctx, url: str, opts:
  bloodjson.JVal, res: bloodjson.JVal) needs { std.sys.Fs, std.sys.Clock }` —
  writes eligible results as gzip JSON, removes legacy JSON, and enforces the
  fetch quota.
- `pub fn touch_cache(ctx: bloodweb.core.Ctx, url: str, opts:
  bloodjson.JVal) -> bool needs { std.sys.Fs }` — rewrites an existing entry
  atomically to refresh mtime.
- `pub fn cache_stats(ctx: bloodweb.core.Ctx) -> bloodjson.JVal needs {
  std.sys.Fs, std.sys.Clock }` — builds the `search`/`fetch`/`browse` stats
  object with files, bytes, fresh, expired, empty, oldest and newest ages.
- `pub fn cache_clear(ctx: bloodweb.core.Ctx, which: str, expired_only: bool)
  -> bloodjson.JVal needs { std.sys.Fs, std.sys.Clock }` — clears
  `all`/`search`/`fetch`/`browse`/`providers` entries (or only expired ones)
  and returns the per-area count object.

### `bloodweb.search`

- `pub struct SearchOpts { time_range: Option<str>, site: Option<str>,
  country: Option<str>, lang: Option<str>, timeout_ms: Option<u64> }` —
  search-level request options.
- `pub fn new_search_opts() -> SearchOpts` — returns options with all fields
  unset.
- `pub fn _augment_query(q: str, site: Option<str>) -> str` — appends
  ` site:<site>` when a site is given and the query has no `site:` token.
- `pub fn _remaining(deadline_ts: Option<f64>) -> Option<f64> needs {
  std.sys.Clock }` — remaining seconds until a deadline, or `None`.
- `pub fn _time_limit(default: f64, deadline_ts: Option<f64>) -> f64 needs {
  std.sys.Clock }` — minimum of `default` and remaining deadline seconds.
- `pub fn _provider_opts_for_call(opts: bloodweb.providers.SearchOpts,
  deadline_ts: Option<f64>) -> Option<bloodweb.providers.SearchOpts> needs {
  std.sys.Clock }` — returns `None` when the deadline passed, otherwise clones
  options with per-call timeout clamped to `1..12` seconds.
- `pub fn _rrf_merge(batches: Vec<Vec<bloodjson.JVal>>, n: u64) ->
  Vec<bloodjson.JVal>` — Reciprocal Rank Fusion merge with URL-key
  deduplication, `engines` accumulation, four-decimal scores, score/URL
  sorting and limit `n`.
- `pub fn _search_auto(ctx: bloodweb.core.Ctx, q: str, n: u64, opts:
  bloodweb.providers.SearchOpts, deadline_ts: Option<f64>) ->
  Vec<bloodjson.JVal> needs { std.sys.Env, bloodtransport.Transport,
  std.sys.Clock, std.sys.Fs, std.sys.Stdio }` — walks configured API then free
  providers until a validated result set wins; returns a marked unvalidated
  fallback if needed.
- `pub fn _search_all(ctx: bloodweb.core.Ctx, q: str, n: u64, opts:
  bloodweb.providers.SearchOpts, deadline_ts: Option<f64>) ->
  Vec<bloodjson.JVal> needs { std.sys.Env, bloodtransport.Transport,
  std.sys.Clock, std.sys.Fs, std.sys.Stdio }` — queries all configured
  providers and merges validated (or marked fallback raw) batches with RRF.
- `pub fn search(ctx: bloodweb.core.Ctx, q: str, n: u64, engine: str,
  time_range: Option<str>, site: Option<str>, country: Option<str>, lang:
  Option<str>, deadline: f64) -> Vec<bloodjson.JVal> needs {
  bloodtransport.Transport, std.sys.Fs, std.sys.Env, std.sys.Clock,
  std.sys.Stdio }` — public search entry: normalizes options, checks/writes the
  6 h cache, augments/filters site, dispatches the engine and returns result
  objects.

### `bloodweb.providers`

Constants:

- `API_ORDER: [str; 7]` — default keyed provider order:
  `brave, serper, exa, tavily, querit, linkup, firecrawl`.
- `SEARCH_ENGINES: [str; 13]` — accepted `--engine` values:
  `auto, all`, the seven API providers, and `ddgs, searxng, ddg-http, bing`.
- `PROVIDER_MAX_N: [u64; 7]` — per-provider request caps aligned with
  `API_ORDER`: `20, 100, 100, 20, 50, 50, 50`.
- `TIME_MAP: [str; 4]` — canonical time-range keys `day, week, month, year`.
- `TIME_BRAVE`, `TIME_GOOGLE`, `TIME_TAVILY`, `TIME_DDGS`, `TIME_SEARXNG` —
  provider-specific time-range values aligned with `TIME_MAP` (`pd/pw/pm/py`,
  `qdr:d/w/m/y`, `day/week/month/year`, `d/w/m/y`, `day/week/month/year`).
- `TIME_DAYS: [u64; 4]` — day counts `[1, 7, 31, 366]` aligned with
  `TIME_MAP`.

Types:

- `pub struct SearchOpts { time_range: Option<str>, country: Option<str>,
  lang: Option<str>, timeout_ms: Option<u64> }` — provider request options.
- `pub struct ApiFailure { status: u64, body: str, retry_after: Option<u64> }`
  — failed API response/network error.
- `pub enum ApiResult { Ok(bloodjson.JVal), Err(ApiFailure) }` — parsed JSON
  API response or failure.
- `pub enum ProviderResult { Ok(Option<Vec<bloodjson.JVal>>), Err(ApiFailure) }`
  — provider call result (`Ok(None)` means no key/empty/no results).

Functions:

- `pub fn api_env_names(engine: str) -> Vec<str>` — environment variable names
  checked for a provider, in lookup order (Brave has two).
- `pub fn time_value(engine: str, tr: str) -> Option<str>` — maps a time range
  to the provider-specific query value (`brave`, `google`, `tavily`, `ddgs`,
  `searxng`).
- `pub fn time_days_public(tr: str) -> u64` — days represented by a time range
  (`1/7/31/366`) or `0` for unknown.
- `pub fn api_key(engine: str) -> Option<str> needs { std.sys.Env }` — reads
  the first non-empty API key environment variable for a provider.
- `pub fn api_order() -> Vec<str> needs { std.sys.Env }` — parses
  `WEBPY_API_ORDER` (ignoring unknown/empty names) or returns `API_ORDER`.
- `pub fn new_opts() -> SearchOpts` — options with all fields unset.
- `pub fn with_timeout_ms(move opts: SearchOpts, ms: u64) -> SearchOpts` —
  returns options with `timeout_ms` set.
- `pub fn req_n(name: str, n: u64) -> u64` — min of `n` and the provider's
  `PROVIDER_MAX_N` cap.
- `pub fn opt_timeout(opts: SearchOpts) -> f64` — per-call timeout seconds
  (`timeout_ms / 1000` clamped to at least 1, else 12).
- `pub fn api_error_permanent(status: u64, body: str) -> bool` — true for
  status `401/402/403` or bodies indicating insufficient funds/credit.
- `pub fn parse_retry_after(v: str) -> Option<u64> needs { std.sys.Clock }` —
  parses integer/float seconds or an HTTP date into seconds from now.
- `pub fn parse_http_date(s: str) -> Option<u64>` — parses an RFC 7231
  `IMF-fixdate` into Unix seconds.
- `pub fn api_json(ctx: bloodweb.core.Ctx, method: str, url: str, headers:
  Vec<(str, str)>, params: Vec<(str, str)>, body: bloodjson.JVal, timeout:
  f64) -> ApiResult needs { bloodtransport.Transport, std.sys.Clock,
  std.sys.Fs }` — builds/encodes an API request, adds JSON content type when
  absent, calls the transport, parses JSON and converts errors into
  `ApiFailure` (with `Retry-After`).
- `pub fn pack(engine: str, rows: Vec<(str, str, str, Option<str>)>, n: u64)
  -> Option<Vec<bloodjson.JVal>>` — filters to `http*` URLs, deduplicates by
  normalized URL key, clips title/snippet to 320 and date to 40 characters,
  and limits to `n` (`None` if empty).
- `pub fn api_brave(...) -> ProviderResult`, `api_serper(...)`,
  `api_exa(...)`, `api_tavily(...)`, `api_querit(...)`, `api_linkup(...)`,
  `api_firecrawl(...)` — signature `(ctx: bloodweb.core.Ctx, q: str, n: u64,
  opts: SearchOpts) -> ProviderResult needs { std.sys.Env,
  bloodtransport.Transport, std.sys.Clock, std.sys.Fs }`; issue the provider's
  search request with time/country/lang/site parameters, pack results and
  return `Ok(None)` without a key.
- `pub fn searxng_results(ctx: bloodweb.core.Ctx, q: str, n: u64, opts:
  SearchOpts) -> Option<Vec<bloodjson.JVal>> needs { std.sys.Env,
  bloodtransport.Transport, std.sys.Clock, std.sys.Fs }` — SearXNG JSON search
  using `SEARXNG_URL`.
- `pub fn ddg_results(ctx: bloodweb.core.Ctx, q: str, n: u64) ->
  Option<Vec<bloodjson.JVal>> needs { bloodtransport.Transport,
  std.sys.Clock, std.sys.Fs }` — DuckDuckGo HTML search/result parser.
- `pub fn bing_results(ctx: bloodweb.core.Ctx, q: str, n: u64) ->
  Option<Vec<bloodjson.JVal>> needs { bloodtransport.Transport,
  std.sys.Clock, std.sys.Fs }` — Bing HTML search/result parser.
- `pub fn ddgs_results(ctx: bloodweb.core.Ctx, q: str, n: u64, opts:
  SearchOpts) -> Option<Vec<bloodjson.JVal>> needs { std.sys.Stdio }` — stub
  mirroring the missing `ddgs` package: logs a debug message and returns
  `None`.
- `pub fn provider_state(ctx: bloodweb.core.Ctx) -> bloodjson.JVal needs {
  std.sys.Fs }` — reads breaker state from `providers.json` (`{}` if absent).
- `pub fn provider_skip(ctx: bloodweb.core.Ctx, name: str) -> Option<str>
  needs { std.sys.Fs, std.sys.Clock }` — returns the cooldown reason when the
  provider is currently cooling down.
- `pub fn provider_fail(ctx: bloodweb.core.Ctx, name: str, reason: str, exc:
  Option<ApiFailure>) -> bool needs { std.sys.Fs, std.sys.Clock }` — records a
  failure, increments `fails`, computes/persists cooldown state and returns
  write success.
- `pub fn provider_ok(ctx: bloodweb.core.Ctx, name: str) -> bool needs {
  std.sys.Fs, std.sys.Clock }` — clears cooldown/`fails`, records
  `last_ok_at`, preserves last error fields and returns write success.

### `bloodweb.remote`

- `pub fn remote_extract(ctx: bloodweb.core.Ctx, url: str, move attempts:
  Vec<bloodjson.JVal>, timeout: f64) -> (Option<bloodjson.JVal>,
  Vec<bloodjson.JVal>) needs { std.sys.Env, bloodtransport.Transport,
  std.sys.Clock, std.sys.Fs, std.sys.Stdio }` — tries Firecrawl, Tavily then
  Exa when keys exist; appends attempt objects, updates breaker state, rejects
  text shorter than or equal to `REMOTE_MIN_CHARS` (800), and returns the
  first accepted result object plus the updated attempts list.

### `bloodweb.fetch`

`bloodweb.fetch` is the historical CLI fetch pipeline: it retains the exact
result JSON shape, attempts, remote provider stages, challenge/tiny heuristics,
cache eligibility and stale-cache behavior. Preflight delegates to
`bloodweb.preflight_compat`; content dispatch, charset decoding, PDF/JSON/XML/
text/HTML extraction, links and truncation delegate to
`bloodfetch.process_response` with legacy metadata/info mapping retained in the
adapter. `merge_headers` remains app-side because the historical merge is
case-sensitive while the generic helper is case-insensitive.

- `pub fn short_err_msg(err: str) -> str` — collapses whitespace, trims and
  truncates an error string to 160 characters.
- `pub fn merge_headers(base: Vec<(str, str)>, extra: Vec<(str, str)>) ->
  Vec<(str, str)>` — merges headers, replacing existing names with `extra`.
- `pub fn is_tiny_text(text: str, html: str) -> bool` — tiny-content heuristic
  using character counts and `TINY_CHARS`/HTML thresholds.
- `pub fn links_jval(items: Vec<bloodhtml.links.LinkItem>) ->
  bloodjson.JVal` — converts extracted links to `[{text, url}]` JSON.
- `pub fn md_links_jval(md: str) -> bloodjson.JVal` — extracts Markdown links
  and converts them to `[{text, url}]` JSON.
- `pub fn build_local_result(url: str, content: Vec<u8>, html_text: str,
  content_type: str, status: u64, selector: Option<str>, raw: bool, links:
  bool) -> (str, str, bloodjson.JVal, bloodjson.JVal)` — content-type
  dispatcher returning `(title, text, info, links)` for PDF, JSON, plain
  text/XML, unsupported binary and HTML paths.
- `pub fn response_to_local(url: str, status: u64, content: Vec<u8>,
  content_type: str, etag: Option<str>, last_modified: Option<str>, final_url:
  str, selector: Option<str>, raw: bool, links: bool, charset_hint:
  Option<str>) -> (str, str, bloodjson.JVal, bloodjson.JVal)` — decodes the
  response charset, builds the local result and adds `final_url`,
  `content_type`, and truncated `etag`/`last_modified` info.
- `pub fn httpx_fetch(ctx: bloodweb.core.Ctx, url: str, selector: Option<str>,
  raw: bool, links: bool, headers: Vec<(str, str)>, allow_private: bool) ->
  (str, str, bloodjson.JVal, bloodjson.JVal) needs { bloodtransport.Transport
  }` — local transport fetch with merged default headers, redirects, size cap,
  304 handling and optional `size_capped` flag.
- `pub fn cffi_fetch(ctx: bloodweb.core.Ctx, url: str, selector: Option<str>,
  raw: bool, links: bool, headers: Vec<(str, str)>, allow_private: bool,
  timeout_secs: f64) -> (str, str, bloodjson.JVal, bloodjson.JVal) needs {
  bloodtransport.Transport }` — the `curl_cffi`-stage fetch using the same
  native transport with an explicit timeout.
- `pub fn stage_ok(info: bloodjson.JVal) -> bool` — true for status 200 with no
  blocked/tiny/error/unsupported flags.
- `pub fn is_definitive(info: bloodjson.JVal) -> bool` — true when `definitive`
  or `unsupported` is set, or status is in `DEFINITIVE_STATUSES`.
- `pub fn mark_definitive(res: bloodjson.JVal) -> bloodjson.JVal` — sets
  `info.definitive` for definitive statuses and `info.not_found` for
  `404`/`410`.
- `pub fn attempt(name: str, ok: bool, info: bloodjson.JVal, chars:
  Option<u64>, t0: f64) -> bloodjson.JVal needs { std.sys.Clock }` — builds an
  attempt object (`engine`, `ok`, `ms`, optional `status`, `chars`, failure
  `reason`).
- `pub fn with_attempts(mut res: bloodjson.JVal, attempts:
  Vec<bloodjson.JVal>) -> bloodjson.JVal` — sets `res.attempts` and returns
  the result.
- `pub fn prepare_best(url: str, title: str, md: str, mut info:
  bloodjson.JVal, lnk: bloodjson.JVal, engine: str) -> bloodjson.JVal` —
  constructs the standard result object and lifts `info.meta` to a top-level
  `meta` field when non-empty.
- `pub fn spawn_fail_result(url: str, info_param: bloodjson.JVal) ->
  bloodjson.JVal needs { std.sys.Clock }` — builds a preflight/failure result
  with `engine: "preflight"` and one failed attempt.
- `pub fn time_limit(default_secs: f64, end: Option<f64>) -> f64 needs {
  std.sys.Clock }` — clamps a stage timeout to the remaining deadline.
- `pub fn continue_fetch(ctx: bloodweb.core.Ctx, url: str, selector:
  Option<str>, raw: bool, remote: bool, links: bool, stale:
  Option<bloodjson.JVal>, end: Option<f64>, move attempts:
  Vec<bloodjson.JVal>, move best: bloodjson.JVal, allow_private: bool) ->
  bloodjson.JVal needs { std.sys.Clock, std.sys.Fs, std.sys.Env,
  std.sys.Stdio, bloodtransport.Transport }` — runs the `curl_cffi` retry,
  remote extraction, stale-cache fallback and final `needs_browser` handling.
- `pub fn fetch(ctx: bloodweb.core.Ctx, url: str, selector: Option<str>, raw:
  bool, remote: bool, links: bool, stale: Option<bloodjson.JVal>, deadline:
  f64, allow_private: bool, robots: bool) -> bloodjson.JVal needs {
  std.sys.Clock, std.sys.Fs, std.sys.Env, std.sys.Stdio, std.sys.Dns,
  bloodtransport.Transport }` — complete single-URL fetch pipeline with
  preflight, conditional headers, local stage, definitive shortcuts and
  fallback continuation.
- `pub fn result_ok(res: bloodjson.JVal) -> bool` — true for non-empty stripped
  text without challenge/needs_browser/error flags and without an engine name
  ending in `error`.
- `pub fn finalize_fetch(mut res: bloodjson.JVal, max_chars: u64) ->
  bloodjson.JVal` — sets `chars`, truncates text to `max_chars` when non-zero
  and marks `truncated`, then sets `ok` via `result_ok`.

### `bloodweb.batch`

`bloodweb.batch` keeps the application fetch batch pipeline, error shapes,
cache integration and sequential/async API while using `bloodbatch` for
dedupe planning (`plan_dedupe`, `expand_indices`, `expand_results`) and worker
calculation (`effective_workers`).

- `pub fn error_result(url: str, err: str) -> bloodjson.JVal` — builds the
  `fetch-error` result object with empty title/text/links and one failed
  attempt.
- `pub fn run_batch(ctx: bloodweb.core.Ctx, urls: Vec<str>, max_chars: u64,
  selector: Option<str>, raw: bool, remote: bool, links: bool, use_cache:
  bool, workers: u64, deadline: f64, allow_private: bool, robots: bool) ->
  Vec<bloodjson.JVal> needs { std.sys.Clock, std.sys.Fs, std.sys.Env,
  std.sys.Stdio, std.sys.Dns, bloodtransport.Transport }` — runs pruning,
  fresh-cache lookup, duplicate collapse with order preservation, stale lookup,
  sequential fetch, cache store/touch and per-result finalization.
- `pub fn run_batch_async(ctx: bloodweb.core.Ctx, urls: Vec<str>, max_chars:
  u64, selector: Option<str>, raw: bool, remote: bool, links: bool, use_cache:
  bool, workers: u64, deadline: f64, allow_private: bool, robots: bool) ->
  Vec<bloodjson.JVal> needs { std.sys.Clock, std.sys.Fs, std.sys.Env,
  std.sys.Stdio, std.sys.Dns, bloodtransport.Transport }` — alias that delegates
  to `run_batch` (sequential execution).

### `bloodweb.url_search`

Parity adapter for search query/result handling over `bloodurl` helpers.

- `pub fn search_terms(q: str) -> Vec<str>` — folds the query, strips search
  operators (`site:`, `intitle:`, `inurl:`, `filetype:`, `ext:`) and returns
  unique word terms of at least three word characters.
- `pub fn validate(q: str, res: Vec<bloodjson.JVal>) -> bool` — validates the
  first results against explicit `site:` constraints, quoted phrases and
  query terms (Turkish-aware folding).
- `pub fn filter_site(move res: Vec<bloodjson.JVal>, site: str) -> Vec<bloodjson.JVal>`
  — keeps results whose URL matches the normalized site or a subdomain.
- `pub fn bing_decode(u: str) -> str` — decodes Bing `bing.com/ck/a` redirect
  URLs from their base64 `u=a1...` parameter.

### `bloodweb.preflight_compat`

Historical preflight adapter around `bloodpreflight`.

- `pub fn allow_private_flag(allow_private: bool) -> bool needs { std.sys.Env }`
  — returns `true` when the flag is set or `WEBPY_ALLOW_PRIVATE` is a truthy
  value (`1`, `true`, `yes`, `on`, trimmed and case-insensitive).
- `pub fn robots_allowed(url: str) -> bool needs { bloodtransport.Transport }`
  — browser-compatible robots check using default browser headers, the
  `web.py` robots user agent and a 5-second timeout.
- `pub fn preflight_info(url: str, allow_private: bool, robots: bool) ->
  Option<bloodjson.JVal> needs { bloodtransport.Transport, std.sys.Env,
  std.sys.Dns }` — runs `bloodpreflight.preflight` with the compatibility
  policy and returns the ordered error object when the URL must be skipped
  (invalid URL, unsupported scheme, private address or robots denial), or
  `None` when fetching may proceed.

### `bloodweb.extract_compat`

Historical extraction adapter around `bloodextract`.

- `pub struct Extracted { pub title: str, pub text: str, pub meta:
  bloodjson.JVal }` — legacy extraction result carrying `title`, `text` and
  the ordered `meta` object.
- `pub fn extract(html: str, url: str, selector: Option<str>, raw: bool) ->
  Extracted` — calls `bloodextract.extract` and reconstructs parity behavior:
  metadata key order (`title`, `author`, `published_date`, `sitename`,
  `language`, `image`) with legacy lengths, title promotion from `meta.title`
  when extracted text is at least 200 characters, `{selector_found}` metadata
  when a selector was supplied, and empty metadata for raw mode.

### `bloodweb.doctor`

- `pub const LIVE_QUERY: str = "python programming language"` — query used by
  `--live` probes.
- `pub fn doctor(ctx: bloodweb.core.Ctx, live: bool) -> bloodjson.JVal needs {
  std.sys.Env, std.sys.Fs, std.sys.Clock, bloodtransport.Transport }` — builds
  the environment report (`version`, `python`, `deps`, `providers`,
  `api_order`, `searxng`, `allow_private`, `cache`) and optionally probes
  providers.
- `pub fn format_doctor(d: bloodjson.JVal) -> str` — formats the exact
  human-readable doctor report without a trailing newline.
- `pub fn pad_right(s: str, width: u64) -> str` — right-pads to `width` Unicode
  code points.
- `pub fn format_1f(x: f64) -> str` — formats a non-negative float with one
  decimal using round-half-even.
- `pub fn format_kb(bytes: u64) -> str` — formats `bytes / 1024` with one
  decimal.

### `bloodweb.pdftext`

- `pub fn pdf_text(data: Vec<u8>) -> str` — historical wrapper delegating to
  `bloodpdftext.extract_text`: parses PDF bytes, extracts each page's text,
  joins pages with a blank line and trims; returns an empty string on
  parse/extraction failure.

### `bloodweb.main`

- `pub fn main() -> u8` — program entry: configures the HTTP client reactor
  (plain HTTP allowed, preflight controls private hosts), provides the host
  stack, DNS lookup, task pool and live transport, builds the context from the
  environment and returns `bloodweb.cli.run(std.os.args(), ctx)`.

### `bloodweb.examples`

- `pub fn sample_search_args() -> bloodweb.cli.Args fails {
  bloodweb.cli.ArgError }` — parses a representative `search` command line.
- `pub fn sample_text_output() -> str` — formats a synthetic fetch result with
  the CLI text renderer.
- `pub fn sample_cache_roundtrip(cache_root: str) -> bool needs {
  std.sys.Fs, std.sys.Clock }` — writes and reads back one fetch cache entry.
- `pub fn sample_exit_code() -> u64` — maps a successful synthetic result to
  the CLI exit-code convention.

## License

MIT — see [`../../LICENSE`](../../LICENSE). Copyright (c) 2026 blood-web
contributors.
