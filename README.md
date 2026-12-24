# blood-web — pure-Blood port of web.py v11

A byte-oriented port of `/root/.freehand/tools/web.py` (v11) to the Blood language (0.0.22).
The CLI surface, JSON/text outputs, exit codes, cache layout and fetch/search pipeline mirror the
Python reference; see `docs/PORT_REPORT.md` for the parity evidence and the documented deviations.

## Build / test

```sh
cd /root/workspace/blood-web
blood check                 # type/effect check (~1.5 s)
blood test                  # 445 offline tests (~6-10 s)
blood build -o bloodweb     # native binary (~2 s, ~4 MB)
./bloodweb doctor --json
```

The package depends on the Blood packages `http`, `regex`, `pdf` (pinned in `package.blood` /
`package.lock`; the local package store is `.blood/`, ignored by git).

## CLI

Same subcommands and flags as Python `web.py`:

```sh
./bloodweb search "sorgu" [-n 8] [--engine auto|all|brave|serper|exa|tavily|querit|linkup|firecrawl|ddgs|searxng|ddg-http|bing]
                         [--time day|week|month|year] [--site DOMAIN] [--country CC] [--lang LL] [--deadline N] [--json] [--debug]
./bloodweb fetch URL... [--json] [--links] [--no-cache] [--selector CSS] [--raw] [--max-chars N]
                         [--no-remote] [--workers N] [--deadline N] [--async] [--robots] [--allow-private] [-o FILE] [--debug]
./bloodweb doctor [--json] [--live]
./bloodweb cache stats|clear [all|search|fetch|browse|providers] [--expired] [--json]
./bloodweb render ...        # delegates to browser_use.py (see NOTES_cli.md)
```

Exit codes: `0` success, `2` no results / all failed, `3` partial batch, `4` `-o` write failure.

Environment: `BLOODWEB_CACHE_DIR` overrides the cache root (default `<exe dir>/.cache`); all
`WEBPY_*` tuning variables and search API keys are read from the environment exactly like the
Python tool. `WEBPY_ALLOW_PRIVATE` / `--allow-private` gate private hosts (preflight).

## Layout

- Core: `core.blood`, `json.blood`, `transport.blood`, `transport_live.blood`, `cache.blood`
- Search: `urls.blood`, `providers.blood`, `search.blood`
- Fetch: `preflight.blood`, `fetch.blood`, `remote.blood`, `batch.blood`
- Extraction: `html.blood`, `extract.blood`, `links.blood`, `pdftext.blood`, `charset.blood`
- CLI: `cli.blood`, `doctor.blood`, `main.blood`
- Tests: `*_tests.blood`, `*_compat_tests.blood` (445 tests)
- Differential harness: `harness/run_diff.py` + `harness/server.py` + recorded `harness/golden/`
- Notes per module: `NOTES_*.md`; orchestration contract: `docs/PORT_SPEC.md`, `docs/TASK_*.md`;
  final report: `docs/PORT_REPORT.md`.

## Differential harness

```sh
PY=/root/.freehand/tools/.venv/bin/python
$PY harness/run_diff.py --python-only --all            # Python oracle vs recorded goldens (40 cases)
$PY harness/run_diff.py --check --all --blood-bin ./bloodweb
```

The harness runs the Python oracle (`reference/web.py`) and the Blood binary against a
deterministic localhost fixture server and compares exit code, stdout, stderr, output files and
request sequences. See `harness/README.md` and `NOTES_diff.md` for the normalisation rules.
