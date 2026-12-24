# Task: search + providers (`urls.blood`, `providers.blood`, `search.blood`, `search_tests.blood`)

Read first: `docs/PORT_SPEC.md`, `reference/web.py` lines 258–1135 (url helpers, DDG/Bing/ddgs/SearXNG,
ApiError, api keys/order, api_json, pack, 7 provider APIs, breaker, auto/all/RRF, search()), and
`reference/test_web.py`: ValidateTests, BingDecodeTests, PackTests, SearchTests (126–230),
SearchV11Tests (745–1016), plus `_api_order_env`. Your files: `urls.blood`, `providers.blood`,
`search.blood`, `search_tests.blood`, `NOTES_search.md`. Do not edit shared files.

Contract highlights (details in the Python source you must mirror):

`urls.blood`
- `url_key(url)`, `normalize_site(site)`, `url_matches_site(url, site)`, `filter_site(res: Vec<JVal>, site) -> Vec<JVal>`
  port `_url_key/_normalize_site/_url_matches_site/_filter_site` (drop utm_*, fbclid, gclid, msclkid, mc_cid, mc_eid;
  lowercase scheme/host; rstrip path '/'; keep blank query values; Python parse_qsl/urlencode semantics).
- `search_terms(q) -> Vec<str>` (`_search_terms`: strip operators, fold, tokens of 3+ word chars, dedupe),
  `validate(q, res: [JVal]) -> bool` (`_validate`: site:, quoted phrases, ~1/3 term coverage on first 4 results).
- `bing_decode(u) -> str` (base64 urlsafe decode of `u=a1...` after `?`/`&`, pad `=`, otherwise unchanged).
- Use `bloodweb.core.fold_text`, `clip`. You may use `pkg/regex` or hand parsing.

`providers.blood`
- Constants: API_ENV order/keys, API_ORDER, SEARCH_ENGINES, PROVIDER_MAX_N, TIME_MAP (brave pd/pw/pm/py,
  google qdr:d/w/m/y, tavily day/week/month/year, ddgs d/w/m/y, searxng day/week/month/year, days 1/7/31/366).
- `api_key(engine) -> Option<str> needs { std.sys.Env }` (checks env names in order, non-empty).
- `api_order() -> Vec<str> needs { std.sys.Env }` (WEBPY_API_ORDER valid names only else API_ORDER).
- Breaker/state stored in `ctx.provider_cache` JSON via `bloodweb.cache.read_json/write_json` + `now_secs()`
  (`_provider_state/_provider_skip/_provider_fail/_provider_ok`): exact fields/order `until, reason, at, fails,
  last_error, last_error_at, last_ok_at`; backoff (60,300,900,1800), permanent (401/402/403 or body contains
  insufficient_funds / insufficient funds / insufficient credit / credit balance) → 6h, Retry-After honored
  max(30,min(value,6h)); success clears until/fails and keeps last_error/last_error_at.
- `ApiFailure { status: u64, body: str, retry_after: Option<u64> }`, `api_error_permanent`, `parse_retry_after`
  (int, or RFC 7231 date → seconds). `_api_json` equivalent: POST/GET via `bloodweb.transport.Transport`,
  headers default Content-Type: application/json; status != 200 → failure with body[:400]; 200 with bad JSON →
  failure `"gecersiz json: ..."`; network/timeout (resp.status==0/error) → status 0 `timeout: ...`.
  Return a result enum rather than Blood `fails` unless you prefer a Discard error type.
- `req_n(name,n)`, `opt_timeout(opts)`, `pack(engine, rows, n)` (rows may be 3- or 4-tuples; dedupe by url_key,
  clip title/snippet, only http urls, published_date clipped to 40; returns None when empty).
- Seven API providers: `api_brave`, `api_serper`, `api_exa`, `api_tavily`, `api_querit`, `api_linkup`,
  `api_firecrawl` mirroring the exact endpoints, HTTP methods, headers, query params, JSON bodies, n caps and
  result field mappings (incl. `_brave_snippet` joining `extra_snippets`, `_exa_snippet` highlights/text/summary,
  Exa `startPublishedDate` = now-days formatted `%Y-%m-%dT%H:%M:%S.000Z` needs Clock, Firecrawl
  `WEBPY_FIRECRAWL_CATEGORIES` env, etc.). Use `SearchOpts { time_range, country, lang }` + timeout_ms.
  Each provider: no key → Ok(None) (Python returns None); success → Ok(pack(...)); failure → Err(ApiFailure).
