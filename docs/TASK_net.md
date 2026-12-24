# Task: live transport + SSRF/robots preflight (`transport_live.blood`, `preflight.blood`, `net_tests.blood`)

Read first: `docs/PORT_SPEC.md`, `reference/web.py` lines 1371–1430 (httpx_fetch/cffi_fetch response contract),
1422–1467 (_post_json, _try_remote_provider), 1547–1640 (_host_is_private, _allow_private_flag,
_robots_permits, _robots_allowed, _preflight_info, ROBOTS_UA, ROBOTS_TIMEOUT, HDRS), and
`reference/test_web.py` tests mentioning robots/preflight/host_is_private/allow_private (grep).
Your files: `transport_live.blood`, `preflight.blood`, `net_tests.blood`, `NOTES_net.md`. Do not edit anything else.

## 1. `transport_live.blood`
Replace the stub `layer Transport.Live: Transport` (namespace `bloodweb.transport`) with a real implementation
over the `pkg/http` `http.Client` service (NOT `http.Client.Host` directly; require `needs { http.Client }`).
Explore the package API with `blood map --sig 'http.*'`, `blood show http.Client`, `blood show http.ClientRequest`,
`blood show http.ClientTimeout`, `blood show http.ClientResponse`, `blood show http.ClientError`,
`blood show http.ClientBodyChunk`, `blood show http.OpenedResponse`, `blood show http.Client.Redirects`,
`blood show http.Client.Live`, `blood show http.ClientFetchConfig` and the `.blood/pkgs/.../client/*.blood` sources.

Contract: map `bloodweb.transport.HttpRequest` → `http.ClientRequest`/`http.Client.execute` (or streaming
`open`/`read_body`/`close_body`) and back to `HttpResponse`:
- method (default GET), url, all headers verbatim, body bytes (non-empty → ClientBody.Bytes; never send a body
  for GET/HEAD unless req.body is non-empty), timeout (`req.timeout_ms`; 0 → a sane default such as 30s) and
  `max_bytes` (0 → pkg default; otherwise cap). Python truncates the body at MAX_BYTES and sets
  `size_capped=True` — reproduce that (e.g. streaming `open`+`read_body(max+1)`+`close_body` and cut at
  `max_bytes`, or detect the pkg cap error and re-read; document what you chose).
- response: `status` u64 (u16 widened), `headers` as `Vec<(str,str)>` from `ClientHeaders.entries()`
  (keep original names; `header_get` is case-insensitive), `body` Vec<u8>, `final_url` = response URL
  (after redirects; fall back to req.url if empty), `charset_hint` = lowercase charset parameter from
  Content-Type if present, `size_capped`, `error` = None.
- failures (`fails { ClientError }`): return `HttpResponse { status: 0, error: Some(_short_err-like text) }`
  with `ClientError.describe(err)` truncated to 160 chars (do NOT propagate `fails` as a Blood error; Python
  turns all transport exceptions into `info.error`). Non-2xx HTTP statuses are normal responses, not errors.
- redirects: httpx in Python has `follow_redirects=True`. `http.Client.Host` does not follow by default, so in
  NOTES_net.md give the exact production `provide { ... }` stack the CLI root must use (e.g.
  `http.Client.Host, http.Client.Redirects(RedirectConfig{...}), Transport.Live` plus what is needed for plain
  `http://` — check `ClientFetchConfig.with_allow_http` / Client.Live behavior). Write a tiny compile-only
  sanity or test if feasible.
- charset/header/error mapping helpers should be pure and unit-tested. For layer tests, look for a fake/stub
  `http.Client` in pkg/http (grep `layer .*: Client`), otherwise write a small fake client layer in
  `net_tests.blood` (service has `open`, `read_body`, `close_body`, `execute_all`) or test via a localhost
  `http.Server` if straightforward. If neither is practical, at minimum test pure helpers and document it.

