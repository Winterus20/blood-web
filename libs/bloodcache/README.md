# bloodcache

`bloodcache` is a small file-backed JSON cache library for Blood: TTL entries
keyed by stable MD5 hashes, optional gzip compression, atomic writes,
oldest-first quota eviction, age-based pruning, directory statistics and
low-level path helpers for applications that keep a custom key/path policy.
It is a pure-Blood package with a single dependency (`bloodjson`) and no
application context, environment variables or network access.

- **Package name:** `bloodcache` (version `0.1.0`)
- **Public namespace:** `bloodcache`
- **Example namespace:** `bloodcache.examples`
- **Dependency:** `bloodjson` (`bloodjson.JVal` payloads)
- **Services:** `std.sys.Fs`, `std.sys.Clock` where declared by `needs`

## Features

- **Key API.** `put`, `get`, `remove`, `touch`, `list`, `stats`, `prune`,
  `enforce_quota` and `clear` operate on a `CacheConfig` directory. Keys are
  hashed with MD5 to a lowercase 32-character hex filename, suffixed `.json`
  or `.json.gz` according to `CacheConfig.compress`.
- **TTL by mtime.** Freshness is determined solely from the file modification
  time against `CacheConfig.ttl_secs` (or the `ttl_secs` argument of low-level
  helpers). `get(cfg, key, true)` can read an expired entry explicitly.
- **Optional gzip.** `write_entry` / `read_entry` select gzip by the path's
  `.gz` suffix; `put`/`get` follow `CacheConfig.compress`. Entries written as
  plain JSON remain readable through the low-level plain helpers.
- **Atomic writes and parent creation.** All writes use
  `std.sys.Fs.write_atomic`; missing parent directories are created before
  writing.
- **Quota eviction.** `enforce_quota` / `enforce_dir_quota` remove the oldest
  entries (by modification time, ascending) until the directory size fits
  `max_bytes`. `max_bytes == 0` means unlimited.
- **Prune and clear.** `prune` removes entries older than `ttl_secs`;
  `prune_dir` removes entries older than an absolute epoch cutoff;
  `remove_dir_entries` can remove all entries or only expired ones; `clear`
  removes every cache entry file and returns the count.
- **Statistics.** `stats` / `dir_stats` report files, bytes, fresh vs expired
  counts, empty-payload count, and the oldest/newest entry age in whole
  seconds (`Option<u64>`, `None` for an empty directory). An entry counts as
  empty when its payload is `null`, an empty array, or an object whose `text`
  field is missing or whitespace-only (malformed/unreadable entries also count
  as empty).
- **Adapter helpers.** `read_json`, `write_json`, `read_entry`, `write_entry`,
  `is_fresh`, `list_entry_names`, `prune_dir`, `enforce_dir_quota`,
  `dir_stats` and `remove_dir_entries` let applications keep their own key and
  path policy while reusing the storage, gzip, quota, prune and stats logic.

## Limits and behavior notes

- **MD5 is used for filenames, not security.** `md5_hex` and `key_path` match
  the legacy cache naming convention; collisions are theoretically possible
  and should not be used to protect untrusted or adversarial keys. For a
  security-sensitive use case, use separate directories or a stronger key
  encoding.
- **No locking or cross-process coordination.** Concurrent writers to the
  same path race; whichever atomic rename finishes last wins. `touch` rewrites
  the current bytes atomically to refresh the mtime.
- **Filesystem clock semantics.** TTL and ages use the wall clock and file
  mtime; a future mtime is treated as fresh. Age values in `CacheStats` are
  truncated toward zero and never negative.
- **Entry naming.** `list_entry_names` considers only names ending in `.json`
  or `.json.gz`; other files are ignored by list/prune/quota/clear operations.
  `clear(cfg)` removes only those entry files, leaving unrelated files alone.
- **Gzip size bound.** `read_entry` caps decompressed gzip output at 64 MiB
  (`64 * 1024 * 1024` bytes); larger or corrupt streams return `None`.
- **Empty and invalid inputs.** An empty directory string is a no-op for every
  operation (`None`, `false`, `0`, empty `Vec` or zeroed `CacheStats`). An
  empty key is rejected by `put`/`get`/`remove`/`touch`. Missing, unreadable,
  malformed and non-JSON files return `None`.
