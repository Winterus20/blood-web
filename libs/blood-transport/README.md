# blood-transport

`blood-transport` is the small, transport-agnostic HTTP exchange layer used by
`blood-web`. It defines the `Transport` service, the `HttpRequest`/`HttpResponse`
value types, pure helpers for headers, methods, charsets and error text, and a
production `Transport.Live` layer over the `http` package's `http.Client`.
Application code depends only on `bloodtransport.Transport`, so tests can swap
the live network stack for an in-memory fake without changing call sites.

- **Package name:** `blood-transport` (version `0.1.0`)
- **Public namespace:** `bloodtransport`
- **Example namespace:** `bloodtransport.examples`

## Features and behavior

- **One request/response contract.** `Transport.request` is a `shareable`
  service method that takes an `HttpRequest` and always returns an
  `HttpResponse`; it never fails with a Blood error. Non-2xx HTTP statuses are
  ordinary responses, while network/client failures are encoded as
  `status = 0` with `error = Some(message)`.
- **Live HTTP client.** `Transport.Live` maps the request onto `http.Client`,
  follows redirects, buffers normal responses, and enforces a body cap that
  truncates oversized responses instead of failing.
- **Fake-friendly.** Provide any layer implementing `Transport` in tests; no
  sockets, DNS or clock are needed.
- **Pure helpers.** Header lookup, method mapping, Content-Type charset parsing,
  `http.ClientHeaders` conversion and short error formatting are public and
  directly unit-testable.

### `Transport.Live` semantics

`Transport.Live` needs an `http.Client` provider. For each request it:

1. **Method:** `method_from_str(req.method)` lowercases the string and maps
   `GET`, `POST`, `PUT`, `DELETE`, `HEAD`, `PATCH`, `OPTIONS`, `CONNECT` and
   `TRACE` to `http.Method`; empty or unknown methods become `GET`.
2. **Headers and body:** request headers are applied through
   `http.RequestOptions.headers`; a non-empty `req.body` is sent as a byte body.
   An empty body sends no body (including plain `GET`/`HEAD`).
3. **Timeout:** `req.timeout_ms` is copied to every `http.ClientTimeout` phase
   (`connect_ms`, `headers_ms`, `total_ms`, `idle_ms`). `0` means `30000` ms.
4. **Body cap:** `req.max_bytes == 0` uses
   `http.CLIENT_DEFAULT_MAX_RESPONSE_BYTES` (8 MiB, alias of
   `http.FETCH_MAX_BYTES`). Otherwise the response body is limited to
   `req.max_bytes` bytes. If the server sends more, the body is truncated to
   exactly the cap and `size_capped` is `true`.
5. **Redirects:** it calls `http.execute_with_redirects` with
   `RedirectConfig { max_redirects: 20, strip_sensitive_cross_origin: true,
   allow_https_downgrade: true }`. Redirects are followed internally, so the
   provided `http.Client` should be a plain implementation such as
   `http.Client.Live`, `http.Client.Reactor` or `http.Client.Stub`; wrapping it
   in `http.Client.Redirects` is unnecessary (and can hide the final hop URL).
6. **Response mapping:** `status` is widened from `u16` to `u64`; headers come
   from `client_headers_to_vec` (original names, entries in order, values
   decoded as lossy UTF-8); `final_url` is the response URL after redirects
   (falling back to `req.url` when empty); `charset_hint` is the lowercased
   `charset=` parameter of the response `Content-Type`; `error` is `None`.
7. **Oversized responses:** normal responses are read through the buffered
   redirect path with a limit of `max_bytes + 1`. If that reports
   `ResponseError.BodyTooLarge`, the layer falls through to a streaming request
   for the final-hop URL: it opens a fresh `GET` with the original request
   headers and no body, reads at most `max_bytes + 1` bytes, closes the body,
   truncates to `max_bytes` and sets `size_capped = true`. Status, headers,
   final URL and charset hint come from the final hop.
8. **Errors:** any `http.ClientError` from the buffered path, the oversized
   fallback or a mid-body read becomes `HttpResponse { status: 0, error:
   Some(short_err(err)) }` with empty headers/body and default `final_url`.
   `short_err` is `http.ClientError.describe(err)` truncated to at most 160
   UTF-8 bytes on a character boundary.

