# bloodextract

`bloodextract` turns an HTML document into readable article text plus optional
metadata. It is a pure-Blood, offline library with no host I/O, network or
capability requirements: pass the HTML string, the page URL and an
`ExtractOptions` value, and receive a structured `Extracted` result with a
document title, either Markdown or plain text, optional metadata and a
`selector_found` flag. The package is published as `bloodextract` and exports
the single public namespace `bloodextract`.

## Features

- Markdown main-content extraction with boilerplate pruning, chrome removal,
  heading injection and Markdown link/image cleanup.
- Plain-text (raw) extraction: chrome removal followed by newline-joined text
  nodes.
- Optional CSS selector scoping with an explicit `selector_found` boolean and a
  deterministic fallback root when the selector does not match.
- Optional metadata recovery from `<title>`, `<h1>`, `<meta>` tags and JSON-LD
  (`application/ld+json`) scripts, returned as an ordered `bloodjson.JVal`
  object with the keys `title`, `author`, `published_date`, `sitename`,
  `language` and `image`.
- Optional character-count truncation of the extracted text (`max_chars`).
- Coarse stopword-based language fallback (English, Turkish, German, French,
  Spanish, Italian, Portuguese and Dutch) when `<html lang>` is absent.
- No hidden state and no capabilities or services: every call is deterministic
  and offline.

## Package and namespaces

| Package | Public namespace | Dependencies |
|---|---|---|
| `bloodextract` | `bloodextract` | `bloodhtml` (`bloodhtml`), `bloodjson` (`bloodjson`), `bloodtext` (`bloodtext`) |

The dependencies are ordinary path dependencies in the workspace, and none of
them declare capabilities. `bloodextract` itself declares no `needs`, `fails`
or `caps`; it never touches the filesystem, clock, environment or network.

## Installation and use

### Locally from the workspace

Inside a workspace that contains this repository, depend on the member by name:

```blood
Package {
    name: "my-app"
    entry: "myapp.main"
    deps: [
        Dep { name: "bloodextract" }
    ]
}
```

### From the `blood-web` monorepo

Add this library to another Blood project with the repository URL, a pinned tag
and the package path:

```sh
blood pkg add github:Winterus20/blood-web@v0.1.0 --path libs/bloodextract
```

The upstream repository is `github:Winterus20/blood-web`; replace the owner for your own fork. Keep the tag or revision pinned for reproducible builds.

For a package outside this workspace, `blood pkg add` records a `.Git`
dependency and Blood fetches the transitive workspace members (`bloodhtml`,
`bloodjson`, `bloodtext`) from the same repository revision.

## API reference

Public namespace: `bloodextract`.

### `ExtractOptions`

```blood
pub struct ExtractOptions {
    pub selector: Option<str> = Option.None,
    pub raw: bool = false,
    pub include_metadata: bool = true,
    pub max_chars: Option<u64> = Option.None,
}
```

| Field | Type | Default | Description |
|---|---|---|---|
| `selector` | `Option<str>` | `Option.None` | Optional CSS selector. `Option.Some(sel)` scopes extraction to the first matching element; `Option.None` chooses and prunes a fallback root. |
| `raw` | `bool` | `false` | `true` returns plain text without Markdown rendering, heading injection or metadata. `false` returns Markdown. |
| `include_metadata` | `bool` | `true` | When `true` and `raw` is `false`, recover the document metadata object. Otherwise `metadata` is an empty object. |
| `max_chars` | `Option<u64>` | `Option.None` | When `Option.Some(n)`, truncate the final `text` to at most `n` Unicode code points with `bloodtext.truncate_chars`. Title and metadata are not affected. |

### `Extracted`

```blood
pub struct Extracted {
    pub title: str,
    pub text: str,
    pub metadata: bloodjson.JVal,
    pub selector_found: bool,
}
```

| Field | Type | Description |
|---|---|---|
| `title` | `str` | Document title: the trimmed text of the first `<title>` element, or the empty string when absent. It is never replaced or promoted from metadata. |
| `text` | `str` | Extracted body: normalized Markdown (with optional heading injection) when `raw` is `false`, or chrome-stripped newline-joined plain text when `raw` is `true`, optionally truncated by `max_chars`. Empty string when the root has no text. |
| `metadata` | `bloodjson.JVal` | Ordered JSON object from `bloodjson`. Populated when `include_metadata` is `true` and `raw` is `false`; otherwise `{}`. |
| `selector_found` | `bool` | `true` when `selector` is `Option.None` or the selector matched an element; `false` when a selector was supplied and did not match (the fallback root is then used). |

### `extract`

```blood
pub fn extract(html: str, url: str, options: ExtractOptions) -> Extracted
```

