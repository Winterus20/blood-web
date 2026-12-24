# web.py differential harness

Black-box differential test harness for the Python oracle (`reference/web.py`)
and the Blood CLI implementation (`BLOODWEB_BIN` / `--blood-bin`).

Stdlib-only Python; no network access except the deterministic localhost
fixture server.

## Layout

- `server.py` – deterministic localhost fixture HTTP server (port 0).  Routes:
  long article, small HTML, raw/chrome page, selector page, links page, JSON,
  text/plain, XML, binary octet-stream, hand-written minimal PDF with
  extractable text, 302 redirect, 404/403/429/503, Cloudflare-like challenge,
  empty page, `robots.txt`, ETag/Last-Modified with 304, slow route and a
  togglable `/flaky` route for stale-cache tests.  Requests are logged as JSONL.
- `run_diff.py` – CLI runner.  Copies the Python oracle into an isolated temp
  directory (so `.cache` is per-run) and runs the Blood binary in another temp
  directory with `BLOODWEB_CACHE_DIR=<temp>/cache`.
- `golden/` – recorded Python outputs, request logs and collected output files.

## Usage

```sh
PY=/root/.freehand/tools/.venv/bin/python

# self-test the Python oracle against recorded goldens (records missing ones)
$PY harness/run_diff.py --python-only --all

# list cases
$PY harness/run_diff.py --list

# run one case (glob allowed, repeatable)
$PY harness/run_diff.py --python-only --case 'fetch_*'

# record/re-record Python goldens
$PY harness/run_diff.py --record --all

# compare Python and Blood (binary via --blood-bin or BLOODWEB_BIN)
BLOODWEB_BIN=/path/to/bloodweb $PY harness/run_diff.py --check --all
$PY harness/run_diff.py --check --all --blood-bin /path/to/bloodweb --verbose

# keep temp dirs for debugging
$PY harness/run_diff.py --python-only --case fetch_pdf --keep-tmp
```

Useful flags: `--case NAME` (repeatable, fnmatch), `--list`, `--all`,
`--record`, `--check`, `--python-only`, `--blood-bin PATH`, `--keep-tmp`,
`--verbose`.

If the Blood binary is missing or not executable, the harness prints a clear
`[SKIP]`/`NOTE` and still runs the Python oracle against goldens; it does not
crash.

## Normalisations (see also ../NOTES_diff.md)

- Fixture server base URL `http://127.0.0.1:<ephemeral-port>` and its bare
  `127.0.0.1:<port>` form (e.g. `meta.sitename`) are replaced by placeholders
  before comparing/recording.
- JSON outputs are parsed and compared structurally (object key order is
  checked); whitespace/indent formatting differences are ignored.
- Volatile numeric keys are masked: `ms` everywhere, and
  `oldest_age_s`/`newest_age_s`/`cooldown_s`/`last_ok_age_s`.  `doctor` runtime
  and dependency availability (`python`, `deps[*].installed`, `deps[*].version`,
  and dependency status/version tokens in `doctor` text) are masked: the Python
  oracle reports Python packages, the Blood port reports the equivalent
  built-in capabilities (ddgs is honestly `installed:false` in Blood).  Names,
  key order and all other doctor fields are still compared.
- Text outputs (non-JSON) are compared byte-for-byte after base-URL
  normalisation.  `doctor` text has the runtime/dependency version tokens
  normalised.
- `doctor_json`/`doctor_text` and `-o FILE` JSON files use the same JSON
  normalisation.
- The Python-environment `urllib3` SOCKS `DependencyWarning` is stripped from
  stderr for comparisons.
- `unknown_flag`, `unknown_subcommand` and `missing_arg` compare exit codes
  only (argparse wording may differ).
- Request logs are compared by `(method, path)` sequence per step after
  dropping `/control` requests; selected headers and bodies are recorded in
  the goldens for inspection but not currently asserted.

## Environment sanitisation

API keys (`BRAVE_API_KEY`, `BRAVE_SEARCH_API_KEY`, `SERPER_API_KEY`,
`EXA_API_KEY`, `TAVILY_API_KEY`, `QUERIT_API_KEY`, `LINKUP_API_KEY`,
`FIRECRAWL_API_KEY`, `SEARXNG_URL`) and web.py tuning env vars are removed
before every run.  Fixture cases set `WEBPY_ALLOW_PRIVATE=1` (except the
allow-private flag/error cases).  Blood additionally receives
`BLOODWEB_CACHE_DIR=<side-temp>/cache`.

Network search is intentionally not exercised: real providers use hardcoded
hosts and cannot be pointed at fixtures.  Only the no-key explicit-engine
search case is covered.
