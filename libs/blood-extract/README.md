# blood-extract

`blood-extract` turns an HTML document into readable article text plus lightweight
metadata. It is a pure-Blood library with no host I/O, network or capability
requirements: give it the HTML string, the page URL and an optional CSS selector,
and choose between a Markdown article rendering (non-raw) or newline-joined
visible text (raw). The package is published as `blood-extract` and exports the
single public namespace `bloodextract`.

## Features

- Markdown main-content extraction with boilerplate pruning, chrome removal,
  heading injection and Markdown link/image cleanup.
- Raw plain-text extraction that mirrors the reference pipeline: chrome removal
  followed by newline-joined text nodes.
- Optional CSS selector scoping with an explicit `selector_found` result flag and
  a deterministic fallback root when the selector does not match.
- Metadata recovery from `<title>`, `<h1>`, `<meta>` tags and JSON-LD
  (`application/ld+json`) scripts, returned as an ordered `bloodjson.JVal`
  object.
- Coarse stopword-based language fallback (English, Turkish, German, French,
  Spanish, Italian, Portuguese and Dutch) when `<html lang>` is absent.
- No hidden state and no capabilities or services: every call is deterministic
  and offline.

## Package and namespaces

| Package | Public namespace | Dependencies |
|---|---|---|
| `blood-extract` | `bloodextract` | `blood-html` (`bloodhtml`), `blood-pyjson` (`bloodjson`), `blood-textcompat` (`bloodtext`) |

The dependencies are ordinary path dependencies in the workspace, and none of
them declare capabilities. `blood-extract` itself declares no `needs`, `fails`
or `caps`; it never touches the filesystem, clock, environment or network.

## Installation and use

### From the `blood-web` monorepo

Add this library to another Blood project with the repository URL, a pinned tag
and the package path:

```sh
blood pkg add github:<owner>/blood-web@v0.1.0 --path libs/blood-extract
```

`<owner>` is a placeholder for the GitHub user or organization that hosts this
repository (or your fork); replace it with the real account name, for example
`github:acme/blood-web@v0.1.0`. Keep the tag or revision pinned for reproducible
builds.

### Locally from the workspace

Inside a workspace that contains this repository, depend on the member by name:

```blood
Package {
    name: "my-app"
    entry: "myapp.main"
    deps: [
        Dep { name: "blood-extract" }
    ]
}
```

For a package outside this workspace, point `source` at the checkout or add it
with `blood pkg add ../blood-web/libs/blood-extract`:

```blood
Dep { name: "blood-extract", source: .Path { path: "../blood-web/libs/blood-extract" } }
```

## API reference

Public namespace: `bloodextract`.

### `Extracted`

```blood
pub struct Extracted {
    pub title: str,
    pub text: str,
    pub meta: bloodjson.JVal,
}
```

| Field | Type | Description |
|---|---|---|
| `title` | `str` | Page title. In non-raw, no-selector extraction with at least 200 characters of final text, this is the metadata title (truncated to 300 characters); otherwise it is the trimmed `<title>` text (or empty). |
| `text` | `str` | Extracted body: normalized Markdown in non-raw mode, or newline-joined plain text in raw mode. Empty string when the root has no text. |
| `meta` | `bloodjson.JVal` | Ordered JSON object from `blood-pyjson`. General metadata in non-raw, no-selector mode; `{"selector_found": bool}` whenever a selector is supplied (both raw and non-raw); `{}` in raw mode without a selector. |

### `extract`

```blood
pub fn extract(html: str, url: str, selector: Option<str>, raw: bool) -> Extracted
```

Extracts readable text and metadata from `html`. It is pure and infallible (no
`fails` clause, no `needs`).

| Parameter | Description |
|---|---|
| `html` | HTML source text, already decoded to `str` (use `bloodhtml.charset` if you need charset detection from bytes). |
| `url` | Page URL. Used only as the `sitename` fallback host; links in the output are unwrapped to their text and images are dropped, so the URL is not used to resolve URLs. |
| `selector` | Optional CSS selector. `Option.Some(sel)` scopes extraction to the first matching element; `Option.None` selects and prunes a fallback root. |
| `raw` | `true` returns plain text without Markdown rendering or general metadata. `false` returns Markdown with metadata. |

