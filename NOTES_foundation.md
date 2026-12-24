# Foundation Agent Notes

## Files changed
- `cache.blood` – implemented all cache primitives and helpers.
- `cache_tests.blood` – translated Python cache tests to Blood.

## Implementation notes
- All public function signatures match the stubs exactly.
- `read_json`/`write_json` use atomic writes and UTF-8 JSON.
- `read_cache_file`/`write_cache_file` support `.json.gz` via `std.compress.gzip`.
- Cache freshness/pruning/quota logic follows the Python reference.
- `search_cache_path` and `fetch_key` use `bloodweb.json.dump_sorted` for stable MD5 keys.
- `cache_stats` reports files/bytes/fresh/expired/empty/oldest_age_s/newest_age_s in the exact key order.
- `cache_clear` handles expired-only and full clear for search/fetch/browse and providers.

## Deliberate deviations
- The Python reference calls `_debug(...)` when a cache write fails. The stub signatures for `write_json`, `write_cache_file`, and `enforce_quota` only declare `needs { std.sys.Fs }`, so debug logging is omitted to keep signatures unchanged.

## TODO
- Nothing remaining for the foundation module.
