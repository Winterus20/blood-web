# Task: CLI + doctor + main wiring (`cli.blood`, `doctor.blood`, `main.blood`, `cli_tests.blood`)

Read first: `docs/PORT_SPEC.md`, merged modules (`search.blood`, `fetch.blood`, `batch.blood`, `cache.blood`,
`providers.blood`, `transport.blood`, `preflight.blood`, `preflight.blood`, `core.blood`), `reference/web.py`
lines 2103–2481 (`cache_stats`/`cache_clear` are in cache.blood, `doctor`, `_print_doctor`, `_print_results`,
`_exit_code`, `_nonneg_int`, `build_parser`, `main`) and `reference/test_web.py`: CliTests, DoctorTests,
CliV11Tests, DoctorV11Tests.
Your files: `cli.blood`, `doctor.blood`, `main.blood` (replace stub), `cli_tests.blood`, `NOTES_cli.md`.
Do not edit other modules.

Blood CLI facts: entry `pub fn main() -> u8`; args via `std.os.args()` (needs std.sys.Env; check whether the
vec includes argv[0]); stdout `std.sys.Stdio.write_out(bytes)` fails IoError (handle broken pipe by returning
the proper exit code; Python would traceback? keep simple: ignore write errors), stderr `write_err_bytes(bytes)`
(same) or `eprintln(s)` which drops errors. `main` is a root: wire `provide { ... }` with the full host stack
(`std.sys.Host`, `http.Client.Host` or the stack documented in NOTES_net.md, `Transport.Live`, etc.) — read
NOTES_net.md after merge. Tests can call `cli.run(args, ctx)` directly and use `std.sys.Stdio.Capture`
(`provide { std.sys.Host, std.sys.Stdio.Capture, std.sys.Stdio.CaptureControl }` — inspect
`blood show std.sys.Stdio.Capture`; or provide a small fake Stdio layer) to assert stdout/stderr bytes, and
`std.sys.Env.Fixed`/Overlay for env.

## `cli.blood` (namespace bloodweb.cli)
- `pub fn run(args: Vec<str>, ctx: Ctx) -> u64 needs { ... }` implementing `main(argv)` semantics for
  subcommands:
  * search QUERY [-n N] [--engine E] [--time day|week|month|year] [--site D] [--country CC] [--lang LL]
    [--deadline F] [--json] [--debug]: call merged `bloodweb.search.search(ctx, ...)`; print
    `bloodweb.json.dump_indent(res, 1)` + '\n' (Python print(json.dumps(..., ensure_ascii=False, indent=1)));
    if res empty: stderr `web.py: sonuc yok. --debug ile saglayici denemelerini gorebilirsin.\n`, exit 2.
  * fetch URL... [--selector CSS] [--no-remote] [--raw] [--links] [--links-limit N] [--no-cache]
    [--max-chars N] [--workers N] [--deadline F] [--async] [--robots] [--allow-private] [--json] [-o FILE]
    [--debug]: call merged batch.run_batch/run_batch_async; out = results[0] if len==1 else results;
    --json → compact `dump` + '\n'; else print `_print_results` format exactly (head line `# title\nURL: ... |
    engine: ... | status: ...` + flags cached/revalidated/STALE, blank line, text[:max_chars or all], info
    notes in exact Python order and wording, truncated note, links block with 50-char left-aligned text and
    `## Linkler (total, gosterilen min):`, debug attempts lines `  ` + compact json per attempt, separator
    `\n` + 70 '=' + `\n` between multiple results); -o writes indent=1 JSON + newline? (Python json.dump has
    no trailing newline; write exactly), stderr `\n[kaydedildi] FILE\n` on success, failure `web.py: FILE
    yazilamadi: <msg>\n` exit 4; exit code `_exit_code`: 0 all result_ok, 2 none, 3 some; stderr
    `web.py: X/Y URL basarisiz (exit N)\n` when nonzero. Try/except OSError equivalent for output write.
  * render ...: delegate to browser_use.py. Python runs `sys.executable browser_use.py render ...` from the
    script dir. For Blood use env `BLOODWEB_BROWSER_USE` (python interpreter path) + `BLOODWEB_BROWSER_USE_SCRIPT`
    (script path) or sensible defaults (`/root/.freehand/tools/.venv/bin/python`,
    `/root/.freehand/tools/browser_use.py`); if script missing: stderr `browser_use.py bulunamadi: <path>\n`
    exit 2; otherwise spawn and pass through exit code (std.sys.Process). Document deviation in NOTES_cli.md.
  * doctor [--json] [--live] and cache stats|clear [all|search|fetch|browse|providers] [--expired] [--json]:
    call doctor.blood / merged cache functions; exact output formats from Python (`_print_doctor`,
    `cache stats` text lines with `{bytes/1024:.1f} KB`, `silindi: k=v, ...`, JSON indent=1 for stats and
    compact for clear).
