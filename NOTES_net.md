# NOTES_net — live transport + SSRF/robots preflight

Files owned/updated by this task:
- `transport_live.blood` — `bloodweb.transport.Transport.Live` over `http.Client`.
- `preflight.blood` — `host_is_private`, `allow_private_flag`, `robots_permits`,
  `robots_allowed`, `preflight_info` and pure helpers.
- `net_tests.blood` — unit tests for the above.
- `NOTES_net.md` — this file.

## Production `provide { ... }` stack

`http.Client.Live` (and the `http.Client.Host` bundle) is fail-closed:
`allow_http: false`, `allow_private_ips: false`. It does **not** follow redirects. The CLI
root should wrap the client in `http.Client.Redirects` and then provide `Transport.Live`.

### 1. HTTPS-only, public addresses (most restrictive)

```blood
provide { http.Client.Host } {
    provide { http.Client.Redirects(http.RedirectConfig {}) } {
        provide { bloodweb.transport.Transport.Live } {
            // run CLI / fetch code here
        }
    }
}
```

`http.Client.Host` supplies `http.Client.Live`, `std.sys.Host` (Fs, Clock, Net, Dns,
Poll, Random, TlsRoots, Env, Stdio, ...), `std.tasks.PoolTasks`, and `http.DnsLookup`.
Plain `http://` fails with `RequestError.Insecure`; private addresses are refused by the
reactor.

### 2. `web.py` parity: plain `http://` + private addresses (preflight is the gate)

Because `Client.Live` has no config parameter, use `Client.Reactor` with a custom
`ClientReactorConfig` when `http://` and/or private IPs must be reachable:

```blood
let cfg = http.ClientReactorConfig.default()
    .with_allow_http(true)
    .with_allow_private_ips(true)   // or tie this to --allow-private / WEBPY_ALLOW_PRIVATE
provide { std.sys.Host, std.tasks.PoolTasks, http.DnsLookup, http.Client.Reactor(cfg) } {
    provide { http.Client.Redirects(http.RedirectConfig {}) } {
        provide { bloodweb.transport.Transport.Live } {
            // run CLI / fetch code here
        }
    }
}
```

Notes:
- The reactor config is fixed per `provide` scope. Since `HttpRequest.allow_private` is a
  per-request field that `Transport.Live` cannot change on an existing reactor, the CLI
  should either set `allow_private_ips(true)` and rely on `bloodweb.preflight` (which
  blocks private hosts unless allowed), or provide separate reactor stacks depending on
  `WEBPY_ALLOW_PRIVATE` / `--allow-private`.
- `http.ClientFetch` + `ClientFetchConfig.with_allow_http(true)` is a separate single-hop
  buffered service (`ClientFetchCtrl`), not `http.Client`, so it cannot directly back
  `Transport.Live` without an adapter.
- `net_tests.blood` contains a compile/run sanity test for this stack.

## Transport.Live choices and deviations

- **Streaming + manual cap.** Python `httpx_fetch` truncates at `MAX_BYTES` and sets
  `size_capped=True`. `http.Client.execute` instead fails with
  `ClientError.Response(ResponseError.BodyTooLarge)` when the body exceeds
  `max_response_bytes`. Therefore `Transport.Live` uses `open` / `read_body` /
  `close_body`, reads at most `effective_max + 1` bytes, truncates to `effective_max`,
  and sets `size_capped`. `max_bytes == 0` uses
  `http.CLIENT_DEFAULT_MAX_RESPONSE_BYTES` (8 MiB) as the stream cap; callers normally
  pass `core.DEFAULT_MAX_BYTES` (5 MiB).
- **`final_url` fallback.** `http.OpenedResponse` exposes only status/headers/body handle
  (no final URL). `Transport.Live` therefore sets `final_url = req.url`. `ClientResponse.url`
  is only available through `execute`, which cannot do graceful truncation. If exact
  post-redirect URLs are needed, expose them via a client wrapper that records the final
  URL (TODO).
- **Timeout.** `req.timeout_ms` is applied to all `ClientTimeout` phases; `0` becomes
  `30000` ms.
- **Method/body.** Method strings are matched ASCII case-insensitively and unknown
  methods fall back to GET. A non-empty body is sent as `ClientBody.Bytes`; GET/HEAD
  with an empty body sends no body.
- **Errors.** Any `http.ClientError` from `open` or mid-body `read_body` becomes
  `HttpResponse { status: 0, error: Some(ClientError.describe(err) truncated to 160 chars) }`.
  Non-2xx statuses are returned normally.
- **Ignored request fields.** `follow_redirects`, `allow_private`, and `charset_hint`
  are not consumed by `Transport.Live`: redirects/policy live in the provided Client
  stack and private-address policy is enforced by `preflight`.
- **Headers/charset.** Response headers preserve original names and UTF-8 lossy values;
  `charset` is extracted from `Content-Type` and lowercased.

## Preflight deviations / notes

- **Robots parser version.** `robots_permits` follows CPython 3.12
  `urllib.robotparser.RobotFileParser.parse/can_fetch`: first matching user-agent group
  wins, first matching rule inside the group wins, `*` agent fallback, empty `Disallow`
  means allow-all, comments stripped at `#`, rule values percent-decoded, URL path
  percent-decoded. CPython 3.12 does **not** implement `$` anchors,
  longest-match-wins, or Allow-wins-ties; this port deliberately matches the Python
  oracle rather than those extra features mentioned in the task text.
- **No global caches.** Python caches private-host lookups and robots.txt per origin in
  process-global dicts. This port does not add mutable global state: every
  `host_is_private(hostname)` resolves via `std.sys.Dns`, and every `robots_allowed`
  fetches `origin/robots.txt`.
- **URL splitting.** `preflight.blood` uses a small Python-`urlsplit`-like parser for
  scheme/netloc/host/path instead of `std.url.parse`, because WHATWG parsing rejects
  inputs that Python accepts (e.g. `http://` or `not a url`) and the preflight error
  messages must match Python. It handles userinfo, ports, IPv6 brackets (validated with
  `std.sys.IpAddr.parse`), and lowercased hosts.
- **IP globals.** IPv4 follows CPython 3.12 `_IPv4Constants`: private networks plus
  exceptions `192.0.0.9/32` and `192.0.0.10/32`, and `100.64.0.0/10` (`_public_network`)
  is non-global. IPv6 follows `_IPv6Constants` including `2001::/23` exceptions and
  IPv4-mapped handling (mapped addresses use the IPv4 private check, matching CPython
  `is_private`). Multicast IPv4/IPv6 is treated as global, matching CPython 3.12.
- **robots request.** `robots_allowed` sends GET to `scheme://netloc/robots.txt` with
  `core.default_headers()`, `timeout_ms = ROBOTS_TIMEOUT * 1000` (5000 ms),
  `follow_redirects = true`, `allow_private = true` (preflight already decided the host
  policy). Status 200 parses with UA `"web.py"`, 401/403 deny, any other status or
  transport error allows.

## TODO

- Expose post-redirect final URL through a client wrapper if the fetch/CLI layer needs
  it (see `final_url` note above).
- Optionally tie `ClientReactorConfig.allow_private_ips` to `WEBPY_ALLOW_PRIVATE` /
  `--allow-private` in the CLI root instead of relying solely on preflight.
- If robots caching becomes a performance requirement, move a per-origin cache onto
  `bloodweb.core.Ctx` rather than using process-global state.
