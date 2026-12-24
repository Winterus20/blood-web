# Task: fetch pipeline + remote extract + batch (`fetch.blood`, `remote.blood`, `batch.blood`, `fetch_tests.blood`)

Read first: `docs/PORT_SPEC.md`, the merged modules `cache.blood`, `extract.blood`, `links.blood`, `html.blood`,
`pdftext.blood`, `charset.blood`, `preflight.blood`, `providers.blood`, `transport.blood`, `core.blood`, and
`reference/web.py` lines 1284–2102 (local result builders, httpx_fetch/cffi_fetch, remote extract, preflight
helpers are merged, fetch, finalize, cache helpers are in cache.blood, batch, async batch) and
`reference/test_web.py`: FinalizeTests, FetchAttemptsTests, V11SelectionTinyTests, ContentTypeTests,
FetchV11Tests, RemoteV11Tests, BatchV11Tests (plus any fetch-related cases elsewhere).
Your files: `fetch.blood`, `remote.blood`, `batch.blood`, `fetch_tests.blood`, `NOTES_fetch.md`. Do not edit others.

## Representation
All fetch/search result structures, `info`, `attempts`, `links`, `meta`, cache objects and stale values are
`bloodweb.json.JVal` objects built with `obj_push`/`obj_set` in **exact Python insertion order**. Use `JVal.Null`
where Python has `None` (e.g. `selector` in `_fetch_opts`). Deep copy = `v.clone()` (verify it clones nested
vecs/strings; if not, write a private deep-copy helper). Never lose optional-key semantics (`if cond: d[k]=...`).

## `fetch.blood` (namespace bloodweb.fetch)
Required public surface (CLI/batch/tests call these; keep names/params):
```blood
pub fn fetch(ctx: bloodweb.core.Ctx, url: str, selector: Option<str>, raw: bool, remote: bool, links: bool,
             stale: Option<bloodweb.json.JVal>, deadline: f64, allow_private: bool, robots: bool)
    -> bloodweb.json.JVal
pub fn finalize_fetch(mut res: bloodweb.json.JVal, max_chars: u64) -> bloodweb.json.JVal
pub fn result_ok(res: bloodweb.json.JVal) -> bool
```
`needs` must include everything the body transitively uses (Transport, Fs, Env, Clock, Dns, Stdio, ...).
Internals to port faithfully (make helpers public where useful for tests):
- `httpx_fetch` / `cffi_fetch`: both go through `bloodweb.transport.Transport` (no direct pkg/http in this
  module). Build the request from `bloodweb.core.default_headers()` merged with any conditional headers
  (If-None-Match / If-Modified-Since from stale.info), timeout ctx.http_timeout resp. ctx.cffi_timeout (Python
  HTTP_TIMEOUT/CFFI_TIMEOUT), max_bytes ctx.max_bytes, charset_hint None. Python curl_cffi impersonates a
  browser TLS fingerprint; Blood has no TLS impersonation — the cffi stage is the same HTTP fetch through
  Transport (document deviation). Keep engine labels `httpx` / `curl_cffi` and attempt order exactly.
  Response headers passed to `_response_to_local` are exactly `{'content-type', 'etag', 'last-modified'}` from
  the response (None/missing → null/absent as Python does). status 304 → `info = {status:304, final_url,
  text_len:0}` + etag/last_modified if present, return empty title/text/links.
  Transport error (status 0 / resp.error Some) → `info = {'error': <short err>}`, engine `httpx-error`/...
  (mirror the Python try/except structure: errors from fetch become info.error, not a thrown Blood error).
  If your Transport returns `size_capped` use it; otherwise set info['size_capped'] when capping applies.
