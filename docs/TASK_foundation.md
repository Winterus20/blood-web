# Task: foundation — cache primitives (`cache.blood`, `cache_tests.blood`)

Read first: `docs/PORT_SPEC.md`, `reference/web.py` lines 117–350 (cache + url helpers),
1774–1998 (fetch cache/batch helpers), 2103–2180 (cache stats/clear), and the Python tests
`reference/test_web.py` lines 309–430, 1060–1110, 1146–1157 (plus `TempCacheCase`).

Your files: `cache.blood`, `cache_tests.blood`, `NOTES_foundation.md` (notes only). The stubs in
`cache.blood` define the exact signatures every other module already calls — keep them
(you may add private helpers; don't change public signatures or the manifest).

Implement every function to match the Python behaviour **exactly**, including key order in JSON
objects, exact md5 inputs, atomic writes, gzip cache file format, quota/prune semantics, and all
skip rules. Key points:

- `read_json`: read UTF-8 text and `bloodweb.json.parse`; any error → `Option.None`.
- `write_json`: mkdir parents, write atomically (`std.sys.Fs.write_atomic`), body =
  `bloodweb.json.dump(v)` (Python `json.dump(..., ensure_ascii=False)`); return bool; on error debug and false.
- `read_cache_file`: `.gz` → gzip decompress then UTF-8 parse; otherwise `read_json`. Unreadable → None.
- `write_cache_file`: `.gz` → gzip compress of `dump(v)` (must be readable by Python gzip + json.load);
  otherwise plain. Atomic, mkdir parents, bool.
- gzip API: `std.compress.gzip.compress([u8]) -> Vec<u8>`, `std.compress.gzip.decompress([u8], max_out) -> Vec<u8> fails { ... }`.
- `cache_fresh(ctx, path, ttl)`: exists and `now - mtime < ttl` (seconds; `stat.modified.ns` is epoch ns).
- `cache_files(ctx, d)`: entry names ending `.json` or `.json.gz` from `std.sys.Fs.list(d)`; missing dir → [].
- `prune_dir(ctx, d, cutoff_secs)`: delete files with mtime < cutoff; return count.
- `enforce_quota(ctx, d, max_bytes)`: sort by mtime ascending, delete oldest until total ≤ max_bytes, debug message.
- `maybe_prune(ctx)`: PRUNE_EVERY gate via `ctx.prune_mark` mtime (missing = 0), prune search (now-2*SEARCH_TTL),
  fetch (now-2*FETCH_TTL), browse (now-2*BROWSE_TTL), `enforce_quota(ctx.fetch_cache, ctx.cache_max_bytes)`,
  write `str(int(now))` to prune_mark atomically; any error → 0. Return removed count.
- `search_cache_path(ctx,q,n,engine,extra)`: if `extra` is a non-empty object → md5 of
  `dump_sorted([engine, n, q, extra])`; else md5 of `"engine|n|q"`; return `join(ctx.search_cache, key+".json")`.
  (Check `json.dumps(..., sort_keys=True, ensure_ascii=False)` semantics: our `dump_sorted` is compact with
  `", "`/`": "` separators; verify against Python.)
- `fetch_opts(selector,raw,remote,links)`: object with keys in Python insertion order:
  selector (Str or Null), raw, remote, links.
- `fetch_key(url,opts)`: md5 of `dump_sorted([url, opts, "v11"])`.
- `cache_paths(ctx,url,opts)`: `(base+".json.gz", base+".json")`, base = join(ctx.fetch_cache, fetch_key).
- `cache_get(ctx,url,opts,allow_expired)`: try gz then js; skip missing; skip expired unless allow_expired;
  return obj if it is an object whose `text` is a non-empty (non-whitespace) string.
- `cache_put(ctx,url,opts,res)`: skip when no/empty text (`.trim().len()==0`), `stale` true, engine ends
  with `"error"`, or `info.needs_browser` / `info.challenge` / `info.error` truthy. Write gz, remove legacy js
  if present, `enforce_quota(ctx.fetch_cache, ctx.cache_max_bytes)`.
- `touch_cache`: Python `os.utime(p, None)`. Implement as: for gz then js, if exists, read raw bytes and
  `write_atomic` them back unchanged (bumps mtime), return true.
- `cache_stats(ctx)`: object `{search, fetch, browse}`; per dir stats keys in exact order:
  files, bytes, fresh, expired, empty, oldest_age_s, newest_age_s. Ages are ints (u64) or Null; empty counts
  `[]`, unreadable, or an object with no truthy `text`.
- `cache_clear(ctx, which, expired_only)`: keys in order search, fetch, browse, providers; counts; providers:
  without expired → remove provider_cache file (1 if removed); with expired → keep entries with `until` > now
  (objects), rewrite if count changed, count removed.

Testing: write `cache_tests.blood` translating the Python cache tests you can express offline:
gzip round-trip + legacy plain JSON read, cache_get/put skip rules, fetch key ignores max_chars,
search cache path determinism (compare the md5 hex with Python-computed values; you may compute expected
constants with `/root/.freehand/tools/.venv/bin/python`), quota enforcement, stats/clear, maybe_prune gate,
touch_cache. Use `bloodweb.core.ctx_with_cache(tmp)` where `tmp` is a real temporary dir. Tests can
`provide { std.sys.Host }` to get real Clock/Fs/Env/Stdio; inspect `blood show std.r#test.TempDir` for a temp dir.
For the expiry test, `ttl = 0` makes a just-written file not fresh (age >= 0); if you need an old mtime,
`std.os.utimens` exists (`blood map --sig '*utimens*'`) under `std.os.Libc` if a root test may provide it.

Acceptance: `blood check` clean, `blood test` green for all your tests, commit on branch `agent/foundation`.
Report: files, test counts, deviations/TODOs.
