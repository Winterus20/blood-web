# bloodpreflight

`bloodpreflight` implements the pre-fetch safety checks used by `blood-web`:
URL scheme validation, private/link-local IP and DNS classification, the
`--allow-private` / `WEBPY_ALLOW_PRIVATE` policy, a Python 3.12-compatible
`robots.txt` parser, and the `robots_allowed` / `preflight_info` helpers that
combine them. The library is stateless and has no application context type:
every function takes plain values and declares only the services it needs
(`bloodtransport.Transport`, `std.sys.Env`, `std.sys.Dns`).

- **Package name:** `bloodpreflight` (version `0.1.0`)
- **Public namespace:** `bloodpreflight`
- **Example namespace:** `bloodpreflight.examples`

## Features and behavior

- **Private-host detection.** `host_is_private` normalizes the host, recognizes
  loopback names and IP literals, resolves hostnames through `std.sys.Dns`, and
  applies CPython 3.12 `ipaddress.is_global` rules to IPv4 and IPv6 addresses.
- **Allow-private policy.** `allow_private_flag` accepts the explicit flag or
  the `WEBPY_ALLOW_PRIVATE` environment variable (`1`, `true`, `yes`, `on`,
  trimmed and case-insensitive).
- **Robots evaluation.** `robots_permits` parses `robots.txt` text and
  evaluates a URL path for a user agent; `robots_allowed` fetches the origin's
  `/robots.txt` through `bloodtransport.Transport` and applies the status rules.
- **Preflight decision.** `preflight_info` performs the checks in the original
  order and returns either `None` (proceed) or an ordered `bloodjson.JVal`
  object describing why the URL must be skipped.
- **Fresh, cache-free state.** Every call resolves DNS and (when requested)
  fetches `robots.txt` again; no process-global caches are kept.

### URL parsing and scheme checks

`preflight_info` and `robots_allowed` use a small Python `urlsplit`-style
parser, so inputs that Python accepts (for example `http://` or `//host/path`)
produce the same classification and error strings. It:

- reads an optional `scheme:` (ASCII alpha followed by ASCII alphanumerics,
  `+`, `-`, or `.`, lowercased);
- reads `//netloc` up to `/`, `?` or `#` when present;
- strips userinfo up to the last `@`, splits a `:port` suffix, and accepts a
  bracketed IPv6 host only when `std.sys.IpAddr.parse` validates the address;
- lowercases the host and uses the path before `?`/`#` (default `/` for
  `robots_permits`);
- returns an unparseable result only for a malformed bracketed IPv6 host.

`preflight_info` accepts only `http` and `https` with a non-empty netloc.
`robots_allowed` does not restrict the scheme; it builds the robots URL from
whichever scheme and netloc the parser found.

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

Non-global IPv4 ranges (CPython 3.12 semantics with exceptions):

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
treated as global, matching the CPython 3.12 oracle used for parity. Every
lookup is live; there is no private-host cache.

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

### `robots_allowed(url)` request

`robots_allowed` builds `scheme://netloc/robots.txt` from the parsed URL (the
netloc keeps any port or userinfo text), then sends one
`bloodtransport.HttpRequest`:

- method `GET`;
- timeout `5000` ms (internal constant `ROBOTS_TIMEOUT = 5.0` seconds);
- `allow_private = true` and `follow_redirects = true` (the caller's preflight
  step already decided host policy);
- the fixed default headers below, including the internal `ROBOTS_UA` value
  `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like
  Gecko) Chrome/155.0.0.0 Safari/537.36`:

| Header | Value |
|---|---|
| `User-Agent` | `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36` |
| `Accept` | `text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8` |
| `Accept-Language` | `tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7` |
| `Upgrade-Insecure-Requests` | `1` |

Results by response:

- transport error (`resp.error` is `Some`) -> allow;
- status `200` -> decode the body as lossy UTF-8 and return
  `robots_permits(text, url, "web.py")`;
- status `401` or `403` -> deny;
- any other status (including `404` and `5xx`) -> allow.

**No cache is implemented.** `robots_allowed` and `preflight_info` make a fresh
`robots.txt` request every time; callers that need caching must add it around
this API.

### `preflight_info` result object

`preflight_info(url, allow_private, robots)` returns `Option<bloodjson.JVal>`.
`None` means the URL may proceed. `Some(obj)` is an ordered `bloodjson`
object; `bloodjson.dump` serializes its keys in insertion order exactly as
listed below:

