# Differential harness

Black-box differential test harness for the Blood CLI (`bloodweb`) and the
optional Python `web.py` v11 oracle. It uses only the Python standard library
and is offline except for the deterministic localhost fixture server.

## Layout

- `server.py` — deterministic localhost fixture HTTP server (port 0). Routes
  cover a long article, small HTML, raw/chrome page, selector page, links
  page, JSON, text/plain, XML, binary octet-stream, a minimal PDF with
  extractable text, 302 redirect, 404/403/429/503, a Cloudflare-like
  challenge, an empty page, `robots.txt`, ETag/Last-Modified with 304, a slow
  route and a togglable `/flaky` route for stale-cache tests. Requests are
  logged as JSONL.
- `run_diff.py` — CLI runner. It runs the Blood binary in an isolated temp
  directory with `BLOODWEB_CACHE_DIR=<temp>/cache`; when using the Python
  oracle it copies the selected `web.py` into a separate temp directory so
  `.cache` is per-run.
- `golden/` — recorded Python oracle outputs, request logs and collected
  output files (40 cases).

## Build the binary

From the workspace root:

```sh
blood check
blood test
blood build bloodweb.main -o bloodweb
```

## Golden-only CI mode

This mode compares the Blood binary directly against the recorded goldens. It
does not need `reference/web.py`, a Python oracle or third-party packages, and
never records new goldens.

```sh
python3 harness/run_diff.py --golden-only --all --blood-bin ./bloodweb
BLOODWEB_BIN=./bloodweb python3 harness/run_diff.py --golden-only --all
python3 harness/run_diff.py --golden-only --case 'fetch_*' --blood-bin ./bloodweb --verbose
```

The binary path given to `--blood-bin` or `BLOODWEB_BIN` is resolved against
the directory from which you invoke the runner. Relative paths such as
`./bloodweb` therefore work from the repository root even though every case
runs in an isolated temporary directory.

The runner prints a per-case result and a final summary
(`Mode: golden-only  Cases: N  Passed: N  Failed: N`). It exits nonzero on
any diff, a missing golden file, or a missing, non-regular-file or
non-executable Blood binary, with an explicit error naming the resolved path.
A missing golden is never created in golden-only mode.

## Optional Python oracle setup

The Python oracle is not distributed in this repository. To exercise
`--python-only`, `--check` or `--record`, supply a Python `web.py` v11 copy
either with `--oracle PATH`, through the `WEBPY_REFERENCE` environment
variable, or by placing it at `reference/web.py` (ignored by git). Oracle
resolution order is `--oracle` → `WEBPY_REFERENCE` → `reference/web.py`.
Relative oracle paths are resolved against the invocation directory too. If
no oracle is found, the runner exits with a clear error message.

Create a virtual environment with the optional packages used by the oracle:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install httpx curl_cffi beautifulsoup4 trafilatura markdownify pypdf ddgs
```

Then run:

```sh
# self-test the Python oracle against recorded goldens (records missing ones)
python3 harness/run_diff.py --python-only --all --oracle /path/to/web.py

# compare Python vs goldens and Blood vs Python
python3 harness/run_diff.py --check --all --oracle /path/to/web.py --blood-bin ./bloodweb

# re-record Python goldens (intentional golden updates only)
python3 harness/run_diff.py --record --all --oracle /path/to/web.py
```

`ddgs` is optional; if it is absent, the oracle reports it as not installed.
If the Blood binary is missing or not executable in `--check` mode, the runner
prints a clear `[SKIP]`/`NOTE` and still validates the Python oracle against
the goldens.

## Flags

```text
--golden-only          compare the Blood binary directly to goldens (no oracle)
--python-only          compare the Python oracle to goldens
--check                compare Python vs goldens and Blood vs Python
--record               (re)record Python outputs as goldens
--list                 list case names
--case NAME            select case name/glob (repeatable)
--all                  run all cases (also the default without --case)
--blood-bin PATH       Blood CLI binary (or env BLOODWEB_BIN); relative
                       paths resolve against the invocation directory
--oracle PATH          Python web.py oracle (or env WEBPY_REFERENCE;
                       fallback reference/web.py if present); relative paths
                       resolve against the invocation directory
--keep-tmp             keep temporary directories for debugging
--verbose              print per-step exit codes, request logs and diffs
```

## Normalisations

- Fixture server base URLs `http://127.0.0.1:<ephemeral-port>` and their bare
  `127.0.0.1:<port>` form (e.g. `meta.sitename`) are replaced by placeholders
  before comparing or recording.
- JSON outputs are parsed and compared structurally; object key order is
  checked, while whitespace/indent formatting differences are ignored.
- Volatile numeric keys are masked: `ms` everywhere, and
  `oldest_age_s`/`newest_age_s`/`cooldown_s`/`last_ok_age_s`. `doctor` runtime
  and dependency availability fields (`python`, `deps[*].installed`,
  `deps[*].version`, and dependency status/version tokens in `doctor` text)
  are masked: the Python oracle reports Python packages while the Blood port
  reports equivalent built-in capabilities (`ddgs` is honestly
  `installed:false` in Blood). Names, key order and all other doctor fields
  are still compared.
- Non-JSON text outputs are compared byte-for-byte after base-URL
  normalisation; `doctor` text has runtime/dependency version tokens
  normalised.
- `doctor_json`/`doctor_text` and `-o FILE` JSON files use the same JSON
  normalisation.
- The Python environment's `urllib3` SOCKS `DependencyWarning` is stripped
  from stderr for comparisons.
- `unknown_flag`, `unknown_subcommand` and `missing_arg` compare exit codes
  only (argparse wording may differ).
- Request logs are compared by `(method, path)` sequence per step after
  dropping `/control` requests; selected headers and bodies are recorded in
  goldens for inspection but are not currently asserted.

## Environment sanitisation

API keys (`BRAVE_API_KEY`, `BRAVE_SEARCH_API_KEY`, `SERPER_API_KEY`,
`EXA_API_KEY`, `TAVILY_API_KEY`, `QUERIT_API_KEY`, `LINKUP_API_KEY`,
`FIRECRAWL_API_KEY`, `SEARXNG_URL`) and web.py tuning variables are removed
before every run. Fixture cases set `WEBPY_ALLOW_PRIVATE=1` (except the
allow-private flag/error cases). Blood additionally receives
`BLOODWEB_CACHE_DIR=<side-temp>/cache`.

Network search is intentionally not exercised: real providers use fixed hosts
and cannot be pointed at fixtures. Only the no-key explicit-engine search case
is covered.
