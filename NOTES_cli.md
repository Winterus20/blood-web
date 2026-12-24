# NOTES_cli — CLI, doctor and main wiring

## Files changed
- `cli.blood` — hand-rolled argument parser (`parse_args`), `run`, `exit_code`,
  `format_results` (`_print_results`), `format_cache_stats`, `format_cache_clear`,
  `ctx_with_debug`.
- `doctor.blood` — `doctor(ctx, live)`, `format_doctor`, `pad_right`, `format_1f`,
  `format_kb`.
- `main.blood` — root `main`: `std.sys.Host`, `std.tasks.PoolTasks`, `http.DnsLookup`,
  `http.Client.Reactor(cfg)` with `allow_http=true` / `allow_private_ips=true`,
  `http.Client.Redirects`, `bloodweb.transport.Transport.Live`; calls
  `bloodweb.cli.run(std.os.args(), ctx_from_env())`.
- `cli_tests.blood` — 19 offline tests (parser defaults/flags/choices/errors, exit codes,
  `_print_results` formatting, doctor offline/cooldown/last-ok/live, `format_doctor`,
  KB/1-decimal formatting, cache stats/clear JSON+text, `run` cache/search/fetch/-o/render).
- `NOTES_cli.md` — this file.

No shared files were edited.

## Deliberate deviations / decisions
- **Argument parser**: hand-rolled instead of argparse; wording of error messages is not
  byte-identical (argparse wording/usage output not reproduced). Exit code on parse errors
  is 2. Options are accepted anywhere after the subcommand, `--opt=value` and `--opt value`
  are supported, short `-n`/`-o` too. `-n` and `--max-chars` require non-negative integers
  (`--max-chars -1` errors). `--workers` and `--links-limit` accept plain signed integers
  (negative becomes 0, matching Python's later truthy/`>0` checks and batch clamping).
  Render passes the remaining arguments verbatim (a leading `--` is dropped).
- **Search/filter choices**: `--engine` validates against
  `bloodweb.providers.SEARCH_ENGINES`; `--time` day/week/month/year; cache `which`
  all/search/fetch/browse/providers.
- **`--debug`**: builds a copy of `Ctx` with `debug=true` via `ctx_with_debug` and passes it
  through search/fetch/cache/doctor.
- **Output writes**: stdout/stderr write errors are ignored (broken pipe does not change
  the exit code). `-o` uses `std.sys.Fs.write_atomic`; on failure prints
  `web.py: FILE yazilamadi: <IoKind message>` and returns 4. Python's `errno`-style OSError
  text is not reproduced (Blood's `IoKind.message` is used instead). The written JSON is
  `dump_indent(out, 1)` with **no** trailing newline, matching `json.dump`.
- **`_print_results`**: implemented byte-exactly via `format_results` (head/flags, blank
  line, capped text, notes in Python order/wording, truncated note, links with 50-code-point
  left padding, debug attempt lines, `\n` + 70 `=` + `\n` separators). Size-cap KB uses
  `ctx.max_bytes / 1024`, which mirrors Python's env-based `MAX_BYTES`.
- **`render`**: Python invokes `sys.executable browser_use.py render ...` next to the
  script. The Blood binary uses `BLOODWEB_BROWSER_USE` (python executable; default
  `/root/.freehand/tools/.venv/bin/python`) and `BLOODWEB_BROWSER_USE_SCRIPT`
  (default `/root/.freehand/tools/browser_use.py`), checks the script with `Fs.exists`,
  prints `browser_use.py bulunamadi: <path>` and returns 2 when missing, otherwise spawns
  with inherited stdout/stderr and returns the child exit code (signals map to 128+signal;
  spawn failure returns 1).
- **`doctor` python field**: `"blood"` instead of `sys.version.split()[0]` (schema kept).
- **`doctor` deps**: same keys/order as Python `DEP_MODULES` (`httpx, bs4, trafilatura,
  markdownify, curl_cffi, pypdf, ddgs`). The Blood implementations are self-contained, so
  the first six report `installed: true` with a Blood module as `version`
  (`bloodweb.transport`, `bloodweb.html`, `bloodweb.extract`, `bloodweb.extract`,
  `bloodweb.transport`, `bloodweb.pdftext`); `ddgs` reports `installed: false, version:
  null` because `providers.ddgs_results` is an explicit stub. `format_doctor` stays generic.
- **`doctor` live**: calls the merged `providers.api_*` functions directly with
  `LIVE_QUERY = "python programming language"`, `n=2`, bypassing breaker/cache as Python
  does. `ApiFailure` becomes `ApiError: <status>: <body[:100]>` (whitespace collapsed,
  trimmed, capped 160 chars). `ms` is computed with wall milliseconds.
- **`main` reactor**: uses `ClientReactorConfig` with plain HTTP and private IPs enabled,
  because the config is fixed per provide scope and `HttpRequest.allow_private` is not
  consumed by `Transport.Live`; private-address blocking is therefore enforced by
  `bloodweb.preflight` (not by the reactor). This matches NOTES_net's recommended stack.

## TODO
- Tie `ClientReactorConfig.with_allow_private_ips` to `WEBPY_ALLOW_PRIVATE` /
  `--allow-private` at the root if reactor-level SSRF protection is also wanted (currently
  preflight remains the gate).
- Optionally render `IoError` messages with Python errno wording for `-o` failures.
- Optional: parallelize batch workers (owned by batch module; CLI already passes workers).
- Optional: support combined short options / `-n3` style (not used by tests).