- **Cleanup.** The library never removes the cache root directory itself and
  never stores extra metadata files in it.

## Installation and use

### Consuming the package from this monorepo

Add the library to another Blood project with a pinned tag and package path:

```sh
blood pkg add github:Winterus20/blood-web@v0.1.0 --path libs/bloodcache
```

The upstream repository is `github:Winterus20/blood-web`; replace the owner for your own fork. Keep the tag or revision pinned for reproducible builds.

`bloodcache` depends only on the sibling workspace package `bloodjson`:

```blood
Package {
    name: "bloodcache"
    version: "0.1.0"
    entry: "bloodcache.cache"
    deps: [
        Dep { name: "bloodjson" }
    ]
}
```

### Using the library inside this repository

`libs/bloodcache` is already a member of the root `workspace.blood`. A package
inside this workspace declares the dependency by name and calls the namespace
directly:

```blood
Package {
    name: "my-app"
    entry: "myapp.main"
    deps: [
        Dep { name: "bloodcache", caps: [.Clock, .Fs] }
        Dep { name: "bloodjson" }
    ]
}
```

```blood
let cfg = bloodcache.CacheConfig { dir: "/tmp/example-cache", ttl_secs: 3600u64, compress: true }
if bloodcache.put(cfg, "page:index", bloodjson.strv("cached")) {
    let value = bloodcache.get(cfg, "page:index", false)
    let _ = bloodcache.enforce_quota(cfg)
}
```

A binary needs `std.sys.Host` (provided automatically through `main`) or an
explicit `provide { std.sys.Fs, std.sys.Clock }`. Tests can provide
`std.sys.Host` and create temporary directories with `std.r#test.TempDir`.

## Usage example

The compiled example lives at
[`examples/cache_example.blood`](examples/cache_example.blood) (namespace
`bloodcache.examples`) and runs as part of the package test suite:

```blood
namespace bloodcache.examples

priv fn payload(move text: str) -> bloodjson.JVal {
    let o = bloodjson.obj()
    bloodjson.obj_push(mut o, "text", bloodjson.strv(text))
    o
}

/// Build a cache configuration for the given directory.
pub fn config(dir: str, compress: bool) -> bloodcache.CacheConfig {
    bloodcache.CacheConfig {
        dir: dir.clone(),
        ttl_secs: 3600u64,
        max_bytes: 0u64,
        compress: compress,
    }
}

test "cache example: key API and low-level helpers" {
    provide { std.sys.Host } {
        let tmp = std.r#test.TempDir.with_prefix("bc_example_")?
        let dir = std.r#test.TempDir.keep(tmp)
        let cfg = config(dir.clone(), true)
        let path = bloodcache.key_path(cfg, "greeting")
        assert path.ends_with(".json.gz")

        assert bloodcache.put(cfg, "greeting", payload("hello"))
        let got = bloodcache.get(cfg, "greeting", false) ?? bloodjson.null()
        assert bloodjson.str_or(got, "text", "") == "hello"
        assert bloodcache.list(cfg).len() == 1u64

        let st = bloodcache.stats(cfg)
        assert st.files == 1u64
        assert st.bytes > 0u64
        assert st.fresh == 1u64
        assert st.expired == 0u64
        assert st.empty == 0u64
        assert st.oldest_age_s.is_some()
        assert st.newest_age_s.is_some()

        assert bloodcache.touch(cfg, "greeting")
        assert bloodcache.enforce_quota(cfg) == 0u64
        assert bloodcache.prune(cfg) == 0u64

        assert bloodcache.put(cfg, "gone", payload("temporary"))
        assert bloodcache.remove(cfg, "gone")
        assert bloodcache.get(cfg, "gone", true).is_none()

        // Low-level helpers work with adapter-defined paths as well.
        let plain_path = std.path.join(dir.clone(), "manual.json")
        assert bloodcache.write_json(plain_path.clone(), payload("manual"))
        assert bloodcache.read_entry(plain_path.clone()).is_some()
        assert bloodcache.read_json(plain_path.clone()).is_some()
        assert bloodcache.is_fresh(plain_path, 3600u64)
        assert bloodcache.list_entry_names(dir.clone()).len() == 2u64
        assert bloodcache.dir_stats(dir.clone(), 3600u64).files == 2u64
        assert bloodcache.remove_dir_entries(dir.clone(), false, 3600u64) == 2u64

        assert bloodcache.put(cfg, "last", payload("clear me"))
        assert bloodcache.clear(cfg) == 1u64
        assert bloodcache.list(cfg).len() == 0u64
        std.sys.Fs.remove_tree(dir)?
    }
}
```

