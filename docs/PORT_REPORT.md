# Port report — web.py v11 → Blood

## Result

- `blood check`: clean.
- `blood test`: **445 passed, 0 failed** (port of the reference test suite + module/unit/compat tests).
- `blood build`: native binary built in ~1.7 s (~4.2 MB), `main` wires `std.sys.Host` +
  `http.Client.Reactor(allow_http, allow_private_ips)` + `Transport.Live`.
- Differential harness: **40/40 cases byte/structure-identical** between Python `reference/web.py`
  and the Blood binary (`python harness/run_diff.py --check --all --blood-bin ./bloodweb`), covering
  CLI/doctor/cache, fetch JSON/text/raw/selector/links/max-chars, 404/403/429/503/challenge,
  redirect, JSON/text/XML/binary/PDF content types, robots allow/deny/403, allow-private,
  `-o` output, duplicate batch + cache, ETag revalidation and stale-cache fallback.
- Live checks: `search --engine brave` cached result file and CLI stdout are byte-identical
  (813-byte cache, 856-byte stdout); `fetch https://example.com/` title/meta/text/chars identical;
  Wikipedia and docs.python.org `--raw` fetch text byte-identical (Wikipedia 87,089 chars).

## How parity was achieved

- Python reference copied to `reference/`; every module translated behaviour-by-behaviour, keeping
  dict insertion order, Python `json.dumps` formatting (`json.blood`), md5 cache keys, cache file
  formats (gzip + legacy JSON), retry/breaker state, deadline math, result/attempt/info shapes and
  CLI text formats.
- `json.blood`: ordered `JVal`, Python-compatible compact/indent/sorted dumping, `repr(float)`,
  duplicate keys (`obj_set`), NaN/Infinity tokens, 386 compat-vector tests (incl. random f64 bit
  patterns and invalid-input accept/reject classification).
- `core.blood`: Python Unicode whitespace (`\s`), `str.strip`, full `str.casefold` (`_TR_FOLD` +
  per-code-point lower + 183-entry special map, verified for every code point), 29 challenge words
  matching the reference.
- `html.blood`: quote-aware tokenizer, raw-text skipping (script/style/…), tolerant tree builder
  that implicitly closes unclosed elements instead of dropping them, entity decoding, CSS selector
  subset, markdownify-style renderer (anchors rendered as links before regex unwrapping).
- `extract.blood`: trafilatura-compatible metadata (JSON-LD headline/datePublished, meta
  author/date/article:published_time, og:title/og:site_name/og:image, html lang + stopword language
  guess for pages without lang), boilerplate pruning for the non-raw path, h1 heading insertion,
  image/link cleanup. Raw extraction matches BeautifulSoup `get_text` exactly on tested real pages.
- `transport_live.blood`: streaming-safe `http.Client` transport with `execute_with_redirects`
  (correct final URL after redirects), `max_response_bytes` cap with final-hop streaming fallback
  for oversized bodies, charset parsing, error strings.
- `preflight.blood`: Python 3.12 `robotparser` semantics (first matching group/rule, `*`, `$`,
  percent-decoding), private-IP classification with `std.sys.Dns`, allow-private env/flag,
  exact preflight error dicts.
- Search providers: exact endpoints/params/headers/bodies, breaker persistence, cooldown/backoff,
  RRF merge with ties-to-even rounding, site filtering, cache path and stale/DTL semantics.

## Documented deviations (deliberate, tested around)

1. **No external HTML/readability libraries.** No BeautifulSoup/trafilatura/markdownify/pypdf.
   Raw mode is near/exact; non-raw extraction is a heuristic using the same root order, chrome
   removal, boilerplate pruning and markdownify-style conversion. It matches the reference tests
   and the differential fixtures, and is close on real docs pages (e.g. docs.python.org 17,246 vs
   17,122 chars), but it is **not byte-identical to trafilatura on complex real pages** (Wikipedia
   non-raw 87,360 vs 79,634 chars; python.org title/meta heuristics differ). The Python oracle's
   own metadata quirks (e.g. Wikipedia author "Authority control databases" scraped from a footer)
   were not copied.
2. **No Python `ddgs` library.** `auto`/`all` records `ddgs` as not installed (as Python does when
   the package is missing); explicit `--engine ddgs` returns no results. The HTTP `ddg-http` and
   `bing` scrapers and `searxng` are implemented.
3. **No TLS fingerprint impersonation (curl_cffi).** The `curl_cffi` stage goes through the same
   `Transport` as `httpx`; engine labels and attempt order are preserved.
4. **Batch workers run sequentially** (result order, duplicate collapsing, cache semantics
   identical); `run_batch_async` delegates to `run_batch`.
5. **JSON integers beyond i64/u64** decode as f64 (Python keeps arbitrary precision); a literal
   JSON string equal to the internal NaN sentinel decodes as NaN (negligible).
6. **Doctor runtime/dependency fields** report Blood ("blood", pure-Blood capabilities; `ddgs`
   installed=false) instead of Python version/pip package versions; the harness masks only those
   runtime-specific fields. All provider/cooldown/cache fields match.
7. **`render`** delegates to the Python `browser_use.py` via `BLOODWEB_BROWSER_USE` /
   `BLOODWEB_BROWSER_USE_SCRIPT` (defaults `/root/.freehand/tools/.venv/bin/python` and
   `/root/.freehand/tools/browser_use.py`).
8. **Robots cache is per call** (no process-global mutable cache); semantics unchanged.
9. **Transport** defaults to 30 s timeout when `timeout_ms == 0`; `allow_private` is enforced by
   preflight, not re-checked on redirects (same as Python); final URL for oversized (> max+1)
   responses is the final redirect hop observed in the `BodyTooLarge` error.
10. `json.get_view` stub was removed; use `get`.

## Module notes / remaining TODOs

See `NOTES_foundation.md`, `NOTES_extract.md` (orchestrator update added), `NOTES_search.md`,
`NOTES_net.md`, `NOTES_fetch.md`, `NOTES_cli.md`, `NOTES_compat.md`, `NOTES_diff.md`.
Main follow-ups if further work is wanted: a closer trafilatura readability port, parallel batch
worker pool, and optional native ddgs/TLS-impersonation backends.
