#!/usr/bin/env python
"""Deterministic localhost fixture HTTP server for web.py differential harness.

Uses only the Python standard library.  Start with:

    python -m harness.server

The server writes its chosen port to stdout as a single line JSON object and
logs every handled request to a JSONL file.  Request log entries contain the
method, path, selected headers and body.
"""

import argparse
import json
import os
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


SELECTED_HEADERS = (
    "user-agent",
    "accept",
    "accept-language",
    "if-none-match",
    "if-modified-since",
    "content-type",
)


def build_minimal_pdf(text_lines):
    """Build a minimal valid PDF with extractable text using hand-written objects."""
    # Content stream: one Tj per line with a vertical move between lines.
    parts = ["BT", "/F1 12 Tf", "72 720 Td"]
    for i, line in enumerate(text_lines):
        if i:
            parts.append("0 -18 Td")
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        parts.append("(%s) Tj" % escaped)
    parts.append("ET")
    stream = "\n".join(parts).encode("ascii")

    objects = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
    )
    objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % i).encode("ascii")
        out += obj
        out += b"\nendobj\n"
    xref_pos = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for off in offsets[1:]:
        out += ("%010d 00000 n \n" % off).encode("ascii")
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)).encode("ascii")
    out += ("startxref\n%d\n%%%%EOF\n" % xref_pos).encode("ascii")
    return bytes(out)


PDF_LINES = [
    "Hello PDF fixture document with enough extractable text to pass the tiny threshold.",
    "The second line adds more words so that pypdf extraction returns a substantial string.",
    "The third line closes the fixture content and makes the text comfortably longer than 350 characters in total.",
    "The fourth line adds another full sentence of deterministic content for the differential harness PDF check.",
    "The fifth and final line ensures the extracted text is comfortably above the tiny character limit.",
]