- `_response_to_local`, `_build_local_result`, `_is_tiny_text`: port byte-for-byte, including:
  * PDF (content_type contains 'pdf', URL path endswith .pdf before '?', or content starts `%PDF`): pdftext.
  * JSON content types (application/json, text/json, *+json): decode + strip + `json.dumps(json.loads(txt),
    ensure_ascii=False, indent=2)` via `bloodweb.json.parse` + `dump_indent(2)`; parse failures leave txt;
    info has `json: true`, tiny = len==0.
  * text/plain, text/markdown, text/csv, text/tab-separated-values, application/xml, text/xml, *+xml: decode+strip;
    info without json key.
  * image/*, audio/*, video/*, zip/gzip/x-tar/octet-stream/x-msdownload/msword/ms-excel: info['unsupported'] =
    ct_main or 'binary', tiny true, empty text.
  * HTML: call `bloodweb.extract.extract(html_text, url, selector, raw)` (read merged extract.blood for its
    exact signature/struct/JVal layout), then the selector_found pop/default logic, challenge_hit
    (core.is_challenge on title+' '+md[:800] + CHALLENGE_HTML_MARKERS on html.lower(), status 200, len html <
    CHALLENGE_MAX_HTML, len md < CHALLENGE_MAX_TEXT), blocked, tiny (`len(md)==0` when selector found; else
    `_is_tiny_text`), info key order `{status, html_len, text_len, blocked, tiny, url}` then selector_found if
    selector then `meta` if non-empty. links = `bloodweb.links.extract_links(html_text, url)` as JVal array of
    `{text,url}` objects, only when links=true.
  * links/md_links conversion: read merged links.blood; result links are JVal objects with keys text,url.
- `_doc_meta`/`_extract` are the extract agent's; do not duplicate.
- `_prepare_best`: keys `url,title,text,engine,info,api,links` (+ `meta` if info.meta was non-empty; note it
  POPS meta out of info). `_spawn_fail_result`: url,title,text,engine='preflight',info,api,links,attempts.
- attempts: `_attempt(name, ok, info, chars, t0)` with key order `engine, ok, ms`, then status if present, chars
  if not none (pass `0` for preflight spawn), then for failures exactly one `reason` per Python branch with
  the same strings (error[:160], 'blocked/challenge', skip_reason[:160], `status N`, `unsupported (X)`,
  `tiny (<350 chars)`, `status N` again, 'failed'). ms = int((time.time()-t0)*1000); use core.now_secs ms.
- `_stage_ok`, `_is_definitive`, `_mark_definitive` (status in DEFINITIVE_STATUSES → definitive true; 404/410 →
  not_found true).
- `fetch()`: t_start/end deadline handling (deadline <= 0 → no limit), preflight_info → spawn fail; stale
  conditional headers; first stage with deadline check (`engine='httpx-error'`, info error 'deadline',
  definitive false when out of time); 304+stale → clone stale + cached/revalidated true, attempt httpx ok
  status 304 chars stale text len, debug; stage_ok; attempt; prepare_best; ok → return with attempts;
  definitive → mark + return; else `_continue_fetch`.
- `_continue_fetch`: cffi stage (deadline check; attempt; prepare; ok → return; definitive → mark + return;
  longer text replaces best); remote stage (skip when selector or raw → remember remote_skipped reason; deadline
  check → attempt `{engine:'remote', ok:false, ms:0, reason:'deadline'}`; else call remote_extract with
  attempts list, timeout `_time_limit(REMOTE_TIMEOUT, end)` min 1.0; append its attempts; on success append
  `{engine:'remote:'+engine, ok:true, ms, chars}` and set links via md_links when links requested; return;
  failure append `{engine:'remote', ok:false, ms, reason:'firecrawl/tavily/exa basarisiz veya <800 kr'}`);
  stale fallback when stale and best not definitive → clone stale, stale true on res + info, pop
  needs_browser, attempt `{engine:'stale-cache', ok:true, ms:0, reason:'guncel getirilemedi; bayat cache'}`,
  debug 'stale cache kullanildi'; else set info.remote_skipped if remote_skipped, ensure links [], info.
  needs_browser = true; append attempts.
- `finalize_fetch`: text copy, res['chars']=len(text) (Python len = Unicode code points! use core.char_len or
  text char count — check: Python len(str) is code points; Blood s.len() is bytes; use core.char_len; if
  max_chars > 0 and len > max_chars → text = first max_chars code points, truncated true else false; res.ok =
  result_ok. Key insertion order: chars (appended), maybe text existing key updated in place, truncated, ok.
- `result_ok`: text strip non-empty, info.challenge/needs_browser/error falsy, engine not endswith 'error'.

## `remote.blood` (namespace bloodweb.remote)
Port `_post_json`, `_try_remote_provider`, `remote_extract` and the three closures using merged
`bloodweb.providers` breaker/API helpers (read providers.blood; use its Expr keys/state functions and
ApiFailure/result type exactly; if a needed helper is missing/private, implement the minimal equivalent in
remote.blood reading `ctx.provider_cache` with cache.read_json/write_json and matching providers.blood's
format, and note it). Endpoints/bodies/headers/meta as in web.py:
- Firecrawl POST https://api.firecrawl.dev/v2/scrape, Authorization Bearer, body url+formats ['markdown']+
  onlyMainContent true + optional maxAge from env WEBPY_FIRECRAWL_MAX_AGE_MS (invalid int ignored); meta
  mapping title/language/published_date(publishedTime)/description/final_url(sourceURL) with limits 300/40/
  60/300/500; returns (title, markdown, meta).
- Tavily POST https://api.tavily.com/extract, Authorization Bearer, body {urls:[url], format:'markdown',
  extract_depth: env WEBPY_TAVILY_EXTRACT_DEPTH or 'advanced'}; empty results → ApiError(200,'bos results');
  meta title[:300], published_date[:60]; raw_content.
- Exa POST https://api.exa.ai/contents, header x-api-key, body {urls:[url], text:{maxCharacters:8000}}; empty
  results → ApiError(200,'bos results'); meta title[:300], published_date(publishedDate)[:60], author[:120].
- `_try_remote_provider`: requires key else None; skip on cooldown (attempts append remote:<name> ok false
  reason `cooldown: <skip>`; debug); call closure with max(1.0,float(timeout)); exception → short err,
  provider_fail(name, reason, status/retry), debug, attempt `{engine:'remote:<name>', ok:false, ms, reason}`;
  md strip; len <= REMOTE_MIN_CHARS (800) → debug, attempt ok false `short (<= 800 chars)`; provider_ok;
  result `{url,title,text,engine:name,api:[],info:{status:200, remote:true, text_len:len}}` + meta if non-empty.
- `remote_extract(ctx, url, attempts: Option<...>, timeout: f64)` accepts an attempts collector (use a `mut JVal`
  array? decide a clear API, e.g. `attempts: Option<mut Vec<JVal>>` is not easy; simplest:
  `pub fn remote_extract(ctx, url, mut attempts: Vec<JVal>, timeout: f64) -> (Option<JVal>, Vec<JVal>)` or a
  struct; keep it internal-ish and document; fetch.blood is the only caller besides tests). Firecrawl → Tavily →
  Exa with key checks; return None if none. Must honour provider cooldown/breaker and Retry-After exactly like
  Python (exception text for ApiError feeds `_short_err`/provider_fail; match providers.blood's own ApiFailure
  formatting).

## `batch.blood` (namespace bloodweb.batch)
```blood
pub fn run_batch(ctx, urls: Vec<str>, max_chars: u64, selector: Option<str>, raw: bool, remote: bool,
                 links: bool, use_cache: bool, workers: u64, deadline: f64, allow_private: bool, robots: bool)
    -> Vec<bloodweb.json.JVal>
pub fn run_batch_async(ctx, ...same params...) -> Vec<bloodweb.json.JVal>
```
Port `_batch_plan`, `_batch_store`, `_auto_one`, `_error_result`, `run_batch`, `run_batch_async`:
cache hits (cache_get; add cached=true; finalize), duplicate URLs fetched once (index map), stale cache
(allow_expired) kept for fetch fallback, cache put rules (revalidated → touch_cache; stale → no put; cache raw
res before finalize), per-index results finalized (deep copy for duplicates), `_maybe_prune` at start, worker
clamp `max(1,min(workers,MAX_WORKERS_CAP,len(unique)))`. Concurrency: Python uses threads; in Blood a truly
parallel pool is optional — sequential fetching in unique-URL order is acceptable for correctness (order and
cache semantics are identical); if you can use a std task pool cleanly, do it, else document "workers accepted,
fetches sequential" in NOTES_fetch.md. `run_batch_async` may delegate to `run_batch` (asyncio deviates; same
results). `_auto_one` wraps fetch in a catch-all → `_error_result` only if your error model allows; otherwise
ensure fetch itself converts failures to info.error like Python.

## Tests (`fetch_tests.blood`)
Use a fake `Transport` layer (canned responses in request order, capture requests), fake/simple Env where
needed, `bloodweb.core.ctx_with_cache(tmp)` with a real temp dir (`provide { std.sys.Host }`), and pure helpers.
Translate FinalizeTests, FetchAttemptsTests (fake transport serves an ok-but-challenge first response, then a
tiny/blocked cffi response, then a successful remote JSON when an API key env is set; or test `_continue_fetch`
with seams), V11SelectionTinyTests/ContentTypeTests/`_build_local_result` directly, FetchV11Tests, RemoteV11Tests
(fake Transport JSON + env keys/cooldown state), BatchV11Tests (fake Transport + temp ctx). Keep expected JSON
key orders. Report anything blocked by another module in NOTES_fetch.md (do not edit it).

Acceptance: `blood check` clean, `blood test` green, commit on branch `agent/fetch`. Report files/tests/deviations.