## 2. `preflight.blood` (namespace `bloodweb.preflight`)
Public API (fetch/cli code will call exactly this):
```blood
pub fn host_is_private(host: str) -> bool needs { std.sys.Dns }
pub fn allow_private_flag(allow_private: bool) -> bool needs { std.sys.Env }
pub fn robots_permits(robots_text: str, url: str, ua: str) -> bool
pub fn robots_allowed(ctx: bloodweb.core.Ctx, url: str) -> bool needs { bloodweb.transport.Transport, std.sys.Stdio }
pub fn preflight_info(ctx: bloodweb.core.Ctx, url: str, allow_private: bool, robots: bool) -> Option<bloodweb.json.JVal>
   needs { bloodweb.transport.Transport, std.sys.Env, std.sys.Dns }
```
(Adjust `needs` to what your bodies actually use, but keep the public names/params/return types.)
- `host_is_private`: trim, strip `[]`, lowercase, rstrip `.`; empty → true; localhost/localhost.localdomain/
  `*.localhost` → true. IP literal via `std.sys.IpAddr.parse`; hostname via `std.sys.Dns.resolve` (any resolved
  address non-global → true; DNS failure → false). Implement Python `ipaddress.is_global` semantics for IPv4
  (private, loopback, link-local, CGNAT 100.64/10, documentation ranges, multicast, reserved, 0.0.0.0/8,
  broadcast; remember 192.0.0.9/10 and 192.0.0.8? check CPython's `_IPv4Constants._private_networks` /
  is_global logic) and IPv6 (::, ::1, fc00::/7, fe80::/10, ff00::/8, 2001:db8::/32, IPv4-mapped addresses).
  Test the obviously important cases: 127.0.0.1, 10.1.2.3, 172.16.0.1, 192.168.1.1, 169.254.169.254,
  ::1, fc00::1, 8.8.8.8 false, 1.1.1.1 false, example.com false (with real Dns or Dns.Memory fake).
- `allow_private_flag`: true if allow_private or env WEBPY_ALLOW_PRIVATE in (1,true,yes,on) after trim/lower.
- `robots_permits`: faithful port of Python `urllib.robotparser.RobotFileParser.parse/can_fetch` (case-insensitive
  `User-agent` groups, multiple agents per group, `Allow`/`Disallow` incl. empty Disallow, `*` wildcard and `$`
  anchor, longest-match rule wins with Allow winning ties, percent-decoding of the URL path like robotparser,
  `*` agent fallback, default allow, request-rate/crawl-delay ignored). Port the test cases from Python's
  robotparser docs/tests that are relevant.
- `robots_allowed`: origin = scheme://netloc; GET `origin + "/robots.txt"` through `bloodweb.transport.Transport`
  using `bloodweb.core.default_headers()`, timeout `ROBOTS_TIMEOUT` (15000ms? use core constant), follow;
  status 200 → `robots_permits(text-decode, url, "web.py")`; status 401/403 → false; any other status or
  transport error → true. Python caches robots per origin in-process; do NOT add global mutable state (note the
  deviation) — each call fetches.
- `preflight_info`: exact Python dicts (JVal objects in literal key order):
  * unparsable URL → error "gecersiz URL", definitive true, tiny true, blocked false, skip_reason "gecersiz URL"
  * scheme not http/https or empty netloc → error `desteklenmeyen URL semasi: <scheme or "?">`, same flags, skip_reason "gecersiz URL"
  * not allow_private_flag && host_is_private → error `ozel/yerel adres engellendi: <hostname> (--allow-private ile izin ver)`,
    definitive true, tiny true, blocked false, blocked_url true, skip_reason "private address blocked"
  * robots && !robots_allowed → error "robots.txt izin vermiyor", definitive true, tiny true, blocked false,
    robots_disallowed true, skip_reason "robots.txt disallowed"
  * otherwise None.
  Parse URLs faithfully enough for scheme/hostname/netloc (userinfo, ports, IPv6 brackets, lowercase host;
  std.url may have what you need — inspect `blood map --sig 'std.url*'`).

Tests in `net_tests.blood`: robots parser cases, host private cases (use `std.sys.Dns.Memory` or a fake Dns layer
if `provide { std.sys.Host }` makes live DNS flaky; pure IP-literal cases need no DNS), allow_private env layer,
preflight dicts/order (fake Transport for robots), Transport.Live mapping/error/truncation as feasible.
Use `blood show std.sys.Env.Fixed`/`std.sys.Dns.Memory` to see how to provide fixed test layers.

Acceptance: `blood check` clean, `blood test` green, commit on branch `agent/net`. NOTES_net.md: production
provide stack for http.Client redirects/plain-http, deviations, TODOs. Report files/tests/deviations.