- Argument parsing: hand-rolled (no argparse in Blood). Support options anywhere after the subcommand,
  `--opt=value` and `--opt value`, short `-n/-o`, `--` maybe; unknown/missing required args → stderr message +
  exit 2 (argparse wording does not need to be byte-identical; document). `-n` / `--max-chars` / `--workers`
  parse as non-negative ints (`--max-chars` negative or non-int must error exit 2; `--workers` plain int,
  clamp happens in batch), `--deadline` float. Choices validation for --engine/--time/--which. `--debug` sets
  ctx.debug (Ctx is a struct; build a copy with debug=true and pass it down; Ctx default false).
  Defaults: n=8, engine auto, time None, site None, country None, lang None, deadline search 60.0;
  fetch max_chars 20000, links_limit 80, no_cache false, remote true, raw false, links false, workers 4,
  deadline 90.0, robots false, allow_private false, async false, selector None, json false, output None.
- `_print_results` note: Python prints `(text or '')[:cap]`; use core.truncate_chars with a.max_chars when
  max_chars > 0 (cap None → whole text); format widths exactly (`{x['text'][:50]:50s}` = pad right to 50
  chars by Unicode width? Python str format pads by code points; implement UTF-8-aware padding via
  core.char_len).
- `_exit_code` uses `result_ok` from fetch.blood.

## `doctor.blood` (namespace bloodweb.doctor)
Port `doctor(live)` + `_print_doctor`:
- `pub fn doctor(ctx: Ctx, live: bool) -> JVal needs { ... }`: top-level key order `version, python, deps,
  providers, api_order, searxng, allow_private, cache`. `version` = "v11". `python`: Python reports
  `sys.version.split()[0]`; Blood has no Python — use a runtime string e.g. `"blood"` (document deviation;
  keep the key so JSON schema matches).
- `deps`: Python lists DEP_MODULES with installed/version. Blood has no those Python modules; report the same
  keys in the same order with a meaningful mapping: for pure-Blood runtime mark `httpx/bs4/trafilatura/
  markdownify/curl_cffi` as installed false? NO — the Blood port implements all of these itself. Decide and
  document: e.g. keys = Blood capabilities (`http`, `regex`, `pdf`, `html`, `extract`, `remote`, ...) with
  installed true and version from package? Keep `_print_doctor` formatting generic (`{mod:12s} OK  ver`).
  Coordinate with tests: Cli/Doctor tests only assert generic JSON fields (`version`, `providers`,
  `api_order`, `cache`, `searxng`, `allow_private`, cooldown fields, stats fields); DoctorV11Tests checks
  `d['cache']['search']` fields and `api_order`. Implement any reasonable deps map and note it.
- `providers`: for API_ORDER names: `{key, env, cooldown_s, cooldown_reason, fails, last_ok_age_s,
  last_error}`. Read provider state from ctx.provider_cache (via cache.read_json); key/env from providers.blood
  env-var name order; cooldown_s int(until-now) if until > now else Null; fails int(default 0) (Python `int`
  of non-numeric could throw — match normal state); last_ok_age_s when last_ok_at truthy; last_error if truthy.
  `info['cache'] = cache.cache_stats(ctx)`. `searxng` bool env SEARXNG_URL non-empty; `allow_private` via
  preflight.allow_private_flag(false).
- `live=true`: for each provider with key call its API directly with query `python programming language`, n=2
  (Python `API_SEARCH[name](LIVE_QUERY, 2)` bypasses breaker/cache). Use merged providers.blood functions
  (read actual API; if wrapper needed add it in doctor.blood using Transport/provider helpers). Set p['live']:
  `'no key'` when no key; `{ok:true, results:N, ms:M}` or `{ok:false, error:short_err, ms:M}`. Key `live`
  is appended after last_error. Handle transport/ApiFailure exactly like Python's try/except.
- `pub fn format_doctor(d: JVal) -> str` pure formatter producing the exact `_print_doctor` text including
  alignment widths (`{mod:12s}`, `{name:10s}`, `{name:6s}`, `{bytes/1024:.1f}`, rstrip on dependency line,
  `Saglayici sirasi: a,b | SEARXNG_URL var`, cache root? no). CLI prints it with newline. Use 1 decimal for KB
  like Python format.

## `main.blood`
Root entry `pub fn main() -> u8`: provide full stack and call cli.run(std.os.args(), ctx_from_env()). Build
ctx once (debug parsed in cli). Determine exact provide block from merged modules' needs and NOTES_net.md
(Transport.Live + http.Client stack + std.sys.Host + Dns if needed...). If root-level provide cannot include
all because of e.g. layers, follow Blood docs/examples. Compile `blood build` / `blood check` and smoke-run
`blood run -- ...`? (entry invocation: inspect `blood run --help`).

## Tests (`cli_tests.blood`)
Translate CliTests/CliV11Tests argument/default/flag parsing via a pure `parse_args` helper you expose (so
parser tests don't need real search), `_exit_code`, output formatting (`print_results`, `format_doctor`),
doctor offline report/cooldown fields (seed provider state + cache files in temp ctx; Env.Fixed/Overlay),
cache stats/clear CLI text+json formatting, -o write error exit 4 (unwritable path), search print empty path
(fake search seam or an engine with no key → returns [] and exit 2), fetch with a fake batch seam if practical.
Use Stdio.Capture or fake Stdio to assert exact bytes. Keep tests fast and offline.

Acceptance: `blood check` clean, `blood test` green, `blood build` succeeds, a manual `blood run` smoke
(e.g. `cache stats --json`, `doctor --json`) works. Commit on branch `agent/cli`. Report files/tests/deviations.
