# bloodpdftext

`bloodpdftext` extracts plain text from an in-memory PDF byte buffer. It is a
small, pure-Blood library (namespace `bloodpdftext`) built on the foundational
`pdf` package: parse the document, walk its page tree, extract every page's
text independently, join the page texts with a blank line, and trim the final
result. Invalid or corrupt input returns an empty string instead of failing.

- **Package name:** `bloodpdftext` (version `0.1.0`)
- **Public namespace:** `bloodpdftext`
- **Example namespace:** `bloodpdftext.examples`
- **Dependencies:** `pdf` (source `.Blood`)
- **Capabilities:** none — no I/O, network, clock, environment, services or
  failures cross the public API; every call is deterministic and offline.

## Features and behavior

- **One-call extraction.** `extract_text` accepts the raw PDF bytes and returns
  a UTF-8 text string.
- **Independent pages.** After parsing the document and collecting the page
  tree, each page is extracted in isolation. Per-page results are joined with
  `"\n\n"` between consecutive pages and the combined result is trimmed of
  leading and trailing whitespace.
- **Fail-soft input handling.** Parse errors and page-tree collection errors
  return `""`. An extraction error on one page does not abort the call: text
  decoded before the error is kept, and the remaining pages are still processed.
- **Raw content-stream text.** Output follows the `pdf` package's raw text
  extraction: `BT`/`ET`, `Tj`/`TJ`/`'`/`"`, `Td`/`TD`/`T*` and `Tm`, with `\n`
  line breaks in content-stream order and a form-feed (`\x0c`) page terminator
  at the end of each page's buffer. Single-byte fonts are emitted as-is; bytes
  at or above `0x80` are emitted verbatim rather than transcoded.
- **Deterministic fixtures.** Tests build minimal classic-xref PDFs with exact
  byte offsets in memory, so no files, network or external tools are needed.

## Limits

- **No Unicode font decoding.** Type0, Type3, embedded and `/ToUnicode` fonts
  fail extraction (`Error.Unsupported`) for the affected page; the error is
  swallowed and any earlier text on that page is kept. CJK and CID fonts are
  not decoded.
- **No graphics or image text.** Only text-showing operators in page content
  streams are read. Form XObject (`Do`) text, OCR of images, annotations and
  outlines are not extracted.
- **Encrypted PDFs return `""`.** Documents with `/Encrypt` fail parsing.
- **UTF-8 conversion is lossy per page.** A page buffer is converted with
  `Bytes.to_str()`; if it contains bytes that are not valid UTF-8, that page
  contributes an empty string. Bytes emitted verbatim by the `pdf` library are
  assumed to form valid UTF-8 when they are kept.
- **Byte-level limits come from `pdf`.** Documents are processed fully in
  memory under the `pdf` package's bounded parser and text budgets (for
  example a 512 MiB file size cap, 1,000,000 page cap and 256 MiB cumulative
  text-decode/output caps). Oversized or over-budget input fails cleanly rather
  than allocating without bound.
- **Raw page separators are preserved inside the result.** Because each page is
  extracted independently and joined verbatim, a form-feed terminator remains
  inside a multi-page result between the page texts; only leading and trailing
  whitespace is trimmed.

## Installation and use

### Consuming the package from this monorepo

Add the library to another Blood project by pointing at its workspace path
inside the repository:

```sh
blood pkg add github:Winterus20/blood-web@v0.1.0 --path libs/bloodpdftext
```

The upstream repository is `github:Winterus20/blood-web`; replace the owner
for your own fork. Keep the tag or revision pinned for reproducible builds.

### Using the library inside this repository

`libs/bloodpdftext` is already a member of the root `workspace.blood`. A
consumer package declares the workspace dependency by name:

```blood
Package {
    name: "my-app"
    entry: "myapp.main"
    deps: [
        Dep { name: "bloodpdftext" }
    ]
}
```

The package itself declares its dependency on the Blood `pdf` package:

```blood
Package {
    name: "bloodpdftext"
    version: "0.1.0"
    entry: "bloodpdftext.pdftext"
    deps: [
        Dep { name: "pdf", source: .Blood }
    ]
}
```

Then call the namespace directly:

```blood
let data = std.sys.Fs.read("document.pdf")?
let text = bloodpdftext.extract_text(data)
```

## API reference

Public namespace: `bloodpdftext`. The library exposes a single `pub` function
and no public structs, enums or constants.

```blood
pub fn extract_text(data: Vec<u8>) -> str
```

- `data` — the complete PDF file bytes held in memory.
- **Returns** — the extracted plain text with each page's text separated by
  `"\n\n"` and the final string trimmed. Returns `""` when `data` is empty,
  not a PDF, malformed, encrypted, or lacks a readable page tree.
- **Errors** — the function does not declare `fails`. Parse, page-tree and
  per-page extraction errors are handled internally; a page error preserves any
  partial text already extracted for that page.

## Example

The compiled example lives at
[`examples/pdftext_example.blood`](examples/pdftext_example.blood) (namespace
`bloodpdftext.examples`). It builds a minimal one-page PDF in memory and
extracts its text:

```blood
namespace bloodpdftext.examples

/// Extract plain text from PDF bytes (returns an empty string for invalid input).
pub fn extract(data: Vec<u8>) -> str {
    bloodpdftext.extract_text(data)
}

/// Build a minimal valid one-page PDF containing `text` in its content stream.
pub fn single_page_pdf(text: str) -> Vec<u8> {
    // ... minimal catalog, page tree, page and content-stream objects with
    // exact classic-xref byte offsets ...
}

test "pdftext example" {
    let empty = Vec.new<u8>()
    assert extract(empty) == ""
    let pdf = single_page_pdf("Hello from bloodpdftext")
    assert extract(pdf) == "Hello from bloodpdftext"
}
```

The example is compiled by `blood check` and its test runs with the package
test suite.

## Running tests

From the repository root:

```sh
blood check libs/bloodpdftext
blood test libs/bloodpdftext
blood check
blood test
```

The deterministic offline tests in `pdftext_tests.blood` cover empty and
invalid bytes, malformed and truncated PDFs, a minimal valid single-page PDF,
and a two-page PDF fixture.

## License

MIT — see [LICENSE](../../LICENSE).
