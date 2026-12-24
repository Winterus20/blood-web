# Blood port of web.py — orchestration contract

Mission: reimplement `/root/.freehand/tools/web.py` (v11, 2481 lines, 92 offline tests) in Blood, in this repo,
with byte-for-byte compatible CLI behaviour and JSON/text output on the reference test corpus and fixtures.

Reference copies: `reference/web.py`, `reference/test_web.py`, `reference/README.md`, `reference/CHANGELOG.md`.
The Python module is the oracle. When in doubt, read the Python source line and port that behaviour exactly.

## Repository / ownership

Each subagent works in its own git worktree and branch. **Only edit files you own.** Shared files:
`package.blood`, `docs/*`, `json.blood`, `core.blood`, `transport.blood`, `main.blood`, `reference/*` are owned
by the orchestrator. If you believe a shared file must change, write a precise note in `NOTES_<agent>.md` and
work around it; do not edit it unless your task file explicitly allows it.

Package name: `bloodweb`, entry `bloodweb.main`. Namespaces are per-file (`namespace bloodweb.<module>`).
There are no imports: refer to other modules with full paths (`bloodweb.json.JVal`), and to the standard
library as `std.text.lower`, `std.sys.Fs.read_text`, etc.

Dependencies already in `package.blood` and locked: `http` (caps Clock/Fs/Net/Process/Random/Scheduler +
grants to schedule/tls/tls.io), `regex`, `pdf`. Do not edit the manifest.

## Shared APIs (already implemented in main branch)

### `bloodweb.json` (ordered JSON value, Python-compatible dumping)
```blood
@derive(Copy, Eq) pub enum JKind { Null, Bool, U64, I64, F64, Str, Arr, Obj }
pub struct JField { pub key: str, pub val: JVal }
pub struct JVal { pub kind: JKind = .Null, pub b: bool, pub u: u64, pub i: i64, pub f: f64,
                  pub s: str, pub arr: Vec<JVal>, pub obj: Vec<JField> }
pub fn null() -> JVal; pub fn boolv(bool); pub fn u64v(u64); pub fn i64v(i64); pub fn f64v(f64);
pub fn strv(move s: str); pub fn arr() -> JVal; pub fn arrv(move xs: Vec<JVal>);
pub fn obj() -> JVal; pub fn objv(move xs: Vec<JField>)
pub fn arr_push(mut a: JVal, move v: JVal)
pub fn obj_push(mut o: JVal, key: str, move v: JVal)      // appends (keeps Python insertion order)
pub fn obj_set(mut o: JVal, key: str, move v: JVal)       // update in place or append
pub fn obj_del(mut o: JVal, key: str)
pub fn get(v: JVal, key: str) -> Option<JVal>
pub fn get_str(v, key) -> Option<str>; get_u64; get_i64; get_f64; get_bool; get_arr(v,key)->Vec<JVal>
pub fn as_str/as_u64/as_i64/as_f64/as_bool/as_text(v: JVal) -> Option<...>/str
pub fn str_or(v,key,fallback) -> str; u64_or; bool_or; has(v,key); len(v); at(v,i); is_null(v)
pub fn parse(s: str) -> JVal fails { std.json.Bad }        // preserves object order
pub fn parse_or_null(s: str) -> JVal
pub fn dump(v: JVal) -> str            // Python json.dumps(v, ensure_ascii=False), compact with ", "/": "
pub fn dump_indent(v: JVal, indent: u64) -> str   // Python json.dumps(v, ensure_ascii=False, indent=N)
pub fn dump_sorted(v: JVal) -> str     // same but objects key-sorted (Python sort_keys=True)
pub fn py_float_repr(x: f64) -> str    // Python repr(float)
```
Order matters: build result objects with `obj_push`/`obj_set` in the same order the Python code inserts its
dict keys. Optional keys are omitted exactly like Python (`if cond: d['k'] = ...`). `None` is `JVal.Null`
(use for `oldest_age_s` etc.).

### `bloodweb.core`
Constants mirroring web.py (VERSION v11, UA, TINY_*, TRAFILATURA_MIN_CHARS, REMOTE_MIN_CHARS,
DEFAULT_MAX_CHARS, DEFAULT_LINKS_LIMIT, MAX_WORKERS, MAX_WORKERS_CAP, SEARCH_MAX_N, ROBOTS_TIMEOUT,
DEFAULT_SEARCH_DEADLINE=60.0, DEFAULT_FETCH_DEADLINE=90.0, CHALLENGE_MAX_HTML/TEXT, SEARCH_TTL, FETCH_TTL,
BROWSE_TTL, PERMANENT_COOLDOWN, PRUNE_EVERY, PROVIDER_BACKOFF, HARD_BLOCK_STATUSES, DEFINITIVE_STATUSES,
CHALLENGE_WORDS, CHALLENGE_HTML_MARKERS), `default_headers() -> Vec<(str,str)>` (same order as HDRS),
`Ctx`, `ctx_with_cache(root)`, `ctx_from_env()`, `debug(ctx,msg)`, `now_secs()`, `now_ms()`, `char_len`,
`truncate_chars(s,n)` (Python `s[:n]`), `strip_html`, `collapse_ws`, `clip(t,n)` (`_clip`),
`fold_text`, `is_challenge`, `status_in`, `status_in3`, `in_challenge_markers`, `md5_hex(s)`.

