# NOTES_diff — differential harness (Python oracle vs Blood CLI)

## Scope

Owned files: `harness/` (new) and this note.  No other repository files were
modified.

The harness is a black-box differential test runner for the Python oracle
(`reference/web.py`) and, later, the Blood CLI.  It is stdlib-only and offline:
the only sockets opened are to a local `127.0.0.1` fixture server spawned per
case.  It does not import `reference/web.py`; it executes it as a subprocess in
an isolated temp directory (the copy makes web.py's `HERE/.cache` per-run).

## Components

### `harness/server.py`

Deterministic `ThreadingHTTPServer` bound to port 0 (ephemeral).  Startup prints
one JSON line `{"host","port","log","robots_mode"}` and every request is
appended to a JSONL log with `method`, `path`, selected headers
(`user-agent`, `accept`, `accept-language`, `if-none-match`,
`if-modified-since`, `content-type`) and `body`.

Routes:

- `/article` — long HTML for trafilatura (h1/p, author/date/sitename/lang meta,
  JSON-LD, nav/footer chrome).
- `/small` — short HTML that falls through to the bs4/markdownify fallback.
- `/raw` — chrome page with nav/header/footer/script/button.
- `/selector` — `.content` exists; `.missing` intentionally does **not** exist
  (test selector hit and selector-missing fallback).
- `/links` — relative, absolute, fragment, javascript, mailto, duplicate and
  `../up` links.
- `/json` — compact/unsorted `application/json` (web.py pretty-prints it).
- `/text` — `text/plain`; `/xml` — `application/xml`.
- `/binary` — `application/octet-stream`.
- `/pdf` — hand-written minimal PDF whose text extraction via pypdf is ~487
  chars (above `TINY_CHARS`), so the PDF path is a successful fetch.
- `/redirect` — 302 to `/article`.
- `/notfound` — 404 with **empty** body (so `_result_ok` is false and the
  definitive 404 path exits 2; a non-empty short text/plain 404 would be
  reported `ok:true` by the oracle because `_result_ok` does not check status).
- `/forbidden` (403), `/rate` (429), `/unavailable` (503).
- `/challenge` — small Cloudflare-like "Just a moment / Checking your browser"
  page and `/empty`.
- `/robots.txt` — normal mode: `User-agent: *`, `Disallow: /private` **before**
  `Allow: /` (Python 3.12 `urllib.robotparser` returns the first matching rule);
  `--robots-mode forbid` returns HTTP 403 for robots.txt.
- `/private` — plain 200 page used with robots disallow/allow tests.
- `/etag` — ETag `"abc123"` + Last-Modified; honours `If-None-Match` /
  `If-Modified-Since` with 304.
- `/slow` — 100 ms delay route (available, not used in default cases).
- `/flaky` + `/control?flaky=block` — two-phase server state for the stale-cache
  test.  `/control` requests are filtered out of request-log comparisons.

### `harness/run_diff.py`

Modes:

- `--python-only` — runs every selected case through Python, compares against
  `harness/golden/<case>.json`; if a golden is missing it records it.
- `--record` — (re)records Python stdout/stderr/exit, request log and collected
  output files under `harness/golden/`.
- `--check` — compares Python vs golden and (if a Blood binary is configured)
  Blood vs Python.  Missing/non-executable `--blood-bin` / `BLOODWEB_BIN` is
  reported with a clear `NOTE`/`[SKIP]`, never treated as a crash.
- `--list`, `--case GLOB` (repeatable), `--all`, `--keep-tmp`, `--verbose`.

For each case the runner creates a temp root with `python/` and `blood/`
subdirectories.  Python runs a copy of `reference/web.py` with cwd=`python/`
so its `.cache` is isolated.  Blood runs with cwd=`blood/` and
`BLOODWEB_CACHE_DIR=<temp>/blood/cache`.  A fresh fixture server (and fresh
request log) is started per side, so multi-phase state changes never leak
between sides.

Multi-phase support: a step can set `expire_cache_after=True` (all cache files
under `.cache/` and `cache/` get an mtime 2 hours old), `control_after={...}`
(server control request), and `collect_files=[...]`.  Request logs are sliced
per step by filtering out `/control` requests.

### Golden format

`harness/golden/<case>.json` stores `base_url` plus per-step `exit_code`,
`stdout_b64`, `stderr_b64`, `request_log` (method/path/selected headers/body)
and collected `files` (`-o out.json`).  Goldens are committed.

## Cases (40)

CLI offline:
`doctor_json`, `doctor_text`, `cache_stats_json`, `cache_clear_json`,
`cache_clear_expired_json`, `search_explicit_engine_no_key`,
`unknown_flag`, `unknown_subcommand`, `missing_arg`.

Fetch local (fixture server):
`fetch_article_json`, `fetch_article_text`, `fetch_small`, `fetch_raw`,
`fetch_selector_hit`, `fetch_selector_missing`, `fetch_links`,
`fetch_max_chars`, `fetch_no_remote`, `fetch_404`, `fetch_403`, `fetch_429`,
`fetch_503`, `fetch_challenge`, `fetch_challenge_no_remote`, `fetch_redirect`,
`fetch_json`, `fetch_text`, `fetch_xml`, `fetch_binary`, `fetch_pdf`,
`fetch_robots_allowed`, `fetch_robots_denied`, `fetch_robots_403`,
`fetch_allow_private_flag`, `fetch_allow_private_error`,
`fetch_invalid_scheme`, `fetch_output_file`.

Multi-phase:
`fetch_duplicate_batch_cache` (duplicate URL dedupe: one request in step 1,
zero requests / `cached:true` in step 2),
`fetch_etag_revalidate` (step 1 200 caches ETag; cache mtime expired; step 2
conditional GET returns 304 -> `cached:true`, `revalidated:true`),
`fetch_stale_cache_fallback` (step 1 caches `/flaky`; cache expired and server
switches `/flaky` to 403; step 2 returns `stale:true` with two 403 GETs
(httpx + curl_cffi) and `needs_browser` removed).

Real network search is intentionally not tested: provider hosts are hardcoded
and cannot be redirected to fixtures.  Only the no-key explicit-engine search
(`--engine brave -n 3`) is covered; it returns `[]`, exit 2 and the Turkish
stderr hint.

## Current Python-side results

- `python -m py_compile harness/server.py harness/run_diff.py` — clean.
- `python harness/run_diff.py --python-only --all` — **40/40 pass**, repeated
  twice for determinism.
- `--check` was smoke-tested with a temporary wrapper that executes the Python
  oracle as the "Blood" binary: **40/40 parity**, so the comparison/plumbing
  path is verified.  Missing binary is reported as skipped.
- No network calls are made by the default cases.

## Normalisations / comparison decisions

1. Base URL `http://127.0.0.1:<ephemeral-port>` and its bare
   `127.0.0.1:<port>` form (e.g. trafilatura `meta.sitename`) are replaced by
   `http://127.0.0.1:PORT` / `127.0.0.1:PORT` before recording/comparing.
   Needed because the fixture server uses port 0.
2. `--json`/`--json`-like stdout is parsed and compared structurally.  Object
   key order is compared (Python insertion order is part of the contract);
   whitespace/indent formatting differences are ignored.  Non-JSON text mode is
   compared byte-for-byte after base-URL normalisation.
3. Volatile numeric keys are masked: `ms` anywhere (attempts, etc.) and
   `oldest_age_s`, `newest_age_s`, `cooldown_s`, `last_ok_age_s` (numeric
   values become `<AGE>`; `null` stays `null`).  Content fields (`text`,
   `title`, `url`, `status`, `chars`, `ok`, `cached`, `revalidated`, `stale`,
   `meta`, `links`, `info.*`, ...) are never masked.
4. `doctor` runtime/deps: JSON top-level `python` and `deps[*].version` strings
   are masked; `deps[*].installed` booleans and provider/cache reports are kept.
   Text doctor normalises `Python <ver>` and the dependency version token while
   keeping OK/YOK/installed status and everything else exact.
5. stderr: the Python venv's `urllib3` SOCKS `DependencyWarning` (path plus two
   warning lines, emitted on trafilatura/httpx import in this environment) is
   stripped.  It is third-party environment noise, not web.py output.  Remaining
   stderr (including the `sonuc yok` and `N/1 URL basarisiz` messages) is
   exact.