The returned `Extracted.meta` is a `bloodjson.JVal`; inspect it with
`bloodjson.dump`, `bloodjson.get`, `bloodjson.has`, `bloodjson.str_or`,
`bloodjson.bool_or` or the other helpers from `blood-pyjson`.

## Behavior

### Mode matrix

| `selector` | `raw` | Root | `text` | `meta` | Heading injection | Metadata |
|---|---|---|---|---|---|---|
| `None` | `false` | Fallback root | Markdown + cleanup, normalized | General metadata object | Yes (first `<h1>`) | Yes |
| `None` | `true` | Fallback root | Chrome-stripped newline-joined text | `{}` | No | No |
| `Some(sel)` matched | `false` | Selected element | Markdown + cleanup, normalized | `{"selector_found": true}` | No | No |
| `Some(sel)` matched | `true` | Selected element | Chrome-stripped newline-joined text | `{"selector_found": true}` | No | No |
| `Some(sel)` missing | either | Fallback root | Same pipeline as above for the selected root | `{"selector_found": false}` | No | No |

Key consequences:

- Supplying any selector — even one that does not match — disables general
  metadata, boilerplate pruning and heading injection, and always returns
  `{"selector_found": bool}` as the metadata object.
- Raw mode never returns general metadata and never renders Markdown.
- The root element itself is never removed as boilerplate or chrome; chrome
  removal applies to its descendants. Selecting `header` or `nav` therefore
  keeps that element's own text while stripping nested chrome.

### Root selection

When `selector` is `Option.Some(sel)`, the first element matching `sel` is used.
If it does not match, or when `selector` is `Option.None`, the fallback root is
chosen in this order:

1. the first `article` element,
2. the first `main` element,
3. the first `[role=main]` element,
4. the first match among `#content`, `#main`, `#article` (in that order),
5. the first `body` element,
6. the parsed document itself.

### CSS selectors

Selectors use the subset implemented by `blood-html`:

- comma-separated selector groups,
- descendant (`A B`) and direct-child (`A > B`) combinators,
- simple selectors with a tag name, `.class`, `#id`, `[attr]` and
  `[attr=value]` (quoted or unquoted value), and any combination of those.

Pseudo-classes, sibling combinators (`+`, `~`), wildcard `*` and attribute
operators other than `=` are not supported and simply do not match.

### Metadata (non-raw, no selector only)

`meta` is an ordered `bloodjson` object. Keys are inserted in exactly this
order and omitted when their value is empty:

| Key | Sources and precedence | Limit |
|---|---|---|
| `title` | `og:title` when non-empty and different from `<title>`; else JSON-LD `headline` when equal to `<title>` or the first `<h1>`; else first `<h1>`; else `og:title`; else `<title>`. | 300 characters |
| `author` | `<meta name="author">`; else JSON-LD `author` (string, object `name`, or first array item with a string value or object `name`). | 200 characters |
| `published_date` | `<meta name="date">`; else `<meta property="article:published_time">`; else JSON-LD `datePublished`; else JSON-LD `dateCreated`. If longer than 10 bytes, the first 10 bytes are kept (an ISO `YYYY-MM-DD` prefix). | 60 characters |
| `sitename` | `<meta property="og:site_name">`; else the host of `url` (between `://` and the next `/`). | 200 characters |
| `language` | `<html lang="...">` truncated at the first `-`; else the stopword guess described below. | 40 characters |
| `image` | `<meta property="og:image">`. | 500 characters |

Limits are applied as Unicode code-point truncation (`bloodtext.truncate_chars`)
when the input is longer than the byte limit.

The `<meta>` scanner is deliberately lightweight: it matches lowercased
`name="..."` or `property="..."` patterns, then the next lowercase double-quoted
`content="..."` after that point. Tags that use single quotes, uppercase
`CONTENT=`, or place `content` before `name`/`property` are not recognized.