### Limits and deviations

- `HttpRequest.follow_redirects` is **ignored** by `Transport.Live`: redirects
  are always followed with the fixed 20-hop policy above. To disable redirects,
  provide a different `Transport` (or `http.Client`) stack.
- `HttpRequest.allow_private` is **not** consulted by `Transport.Live`. Private
  addresses are controlled by the provided `http.Client` policy
  (`ClientReactorConfig.allow_private_ips`) and by `blood-preflight`'s SSRF
  check; the live layer does not re-check redirect targets itself.
- `HttpRequest.charset_hint` is not consumed by `Transport.Live`; the response
  `charset_hint` is derived only from the response `Content-Type`.
- The oversized-response fallback re-issues a `GET` from the final URL using
  only the original headers (no request body and no cookies added by the
  client), so an oversized `POST` body is not replayed.
- `parse_content_type_charset` is intentionally small: it lowercases the header
  value, takes the text after the first `charset=`, stops at the first `;`,
  trims whitespace, and returns `None` when empty. It does not unquote quoted
  values or handle RFC 5987 `charset*` parameters.
- `header_get` matches header names with Unicode `std.text.lower`, returning
  the first matching value; semantics are case-insensitive for ASCII names.
- There is no caching, retry policy, cookie jar or decompression in this
  library; those belong to callers or to the provided `http.Client`.

## Installation and use

### Consuming the package from this monorepo

Add the library to another Blood project by pointing at its workspace path
inside the `blood-web` repository:

```sh
blood pkg add github:<owner>/blood-web@v0.1.0 --path libs/blood-transport
```

`<owner>` is a placeholder for the GitHub user or organization hosting this
repository (or your fork); replace it with the real account name, for example
`github:acme/blood-web@v0.1.0`. Keep the tag or revision pinned for
reproducible builds and run `blood pkg lock` afterwards. `blood pkg add` prints
the capability grants required by the dependency graph.

This package itself declares a dependency on the Blood `http` package:

```blood
Package {
    name: "blood-transport"
    version: "0.1.0"
    deps: [
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    ]
}
```

When `blood-transport` is a **fetched** dependency, `http` is transitive and
needs grants in the consumer's workspace manifest (use the `via` names printed
by `blood pkg add`; they start at the dependency you added):

```blood
grants: [
    Grant { via: ["blood-transport", "http"], caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
    Grant { via: ["blood-transport", "http", "schedule"], caps: [.Clock] }
    Grant { via: ["blood-transport", "http", "tls"], caps: [.Fs] }
    Grant { via: ["blood-transport", "http", "tls.io"], caps: [.Fs, .Net] }
]
```

If your code also names `http` types or provides `Transport.Live` directly,
add `http` as a direct dependency (`Dep { name: "http", source: .Blood, caps:
[.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }`) and list the grants
printed by `blood pkg add http`; in a workspace where `http` is direct, the
grants target `http`'s transitive packages (`via: ["http", "schedule"]`,
`via: ["http", "tls"]`, `via: ["http", "tls.io"]`).

### Using the library inside this repository

The root `workspace.blood` lists `libs/*` as members and supplies the HTTP
grants. A consumer package declares:

```blood
Dep { name: "blood-transport", source: .Path { path: "../../libs/blood-transport" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
```

Its functions declare `needs { bloodtransport.Transport }` (and, when they set
up the live client themselves, `needs { http.Client }`). Tests provide a fake
`Transport` layer or `http.Client.Stub` with `provide`.

### Production and test wiring

Any function that performs HTTP exchange depends only on the service:

```blood
fn fetch_page(url: str) -> bloodtransport.HttpResponse needs { bloodtransport.Transport } {
    bloodtransport.Transport.request(bloodtransport.HttpRequest {
        method: "GET",
        url: url,
        headers: [("Accept", "text/html")],
    })
}
```

