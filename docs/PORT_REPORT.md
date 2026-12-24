# Port report — web.py v11 → Blood

## Result

- `blood check`: clean.
- `blood test`: **178/178 application tests pass** in this app-only
  repository after the universal libraries were split into their standalone
  GitHub repositories (`v0.1.0` tags); the universal library suites run in
  those repositories and are not counted by this workspace.
- `blood build bloodweb.main -o bloodweb`: native binary built in ~1.7 s
  (~4.2 MB); the entry point wires `std.sys.Host`, the HTTP reactor
  (`allow_http`, `allow_private_ips`) and the live transport.
- Differential harness: **40/40 cases byte/structure-identical** between the
  Python `web.py` v11 oracle and the Blood binary
  (`python3 harness/run_diff.py --golden-only --all --blood-bin ./bloodweb`
  and the full `--check --all` mode with an oracle), covering
  CLI/doctor/cache, fetch JSON/text/raw/selector/links/max-chars,
  404/403/429/503/challenge, redirect, JSON/text/XML/binary/PDF content
  types, robots allow/deny/403, allow-private, `-o` output, duplicate batch
  plus cache, ETag revalidation and stale-cache fallback.
- Live checks: `search --engine brave` cached result file and CLI stdout are
  byte-identical (813-byte cache, 856-byte stdout); `fetch https://example.com/`
  title/meta/text/chars identical; Wikipedia and docs.python.org `--raw` fetch
  text byte-identical (Wikipedia 87,089 chars).

## Library documentation

Each standalone library repository and the application package has a README
with its public API reference, a compiled example and test instructions. The
list is in the [Library documentation](../README.md#library-documentation)
section of the root README.

## How parity was achieved

- Every module was translated behaviour-by-behaviour, keeping dict insertion
  order, Python `json.dumps` formatting (`bloodjson`), md5 cache keys, cache
  file formats (gzip + legacy JSON), retry/breaker state, deadline math,
  result/attempt/info shapes and CLI text formats.
- `bloodjson` (standalone repository): ordered `JVal`, Python-compatible
  compact/indent/sorted dumping, `repr(float)`, duplicate keys (`obj_set`),
  NaN/Infinity tokens, and its 386 compatibility-vector tests including random
  f64 bit patterns and invalid-input accept/reject classification.
- `bloodtext` (standalone repository): Python Unicode whitespace (`\s`),
  `str.strip`, full `str.casefold` (`_TR_FOLD` plus per-code-point lower and a
  183-entry special map, verified for every code point), and 29 challenge words
  matching the reference.
- `bloodhtml`: quote-aware tokenizer, raw-text skipping (script/style/…),
  tolerant tree builder that implicitly closes unclosed elements instead of
  dropping them, entity decoding, CSS selector subset, and a markdownify-style
  renderer (anchors rendered as links before regex unwrapping).
- `bloodextract`: trafilatura-compatible metadata (JSON-LD
  headline/datePublished, meta author/date/article:published_time,
  og:title/og:site_name/og:image, html lang plus stopword language guess for
  pages without lang), boilerplate pruning for the non-raw path, h1 heading
  insertion, and image/link cleanup. Raw extraction matches BeautifulSoup
  `get_text` exactly on tested real pages.
- `bloodtransport`: streaming-safe `http.Client` transport with
  `execute_with_redirects` (correct final URL after redirects),
  `max_response_bytes` cap with final-hop streaming fallback for oversized
  bodies, charset parsing and error strings.
- `bloodpreflight`: Python 3.12 `robotparser` semantics (first matching
  group/rule, `*`, `$`, percent-decoding), private-IP classification with
  `std.sys.Dns`, allow-private env/flag, and exact preflight error dicts.
- Search providers: exact endpoints/params/headers/bodies, breaker
  persistence, cooldown/backoff, RRF merge with ties-to-even rounding, site
  filtering, cache path and stale/DTL semantics.

## Documented deviations

Deliberate, tested around:

1. **No external HTML/readability libraries.** No BeautifulSoup, trafilatura,
   markdownify or pypdf. Raw mode is near/exact; non-raw extraction is a
   heuristic using the same root order, chrome removal, boilerplate pruning
   and markdownify-style conversion. It matches the reference tests and the
   differential fixtures, and is close on real documentation pages (e.g.
   docs.python.org 17,246 vs 17,122 chars), but it is **not byte-identical to
   trafilatura on complex real pages** (Wikipedia non-raw 87,360 vs 79,634
   chars; python.org title/meta heuristics differ). The Python oracle's own
   metadata quirks (e.g. Wikipedia author "Authority control databases"
   scraped from a footer) were not copied.
2. **No Python `ddgs` library.** `auto`/`all` records `ddgs` as not installed
   (as Python does when the package is missing); explicit `--engine ddgs`
   returns no results. The HTTP `ddg-http` and `bing` scrapers and `searxng`
   are implemented.
3. **No TLS fingerprint impersonation (curl_cffi).** The `curl_cffi` stage
   goes through the same `bloodtransport` implementation as `httpx`; engine
   labels and attempt order are preserved.
4. **Batch workers run sequentially** (result order, duplicate collapsing and
   cache semantics identical); `run_batch_async` delegates to `run_batch`.
5. **JSON integers beyond i64/u64** decode as f64 (Python keeps arbitrary
   precision); a literal JSON string equal to the internal NaN sentinel
   decodes as NaN (negligible).
6. **Doctor runtime/dependency fields** report Blood (`blood`, pure-Blood
   capabilities; `ddgs` installed=false) instead of Python version and pip
   package versions. The harness masks only those runtime-specific fields;
   all provider/cooldown/cache fields match.
7. **`render`** delegates to an external `browser_use.py` script. By default
   the command runs `browser_use.py` with `python3`; `BLOODWEB_BROWSER_USE_SCRIPT`
   overrides the script path and `BLOODWEB_BROWSER_USE` overrides the Python
   interpreter. The script is not bundled with this repository.
8. **Robots cache is per call** (no process-global mutable cache); semantics
   unchanged.
9. **Transport** defaults to a 30 s timeout when `timeout_ms == 0`;
   `allow_private` is enforced by preflight, not re-checked on redirects (same
   as Python); the final URL for oversized (> max+1) responses is the final
   redirect hop observed in the `BodyTooLarge` error.
10. The `json.get_view` stub was removed; use `get`.

## Future work

The main opportunities if closer parity is wanted are a more faithful
trafilatura readability port, a parallel batch worker pool, and optional
native `ddgs` and TLS-impersonation backends.