Extracts readable text, title, metadata and selector status from `html`. It is
pure and infallible (no `fails` clause, no `needs`).

| Parameter | Description |
|---|---|
| `html` | HTML source text, already decoded to `str` (use `bloodhtml.charset` if you need charset detection from bytes). |
| `url` | Page URL. Used only as the `sitename` metadata fallback host; links in the output are unwrapped to their text and images are dropped, so the URL is not used to resolve URLs. |
| `options` | `ExtractOptions` controlling selector scoping, raw mode, metadata inclusion and text truncation. |

The returned `Extracted.metadata` is a `bloodjson.JVal`; inspect it with
`bloodjson.dump`, `bloodjson.get`, `bloodjson.has`, `bloodjson.str_or`,
`bloodjson.bool_or` or the other helpers from `bloodjson`.

## Behavior

### Mode matrix

| `selector` | `raw` | `include_metadata` | Root | `text` | `metadata` | Heading injection |
|---|---|---|---|---|---|---|
| `None` | `false` | `true` | Fallback root | Markdown + cleanup, normalized | Document metadata object | Yes (first `<h1>`) |
| `None` | `false` | `false` | Fallback root | Markdown + cleanup, normalized | `{}` | Yes |
| `None` | `true` | either | Fallback root | Chrome-stripped newline-joined text | `{}` | No |
| `Some(sel)` matched | `false` | `true` | Selected element | Markdown + cleanup, normalized | Document metadata object | No |
| `Some(sel)` matched | `false` | `false` | Selected element | Markdown + cleanup, normalized | `{}` | No |
| `Some(sel)` matched | `true` | either | Selected element | Chrome-stripped newline-joined text | `{}` | No |
| `Some(sel)` missing | `false` | `true` | Fallback root | Markdown + cleanup, normalized | Document metadata object | No |
| `Some(sel)` missing | `false` | `false` | Fallback root | Markdown + cleanup, normalized | `{}` | No |
| `Some(sel)` missing | `true` | either | Fallback root | Chrome-stripped newline-joined text | `{}` | No |

Key consequences:

- Supplying any selector — even one that does not match — disables boilerplate
  pruning and heading injection, and reports the match result through
  `selector_found` rather than through the metadata object.
- Raw mode never returns metadata and never renders Markdown.
- Metadata is recovered from the full document when requested, even if the text
  comes from a selected subtree.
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

Selectors use the subset implemented by `bloodhtml`:

- comma-separated selector groups,
- descendant (`A B`) and direct-child (`A > B`) combinators,
- simple selectors with a tag name, `.class`, `#id`, `[attr]` and
  `[attr=value]` (quoted or unquoted value), and any combination of those.

Pseudo-classes, sibling combinators (`+`, `~`), wildcard `*` and attribute
operators other than `=` are not supported and simply do not match.

### Metadata (when `include_metadata` is true and `raw` is false)

`metadata` is an ordered `bloodjson` object. Keys are inserted in exactly this
order and omitted when their value is empty:

| Key | Sources and precedence |
|---|---|
| `title` | `og:title` when non-empty and different from `<title>`; else JSON-LD `headline` when non-empty and equal to `<title>` or the first `<h1>`; else first `<h1>`; else `og:title`; else `<title>`. |
| `author` | `<meta name="author">`; else JSON-LD `author` (string, object `name`, or first array item with a string value or object `name`). |
| `published_date` | `<meta name="date">`; else `<meta property="article:published_time">`; else JSON-LD `datePublished`; else JSON-LD `dateCreated`. Returned as recovered. |
| `sitename` | `<meta property="og:site_name">`; else the host of `url` (between `://` and the next `/`). |
| `language` | `<html lang="...">` truncated at the first `-`; else the stopword guess described below. |
| `image` | `<meta property="og:image">`. |

Metadata values are returned without length limits or date slicing; callers
that need fixed caps can truncate them with `bloodtext.truncate_chars`.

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
is cleaned with Unicode whitespace stripping and the guess is made as follows:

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
   link cleanup, heading injection or metadata happens.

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
7. **Truncation** (only when `max_chars` is `Option.Some(n)`): truncate the final
   text to `n` Unicode code points with `bloodtext.truncate_chars`.

Raw text and Markdown text follow the same truncation step; `title`,
`metadata` and `selector_found` are computed from the full extraction.

## Limits and deviations

- **Heuristic extraction.** Non-raw output is a readability-style heuristic
  rather than a full text-density classifier. It uses the fixed fallback root
  chain, chrome/boilerplate pruning and Markdown conventions above; complex
  real-world pages can differ in extracted length, heading structure and
  metadata choices from other extractors.
- **No readability scoring.** There is no paragraph-density or link-density
  scoring; root selection is the fixed fallback chain above, plus the explicit
  selector when provided.