- Free engines: `searxng_results` (SEARXNG_URL env, GET `/search` format=json + time_range/language, pack),
  `ddg_results` (POST `https://html.duckduckgo.com/html/` form q/kl=wt-wt; 200 and `'anomaly'` not in first 3000
  lowercased chars; parse `.result` `a.result__a` href `uddg=` unquote, `.result__snippet`; engine 'ddg-http'),
  `bing_results` (GET `https://www.bing.com/search?q=...&count=max(n,10)`; parse `li.b_algo h2 a` href through
  bing_decode, caption `.b_caption p` or `p`; engine 'bing').
  `ddgs_results`: Blood has no Python `ddgs` library. Implement it to return None with a debug note
  ("not installed"); auto/all attempt books `{'engine':'ddgs','ok':false,'reason':'not installed'}` exactly
  when the Python library is absent. Document this in NOTES_search.md (Python venv here has ddgs 9.16.1).
  HTML parsing for DDG/Bing: a small local tag/class scanner is fine (do not depend on the extract agent).

`search.blood`
- `pub struct SearchOpts { time_range: Option<str>, site: Option<str>, country: Option<str>, lang: Option<str> }`
  (plus timeout_ms for per-call opts).
- `pub fn search(ctx: Ctx, q: str, n: u64, engine: str, time_range: Option<str>, site: Option<str>,
   country: Option<str>, lang: Option<str>, deadline: f64) -> Vec<JVal> needs { Transport, Fs, Env, Clock, Stdio }`
  mirroring `search()`: clamp n to 1..50, opts normalization (time_range lower; site normalized; country
  upper[:2]; lang lower[:8]), cache path/fresh read (return cached non-empty list), augment query with
  `site:`, deadline end time (f64 now_secs), engine dispatch, explicit API engine path (no key debug,
  cooldown skip debug, provider call, breaker on error/ok), free engines, explicit site filtering,
  cache write only when non-empty + maybe_prune, debug messages where Python logs them (exact text optional).
- `_search_auto`, `_search_all` (attempts recorded; only debug-printed; validation; fallback marked
  `validated: false`), `_rrf_merge` (insertion order: title,url,snippet,engine,engines,score then optional
  published_date; score += 1/(60+rank+1); sort by (-score,url); round(score,4) in Python banker's rounding —
  check std.f64 round and document), `_free_fallback_specs`, `_augment_query`, `_provider_opts_for_call`
  (timeout max(1,min(api_timeout, remaining))), `_remaining/_time_limit`.
- Search result objects are `JVal` objects built with `obj_push` in Python's exact insertion order.

Testing (`search_tests.blood`): use a fake `bloodweb.transport.Transport` layer in the test file (canned
responses / captured requests), `provide { std.sys.Host }` for real Fs/Env/Clock plus a temp `Ctx` via
`bloodweb.core.ctx_with_cache(tmp)`, and a fake Env layer or `std.sys.Env.Overlay` for keys/order.
Translate all Python tests in ValidateTests, BingDecodeTests, PackTests, SearchTests, SearchV11Tests where
they are reachable in Blood (mocking provider functions → use fake Transport replies or test the pure helpers
directly; cache stub is being implemented in parallel — its signatures in `cache.blood` are final). Cover:
validate, bing decode, pack dedupe/clip/published, empty results not cached, non-empty cached, legacy empty
cache ignored, cooldown skipping, provider_ok clearing, explicit engine without key, ddg-http explicit,
n clamp, published_date, RRF merge ordering/score, unvalidated fallback marked, WEBPY_API_ORDER, provider
params (brave/exa/tavily/firecrawl), search opts passed, site filter post, searxng mapping.

Acceptance: `blood check` clean, `blood test` green, commit on branch `agent/search`. Report files/tests/deviations/TODOs.