## API reference

All items are declared in namespace `bloodcache`. `CacheConfig` and
`CacheStats` are plain structs with defaulted fields that derive `Eq` and
`Show`. Functions marked with `needs` require the listed services; functions
without `needs` are pure.

### Configuration and result structs

```blood
pub struct CacheConfig {
    pub dir: str = "",
    pub ttl_secs: u64 = 3600u64,
    pub max_bytes: u64 = 0u64,
    pub compress: bool = false,
}

pub struct CacheStats {
    pub files: u64 = 0u64,
    pub bytes: u64 = 0u64,
    pub fresh: u64 = 0u64,
    pub expired: u64 = 0u64,
    pub empty: u64 = 0u64,
    pub oldest_age_s: Option<u64> = Option.None,
    pub newest_age_s: Option<u64> = Option.None,
}
```

| Field | Description |
|---|---|
| `CacheConfig.dir` | Cache directory. Empty disables all directory operations. |
| `CacheConfig.ttl_secs` | Freshness lifetime in seconds; default 3600. |
| `CacheConfig.max_bytes` | Quota ceiling in bytes for `enforce_quota`; `0` means unlimited. |
| `CacheConfig.compress` | When true, key paths use `.json.gz` and `put`/`get` store/read gzip. |
| `CacheStats.files` | Number of entry files successfully inspected. |
| `CacheStats.bytes` | Sum of entry file sizes in bytes. |
| `CacheStats.fresh` | Entries whose whole-second age is `< ttl_secs`. |
| `CacheStats.expired` | Entries whose whole-second age is `>= ttl_secs`. |
| `CacheStats.empty` | Entries matching the empty-payload heuristic (including unreadable/malformed entries). |
| `CacheStats.oldest_age_s` | Maximum age in seconds, or `None` when there are no entries. |
| `CacheStats.newest_age_s` | Minimum age in seconds, or `None` when there are no entries. |

### Key helpers and key API

| Signature | `needs` | Behavior |
|---|---|---|
| `pub fn md5_hex(s: str) -> str` | — | Lowercase 32-character MD5 hex digest of the UTF-8 bytes of `s`. |
| `pub fn key_path(cfg: CacheConfig, key: str) -> str` | — | `std.path.join(cfg.dir, "<md5_hex(key)>.json")`, or `.json.gz` when `cfg.compress`. |
| `pub fn get(cfg: CacheConfig, key: str, allow_expired: bool) -> Option<bloodjson.JVal>` | `std.sys.Fs`, `std.sys.Clock` | Read the entry for `key`. Pass `allow_expired = false` for fresh-only reads matching the documented default; `true` also returns expired entries. Empty dir/key or missing/invalid entry returns `None`. |
| `pub fn put(cfg: CacheConfig, key: str, move value: bloodjson.JVal) -> bool` | `std.sys.Fs` | Atomically write `value` at `key_path(cfg, key)`, creating parent directories and gzip-compressing when `cfg.compress`. Empty dir/key returns `false`. Quota is enforced by an explicit `enforce_quota(cfg)` call. |
| `pub fn remove(cfg: CacheConfig, key: str) -> bool` | `std.sys.Fs` | Remove the entry file for `key`; `true` only when a file was removed. |
| `pub fn touch(cfg: CacheConfig, key: str) -> bool` | `std.sys.Fs` | Rewrite the entry's existing bytes atomically to refresh its mtime; `false` when missing/unreadable. |
| `pub fn list(cfg: CacheConfig) -> Vec<str>` | `std.sys.Fs` | Entry file names in `cfg.dir` (`.json` and `.json.gz` only). |
| `pub fn stats(cfg: CacheConfig) -> CacheStats` | `std.sys.Fs`, `std.sys.Clock` | `dir_stats(cfg.dir, cfg.ttl_secs)`. |
| `pub fn prune(cfg: CacheConfig) -> u64` | `std.sys.Fs`, `std.sys.Clock` | Remove entries whose mtime is older than `now - cfg.ttl_secs`; returns the removed count. |
| `pub fn enforce_quota(cfg: CacheConfig) -> u64` | `std.sys.Fs` | `enforce_dir_quota(cfg.dir, cfg.max_bytes)`; returns the evicted count. |
| `pub fn clear(cfg: CacheConfig) -> u64` | `std.sys.Fs` | Remove every entry file in `cfg.dir`; returns the removed count. |