JSON-LD recovery scans every `<script ...>` tag whose opening tag contains
`application/ld+json`, accepts a top-level object, a top-level array, or an
object with an `@graph` array, ignores invalid JSON, and selects the first
object whose `@type` (string or array of strings) contains `article`
case-insensitively. This matches `Article`, `NewsArticle`, `ScholarlyArticle`
and similar names, but not types such as `BlogPosting` that do not contain the
substring `article`.

### Language heuristic

When no usable `<html lang="...">` attribute exists, the document's text content
is cleaned with Python-compatible whitespace stripping and the guess is made as
follows:

- Return nothing when the cleaned text is shorter than 100 bytes.
- Sample at most the first 4,000 characters and split on Unicode whitespace.
- Lowercase each token and strip leading/trailing ASCII whitespace and the
  punctuation characters `" ' ( ) , . : ; [ ] { }`.
- Count matches against fixed stopword lists for `en`, `tr`, `de`, `fr`, `es`,
  `it`, `pt` and `nl`.
- Return the language with the highest count when it is at least 2; ties favor
  the earlier language in the order `en`, `tr`, `de`, `fr`, `es`, `it`, `pt`,
  `nl`. Return nothing on lower counts.

Only double-quoted lowercase `lang="..."` on the first `<html ...>` tag is
recognized; a region suffix is removed at the first `-` (for example `tr-TR`
becomes `tr`). `en-US` is normalized to `en`.

### Raw mode

1. Take the selected or fallback root, then remove chrome descendants:
   `script`, `style`, `noscript`, `svg`, `template`, `iframe`, `form`, `nav`,
   `footer`, `header`, `aside`, `button`, `select` and `dialog`.
2. Render `bloodhtml.text_content(root, "\n")`: each non-empty text node is
   stripped and joined with newline separators.
3. Trim the result. `title` still comes from `<title>`. No Markdown conversion,
   link cleanup, heading injection or general metadata happens.

Raw mode mirrors the reference browserless extraction pipeline and is intended
to match its plain-text output on tested pages.

### Non-raw Markdown mode

1. **Boilerplate pruning** (only when no selector was supplied): remove any
   element whose lowercased `"class id"` string contains one of
   `navbox`, `vertical-navbox`, `ambox`, `mw-editsection`, `catlinks`,
   `printfooter`, `mw-jump-link`, `sitesub`, `contentsub`, `authority-control`,
   `toc`, `mw-indicators`, `metadata`, `breadcrumb`, `sidebar`, `navigation`,
   `share`, `social`, `cookie`, `newsletter`, `advert`, `related-post`,
   `comment`, `mw-authority-control`. Matching is substring-based, so classes
   such as `comment-list` or `share-buttons` are pruned as well.
2. **Chrome removal**: remove the same chrome descendants listed for raw mode.
3. **Markdown rendering**: convert the tree with `bloodhtml.to_markdown`
   (headings, paragraphs, lists, links, emphasis, code, blockquotes, tables).
4. **Link cleanup**: drop Markdown image links (`![alt](url)`) and replace
   Markdown links `[text](url)` with their visible `text`.
5. **Normalization**: strip a leading YAML front-matter block delimited by
   `---` ... `---`, collapse runs of three or more newlines to two, trim trailing
   whitespace on each line while keeping intentional blank lines, and trim the
   ends.
6. **Heading injection** (only when no selector was supplied): take the first
   `<h1>` text from the full document. If it is non-empty and the rendered text
   does not already start with `"# "`, prepend `"# <h1>\n\n"`.

### Title promotion threshold

The private constant `TRAFILATURA_MIN_CHARS` is `200`. In non-raw mode without a
selector, after heading injection, if the final text is at least 200 Unicode
code points (`bloodtext.char_len(text) >= 200`), `Extracted.title` becomes the
metadata `title` value (falling back to `<title>`); otherwise `Extracted.title`
is the trimmed `<title>` text unchanged. This threshold controls title selection,
not truncation: metadata fields are truncated separately by the limits listed
above.

## Limits and deviations

