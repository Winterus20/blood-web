# Task: differential test harness Python oracle vs Blood CLI (`harness/*`, `NOTES_diff.md`)

Read `docs/PORT_SPEC.md`, `reference/web.py` (esp. fetch/search/CLI output), `reference/test_web.py`, and
`reference/README.md`. You own the whole new `harness/` directory + `NOTES_diff.md`; do not edit other files.

Build a black-box differential harness that runs the Python oracle (`/root/.freehand/tools/.venv/bin/python
reference/web.py ...`) and the Blood CLI binary with the same arguments/environment/fixtures and compares
exit code, stdout and stderr byte-for-byte (with explicit, documented normalizations for inherently volatile
fields). Blood CLI is being built in parallel; the harness must work now against Python (self-test) and accept
`--blood-bin PATH` (or env `BLOODWEB_BIN`) later; if the binary is missing, report the Blood side as skipped
clearly instead of crashing.

Components:
1. `harness/server.py`: deterministic localhost fixture HTTP server (stdlib http.server, port 0, prints/records
   chosen port + request log). Routes should cover: long article HTML (trafilatura path, h1/p/author/date/
   sitename/lang meta + JSON-LD), small HTML (markdown fallback path), raw/chrome page (nav/footer/script/
   button), selector page with `.content` and `.missing`, links page (relative/absolute/fragment/js/mailto/
   duplicates), JSON content-type (compact/unsorted → pretty-printed), text/plain, XML, binary octet-stream,
   a tiny valid PDF with extractable text (generate minimal PDF with pypdf/reportlab if available or a
   hand-written minimal PDF; verify pypdf extracts text), 302 redirect to article, 404, 403, 429/503 hard block,
   Cloudflare-like challenge page, empty page, robots.txt (Allow /, Disallow /private; plus a 403-robots mode),
   `/etag` response with ETag + Last-Modified honoring If-None-Match/If-Modified-Since with 304, maybe a
   sloooow route. Request log (method, path, selected headers, body) to JSONL so request-sequence parity can be
   compared too. Everything deterministic.
2. `harness/run_diff.py`: CLI. For each case: fresh temp dirs (Python: copy/symlink `reference/web.py` into a
   temp dir so its `.cache` is isolated; Blood: env `BLOODWEB_CACHE_DIR=<temp>/cache`), same sanitized env
   plus case env (API keys cleared unless the case sets them; `WEBPY_ALLOW_PRIVATE`, `WEBPY_API_ORDER`, etc.),
   start/stop fixture server, run both, compare. Modes: `--python-only` (self-test all cases run under Python
   and produce goldens), `--record` (store Python stdout/stderr/exit + request log under `harness/golden/`),
   `--check` (run both and compare to each other and goldens when present), `--case NAME`, `--list`,
   `--blood-bin`, `--keep-tmp`, `--verbose`.
   Comparisons: default exact bytes for exit code/stdout/stderr; JSON outputs parsed and compared structurally
   with a documented volatile-key mask (`ms` values inside attempts, doctor runtime/deps, ages relative to
   now — e.g. `oldest_age_s`/`newest_age_s`/`cooldown_s`/`last_ok_age_s` within ±2s tolerance or normalized
   mask), never masking content fields. Text mode exact bytes. Request log compare by (method,path) sequence
   (header differences from HTTP client implementation documented separately).
   Cases: CLI offline — `doctor --json` / text, `cache stats --json` empty, `cache clear --json`, `cache clear
   search --expired --json`, unknown flag/subcommand and missing arg exit codes (argparse wording may differ:
   compare exit code only, document), search no-key explicit API engine (`--engine brave -n 3` with keys
   unset) stdout `[]` + exit 2 + stderr message; fetch local — article json/text, small, raw, selector hit,
   selector missing, links, max-chars truncation, no-remote, 404/403/challenge, redirect, JSON/text/binary/PDF
   content types, robots allowed/denied, allow-private error without --allow-private, duplicate URL batch with
   cache (request log unique fetches), `-o FILE` output file contents, invalid URL scheme; stale-cache/ETag
   304 cases if practical (two-phase server state); search against fixtures is not possible (hardcoded hosts)
   — skip network search, document.
3. `harness/README.md` (short usage) and `NOTES_diff.md` (design, current Python-side results, known
   normalizations/deviations, how to run once Blood CLI exists). Run `--python-only --all` and make all cases
   pass on the Python side (fix fixtures/cases until deterministic). Keep the harness stdlib-only for the
   oracle; no network access. Commit on branch `agent/diff`.

Acceptance: `harness/run_diff.py --python-only --all` clean; harness syntax checked (`python -m py_compile`);
commit. Report case list, normalization decisions, anything the Blood side must expose (e.g. cache-dir env).