### Low-level path helpers

| Signature | `needs` | Behavior |
|---|---|---|
| `pub fn read_json(path: str) -> Option<bloodjson.JVal>` | `std.sys.Fs` | Read and parse a plain JSON file. Missing, empty, unreadable, malformed or non-JSON inputs return `None`. |
| `pub fn write_json(path: str, move v: bloodjson.JVal) -> bool` | `std.sys.Fs` | Create the parent directory and atomically write compact JSON. Empty path or I/O failure returns `false`. |
| `pub fn read_entry(path: str) -> Option<bloodjson.JVal>` | `std.sys.Fs` | Read a cache entry. Paths ending in `.gz` are gunzipped (64 MiB output cap) before decoding UTF-8 and JSON; other paths use `read_json`. Failure/corrupt data returns `None`. |
| `pub fn write_entry(path: str, move v: bloodjson.JVal) -> bool` | `std.sys.Fs` | Atomically write an entry, gzip-compressing when `path` ends in `.gz`. Creates parent directories. |
| `pub fn is_fresh(path: str, ttl_secs: u64) -> bool` | `std.sys.Fs`, `std.sys.Clock` | `true` when the file exists and `(now - mtime) < ttl_secs`; a future mtime is fresh; missing path returns `false`. |
| `pub fn list_entry_names(dir: str) -> Vec<str>` | `std.sys.Fs` | Names in `dir` ending in `.json` or `.json.gz`; missing/unreadable directory yields an empty vector. |
| `pub fn prune_dir(dir: str, cutoff_secs: f64) -> u64` | `std.sys.Fs` | Remove entry files whose mtime in nanoseconds is `< cutoff_secs * 1e9` (absolute epoch seconds, fractional allowed). |
| `pub fn enforce_dir_quota(dir: str, max_bytes: u64) -> u64` | `std.sys.Fs` | Remove oldest-mtime entries (ties in stable order) until total entry bytes are `<= max_bytes`. `max_bytes == 0` removes nothing. |
| `pub fn dir_stats(dir: str, ttl_secs: u64) -> CacheStats` | `std.sys.Fs`, `std.sys.Clock` | Compute the statistics described above for the entry files in `dir`. |
| `pub fn remove_dir_entries(dir: str, expired_only: bool, ttl_secs: u64) -> u64` | `std.sys.Fs`, `std.sys.Clock` | Remove all entry files, or only entries with age `>= ttl_secs` when `expired_only` is true; returns the removed count. |

### Internal helpers

Private helpers (not exported) are `hex_digit`, `is_empty_payload`,
`max_u64` and `min_u64`. They implement hex formatting, the empty-payload
heuristic and age min/max reduction.

## Running tests

From the repository root:

```sh
blood check
blood test libs/bloodcache
blood test
```

Package tests live in [`cache_tests.blood`](cache_tests.blood) plus the
compiled example in [`examples/cache_example.blood`](examples/cache_example.blood).
They are deterministic and offline, creating and cleaning up temporary
directories while covering plain/gzip round-trips, TTL and `allow_expired`,
remove/touch, listing, stats and empty-payload heuristic, prune and cutoff
pruning, oldest-first quota eviction, clear, low-level helpers, corrupt input
and empty/invalid configurations.

## License

MIT — see [LICENSE](../../LICENSE).
