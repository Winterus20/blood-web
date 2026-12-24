# Changelog

## 0.2.0 - 2026-12-24

### Changed

- Universal libraries split into standalone public GitHub repositories at tag
  `v0.1.0`: `bloodtext`, `bloodjson`, `bloodhtml`, `bloodtransport`,
  `bloodurl`, `bloodextract`, `bloodpreflight`, `bloodcache`, `bloodbatch`,
  `bloodpdftext` and `bloodfetch` (all under
  `https://github.com/Winterus20/<name>`). The `blood-web` repository is now
  app-only: `libs/` was removed and `workspace.blood` lists only `packages/*`
  as members.
- `packages/bloodweb` version bumped to `0.2.0` and its eleven library
  dependencies converted from workspace members to pinned `.Git` dependencies
  (`tag: "v0.1.0"`) with their direct capability caps preserved. The root
  `package.lock` now pins the full fetched dependency graph (11 libraries plus
  transitive Git and Blood `.Blood` dependencies) to tag refs; run
  `blood pkg fetch` on fresh clones.
- `tools/gen_compat_vectors.py` now regenerates only
  `packages/bloodweb/core_app_tests.blood`; JSON and text library compatibility
  vectors live in their standalone library repositories. CI cache hash globs
  no longer reference removed library manifests.
- Documentation updated for the app-only repository, standalone library
  repositories/tags and the split test suite.

### Added

- Universal library extraction and expansion:
  - `bloodurl` generalized to pure URL helpers (`url_key`, `normalize_query`,
    `normalize_site`, `url_host`, `url_matches_site`); search validation,
    filtering, search-term extraction and Bing decoding moved to the
    `bloodweb.url_search` adapter.
  - `bloodpreflight` generalized with config-driven `PreflightConfig`,
    `PreflightResult`, `PreflightDenial`, `preflight`, `robots_allowed`,
    `robots_permits` and `host_is_private`; historical policy moved to the
    `bloodweb.preflight_compat` adapter.
  - `bloodextract` exposes `ExtractOptions`/`Extracted` with selector scoping,
    optional metadata and truncation; legacy metadata shape, key order and
    title promotion live in the `bloodweb.extract_compat` adapter.
  - `bloodcache` (TTL JSON/gzip file cache, quota eviction, prune, stats and
    low-level path helpers), `bloodbatch` (dedupe plans, worker/chunk planning,
    stats and result expansion), `bloodpdftext` (PDF bytes to plain text) and
    `bloodfetch` (universal single-URL fetch/extract/link/ETag-cache core) are
    available as standalone packages.
- Application compatibility wrappers: `bloodweb.cache` over `bloodcache`,
  `bloodweb.batch` planning over `bloodbatch`, `bloodweb.pdftext.pdf_text` over
  `bloodpdftext.extract_text`, plus the `bloodweb.url_search`,
  `bloodweb.preflight_compat` and `bloodweb.extract_compat` adapters. The
  universal `bloodfetch` core is wired into `bloodweb.fetch` content
  processing: dispatch, charset decoding, PDF/JSON/XML/text/HTML extraction,
  links and truncation delegate to `bloodfetch.process_response`, while legacy
  result JSON, attempts, remote stages, challenge/tiny flags and cache policy
  remain in the application adapter.
- Documentation: `docs/UNIVERSAL_LIBRARIES.md` with the library boundary and
  actual public APIs, per-library READMEs in the standalone repositories, and
  updated workspace/application documentation.
- Test expansion: the application suite has 178 tests covering the
  compatibility adapters, fetch integration regressions and CLI; the universal
  libraries keep their own suites in their standalone repositories.

### Verified

- `blood pkg fetch` fetches and verifies 17 dependencies from GitHub.
- `blood pkg lock` succeeds; `package.lock` contains no local/file paths and
  pins every library to `refs/tags/v0.1.0`.
- `blood check` is clean.
- `blood test` passes **178/178** application tests (fetched library tests and
  examples are not part of this workspace's test count).
- `python3 tools/gen_compat_vectors.py && git diff --exit-code` is idempotent.
- `blood build bloodweb.main -o ./bloodweb` produces the native CLI.
- The golden-only differential harness passes **40/40** cases against the
  Blood binary (`python3 harness/run_diff.py --golden-only --all --blood-bin ./bloodweb`),
  and oracle `--check --all` mode also passes **40/40**, confirming unchanged
  CLI behavior.

## 0.1.0 - 2026-12-24

First public release of the pure-Blood port of Python `web.py` v11.

### Added

- `bloodweb` CLI implementing `search`, `fetch`, `doctor`, `cache stats|clear`
  and `render` with the same flags, JSON/text output shapes, exit codes and
  cache layout as the Python v11 tool.
- Search pipeline: API providers (Brave, Serper, Exa, Tavily, Querit, Linkup,
  Firecrawl), SearXNG, HTML DDG and Bing, query validation, RRF merging for
  `--engine all`, site filters, deadlines, provider breaker/backoff and cache.
- Fetch pipeline: private-IP/SSRF preflight, optional robots.txt checks,
  streaming HTTP transport with redirect handling, content-type dispatch for
  HTML/PDF/JSON/text/XML, charset detection, selector scoping, raw and
  readability-style extraction, link extraction, `--max-chars` truncation,
  ETag/Last-Modified revalidation, stale-cache fallback, duplicate-URL
  collapsing and `-o` output.
- Blood workspace split into reusable libraries (`bloodtext`, `bloodjson`,
  `bloodhtml`, `bloodextract`, `bloodtransport`, `bloodpreflight`, `bloodurl`,
  and the `bloodweb` application package).
- Differential harness with recorded golden cases and a stdlib-only
  `--golden-only` CI mode, plus optional Python oracle comparison. Relative
  `--blood-bin` / `BLOODWEB_BIN` paths such as `./bloodweb` resolve against the
  invocation directory.
- GitHub Actions workflow (`.github/workflows/ci.yml`) pinned to Blood 0.0.22
  that runs `blood check`, `blood test`, the CLI build and the golden-only
  harness.
- Documentation: `README.md` (including a Library documentation list),
  `docs/DESIGN.md`, `docs/PORT_REPORT.md`, `docs/BENCHMARK.md`,
  `harness/README.md`, and per-package READMEs with API references and compiled
  `examples/` for each library and the app package.

### Verified

- `blood check` is clean and the offline Blood test suite passes: **536/536**
  tests (445 ported parity baseline + 91 package/example tests added alongside
  the library READMEs).
- Native `blood build bloodweb.main -o bloodweb` produces the CLI binary.
- Differential harness: 40/40 golden cases pass against the Blood binary
  (`python3 harness/run_diff.py --golden-only --all --blood-bin ./bloodweb`).
- Parity results and deliberate deviations are documented in
  `docs/PORT_REPORT.md`; benchmark numbers are in `docs/BENCHMARK.md`.

### Known deviations

- Non-raw HTML extraction uses a native heuristic instead of
  BeautifulSoup/trafilatura/markdownify.
- The Python `ddgs` package and `curl_cffi` TLS impersonation are not bundled.
- Batch workers execute sequentially while preserving result order and cache
  semantics.
- JSON integers beyond 64-bit decode as floating point.
- `doctor` reports Blood runtime/dependency capabilities instead of Python
  package versions.
- `render` delegates to an external `browser_use.py` script (run with `python3`
  by default; override the script or interpreter with
  `BLOODWEB_BROWSER_USE_SCRIPT` / `BLOODWEB_BROWSER_USE`).
