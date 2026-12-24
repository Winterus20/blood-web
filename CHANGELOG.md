# Changelog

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

- `blood check` is clean and the offline Blood test suite passes; the 445
  ported tests after the split are the parity baseline, and package-focused
  tests are added alongside each library README.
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
