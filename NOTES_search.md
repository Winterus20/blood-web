# NOTES_search.md — search + providers (`urls.blood`, `providers.blood`, `search.blood`, `search_tests.blood`)

## What was done

- `urls.blood`: `url_key`, `normalize_site`, `url_matches_site`, `filter_site`, `search_terms`,
  `validate`, `bing_decode` ported from `_url_key` / `_normalize_site` / `_url_matches_site` /
  `_filter_site` / `_search_terms` / `_validate` / `_bing_decode`.
  - `url_key`: lowercase scheme/netloc, drop `utm_*`, `fbclid`, `gclid`, `msclkid`, `mc_cid`,
    `mc_eid`, strip fragment, rstrip all trailing `/` on path (fallback `/`), Python
    `parse_qsl(keep_blank_values=True)` + `urlencode` semantics emulated by hand (percent-decode
    `%XX`/`+`, then quote_plus with uppercase hex and `+` for space).
  - `validate`: `site:` operator (case-insensitive), quoted phrases, Turkish fold + 3+ char
    deduped terms, ~1/3 coverage on the first 4 results.
  - `bing_decode`: base64 URL-safe decode of `u=a1...` with padding; UTF-8 lossy decode.
- `providers.blood`: `api_key`, `api_order` (`WEBPY_API_ORDER`), breaker state persisted in
  `ctx.provider_cache` (`until, reason, at, fails, last_error, last_error_at, last_ok_at`),
  backoff (60, 300, 900, 1800), permanent cooldown (401/402/403 or balance body keywords -> 6h),
  Retry-After honored `max(30, min(value, 6h))`.
  - `ApiFailure` + `ProviderResult { Ok(Option<Vec<JVal>>), Err(ApiFailure) }`; provider calls
    return `Err(ApiFailure)` on HTTP/network/JSON failures so the breaker sees them.
  - `api_json`: POST/GET through `bloodweb.transport.Transport`, default `Content-Type:
    application/json`, status != 200 -> body truncated to 400 chars, bad JSON -> "gecersiz json:",
    network/timeout (`status == 0` or `error`) -> status 0 `timeout: ...`.
  - `req_n`, `opt_timeout`, `pack` (dedupe by `url_key`, clip title/snippet 320, only http(s) urls,
    `published_date` clipped to 40).
  - Seven API providers: `api_brave` (+`_brave_snippet`), `api_serper`, `api_exa` (+`_exa_snippet`,
    `startPublishedDate` computed as UTC ISO), `api_tavily`, `api_querit`, `api_linkup`,
    `api_firecrawl` (+`WEBPY_FIRECRAWL_CATEGORIES`).
  - Free engines: `searxng_results`, `ddg_results` (POST form q/kl=wt-wt, anomaly check on first
    3000 lowercased chars, `uddg=` unquote), `bing_results` (GET q/count=max(n,10), bing redirect
    decode), `ddgs_results` stub (see deviations), plus a small local HTML tag/class scanner.
- `search.blood`: `search()` with n clamp 1..50, opts normalization (`time_range` lower, `site`
  normalized, `country` upper[:2], `lang` lower[:8]), cache path/fresh read (empty cached list
  ignored), `_augment_query`, deadline end, engine dispatch (auto/all/explicit API/free),
  explicit-provider no-key vs cooldown vs provider failure/success handling, site filtering,
  cache write only for non-empty results + `maybe_prune`, debug messages.
  - `_search_auto`, `_search_all` (attempts only for debug; validated flag fallback),
    `_rrf_merge` (insertion order title,url,snippet,engine,engines,score[,published_date];
    `score += 1/(60+rank+1)`; sort by `(-score, url)`; round to 4), `_free_fallback_specs`
    (via fixed ddgs/searxng/ddg-http/bing order), `_provider_opts_for_call`, `_remaining`,
    `_time_limit`, public `SearchOpts` (+`timeout_ms`) and `new_search_opts`.
- `search_tests.blood`: 33 tests using an in-test `FakeNet` layer over `bloodweb.transport.Transport`
  and `Shared<Mutex<Vec<HttpRequest>>>` capture, real `std.sys.Host` + temp `Ctx`, and
  `std.sys.Env.Overlay` for keys/order.

## Deliberate deviations / decisions

1. **ddgs library**: Blood has no Python `ddgs` module. `ddgs_results` always returns `None` and
   logs debug `"ddgs yok: not installed"`. `auto`/`all` record
   `{'engine':'ddgs','ok':false,'reason':'not installed'}` exactly when the Python library is
   absent (the Python venv here has ddgs 9.16.1; in Blood the attempt is always recorded).
2. **HTML parsing for DDG/Bing**: a small local `<`/class scanner instead of BeautifulSoup. It
   handles the common `.result` / `a.result__a` / `.result__snippet` and `li.b_algo` / `h2 a` /
   `.b_caption` shapes used by the reference tests. Nested inline markup inside a snippet is
   reduced to the text before the first closing tag (pack's `_clip` strips remaining tags).
3. **`std.f64.round` is ties-away-from-zero**, while Python `round(x, 4)` is banker's
   (ties-to-even). `_rrf_merge` uses a local `round4` helper that applies ties-to-even, so no
   deviation in output for the RRF scores.
4. **`_provider_call` 2-arg fake compatibility** (`inspect.signature` check in Python) has no
   Blood equivalent; all provider functions take `SearchOpts`. Tests exercise providers through
   `FakeNet` HTTP responses rather than swapping function values.
5. **API_ENV / TIME_MAP constants**: Blood has no dict constants. `API_ORDER`, `PROVIDER_MAX_N`
   (numeric caps aligned with `API_ORDER`), `TIME_MAP` (ordered keys), `TIME_BRAVE`,
   `TIME_GOOGLE`, `TIME_TAVILY`, `TIME_DDGS`, `TIME_SEARXNG`, `TIME_DAYS` are exposed, plus
   helpers `api_env_names(engine)`, `time_value(engine, time_range)`, `time_days_public`.
6. **`parse_retry_after`**: accepts integer, float-truncated (`int(float(s))`), and RFC 7231
   IMF-fixdate (`Wed, 01 Jan 2026 00:00:00 GMT`) dates; other obsolete HTTP-date formats and
   non-GMT zones are not parsed (return `None`).
7. **`_provider_fail` / `_provider_ok` nullability**: missing `last_ok_at` / `last_error` /
   `last_error_at` are stored as JSON `null` like Python `None`, and reason strings are truncated
   to 160 chars.
8. **`api_json` failure mapping**: network errors and timeouts arrive as status 0 with body
   `timeout: <error>` through the `Transport` seam.

## TODOs

- Expand the DDG/Bing HTML scanner for attribute order variants, nested snippet markup and
  `.b_caption p` precedence if real-world parity is required.
- Optional obsolete RFC 7231 date formats / timezone offsets in `parse_retry_after`.
- Wire `bloodweb.search.search` from the CLI/main (orchestrator-owned); until then `blood lint`
  reports expected `unwired_export` warnings for these exports.
