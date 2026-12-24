# bloodpreflight

`bloodpreflight` is a small, application-independent policy library for deciding
whether a URL is safe to fetch. It validates URL schemes, classifies private and
link-local hosts (including DNS resolution), parses and evaluates `robots.txt`
for a configured user agent, and combines the checks into a structured
preflight result. Configuration lives in `PreflightConfig`, results are returned
as `PreflightResult` with a `PreflightDenial` reason, and diagnostics are plain
English. The library never reads environment variables and declares only the
services it needs (`bloodtransport.Transport` and `std.sys.Dns`).

- **Package name:** `bloodpreflight` (version `0.1.0`)
- **Public namespace:** `bloodpreflight`
- **Example namespace:** `bloodpreflight.examples`

## Features and behavior

- **Config-driven policy.** `PreflightConfig` selects private-address allowance,
  optional robots checking, the user agent, the robots request timeout and
  optional robots request headers.
- **Structured decisions.** `preflight` returns a `PreflightResult` with
  `allowed`, an optional `PreflightDenial`, a short English `detail` and the
  parsed lowercased `host`.
- **Private-host detection.** `host_is_private` normalizes the host, recognizes
  loopback names and IP literals, resolves hostnames through `std.sys.Dns`, and
  applies CPython 3.12 `ipaddress.is_global` rules to IPv4 and IPv6 addresses.
- **Robots evaluation.** `robots_permits` parses `robots.txt` text and
  evaluates a URL path for a user agent. `robots_allowed` fetches the origin's
  `/robots.txt` through `bloodtransport.Transport` and applies the status
  policy with the configured headers, timeout and user agent.
- **Fixed check order.** `preflight` runs URL parse/scheme, then private-address
  policy (unless `allow_private`), then robots (only when `check_robots`).
- **Fresh, cache-free state.** Every call resolves DNS and (when requested)
  fetches `robots.txt` again; no process-global caches or environment variables
  are used.

### URL parsing and scheme checks

`preflight` and `robots_allowed` share a small `urlsplit`-style parser that:

- reads an optional `scheme:` (ASCII alpha followed by ASCII alphanumerics,
  `+`, `-`, or `.`, lowercased);
- reads `//netloc` up to `/`, `?` or `#` when present;
- strips userinfo up to the last `@`, splits a `:port` suffix, and accepts a
  bracketed IPv6 host only when `std.sys.IpAddr.parse` validates the address;
- lowercases the host and keeps the path before `?`/`#` (empty path becomes `/`
  when matching robots rules);
- returns an unparseable result only for a malformed bracketed IPv6 host.

`preflight` accepts only `http` and `https` with a non-empty netloc.
`robots_allowed` does not restrict the scheme; it builds the robots URL from
whichever scheme and netloc the parser found, and returns `true` without a
request when the URL cannot be parsed or has an empty scheme or netloc.

### Private IP and DNS classification

`host_is_private(host)` trims whitespace, strips one pair of surrounding `[ ]`,
lowercases, removes trailing dots, and then checks:

1. Empty host -> `true`.
2. `localhost`, `localhost.localdomain`, or any name ending in `.localhost` ->
   `true`.
3. An IP literal parsed by `std.sys.IpAddr.parse` -> `true` when it is not
   global.
4. A hostname resolved with `std.sys.Dns.resolve` -> `true` when **any**
   resolved address is not global. DNS failures (`InvalidHost`, `NotFound`,
   `TemporaryFailure`, `ServerFailure`, `OutOfMemory`, `Platform`) return
   `false`; malformed resolved addresses are skipped.

Non-global IPv4 ranges:

- `0.0.0.0/8`, `10.0.0.0/8`, `127.0.0.0/8`, `169.254.0.0/16`,
  `172.16.0.0/12`;
- `192.0.0.0/24` **except** `192.0.0.9/32` and `192.0.0.10/32`, which are
  global;
- `192.0.0.170/31`, `192.0.2.0/24`, `192.168.0.0/16`, `198.18.0.0/15`,
  `198.51.100.0/24`, `203.0.113.0/24`;
- `240.0.0.0/4`, `255.255.255.255/32`;
- `100.64.0.0/10` (CGNAT) is non-global.

Non-global IPv6 ranges:

- `::/128`, `::1/128`, `64:ff9b:1::/48`, `100::/64`;
- `2001::/23` except the global exceptions `2001:1::1/128`,
  `2001:1::2/128`, `2001:3::/32`, `2001:4:112::/48`, `2001:20::/28` and
  `2001:30::/28`;
- `2001:db8::/32`, `2002::/16`, `fc00::/7`, `fe80::/10`.

IPv4-mapped IPv6 addresses (`::ffff:a.b.c.d`) delegate to the IPv4
private-range check. Multicast ranges (`224.0.0.0/4` and `ff00::/8`) are
treated as global. Every lookup is live; there is no private-host cache.