| Case | Keys, in order | Values |
|---|---|---|
| Unparseable URL | `error`, `definitive`, `tiny`, `blocked`, `skip_reason` | `"gecersiz URL"`, `true`, `true`, `false`, `"gecersiz URL"` |
| Scheme is not `http`/`https` or netloc is empty | `error`, `definitive`, `tiny`, `blocked`, `skip_reason` | `"desteklenmeyen URL semasi: <scheme or ?>"`, `true`, `true`, `false`, `"gecersiz URL"` |
| Private host while not allowed | `error`, `definitive`, `tiny`, `blocked`, `blocked_url`, `skip_reason` | `"ozel/yerel adres engellendi: <host> (--allow-private ile izin ver)"`, `true`, `true`, `false`, `true`, `"private address blocked"` |
| `robots` is true and robots denies | `error`, `definitive`, `tiny`, `blocked`, `robots_disallowed`, `skip_reason` | `"robots.txt izin vermiyor"`, `true`, `true`, `false`, `true`, `"robots.txt disallowed"` |

The Turkish `error`/`skip_reason` strings are compatibility text preserved
from the original `web.py` output; check `skip_reason` or the boolean keys for
programmatic decisions. Checks run in this order: URL parse, scheme/netloc,
private-host (using `allow_private_flag(allow_private)`), then robots (only
when `robots` is `true` and the host was allowed). `preflight_info` itself does
not fetch the target URL.

## Installation and use

### Consuming the package from this monorepo

Add the library to another Blood project with:

```sh
blood pkg add github:Winterus20/blood-web@v0.1.0 --path libs/bloodpreflight
```

The upstream repository is `github:Winterus20/blood-web`; replace the owner for your own fork. Keep the tag or revision pinned for reproducible builds.

`bloodpreflight` imports two sibling libraries from this repository by
workspace name and declares this manifest:

```blood
Package {
    name: "bloodpreflight"
    version: "0.1.0"
    deps: [
        Dep { name: "bloodtransport", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "bloodjson" }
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

`blood pkg add` fetches `bloodtransport` and `bloodjson` transitively from the
same repository revision.

### Using the library inside this repository

The root `workspace.blood` lists `libs/*` as members and grants the HTTP stack.
A consumer package (for example `packages/bloodweb`) declares the libraries it
names directly:

```blood
deps: [
    Dep { name: "bloodtransport", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Dep { name: "bloodpreflight", caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Dep { name: "bloodjson" }
]
```

The workspace grants required by the transitive `http`, `schedule`, `tls` and
`tls.io` packages are the same as in the
[bloodtransport installation notes](../bloodtransport/README.md#installation-and-use).

### Services, capabilities and dependencies

`bloodpreflight` declares no `caps` ceiling in its manifest; its `needs`
clauses are the authority it forwards, and the dependency edge in this
workspace uses `[.Clock, .Fs, .Net, .Process, .Random, .Scheduler]`.
`bloodtransport.Transport` comes from the sibling `bloodtransport` package and
`bloodjson.JVal` from `bloodjson`.

| API | `needs` |
|---|---|
| `robots_permits` | none (pure) |
| `robots_allowed` | `bloodtransport.Transport` |
| `preflight_info` | `bloodtransport.Transport`, `std.sys.Env`, `std.sys.Dns` |
| `host_is_private` | `std.sys.Dns` |
| `allow_private_flag` | `std.sys.Env` |

In a binary, `std.sys.Host` supplies `std.sys.Env` and `std.sys.Dns`; in tests,
provide `std.sys.Env.Fixed(...)` and `std.sys.Dns.Memory` plus a fake
`bloodtransport.Transport` layer. Callers of `robots_allowed` or
`preflight_info` normally declare `needs { bloodtransport.Transport }` (plus
`std.sys.Env`/`std.sys.Dns` for `preflight_info`) and let the application root
provide the concrete transport (`bloodtransport.Transport.Live` over an
`http.Client` stack, or a fake).

## API reference

### `pub fn robots_permits(robots_text: str, url: str, ua: str) -> bool`

Return whether `robots_text` permits fetching `url` for user agent `ua`. Pure
(no services); parser and matching rules are described above.

### `pub fn robots_allowed(url: str) -> bool needs { bloodtransport.Transport }`

Fetch `<origin>/robots.txt` for `url` and evaluate it for user agent `web.py`.
Makes a fresh request on every call; transport errors and statuses other than
`200`/`401`/`403` allow the fetch, while `401`/`403` deny.

### `pub fn preflight_info(url: str, allow_private: bool, robots: bool) -> Option<bloodjson.JVal> needs { bloodtransport.Transport, std.sys.Env, std.sys.Dns }`

Run URL scheme, private-host and optional `robots.txt` checks. Returns `Some`
with an ordered JSON error object when the URL must not be fetched, or `None`
to proceed. `allow_private` is combined with `WEBPY_ALLOW_PRIVATE` through
`allow_private_flag`; `robots` selects whether `robots_allowed` is called.
`url` must be an absolute `http` or `https` URL.

### `pub fn host_is_private(host: str) -> bool needs { std.sys.Dns }`

Return `true` when `host` is empty, localhost, a private/non-global IP literal,
or a hostname resolving to any non-global address. DNS failures return `false`.
Detailed normalization and ranges are listed above.

### `pub fn allow_private_flag(allow_private: bool) -> bool needs { std.sys.Env }`

Return `true` when `allow_private` is set, or `WEBPY_ALLOW_PRIVATE` is one of
`1`, `true`, `yes`, `on` (trimmed, case-insensitive); otherwise `false`.

### Internal constants (not exported)

The package exposes no public constants, structs or enums. Two private
constants define the robots request: `ROBOTS_TIMEOUT: f64 = 5.0` (converted to
`5000` ms) and `ROBOTS_UA` (the Chrome 155 user-agent string listed above);
the other default headers are the three fixed request headers in the table
above.

## Example

The compiled example lives at
[`examples/preflight_example.blood`](examples/preflight_example.blood) and is
also run as part of the package test suite:

```blood
namespace bloodpreflight.examples

/// Minimal transport returning a canned robots.txt response.
priv layer FakeRobots(move status: u64, move body: str): bloodtransport.Transport {
    fn request(req: bloodtransport.HttpRequest) -> bloodtransport.HttpResponse {
        bloodtransport.HttpResponse {
            status: status,
            body: std.bytes.of_str(body),
            final_url: req.url.clone(),
        }
    }
}

test "preflight example: robots, private hosts and preflight result" {
    let robots = "User-agent: *\nDisallow: /private\nAllow: /public\n"
    assert !bloodpreflight.robots_permits(robots, "https://example.test/private/page", "web.py")
    assert bloodpreflight.robots_permits(robots, "https://example.test/public", "web.py")

    provide { std.sys.Env.Fixed(std.sys.EnvMap.empty()), std.sys.Dns.Memory } {
        std.sys.DnsTable.set("internal.example", ["10.0.0.5"])
        assert bloodpreflight.host_is_private("internal.example")
        assert bloodpreflight.host_is_private("127.0.0.1")
        assert !bloodpreflight.host_is_private("93.184.216.34")
        assert !bloodpreflight.allow_private_flag(false)
        assert bloodpreflight.allow_private_flag(true)

        provide { FakeRobots(200u64, robots) } {
            let denied = bloodpreflight.preflight_info("https://example.test/private/page", false, true)
            let .Some(info) = denied else { assert false; return }
            assert bloodjson.dump(info) == r#"{"error": "robots.txt izin vermiyor", "definitive": true, "tiny": true, "blocked": false, "robots_disallowed": true, "skip_reason": "robots.txt disallowed"}"#

            let all_clear = bloodpreflight.preflight_info("https://example.test/public", false, true)
            assert all_clear is .None

            let blocked = bloodpreflight.preflight_info("http://127.0.0.1:8080/secret", false, false)
            let .Some(private_info) = blocked else { assert false; return }
            assert bloodjson.dump(private_info) == r#"{"error": "ozel/yerel adres engellendi: 127.0.0.1 (--allow-private ile izin ver)", "definitive": true, "tiny": true, "blocked": false, "blocked_url": true, "skip_reason": "private address blocked"}"#
        }
    }
}
```

## Running tests

From the repository root:

```sh
blood check
blood test libs/bloodpreflight
blood test
```

Package tests live in `preflight_tests.blood` and
`examples/preflight_example.blood`; they are deterministic and offline,
covering the robots parser, request headers/timeout options, private IPv4/IPv6
classification, DNS resolution, allow-private environment handling, preflight
result key order and exact JSON strings.

## License

MIT — see [LICENSE](../../LICENSE).