`Ctx` carries cache paths (`search_cache`, `fetch_cache`, `browse_cache`, `provider_cache`, `prune_mark`),
`debug`, `max_bytes`, `cache_max_bytes`, `http_timeout`, `cffi_timeout`, `api_timeout`, `remote_timeout`.
Build test ctx with `bloodweb.core.ctx_with_cache(tmp_path)`. Functions that print debug need
`needs { std.sys.Stdio }`, file access needs `std.sys.Fs`, wall time needs `std.sys.Clock`.

### `bloodweb.transport` (service seam for all network I/O)
```blood
pub struct HttpRequest { method, url, headers: Vec<(str,str)>, body: Vec<u8>, timeout_ms, max_bytes,
                         allow_private, follow_redirects, charset_hint }
pub struct HttpResponse { status: u64, headers, body: Vec<u8>, final_url, size_capped,
                          charset_hint, error: Option<str> }   // status 0 + error = network failure
pub shareable service Transport { fn request(req: HttpRequest) -> HttpResponse; }
pub fn header_get(resp, name) -> Option<str>   // case-insensitive
```
Production code requires `needs { bloodweb.transport.Transport, ... }`. Tests provide a local fake layer
(`layer FakeNet: bloodweb.transport.Transport { ... }`) inside the test file and configure canned responses.
`Transport.Live` over `pkg/http` is implemented later in the fetch phase. Never call `http.Client` directly
from providers/search/fetch modules; always go through `Transport`.

### `bloodweb.cache` (stubs present now; foundation agent replaces)
Signatures are in `cache.blood` — search/fetch code must use them as written:
`read_json(ctx,path)`, `write_json(ctx,path,v)`, `read_cache_file`, `write_cache_file`, `cache_fresh(ctx,path,ttl)`,
`cache_files`, `prune_dir(ctx,d,cutoff_secs)`, `enforce_quota`, `maybe_prune(ctx)`,
`search_cache_path(ctx,q,n,engine,extra)`, `fetch_opts(selector,raw,remote,links)`, `fetch_key(url,opts)`,
`cache_paths(ctx,url,opts)`, `cache_get(ctx,url,opts,allow_expired)`, `cache_put(ctx,url,opts,res)`,
`touch_cache`, `cache_stats(ctx)`, `cache_clear(ctx,which,expired_only)`.

## Blood rules that repeatedly matter

- No `let mut` (`let` locals are mutable until borrowed). Params are read borrows unless `mut`/`move`;
  repeat `mut`/`move` at call sites (dot receivers are automatic). To store a borrowed `str`/`Vec` in a
  struct/result use `.clone()` (parameter `s: str` → `s.clone()`), or declare the param `move s: str`.
- Struct fields are private by default (`pub` to expose across namespaces). Enum variants like `.Ok(x)`.
- `needs { S }` must list every host service used in the body (transitively). Tests are roots: they may
  `provide { std.sys.Host }` (real clock/fs/env/stdio) or individual layers (`std.sys.Clock.Fixed`,
  `std.sys.Env.Fixed(...)`, `std.sys.MemFs`). To test real files reliably use `std.r#test.TempDir` with
  `provide { std.sys.Host }`; inspect `blood show std.r#test.TempDir` first.
- Failures: `fails { E }` must name every `fail`/`?` error. `?? fallback` handles one error/None, `try { x? } catch { E { .. } => v }`.
- `std.sys.Fs` is a service: `std.sys.Fs.read_text(path)?`, `.write_atomic(path, bytes)?`, `.stat(path)?.modified.ns`
  (i64 epoch ns), `.list(dir)` → DirEntry with `.name`, `.make_dir_all(path)?`, `.remove(path)?`,
  `.exists(path) ?? false`. `std.time.wall_ns()` needs Clock. `std.sys.Env.var_non_empty(name) -> Option<str>`.
- `JVal` mutation: `obj_push(mut o, key, move val)`; `o.obj[i].val = v` works.
- Compile/test with `blood check` and `blood test` (run them repeatedly; the store is incremental).
- `blood test` exits 2 when zero tests match; name tests reasonably.

## Definition of done for a module
1. `blood check` clean and `blood test` passes in your worktree.
2. Behaviour matches the Python reference for every part of your task file (including edge cases and key order).
3. Tests cover the Python tests relevant to your module plus edge cases.
4. Commit your work on your branch (`git add -A && git commit -m "..."`) and report in the final summary:
   files changed, test results, deliberate deviations, TODOs.

Do not ask questions; decide and document. Do not edit files you do not own.