### `robots.txt` parser semantics

`robots_permits(robots_text, url, ua)` follows CPython 3.12
`urllib.robotparser.RobotFileParser.parse` / `can_fetch` behavior:

- Lines have `#` comments stripped, then whitespace trimmed. Blank lines end a
  group; a new `User-agent:` line after rules starts the next group.
- Directive keys are case-insensitive. `User-agent:` lines in one group may
  repeat and accumulate multiple agents. `Disallow:` and `Allow:` lines add
  rules; an empty `Disallow:` value adds an allow-all rule. `Crawl-delay:` and
  `Request-rate:` are ignored (the group is still closed properly); unknown
  directives and rules before any `User-agent:` line are ignored.
- Rule paths and the URL path are percent-decoded (falling back to the raw
  text if decoding fails). Only the URL path is matched; query and fragment
  are ignored, and an empty URL path becomes `/`.
- Group selection tries entries without `*` first in file order and takes the
  **first** whose agent matches; if none matches, it tries `*` entries in file
  order. Agent matching lowercases the user-agent's product token (the text
  before the first `/`) and tests whether it contains the lowercased rule
  agent; `*` matches any agent.
- Within the selected group, rules are checked in file order and the **first**
  matching rule wins: a rule matches when its path is `*` or is a prefix of the
  URL path. If no rule matches (or no group matches), the result is allow.

This is deliberately Python 3.12-compatible rather than a newer robots
standard: there is no longest-match-wins rule, no `$` end anchor, and no
inline `*` pattern matching inside paths. A rule like `Disallow: /*.gif$` is
matched as a literal prefix.

### `robots_allowed(url, cfg)` request

`robots_allowed` builds `scheme://netloc/robots.txt` from the parsed URL (the
netloc keeps any port or userinfo text), then sends one
`bloodtransport.HttpRequest`:

- method `GET`;
- timeout `cfg.robots_timeout_ms`;
- `allow_private = true` and `follow_redirects = true` (a transport hint; the
  caller's `preflight` step has already applied host policy);
- headers equal to `cfg.robots_headers` when that vector is non-empty;
  otherwise a single header `("User-Agent", cfg.user_agent)` is sent.

`cfg.user_agent` is also passed to `robots_permits` when interpreting a `200`
response. Results by response:

- transport error (`resp.error` is `Some`) -> allow;
- status `200` -> decode the body as lossy UTF-8 and return
  `robots_permits(text, url, cfg.user_agent)`;
- status `401` or `403` -> deny;
- any other status (including `404` and `5xx`) -> allow.

**No cache is implemented.** `robots_allowed` and `preflight` make a fresh
`robots.txt` request every time; callers that need caching must add it around
this API.

### `preflight(url, cfg)` result

`preflight` runs the checks in this order:

1. URL parse (malformed bracketed IPv6 host) -> `InvalidUrl`, `detail = "invalid URL"`.
2. Scheme must be `http`/`https` and netloc non-empty -> `UnsupportedScheme`,
   `detail = "unsupported URL scheme: <scheme or ?>"`.
3. When `!cfg.allow_private`, `host_is_private(host)` -> `PrivateAddress`,
   `detail = "private address blocked"`.
4. When `cfg.check_robots`, `robots_allowed(url, cfg)` -> `RobotsDisallowed`,
   `detail = "robots.txt disallowed"`.

An allowed URL returns `PreflightResult { allowed: true, denial: None, detail:
"", host: <parsed host> }`. `host` is the parsed lowercased host when
available (including some unsupported-scheme URLs such as `//host/path`), and
empty when no host could be parsed. `preflight` itself never fetches the target
URL.

## Limits

- No caching, retry, cookie jar or robots.txt memoization is built in.
- The robots parser intentionally reproduces the Python 3.12 robotparser
  semantics described above; it is not an RFC 9309 longest-match engine.
- `preflight` checks only the URL's host before fetching; it does not inspect
  redirect targets or resolved addresses of links inside a response.
- `allow_private = true` only disables this library's private-host check; a
  transport layer may still enforce its own network policy.
- `robots_allowed` returns `true` (allow) when it cannot parse a usable origin
  or encounters most non-200 HTTP statuses, matching the policy above.
- The library reads no environment variables and has no application context
  type; callers map configuration and results to their own output format.

## Installation and use

### Consuming the package from this monorepo

Add the library to another Blood project with:

```sh
blood pkg add github:Winterus20/blood-web@v0.1.0 --path libs/bloodpreflight
```

The upstream repository is `github:Winterus20/blood-web`; replace the owner for your own fork. Keep the tag or revision pinned for reproducible builds.

`bloodpreflight` imports the sibling `bloodtransport` library by workspace name
and declares this manifest:

```blood
Package {
    name: "bloodpreflight"
    version: "0.1.0"
    deps: [
        Dep { name: "bloodtransport", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
}
```

When adding `bloodpreflight` to another workspace, Blood requires authority
approval and prints the grants to add to the consumer's `workspace.blood`:

```blood
grants: [
    Grant { via: ["bloodpreflight", "bloodtransport"], caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Grant { via: ["bloodpreflight", "bloodtransport", "http"], caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Grant { via: ["bloodpreflight", "bloodtransport", "http", "schedule"], caps: [.Clock] }
    Grant { via: ["bloodpreflight", "bloodtransport", "http", "tls"], caps: [.Fs] }
    Grant { via: ["bloodpreflight", "bloodtransport", "http", "tls.io"], caps: [.Fs, .Net] }
]
```

`blood pkg add` fetches `bloodtransport` transitively from the same repository
revision.

### Using the library inside this repository

The root `workspace.blood` lists `libs/*` as members and grants the HTTP stack.
A consumer package (for example `packages/bloodweb`) declares the library it
names directly:

```blood
deps: [
    Dep { name: "bloodtransport", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Dep { name: "bloodpreflight", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
]
```

The workspace grants required by the transitive `http`, `schedule`, `tls` and
`tls.io` packages are the same as in the
[bloodtransport installation notes](../bloodtransport/README.md#installation-and-use).

### Services, capabilities and dependencies

`bloodpreflight` declares no `caps` ceiling in its manifest; its `needs`
clauses are the authority it forwards, and the dependency edge in this
workspace uses `[.Clock, .Fs, .Net, .Process, .Random, .Scheduler]`.
`bloodtransport.Transport` comes from the sibling `bloodtransport` package.

| API | `needs` |
|---|---|
| `robots_permits` | none (pure) |
| `robots_allowed` | `bloodtransport.Transport` |
| `preflight` | `bloodtransport.Transport`, `std.sys.Dns` |
| `host_is_private` | `std.sys.Dns` |

In a binary, `std.sys.Host` supplies `std.sys.Dns`; in tests, provide
`std.sys.Dns.Memory` and a fake `bloodtransport.Transport` layer. Callers of
`robots_allowed` or `preflight` normally declare
`needs { bloodtransport.Transport }` (plus `std.sys.Dns` for `preflight`) and
let the application root provide the concrete transport
(`bloodtransport.Transport.Live` over an `http.Client` stack, or a fake).

## API reference

### `pub struct PreflightConfig`

```blood
pub struct PreflightConfig {
    pub allow_private: bool = false,
    pub check_robots: bool = false,
    pub user_agent: str = "bloodpreflight/0.1",
    pub robots_timeout_ms: u64 = 5000u64,
    pub robots_headers: Vec<(str, str)> = [],
}
```

- `allow_private` — when `false`, private/local addresses are denied by
  `preflight`; when `true`, the private-host check is skipped.
- `check_robots` — when `true`, `preflight` calls `robots_allowed` after the
  scheme and private checks.
- `user_agent` — user agent sent in the default robots request header and used
  to match `robots.txt` rules.
- `robots_timeout_ms` — timeout in milliseconds for the robots request.
- `robots_headers` — optional explicit header vector `(name, value)` for the
  robots request; when non-empty it is used verbatim instead of the single
  default `User-Agent` header.

### `pub enum PreflightDenial`

```blood
pub enum PreflightDenial { InvalidUrl, UnsupportedScheme, PrivateAddress, RobotsDisallowed }
```

- `InvalidUrl` — URL could not be parsed (malformed bracketed IPv6 host).
- `UnsupportedScheme` — scheme is not `http`/`https` or netloc is empty.
- `PrivateAddress` — host is empty, local, private, link-local, non-global or
  resolves to a non-global address.
- `RobotsDisallowed` — the fetched `robots.txt` denies the URL for
  `cfg.user_agent`.

### `pub struct PreflightResult`

```blood
pub struct PreflightResult {
    pub allowed: bool,
    pub denial: Option<PreflightDenial>,
    pub detail: str,
    pub host: str,
}
```

- `allowed` — `true` when fetching may proceed.
- `denial` — `Some` reason when denied, `None` when allowed.
- `detail` — empty when allowed, otherwise one of `"invalid URL"`,
  `"unsupported URL scheme: <scheme or ?>"`, `"private address blocked"` or
  `"robots.txt disallowed"`.
- `host` — parsed lowercased host when available, else empty.

### `pub fn preflight(url: str, cfg: PreflightConfig) -> PreflightResult needs { bloodtransport.Transport, std.sys.Dns }`

Run URL parse/scheme, private-host and optional robots.txt checks in that
order. See the result and order sections above.

### `pub fn robots_allowed(url: str, cfg: PreflightConfig) -> bool needs { bloodtransport.Transport }`

Fetch `<origin>/robots.txt` for `url` and evaluate it using `cfg`. Uses
`cfg.robots_headers` when non-empty, otherwise a single `User-Agent` header
built from `cfg.user_agent`; `cfg.user_agent` is also the user agent matched
against robots rules. Makes a fresh request on every call; transport errors and
statuses other than `200`/`401`/`403` allow the fetch, while `401`/`403` deny.

### `pub fn robots_permits(robots_text: str, url: str, ua: str) -> bool`

Return whether `robots_text` permits fetching `url` for user agent `ua`. Pure
(no services); parser and matching rules are described above.

### `pub fn host_is_private(host: str) -> bool needs { std.sys.Dns }`

Return `true` when `host` is empty, localhost, a private/non-global IP literal,
or a hostname resolving to any non-global address. DNS failures return `false`.
Detailed normalization and ranges are listed above.

## Example

The compiled example lives at
[`examples/preflight_example.blood`](examples/preflight_example.blood) and is
also run as part of the package test suite:

```blood
namespace bloodpreflight.examples

/// Minimal transport returning a canned robots.txt response.
priv layer FakeRobots(move status: u64, move body: str, move expect_url: str): bloodtransport.Transport {
    fn request(req: bloodtransport.HttpRequest) -> bloodtransport.HttpResponse {
        assert req.url == expect_url
        assert req.method == "GET"
        assert req.headers.len() == 1u64
        assert req.headers[0].0 == "User-Agent"
        assert req.headers[0].1 == "examplebot/1.0"
        bloodtransport.HttpResponse {
            status: status,
            body: std.bytes.of_str(body),
            final_url: req.url.clone(),
        }
    }
}

priv layer NoRequest: bloodtransport.Transport {
    fn request(req: bloodtransport.HttpRequest) -> bloodtransport.HttpResponse {
        assert false
        bloodtransport.HttpResponse { error: Option.Some("unexpected request") }
    }
}

test "preflight example: generic policy, robots and private hosts" {
    let robots = "User-agent: *\nDisallow: /private\nAllow: /public\n"
    assert !bloodpreflight.robots_permits(robots, "https://example.test/private/page", "examplebot/1.0")
    assert bloodpreflight.robots_permits(robots, "https://example.test/public", "examplebot/1.0")

    provide { std.sys.Dns.Memory } {
        std.sys.DnsTable.set("internal.example", ["10.0.0.5"])
        assert bloodpreflight.host_is_private("internal.example")
        assert bloodpreflight.host_is_private("127.0.0.1")
        assert !bloodpreflight.host_is_private("93.184.216.34")

        let cfg = bloodpreflight.PreflightConfig {
            check_robots: true,
            user_agent: "examplebot/1.0",
            robots_timeout_ms: 2500u64,
        }
        provide { FakeRobots(200u64, robots, "https://example.test/robots.txt") } {
            let denied = bloodpreflight.preflight("https://example.test/private/page", cfg)
            assert !denied.allowed
            assert denied.detail == "robots.txt disallowed"
            assert denied.host == "example.test"

            let ok = bloodpreflight.preflight("https://example.test/public", cfg)
            assert ok.allowed
            assert ok.detail == ""
            assert ok.host == "example.test"

            assert bloodpreflight.robots_allowed("https://example.test/public", cfg)
            assert !bloodpreflight.robots_allowed("https://example.test/private/page", cfg)
        }

        provide { NoRequest } {
            let blocked = bloodpreflight.preflight("http://127.0.0.1:8080/secret",
                bloodpreflight.PreflightConfig {})
            assert !blocked.allowed
            assert blocked.detail == "private address blocked"
            assert blocked.host == "127.0.0.1"

            let allowed = bloodpreflight.preflight("http://127.0.0.1:8080/secret",
                bloodpreflight.PreflightConfig { allow_private: true })
            assert allowed.allowed
            assert allowed.detail == ""
            assert allowed.host == "127.0.0.1"

            let bad_scheme = bloodpreflight.preflight("file:///tmp/data",
                bloodpreflight.PreflightConfig {})
            assert !bad_scheme.allowed
            assert bad_scheme.detail == "unsupported URL scheme: file"

            let bad_url = bloodpreflight.preflight("http://[::1",
                bloodpreflight.PreflightConfig {})
            assert !bad_url.allowed
            assert bad_url.detail == "invalid URL"
        }
    }
}
```

## Running tests

From the repository root:

```sh
blood check libs/bloodpreflight
blood test libs/bloodpreflight
blood test
```

Library tests live in `preflight_tests.blood` and
`examples/preflight_example.blood`; they are deterministic and offline,
covering the robots parser, config-driven preflight decisions, private
IPv4/IPv6 classification, DNS resolution, robots request headers/timeout/status
handling and custom user-agent matching.

## License

MIT — see [LICENSE](../../LICENSE).