- **Heuristic approximation of trafilatura.** Non-raw output is a native
  readability-style heuristic, not a byte-identical port of Python
  trafilatura + BeautifulSoup + markdownify. It uses the same fallback root
  order, chrome/boilerplate pruning and Markdown conventions, but complex real
  pages can differ in extracted length, heading structure and metadata choices.
- **Raw mode.** Raw extraction mirrors the reference `get_text`-style pipeline
  and is intended to match it on tested pages; it is still implemented over the
  local tokenizer/tree builder in `blood-html`.
- **No readability scoring.** There is no paragraph-density or link-density
  scoring; root selection is the fixed fallback chain above, plus the explicit
  selector when provided.
- **Limited metadata surface.** Only the six keys in the metadata table are
  produced. There is no canonical URL, description, tags or date parsing beyond
  keeping the leading `YYYY-MM-DD`-style bytes.
- **Broad pruning keywords.** Boilerplate matching is substring-based on
  class/id, so content with classes containing words such as `share`, `comment`,
  `metadata` or `toc` can be removed in non-raw, no-selector mode. Use a
  selector to bypass pruning when that is undesirable.
- **Simple HTML pattern scans.** `<meta>`, `<html lang>` and JSON-LD scanning
  work on the raw HTML string with the limitations described above; they do not
  use the parsed DOM.

## Example

The compiled example lives in [`examples/usage.blood`](examples/usage.blood):

```blood
namespace bloodextract.examples

/// Extract a page in Markdown mode and return `(title, text, meta)`.
pub fn article(html: str, url: str) -> (str, str, bloodjson.JVal) {
    let out = bloodextract.extract(html, url, Option.None, false)
    (out.title, out.text, out.meta)
}

/// Extract only a CSS-selected subtree as raw text and report whether it matched.
pub fn selected_raw(html: str, url: str, selector: str) -> (str, bool) {
    let out = bloodextract.extract(html, url, Option.Some(selector.clone()), true)
    (out.text, bloodjson.bool_or(out.meta, "selector_found", false))
}

/// Extract the visible text of a page without Markdown rendering or metadata.
pub fn plain_text(html: str, url: str) -> str {
    bloodextract.extract(html, url, Option.None, true).text
}

priv enum ExampleErr { Failed { msg: str } }

priv fn expect(cond: bool, msg: str) fails { ExampleErr } {
    if !cond { fail ExampleErr.Failed { msg: msg.clone() } }
}

test "example: markdown, raw and selector extraction" {
    let html = "<html lang=\"en\"><head><title>Example Post</title><meta name=\"author\" content=\"Ada\"></head><body><nav>Home</nav><article><h1>Example Post</h1><p>Hello <a href=\"/more\">world</a>.</p><aside>Note</aside><div class=\"sidebar\">Sidebar</div></article><footer>End</footer></body></html>"
    let (title, text, meta) = article(html, "https://example.test/post")
    expect(title == "Example Post", "article title")?
    expect(text == "# Example Post\n\nHello world.", "markdown body")?
    expect(bloodjson.str_or(meta, "author", "") == "Ada", "author metadata")?
    expect(bloodjson.str_or(meta, "language", "") == "en", "language metadata")?

    let raw = plain_text(html, "https://example.test/post")
    expect(raw.contains("Example Post"), "raw keeps article heading")?
    expect(raw.contains("Sidebar"), "raw keeps non-chrome siblings")?
    expect(!raw.contains("Note"), "raw removes chrome")?
    expect(!raw.contains("Home"), "raw drops surrounding navigation")?

    let (selected, found) = selected_raw(html, "https://example.test/post", ".sidebar")
    expect(found, "selector should match .sidebar")?
    expect(selected == "Sidebar", "selected raw text")?
}
```

## Tests

From the repository root, run the workspace checks and tests:

```sh
blood check
blood test
```

To focus on this package's tests:

```sh
blood test bloodextract.extract_tests
```

The package tests are deterministic and offline: `extract_tests.blood` covers raw
and Markdown extraction, selector scoping and fallback, boilerplate and chrome
removal, heading injection, the title-promotion threshold, metadata precedence,
JSON-LD recovery, language guessing and truncation limits.

## License

MIT — see [LICENSE](../../LICENSE).