6. `unknown_flag`, `unknown_subcommand`, `missing_arg`: exit code only
   (argparse wording may differ between Python and Blood).  Goldens still store
   raw output for reference.
7. Request logs compare per-step `(method, path)` sequences after filtering
   `/control`.  Selected headers and bodies are stored in goldens; header
   differences from HTTP-client implementation choices are expected and are not
   currently asserted (documented separately; notable headers recorded:
   `if-none-match` for ETag revalidation, user-agent/accept/accept-language).
8. `-o FILE` content is compared with the same JSON structural + volatile mask
   normalisation; file names and presence are asserted.

## Known deviations / notes for Blood

Blood must expose the following to exercise the same cases:

- `BLOODWEB_CACHE_DIR=<dir>`: cache root for search/fetch/browse/providers
  (all cache paths under it).  The harness sets it for every Blood step.
- `WEBPY_ALLOW_PRIVATE=1` and CLI `--allow-private` (private/localhost gate
  must be checked before robots, matching Python).
- `WEBPY_*` tuning env variables read at startup like Python, and API keys read
  only from env (all cleared by harness).
- Exit codes: 0 success, 2 no results/all failed, 3 partial batch, 4 `-o`
  write failure; argparse errors exit 2.
- JSON output schema and key insertion order matching Python (indent 1 for
  doctor/cache stats? Python uses `indent=1` for search/doctor/cache stats and
  compact for fetch JSON; structural comparison ignores whitespace but key order
  is checked).
