# Fetch Agent Notes

## Files changed
- `fetch.blood` – implemented local fetch pipeline: `build_local_result`, `response_to_local`,
  `httpx_fetch`/`cffi_fetch` over `bloodweb.transport.Transport`, `is_tiny_text`, `stage_ok`,
  `is_definitive`, `mark_definitive`, `attempt`, `prepare_best`, `spawn_fail_result`,
  `continue_fetch`/`continue_after_cffi`, `fetch`, `result_ok`, `finalize_fetch`.
- `remote.blood` – implemented `remote_extract` (Firecrawl -> Tavily -> Exa) with the merged
  `bloodweb.providers` breaker (`api_key`, `provider_skip`, `provider_fail`, `provider_ok`,
  `api_json`, `ApiFailure`).
- `batch.blood` – implemented `run_batch`, `run_batch_async`, cache planning/store semantics,
  duplicate URL collapsing, stale cache fallback, and `error_result`.
- `fetch_tests.blood` – 40 tests covering FinalizeTests, FetchAttemptsTests, V11SelectionTinyTests,
  ContentTypeTests, FetchV11Tests, RemoteV11Tests, BatchV11Tests and extra edge cases.
- `NOTES_fetch.md` – this file.

No shared files were edited.

## Deliberate deviations
- **curl_cffi TLS impersonation**: Blood has no browser TLS fingerprint impersonation. The
  `cffi` stage uses the same `bloodweb.transport.Transport` HTTP fetch as `httpx`; engine labels
  (`httpx`, `curl_cffi`) and attempt order are unchanged. Both stages send
  `bloodweb.core.default_headers()` (merged with conditional headers supplied to the stage), per
  task instructions (Python `curl_cffi` did not merge `HDRS` itself).
- **Transport exceptions are values**: a transport failure (`status == 0` or `error = Some(...)`)
  becomes `info = {'error': <short err>}` rather than a thrown error. `httpx` gets engine
  `httpx-error`; the `cffi` stage uses engine `curl_cffi` as in Python.
- **Batch concurrency**: `workers` is clamped exactly as Python, but unique URLs are fetched
  sequentially in unique-URL order. Result order and cache semantics are identical to the Python
  thread pool; only wall-clock parallelism differs.
- **Async batch**: `run_batch_async` delegates to `run_batch`. There is no asyncio in Blood; the
  result/cache semantics are the same.
- **remote_extract API**: takes an owned attempts `Vec<JVal>` and returns
  `(Option<JVal>, Vec<JVal>)` (the result, if any, plus the extended attempts collector) because
  Blood closures cannot be passed a mutable out-parameter. `fetch.blood` is the main caller.
- **JVal deep copy**: all copies use `.clone()` (JVal/Vec/str structural clone); verified by the
  cache/duplicate tests that duplicate batch entries are finalized independently.
- **Python `len(str)` = code points**: `chars`, `text_len`, `html_len` for HTML, tiny thresholds,
  selector/challenge checks, and attempt `chars` use `bloodweb.core.char_len`; truncation uses
  `bloodweb.core.truncate_chars`. Byte lengths (`html_len` for PDF/JSON/text/binary) use the
  content byte length as Python does.
- **Remote invalid-JSON error wording**: `remote.blood` delegates to `providers.api_json`, so
  invalid-JSON `ApiFailure.body` follows `providers.blood`'s formatting (`gecersiz json: <text[:160]>`)
  rather than Python's exception-description string. Status/body/Retry-After handling, breaker
  cooldowns, and `ApiError` short-error text (`ApiError: <status>: <body[:100]>`) match Python.
- `remote.blood` does not need private helpers copied from `providers.blood`; all required
  helpers are public there and used directly.

## TODO
- CLI/doctor wiring (owned by CLI agent) should build `Ctx` with `bloodweb.core.ctx_from_env()` and
  call `bloodweb.fetch.fetch` / `bloodweb.batch.run_batch(_async)`.
- If a real task pool is desired for batch workers, replace the sequential unique loop in
  `run_batch`; semantics do not need to change.
- `Transport.Live` currently ignores `HttpRequest.allow_private`; fetch passes the flag through,
  so a future security-aware transport can honour it without touching fetch.
- Optional: parse Firecrawl `WEBPY_FIRECRAWL_MAX_AGE_MS` with Python `int()` full syntax
  (currently trims and uses `std.num.parse_i64`; non-integer values are ignored as required).