For a real network client, `http.Client.Live` (and the `http.Client.Host`
bundle) is fail-closed: it refuses plain `http://` and private addresses. A
stack that permits both (matching this workspace's CLI) uses the configurable
reactor:

```blood
let cfg = http.ClientReactorConfig.default()
    .with_allow_http(true)
    .with_allow_private_ips(true)
provide { std.sys.Host, std.tasks.PoolTasks, http.DnsLookup, http.Client.Reactor(cfg) } {
    provide { bloodtransport.Transport.Live } {
        // call bloodtransport.Transport.request(...) here
    }
}
```

Use `http.Client.Host` instead of the manual host/tasks/DNS bundle for
HTTPS-only public traffic, and `http.Client.Stub(http.ClientStubConfig.empty())`
in tests. `http.Client.Host` includes `std.sys.Host` and therefore may only be
provided at a program root (`main`) or a test.

## API reference

### Transport service

```blood
pub shareable service Transport {
    fn request(req: HttpRequest) -> HttpResponse;
}
```

- `Transport.request(req)` — send one HTTP request and return its response.
  The service is `shareable`, so it can be forwarded across tasks; it does not
  declare `fails`, and all transport errors are reported in
  `HttpResponse.error`.

### Request and response types

#### `HttpRequest`

```blood
pub struct HttpRequest {
    pub method: str = "GET",
    pub url: str = "",
    pub headers: Vec<(str, str)> = [],
    pub body: Vec<u8> = [],
    pub timeout_ms: u64 = 0u64,
    pub max_bytes: u64 = 0u64,
    pub allow_private: bool = false,
    pub follow_redirects: bool = true,
    pub charset_hint: Option<str> = Option.None,
}
```

- `method` — HTTP method name; matched case-insensitively by the live layer,
  unknown names default to `GET`.
- `url` — absolute request URL passed to `http.ClientRequest`.
- `headers` — request header `(name, value)` pairs applied in order.
- `body` — request body bytes; sent only when non-empty.
- `timeout_ms` — timeout applied to every client phase; `0` selects the
  `30000` ms default in `Transport.Live`.
- `max_bytes` — response body cap; `0` selects
  `http.CLIENT_DEFAULT_MAX_RESPONSE_BYTES` (8 MiB).
- `allow_private` — policy hint for callers/fakes; `Transport.Live` does not
  consume it (see limits).
- `follow_redirects` — redirect hint for callers/fakes; `Transport.Live`
  always follows redirects (see limits).
- `charset_hint` — optional caller-provided charset hint; not consumed by
  `Transport.Live`.

#### `HttpResponse`

```blood
pub struct HttpResponse {
    pub status: u64 = 0u64,
    pub headers: Vec<(str, str)> = [],
    pub body: Vec<u8> = [],
    pub final_url: str = "",
    pub size_capped: bool = false,
    pub charset_hint: Option<str> = Option.None,
    pub error: Option<str> = Option.None,
}
```

- `status` — HTTP status code, or `0` for a transport failure.
- `headers` — response header `(name, value)` pairs in wire order.
- `body` — response body bytes, truncated at the body cap when `size_capped`.
- `final_url` — URL of the final response after redirects when known, else the
  request URL.
- `size_capped` — `true` when the response body exceeded the cap and was
  truncated.
- `charset_hint` — lowercased `charset` parameter parsed from the response
  `Content-Type`, when present.
- `error` — `Some(short message)` for a transport failure; `None` on any
  completed HTTP exchange (including non-2xx statuses).

### Live layer

```blood
pub layer Transport.Live: Transport needs { http.Client }
```

- Live transport implementation over `http.Client`; follows redirects and
  truncates oversized bodies as described above. Requires an `http.Client`
  provider. See [Installation and use](#installation-and-use) for consumer
  stacks.

### Helpers

```blood
pub fn header_get(resp: HttpResponse, name: str) -> Option<str>
```
- First response header whose name matches `name` case-insensitively (names
  lowercased on both sides); returns the original value cloned, or `None`.

```blood
pub fn is_net_error(resp: HttpResponse) -> bool
```
- `true` when `resp.error` is `Some`.

```blood
pub fn method_from_str(s: str) -> http.Method
```
- Map a method name (lowercased) to `http.Method`; supports `GET`, `POST`,
  `PUT`, `DELETE`, `HEAD`, `PATCH`, `OPTIONS`, `CONNECT`, `TRACE`; unknown or
  empty strings return `http.Method.Get`.

```blood
pub fn parse_content_type_charset(ct: str) -> Option<str>
```
- Extract the first lowercased `charset=` parameter from a `Content-Type`
  value; stops at `;`, trims whitespace, returns `None` if absent or empty.
  Example: `parse_content_type_charset("text/html; charset=UTF-8")` is
  `Some("utf-8")`.

```blood
pub fn client_headers_to_vec(headers: http.ClientHeaders) -> Vec<(str, str)>
```
- Convert `http.ClientHeaders` entries into `Vec<(str, str)>` preserving order
  and header names; non-UTF-8 values are decoded lossily.

```blood
pub fn short_err(err: http.ClientError) -> str
```
- One-line `http.ClientError.describe(err)` text capped at 160 UTF-8 bytes
  (truncation lands on a character boundary). Used for `HttpResponse.error`.

The helper signatures that mention `http` types require the `http` package to
be available in the consuming package; the pure functions are useful in tests
and diagnostics with fakes.

## Example

The compiled example lives at
[`examples/transport_example.blood`](examples/transport_example.blood) and is
also run as part of the package test suite:

```blood
namespace bloodtransport.examples

/// Summarize a response for a log line. Pure helper showing the response accessors.
pub fn response_summary(resp: bloodtransport.HttpResponse) -> str {
    if bloodtransport.is_net_error(resp) {
        let msg = resp.error.clone() ?? "unknown error"
        return "error: ${msg}"
    }
    let ct = bloodtransport.header_get(resp, "content-type") ?? "unknown"
    let cs = resp.charset_hint.clone() ?? "unknown"
    "${resp.status} ${ct} (charset=${cs})"
}

/// Minimal in-memory transport returning one canned response and rejecting empty URLs.
priv layer FakeTransport(move response: bloodtransport.HttpResponse): bloodtransport.Transport {
    fn request(req: bloodtransport.HttpRequest) -> bloodtransport.HttpResponse {
        if req.url.len() == 0u64 {
            return bloodtransport.HttpResponse { status: 0u64, error: Option.Some("missing url") }
        }
        response.clone()
    }
}

test "transport example: fake transport and helpers" {
    assert bloodtransport.parse_content_type_charset("text/html; charset=UTF-8") == .Some("utf-8")
    assert bloodtransport.method_from_str("post") == http.Method.Post

    let headers = Vec.new<(str, str)>()
    headers.push(("Content-Type", "text/html; charset=UTF-8"))
    headers.push(("X-Trace", "demo"))
    let canned = bloodtransport.HttpResponse {
        status: 200u64,
        headers: headers,
        body: std.bytes.of_str("hello"),
        final_url: "https://example.test/final",
        charset_hint: Option.Some("utf-8"),
    }
    provide { FakeTransport(canned) } {
        let req = bloodtransport.HttpRequest {
            method: "GET",
            url: "https://example.test/start",
            headers: [("Accept", "text/html")],
            timeout_ms: 5000u64,
            max_bytes: 1024u64,
        }
        let resp = bloodtransport.Transport.request(req)
        assert !bloodtransport.is_net_error(resp)
        assert bloodtransport.header_get(resp, "content-type") == .Some("text/html; charset=UTF-8")
        assert resp.final_url == "https://example.test/final"
        assert response_summary(resp) == "200 text/html; charset=UTF-8 (charset=utf-8)"
    }
}

test "transport example: live layer over http.Client.Stub" {
    provide { http.Client.Stub(http.ClientStubConfig.empty()) } {
        http.ClientStubCtrl.on_get("/hello", 200u16, "hello")
        provide { bloodtransport.Transport.Live } {
            let req = bloodtransport.HttpRequest {
                method: "GET",
                url: "https://example.test/hello",
                timeout_ms: 2000u64,
                max_bytes: 64u64,
            }
            let resp = bloodtransport.Transport.request(req)
            assert resp.status == 200u64
            assert !resp.size_capped
            assert resp.final_url == "https://example.test/hello"
            assert std.text.from_utf8_lossy(resp.body) == "hello"
            assert resp.error is .None
        }
    }
}
```

## Running tests

From the repository root:

```sh
blood check
blood test libs/blood-transport
blood test
```

The package tests live in `transport_tests.blood` and
`examples/transport_example.blood`; they are deterministic and offline,
covering method/charset/header/error helpers, request mapping, body caps,
network-error mapping and the production `http.Client` wiring.

## License

MIT — see [LICENSE](../../LICENSE).
