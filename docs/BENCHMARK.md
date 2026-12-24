# Python web.py vs Blood port — side-by-side benchmark

Measured on 2026-12-24 on the same machine: the native `bloodweb` release
binary against the Python `web.py` v11 oracle in a virtual environment. Both
sides used the same environment and arguments with isolated caches
(`BLOODWEB_CACHE_DIR` on the Blood side and a temporary directory with a copy
of `web.py` on the Python side). Times are wall clock: medians of 5 fixture
fetches, 7 startup runs and 2 real-network runs. Fixtures are served by the
local `ThreadingHTTPServer` in `harness/server.py`; all fixture fetches used
`--no-cache --no-remote --max-chars 200 --json`.

## Performance

| Work | Python | Blood | Ratio |
|---|---:|---:|---:|
| `doctor --json` (offline) | 108.7 ms | 1.2 ms | ~90x |
| `cache stats --json` | 72.9 ms | 1.5 ms | ~49x |
| `search --engine brave` (no key, startup + dispatch) | 79.5 ms | 1.0 ms | ~80x |
| fixture `/article` non-raw | 388.1 ms | 3.7 ms | ~105x |
| fixture `/article` raw | 263.4 ms | 2.9 ms | ~91x |
| fixture `/small` | 376.2 ms | 3.7 ms | ~102x |
| fixture `/links --links` | 361.3 ms | 2.9 ms | ~125x |
| fixture `/json` | 196.0 ms | 2.5 ms | ~78x |
| fixture `/pdf` | 251.1 ms | 3.2 ms | ~78x |
| fixture `/binary` | 189.7 ms | 1.9 ms | ~100x |
| fixture `/404` | 197.4 ms | 2.4 ms | ~82x |
| batch of 4 fixture URLs (`--workers 4`) | 429.6 ms | 5.8 ms | ~74x |
| real network `example.com` | 433.6 ms | 27.4 ms | ~16x |
| real network Wikipedia `--raw` (1 MB HTML) | 2089.4 ms | 1355.3 ms | ~1.5x |
| real network Wikipedia non-raw | 3028.0 ms | 2045.2 ms | ~1.5x |
| real network docs.python.org non-raw | 791.1 ms | 229.6 ms | ~3.4x |
| Brave live search (cold, network) | 805.0 ms | 740.9 ms | ~1.1x |
| Brave search (warm cache) | 77.8 ms | 1.21 ms | ~64x |

The gap is large for short local jobs because Python pays interpreter startup
and imports httpx/bs4/trafilatura/lxml on every command (~75–390 ms), while
the Blood binary starts directly (~1–4 ms). For longer, network-bound work
the difference approaches network latency.

### Memory (max RSS, `/usr/bin/time -f %M`)

| Work | Python | Blood |
|---|---:|---:|
| Wikipedia non-raw | 102,156 KB (~100 MB) | 69,740 KB (~68 MB) |
| fixture `/article` non-raw | 52,812 KB (~52 MB) | 5,632 KB (~5.5 MB) |

### Output parity (same runs)

- 8 fixture fetches plus batch: exit code and normalized JSON are identical
  (only `attempts[].ms` masked).
- Real network: `example.com` title/meta/text/chars identical; Wikipedia
  `--raw` 87,089 characters identical; Wikipedia non-raw 79,634 (Python) vs
  87,360 (Blood); docs.python.org 17,122 vs 17,246 characters.
- Brave search: stdout 856 bytes **byte-equal**, cache file 813 bytes
  **byte-equal** (same md5 name).
- Differential harness: **40/40** cases identical.

## Feature comparison

| Capability | Python | Blood | Status |
|---|---|---|---|
| CLI commands/flags/exit codes | search/fetch/doctor/cache/render | same | equivalent (argparse wording differs) |
| Search providers | 7 APIs + ddgs + searxng + ddg-http + bing | 7 APIs + searxng + ddg-http + bing | **no ddgs** (reported "not installed" in Blood) |
| Search cache, RRF, breaker/backoff, site filter, deadline | yes | yes | exact |
| Fetch chain | httpx → curl_cffi → Firecrawl/Tavily/Exa → stale → needs_browser | same stages/labels | equivalent; no cffi TLS impersonation |
| Content types | HTML/PDF/JSON/plain/XML/binary | same | exact |
| Extraction | bs4 + markdownify + trafilatura | own HTML engine + heuristic readability | raw and fixtures exact; approximate on complex non-raw pages |
| Selector / links / link limit | yes | yes | exact |
| Cache | gzip + legacy JSON, TTL, prune, quota, stats, clear | same file/key format | exact |
| Safety | SSRF/DNS, robots.txt, allow-private | same + Python 3.12 robotparser semantics | exact |
| doctor | Python version + pip packages | "blood" + Blood capabilities (`ddgs:false`) | runtime/deps difference documented; provider/cache fields exact |
| JSON | Python `json` | same dump/indent/sort, NaN/Inf, duplicate keys | integers beyond 64-bit fall back to f64 |
| Batch parallelism | thread pool / asyncio | sequential; `--async` delegates to `run_batch` | result/order/cache same, wall-clock differs |
| Tests | 92 reference tests (0.55 s, 1 failure in this environment) | 445 ported tests after the split (6–10 s, all passing) + 40/40 harness; package-focused tests are being added alongside each library README | Blood coverage is broader |

## Notes

- The benchmark driver used the harness fixture server and was not committed.
- With `--workers 4`, Blood runs the batch sequentially; local fixtures are so
  fast that Blood is still ~74x faster than Python. On slow/remote servers,
  Python's four parallel workers can have an advantage.
- Cold Brave calls can hit rate limits (429); the table uses the first
  successful calls.
- RSS was measured with `/usr/bin/time` in a single run; Linux page cache and
  network conditions can vary.
- `render` delegates to an external `browser_use.py` script (default
  interpreter `python3`, overridable with `BLOODWEB_BROWSER_USE_SCRIPT` /
  `BLOODWEB_BROWSER_USE`); rendering was not part of these benchmark runs.