- Cache file layout under `BLOODWEB_CACHE_DIR` must allow the harness to expire
  it by mtime (harness walks `.cache/` and `cache/` recursively, setting mtime
  old).  For ETag revalidation the fetch cache entry must retain `info.etag`
  and `info.last_modified`.
- Fetch cache dedupe: duplicate URLs in one batch produce one network request
  and two result entries; a second batch is served from cache with `cached:true`
  and zero requests.
- `robots.txt` parsing should match Python 3.12 `urllib.robotparser`
  semantics (first matching rule wins; 403 robots.txt -> denied).  If Blood
  implements RFC 9309 longest-match, the fixture order was chosen to make both
  agree for `/private` vs `/article`; the `/robots.txt` 403 case is
  unambiguous.
- `fetch_404` fixture returns an empty body; Blood should mirror Python's
  `_result_ok` (empty text => failure, exit 2).  Non-empty 404 text is reported
  `ok:true` by Python and is intentionally not tested.
- `fetch_pdf` requires PDF text extraction above 350 chars (pypdf path).
- Conditional GET headers: stale cache stores `etag`/`last_modified` from the
  first response and sends `If-None-Match`/`If-Modified-Since` when cache is
  expired; a 304 refreshes cache mtime and returns the cached body with
  `revalidated:true`.  Non-definitive failures (e.g. 403/challenge/network)
  fall back to stale cache with `stale:true` and `info.stale:true`, while
  definitive statuses (400/404/410) must not.

## How to run once Blood CLI exists

```sh
PY=/root/.freehand/tools/.venv/bin/python
$PY harness/run_diff.py --check --all --blood-bin /path/to/bloodweb --verbose
# or
BLOODWEB_BIN=/path/to/bloodweb $PY harness/run_diff.py --check --all
```

Record/re-record Python goldens only when the oracle behaviour intentionally
changes:

```sh
$PY harness/run_diff.py --record --all
```

`--keep-tmp` prints the retained temp directory for debugging; otherwise temp
dirs are removed automatically.

## Orchestration update (integration)

- Added detailed structural JSON / first-diff text lines to failure output.
- `doctor` `deps[*].installed` + `deps[*].version` (and dependency status/version tokens in doctor text)
  are now masked as runtime-specific: Python reports Python packages (all 7 installed here), Blood reports
  the pure-Blood equivalents and honestly reports `ddgs` as not installed. Module names, key order and every
  other doctor field remain compared.