- **Limited metadata surface.** Only the six keys in the metadata table are
  produced. There is no canonical URL, description, tags or date parsing;
  `published_date` is returned as recovered. Values have no built-in length
  limits.
- **Broad pruning keywords.** Boilerplate matching is substring-based on
  class/id, so content with classes containing words such as `share`, `comment`,
  `metadata` or `toc` can be removed in non-raw, no-selector mode. Use a
  selector to bypass pruning when that is undesirable.
- **Simple HTML pattern scans.** `<meta>`, `<html lang>` and JSON-LD scanning
  work on the raw HTML string with the limitations described above; they do not
  use the parsed DOM.
- **Parsed-tree inputs.** `html` must already be decoded to `str`; charset
  detection from bytes is the caller's job (`bloodhtml.charset`).
- **Whitespace and tokenization.** Output preserves the newline/spacing
  conventions of `bloodhtml.to_markdown` and `bloodhtml.text_content`; no
  additional language models, scoring or network fallbacks are applied.

## Example

The compiled example lives in [`examples/usage.blood`](examples/usage.blood):

```blood
namespace bloodextract.examples

/// Extract a page in Markdown mode and return `(title, text, metadata)`.
pub fn article(html: str, url: str) -> (str, str, bloodjson.JVal) {
    let out = bloodextract.extract(html, url, bloodextract.ExtractOptions {})
    (out.title, out.text, out.metadata)
}

/// Extract only a CSS-selected subtree as raw text and report whether it matched.
pub fn selected_raw(html: str, url: str, selector: str) -> (str, bool) {
    let opts = bloodextract.ExtractOptions { selector: Option.Some(selector.clone()), raw: true }
    let out = bloodextract.extract(html, url, opts)
    (out.text, out.selector_found)
}

/// Extract the visible text of a page without Markdown rendering or metadata.
pub fn plain_text(html: str, url: str) -> str {
    let opts = bloodextract.ExtractOptions { raw: true, include_metadata: false }
    bloodextract.extract(html, url, opts).text
}

/// Extract Markdown text capped at `max_chars` characters, without metadata.
pub fn preview(html: str, url: str, max_chars: u64) -> str {
    let opts = bloodextract.ExtractOptions { include_metadata: false, max_chars: Option.Some(max_chars) }
    bloodextract.extract(html, url, opts).text
}

priv enum ExampleErr { Failed { msg: str } }

priv fn expect(cond: bool, msg: str) fails { ExampleErr } {
    if !cond { fail ExampleErr.Failed { msg: msg.clone() } }
}

test "example: markdown, raw, selector and truncation extraction" {
    let html = "<html lang=\"en\"><head><title>Example Post</title><meta name=\"author\" content=\"Ada\"></head><body><nav>Home</nav><article><h1>Example Post</h1><p>Hello <a href=\"/more\">world</a>.</p><aside>Note</aside><div class=\"sidebar\">Sidebar</div></article><footer>End</footer></body></html>"
    let (title, text, metadata) = article(html, "https://example.test/post")
    expect(title == "Example Post", "article title")?
    expect(text == "# Example Post\n\nHello world.", "markdown body")?
    expect(bloodjson.str_or(metadata.clone(), "author", "") == "Ada", "author metadata")?
    expect(bloodjson.str_or(metadata, "language", "") == "en", "language metadata")?

    let raw = plain_text(html, "https://example.test/post")
    expect(raw.contains("Example Post"), "raw keeps article heading")?
    expect(raw.contains("Sidebar"), "raw keeps non-chrome siblings")?
    expect(!raw.contains("Note"), "raw removes chrome")?
    expect(!raw.contains("Home"), "raw drops surrounding navigation")?

    let (selected, found) = selected_raw(html, "https://example.test/post", ".sidebar")
    expect(found, "selector should match .sidebar")?
    expect(selected == "Sidebar", "selected raw text")?

    let preview = preview(html, "https://example.test/post", 5u64)
    expect(preview == "# Exa", "preview is truncated by characters")?
}
```

## Tests

From the repository root, check and run the package tests:

```sh
blood check libs/bloodextract
blood test libs/bloodextract
```

To focus on the namespace directly:

```sh
blood test bloodextract.extract_tests
```

The package tests are deterministic and offline: `extract_tests.blood` covers
raw and Markdown extraction, selector scoping, fallback and `selector_found`,
boilerplate and chrome removal, heading injection, metadata recovery and
precedence, JSON-LD recovery, language guessing, `include_metadata: false` and
`max_chars` truncation. The compiled example in `examples/usage.blood` is
exercised by the same test run.

## License

MIT — see [LICENSE](../../LICENSE).