class FixtureHandler(BaseHTTPRequestHandler):
    log_path = None
    robots_mode = "allow"
    state = {"flaky": "ok"}

    def log_message(self, fmt, *args):
        pass

    def _write_log(self, method, path, headers, body):
        if not self.log_path:
            return
        try:
            lower = {k.lower(): v for k, v in headers.items()}
            selected = {k: lower[k] for k in SELECTED_HEADERS if k in lower}
            entry = {
                "method": method,
                "path": path,
                "headers": selected,
                "body": body.decode("utf-8", errors="replace") if body else "",
                "ts": round(time.time(), 3),
            }
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _send(self, status, body=b"", headers=None, content_type="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        method = self.command
        body = b""
        if method == "POST":
            length = self.headers.get("Content-Length")
            if length:
                body = self.rfile.read(int(length))
        self._write_log(method, self.path, dict(self.headers), body)

        if path == "/control":
            self._control(parsed.query)
        elif path == "/":
            self._send(200, b"fixture server")
        elif path == "/article":
            self.article()
        elif path == "/flaky":
            if self.state.get("flaky") == "block":
                self._send(403, b"forbidden", content_type="text/plain; charset=utf-8")
            else:
                self.article()
        elif path == "/small":
            self.small()
        elif path == "/raw":
            self.raw()
        elif path == "/selector":
            self.selector()
        elif path == "/links":
            self.links()
        elif path == "/json":
            self.json_()
        elif path == "/text":
            self.text()
        elif path == "/xml":
            self.xml_()
        elif path == "/binary":
            self.binary()
        elif path == "/pdf":
            self.pdf()
        elif path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/article")
            self.end_headers()
        elif path == "/notfound":
            self._send(404, b"")
        elif path == "/forbidden":
            self._send(403, b"forbidden")
        elif path == "/rate":
            self._send(429, b"rate limited")
        elif path == "/unavailable":
            self._send(503, b"unavailable")
        elif path == "/challenge":
            self.challenge()
        elif path == "/empty":
            self._send(200, b"", content_type="text/html; charset=utf-8")
        elif path == "/robots.txt":
            self.robots_txt()
        elif path == "/private":
            self._send(200, b"private content", content_type="text/plain; charset=utf-8")
        elif path == "/etag":
            self.etag()
        elif path == "/slow":
            time.sleep(0.1)
            self._send(200, b"slow ok")
        else:
            self._send(404, b"not found")

    def do_POST(self):
        return self.do_GET()

    def _control(self, query):
        params = urllib.parse.parse_qs(query)
        for k in ("flaky",):
            if k in params and params[k]:
                self.state[k] = params[k][0]
        self._send(200, json.dumps(self.state).encode("utf-8"),
                   content_type="application/json; charset=utf-8")

    def article(self):
        html = """<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="author" content="Ali Veli">
<meta name="date" content="2026-01-15">
<meta property="og:site_name" content="Test Site">
<meta property="og:locale" content="tr_TR">
<title>Long Article Title</title>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"NewsArticle","headline":"Long Article Title","author":{"@type":"Person","name":"Ali Veli"},"datePublished":"2026-01-15"}
</script>
</head>
<body>
<nav>Home</nav>
<article>
<h1>Long Article Headline</h1>
<p>This is the first paragraph of the long article. It contains enough text to avoid the tiny threshold easily when combined with the following paragraphs.</p>
<p>Second paragraph keeps going so that trafilatura has material to extract and the resulting markdown is comfortably above the tiny limit.</p>
<p>Third paragraph finalizes the content with additional words to make the article substantial and useful for differential testing.</p>
</article>
<footer>Footer text</footer>
</body>
</html>"""
        self._send(200, html.encode("utf-8"), content_type="text/html; charset=utf-8")

    def small(self):
        html = ("<!doctype html><html><head><title>Small</title></head><body>"
                "<p>This small page has just enough text to pass the length check.</p>"
                "</body></html>")
        self._send(200, html.encode("utf-8"), content_type="text/html; charset=utf-8")

    def raw(self):
        html = """<!doctype html>
<html><head><title>Raw Page</title></head>
<body>
<nav>Navigation</nav>
<header>Header</header>
<script>var x = 1;</script>
<button>Click me</button>
<main><p>Raw main content only.</p></main>
<footer>Footer</footer>
</body></html>"""
        self._send(200, html.encode("utf-8"), content_type="text/html; charset=utf-8")

    def selector(self):
        # `.content` exists; `.missing` intentionally does not.
        html = """<!doctype html>
<html><head><title>Selector Page</title></head>
<body>
<div class="content"><p>Selected content paragraph one.</p><p>Selected content paragraph two.</p></div>
<p>Other page text that is not selected.</p>
</body></html>"""
        self._send(200, html.encode("utf-8"), content_type="text/html; charset=utf-8")

    def links(self):
        html = """<!doctype html>
<html><head><title>Links</title></head>
<body>
<a href="/relative">Relative</a>
<a href="https://external.example.com/absolute">Absolute</a>
<a href="#fragment">Fragment</a>
<a href="javascript:void(0)">JS</a>
<a href="mailto:a@b.c">Mail</a>
<a href="/relative">Relative duplicate</a>
<a href="../up">Up</a>
</body></html>"""
        self._send(200, html.encode("utf-8"), content_type="text/html; charset=utf-8")

    def json_(self):
        payload = json.dumps({"b": 2, "a": 1}, ensure_ascii=False, separators=(",", ":"))
        self._send(200, payload.encode("utf-8"), content_type="application/json; charset=utf-8")

    def text(self):
        self._send(200, b"hello plain text")

    def xml_(self):
        self._send(200, b"<?xml version='1.0'?><root><item>value</item></root>",
                   content_type="application/xml; charset=utf-8")

    def binary(self):
        self._send(200, b"\x00\x01\x02\x03" * 256, content_type="application/octet-stream")

    def pdf(self):
        self._send(200, build_minimal_pdf(PDF_LINES), content_type="application/pdf")

    def challenge(self):
        html = ("<!doctype html><html><head><title>Just a moment</title></head>"
                "<body><p>Checking your browser before accessing the site.</p></body></html>")
        self._send(200, html.encode("utf-8"), content_type="text/html; charset=utf-8")

    def robots_txt(self):
        if self.robots_mode == "forbid":
            self._send(403, b"robots forbidden")
        else:
            # NOTE: Python 3.12 urllib.robotparser uses the first matching
            # rule, so the specific Disallow must precede Allow: /.
            body = b"User-agent: *\nDisallow: /private\nAllow: /\n"
            self._send(200, body)

    def etag(self):
        etag = '"abc123"'
        last_modified = "Wed, 01 Jan 2026 00:00:00 GMT"
        inm = self.headers.get("If-None-Match")
        ims = self.headers.get("If-Modified-Since")
        if (inm and inm == etag) or (ims and ims == last_modified):
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Last-Modified", last_modified)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("ETag", etag)
        self.send_header("Last-Modified", last_modified)
        body = b"etag content"
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def make_handler(log_path, robots_mode="allow"):
    class H(FixtureHandler):
        pass
    H.log_path = log_path
    H.robots_mode = robots_mode
    H.state = {"flaky": "ok"}
    return H


def main(argv=None):
    ap = argparse.ArgumentParser(prog="harness.server")
    ap.add_argument("--port", type=int, default=0, help="port (0 for ephemeral)")
    ap.add_argument("--log", default="request.log.jsonl", help="request log path")
    ap.add_argument("--robots-mode", default="allow", choices=["allow", "forbid"],
                    help="robots.txt mode (allow = normal rules, forbid = HTTP 403)")
    args = ap.parse_args(argv)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.log, args.robots_mode))
    host, port = server.server_address
    print(json.dumps({"host": host, "port": port, "log": args.log, "robots_mode": args.robots_mode}),
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
