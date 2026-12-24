# blood-html

`blood-html` is a small, dependency-light HTML toolkit written in pure Blood:
a quote-aware tokenizer and tolerant tree builder, character-reference
decoding, a CSS selector subset, plain-text and Markdown renderers, link
extraction for HTML and Markdown, and charset-aware byte decoding. It is the
HTML foundation used by `blood-web`'s browserless extraction pipeline, and it
can also be used directly in scrapers, content-processing tools and tests.

- **Package:** `blood-html` (`0.1.0`, workspace member `libs/blood-html`)
- **Namespaces:** `bloodhtml`, `bloodhtml.links`, `bloodhtml.charset`
- **Workspace dependency:** `blood-textcompat` (`bloodtext`), used for
  Python-compatible whitespace trimming and collapsing.

## Features at a glance

| Area | What you get |
|---|---|
| Tokenizer | Quote-aware tag scanning, lowercased attribute names, single/double/unquoted attributes, entity-decoded text and attribute values, comments, skipped declarations, raw-text blocks (`script`, `style`, `noscript`, `template`, `svg`, `iframe`). |
| Tree builder | `Node` tree rooted at an element tagged `#root`, void elements, raw-text elements, implicit closing of open elements on end tags/EOF, recovery from mismatched end tags. |
| Entities | Named references (`amp`, `lt`, `gt`, `quot`, `apos`, `nbsp`) plus decimal and hexadecimal numeric references. |
| Selectors | Comma-separated groups; compound tag/class/id/attribute selectors; descendant (whitespace) and direct-child (`>`) combinators. |
| Text & Markdown | Whitespace-aware `text_content` with a caller-supplied separator; Markdown rendering for headings, paragraphs, lists, links, emphasis, code, pre blocks, blockquotes, rules and simple tables. |
| Links | `extract_links` resolves and deduplicates HTTP(S) links from HTML against a base URL; `md_links` extracts inline Markdown links. |
| Charset | `decode_bytes` with hint -> Content-Type -> strict UTF-8 -> lossy UTF-8 fallback, supporting UTF-8/ASCII aliases, Latin-1, Windows-1252 and UTF-16LE/BE. |

All public functions are pure computations: they declare no `needs` services or
capabilities, perform no I/O, and none of them have a `fails` clause.
`decode_bytes` always returns a string, falling back to lossy UTF-8 at worst.

## Installation and use

### Inside this workspace

The package is already a member of the root `workspace.blood`. From the
repository root:

```sh
blood check
blood test
```

Packages in the workspace depend on it with a path dependency:

```blood
Dep { name: "blood-html", source: .Path { path: "../blood-html" } }
```

and import through its namespaces:

```blood
let doc = bloodhtml.parse("<p>Hello</p>")
let links = bloodhtml.links.extract_links("<a href='/x'>x</a>", "https://example.test/")
let text = bloodhtml.charset.decode_bytes(bytes, Option.Some("text/html; charset=utf-8"), Option.None)
```

### From another Blood project

Add the package from the `blood-web` repository at a pinned tag or revision:

```sh
blood pkg add github:<owner>/blood-web@v0.1.0 --path libs/blood-html
```

`<owner>` is a placeholder for the GitHub user or organization hosting this
repository (or your fork); replace it with the real account name, for example
`github:acme/blood-web@v0.1.0`. Keep the tag or commit pinned for reproducible
builds.

`package.blood` declares `blood-textcompat` as a sibling path dependency
(`../blood-textcompat`). When consuming `blood-html` inside the repository
workspace the dependency resolves automatically. If you vendor the package
outside this monorepo, also vendor `libs/blood-textcompat` next to it (or
update the `Dep` source in `package.blood` to point at where you placed it).

## Behavior and limits

### Tokenizer (`bloodhtml.tokenize`)

`tokenize(html)` scans the input left to right and produces `Token` values:

- **Tag starts:** `<name ...>`. The scanner is quote-aware: `>` inside a single-
  or double-quoted attribute value does not terminate the tag. Attribute names
  are lowercased, attribute values are entity-decoded, and attributes may be
  double-quoted, single-quoted, unquoted or boolean (stored with an empty
  string value). Duplicate attributes are preserved in source order. A trailing
  `/` sets `self_closing` and is removed from the tag body.
- **Tag ends:** `</name>`. The name is captured verbatim and matched
  case-insensitively during parsing.
- **Text:** text between tags; character references are decoded in text tokens
  (`Token.Text`).
- **Comments:** `<!-- ... -->` becomes `Token.Comment` with the raw interior
  text. An unterminated comment extends to the end of the input.
- **Declarations:** sequences starting with `<!D` or `<!d` (for example
  `<!DOCTYPE html>`) are skipped through the next `>`. Other declarations or
  processing instructions (such as `<?xml ...?>` or `<![CDATA[...]]>`) are not
  recognized specially and are tokenized as tag syntax.
- **Raw-text elements:** for `script`, `style`, `noscript`, `template`, `svg`
  and `iframe`, everything up to the matching end tag (case-insensitive,
  optionally followed by whitespace or `>`) is emitted as one `Token.Text`
  without nested tag tokenization and **without entity decoding**.
- `Token.Doctype` exists in the public enum for forward compatibility, but the
  current tokenizer does not emit it (doctypes are skipped).

### Tree builder (`bloodhtml.parse`)

`parse(html)` tokenizes the input and returns the root `Node.Element` with tag
`#root`:

- Element tag names are lowercased.
- **Void elements** never take children and are not pushed on the open-element
  stack: `area`, `base`, `br`, `col`, `embed`, `hr`, `img`, `input`, `link`,
  `meta`, `param`, `source`, `track`, `wbr`. Self-closing syntax (`<br/>`) is
  accepted for them.
- **Raw-text elements** become an `Element` containing at most one raw `Text`
  child with the undecoded body.
- **Implicit closes:** an end tag closes the innermost open element and keeps
  closing ancestors until a matching tag name is found. An end tag with no
  matching open element closes every open element up to the root. At EOF, all
  remaining open elements are closed bottom-up. There are no HTML optional-end-tag
  rules: for example `<p>a<p>b` nests the second `p` inside the first, and
  misnested formatting elements are not reparented.
- Self-closing syntax on a non-void element (`<div/>`) does **not** close it
  immediately; it opens a normal element scope that is closed later by an end
  tag or implicit close.
- Comments are kept as `Node.Comment` children; doctypes are not represented.
- The tree constructors (`new_element`, `new_element_with_attrs`, `text_node`)
  store the tag and attribute names exactly as supplied; only the parser
  lowercases them.

### Entities (`bloodhtml.decode_entities`)

`decode_entities` recognizes:

- Named references: `&amp;` `&lt;` `&gt;` `&quot;` `&apos;` `&nbsp;`
  (`&nbsp;` decodes to U+00A0).
- Decimal numeric references `&#NNN;` and hexadecimal numeric references
  `&#xHHH;` / `&#XHHH;` for code points `1..0x10FFFF` (decoded with
  `std.text.from_scalar`).

Anything else — unknown names, missing semicolons, value `0`, or values above
`0x10FFFF` — is left as literal text. Named references are case-sensitive, and
a terminating `;` is required. Entity decoding is applied to text tokens and
attribute values, but not inside raw-text element bodies.

### Text extraction (`bloodhtml.text_content`)

`text_content(node, sep)` walks the tree depth-first, trims every text node
with Python-compatible whitespace trimming (`bloodtext.py_strip`), skips empty
text and comments, and places `sep` before each non-empty text chunk once any
earlier child has been visited. Consequences:

- Pass `" "` or `"\n"` to join blocks with a separator; pass `""` to
  concatenate adjacent text directly.
- A separator is inserted between every pair of non-empty text chunks, even
  when they are adjacent in the same element and even if punctuation was split
  into a separate text node by an inline element boundary.
- An empty element or comment child can leave a pending separator before the
  next text chunk.
- Internal whitespace inside a single text node is preserved; it is not
  collapsed by `text_content`.

### Selector subset (`bloodhtml.select_one`, `bloodhtml.select_all`)

Supported grammar:

```text
selector   := group ("," group)*
group      := compound ( (" " | ">") compound )*
compound   := [tag] ( "." class | "#" id | "[" attr [ "=" value ] "]" )*
```

- Comma-separated groups form a union. Results are emitted group by group in
  selector order (not merged document order) and are not deduplicated, so
  overlapping groups can return the same node twice.
- `tag` is matched ASCII case-insensitively against the element tag.
- `.class` matches one of the element's class tokens (tokens are separated by
  ASCII spaces and compared case-sensitively; tabs or other whitespace inside
  the `class` attribute are not treated as token separators).
- `#id` matches the `id` attribute exactly (case-sensitive).
- Attribute selectors support presence (`[disabled]`) and equality
  (`[data-kind=x]`, `[data-kind='x']`, `[data-kind="x"]`). Stored attribute
  names are compared lowercase; values are compared case-sensitively. Values
  should not contain `=` because the value is taken after the first `=` split.
- Whitespace between compounds means "descendant at any depth"; `>` means
  "direct child". `>` may be surrounded by spaces (`div > p`).
- Supported compound components may be chained (`div.card.featured`,
  `#main.card`, `a[href]`).

Not supported: sibling combinators (`+`, `~`), universal `*`, pseudo-classes
and pseudo-elements (`:first-child`, `::before`, `:not(...)`), attribute
operators (`~=`, `^=`, `$=`, `*=`, `|=`), and escaping. Selectors using them
either fail to match or treat the unsupported characters as part of a
name/tag. The root node itself is never returned as a match; only descendants
are searched. `select_one` returns the first match from `select_all` (cloned)
or `None`; `select_all` returns cloned nodes.

### Markdown rendering (`bloodhtml.to_markdown`)

Supported element mapping:

| HTML | Markdown |
|---|---|
| `h1`–`h6` | `#` repeated 1–6 times, then the heading text and blank line |
| `p` | children followed by a blank line |
| `br` | newline |
| `hr` | `---` surrounded by blank lines |
| `ul` | `- ` item per child, newline after the list |
| `ol` | `1. `, `2. `, ... item per child, newline after the list |
| `a` with non-empty `href` | `[children](href)`; missing/empty `href` renders children only |
| `strong`, `b` | `**children**` |
| `em`, `i` | `*children*` |
| `code` | `` `children` `` |
| `pre` | fenced code block (` ``` `) around children |
| `blockquote` | each child prefixed with `> ` and a newline |
| `table`, `thead`, `tbody`, `tfoot`, `tr`, `th`, `td` | flat pipe rows: cells become `| text ` and each `tr` appends `|`; no header separator row is added |
| any other element (`div`, `article`, `span`, `script`, ...) | children are rendered recursively |

Comments are ignored. The renderer does not escape Markdown special
characters, does not normalize inner whitespace, and recurses into
`script`/`style` raw text like any other element — prune or remove those
elements before rendering if you do not want their contents. As a final step,
runs of three or more newlines are collapsed to two and surrounding whitespace
is trimmed.

### Links (`bloodhtml.links`)

`extract_links(html, base)`:

1. Parses the HTML and collects `<a>` elements with a non-empty `href`.
2. Trims the `href`; skips references starting with `#`, `javascript:`,
   `mailto:` or `tel:`.
3. Resolves the reference against `base` with `std.url.resolve`; unresolved
   URLs are dropped.
4. Strips the fragment (`#...`) and keeps only results starting with `http`.
5. Truncates the URL to its first 120 bytes (intended for ASCII URLs; slicing
   does not guard against a multi-byte boundary).
6. Deduplicates by the final resolved URL, keeping the first occurrence and
   its text.
7. Link text is the concatenation of descendant text nodes with whitespace
   collapsed and trimmed (`bloodtext.collapse_ws`); it may be empty.

An `<a>` without an `href` (or with an empty one) contributes nothing and its
subtree is not descended into for nested links.

`md_links(md)` scans Markdown text for inline links `[text](url)` (image syntax
`![alt](url)` also matches because scanning starts at `[`). A candidate is kept
when the URL starts with `http` and contains no ASCII whitespace; fragments are
preserved and duplicates are removed by exact URL. The text is trimmed and
whitespace-collapsed. Only the first closing `]` and `)` terminate a match;
escaped brackets, nested brackets, reference-style links and link titles are
not parsed.

### Charset decoding (`bloodhtml.charset.decode_bytes`)

`decode_bytes(content, content_type, charset_hint)` tries sources in this
exact order and returns the first successful decode:

1. `charset_hint`, if `Option.Some` and a supported label that decodes cleanly.
2. The `charset=` parameter of `content_type`, if present and decodable.
   Extraction is case-insensitive; the value may be bare or double-quoted
   (`charset="windows-1252"`). Single-quoted values are not parsed correctly
   and behave as unknown labels. `charset=` must appear without a space before
   `=` and is taken from the first occurrence.
3. Strict UTF-8.
4. Lossy UTF-8 (`std.text.from_utf8_lossy`), replacing invalid bytes with the
   replacement character.

An unknown label or a label whose strict decode fails (for example a `utf-8`
hint on invalid bytes) silently falls through to the next source. Supported
labels are trimmed and lowercased:

| Labels | Behavior |
|---|---|
| `utf-8`, `utf8`, `ascii` | Strict UTF-8 decoding (`ascii` is an alias for strict UTF-8, not a 7-bit check) |
| `latin-1`, `iso-8859-1`, `iso8859-1` | Each byte maps to code point `U+0000..U+00FF` |
| `windows-1252`, `cp1252` | `std.text.from_windows_1252` decoding |
| `utf-16le`, `utf-16-le` | Two-byte little-endian code units; odd trailing byte is dropped |
| `utf-16be`, `utf-16-be` | Two-byte big-endian code units; odd trailing byte is dropped |

Limits and deviations:

- No BOM sniffing or stripping: a UTF-8 BOM is preserved as U+FEFF, and UTF-16
  decoding is attempted only when its label is supplied by hint or
  Content-Type.
- UTF-16 code units are converted one pair at a time (no surrogate-pair
  assembly).
- Other encodings (Shift_JIS, EUC-JP, KOI8-R, ISO-8859-2, UTF-32, ...) are not
  implemented; their labels fall through the chain.

## API reference

### Node and token model (`bloodhtml`)

```blood
pub enum Node {
    Element { tag: str, attrs: Vec<(str, str)>, children: Vec<Node> },
    Text { text: str },
    Comment { data: str },
}

pub enum Token {
    TagStart { name: str, attrs: Vec<(str, str)>, self_closing: bool },
    TagEnd { name: str },
    Text { text: str },
    Comment { data: str },
    Doctype { data: str },
}
```

- `Node.Element` — tag name, ordered `(name, value)` attribute pairs, child
  nodes.
- `Node.Text` — text segment (already entity-decoded unless it is a raw-text
  body child).
- `Node.Comment` — comment interior text; ignored by text/Markdown rendering.
- `Token` — tokenizer output: tag starts (with `self_closing` flag), tag ends,
  decoded text, comments, and a reserved `Doctype` variant that is not
  currently emitted.

### Constructors and node helpers (`bloodhtml`)

| Signature | Description |
|---|---|
| `pub fn new_element(tag: str) -> Node` | Creates an `Element` with no attributes or children; stores `tag` as given. |
| `pub fn new_element_with_attrs(tag: str, move attrs: Vec<(str, str)>) -> Node` | Creates an `Element` with the given attribute pairs and no children; consumes `attrs`. |
| `pub fn text_node(move t: str) -> Node` | Creates a `Text` node from an owned string. |
| `pub fn append_child(move parent: Node, move child: Node)` | Consumes a parent and pushes `child` into its child list. Because the updated parent is consumed and not returned, prefer matching on a node and pushing into its `children` directly. |
| `pub fn attr(node: Node, name: str) -> Option<str>` | Returns the first attribute value with the exact name, or `None` for non-elements/missing names. |
| `pub fn has_class(node: Node, cls: str) -> bool` | True when the element's `class` attribute has an ASCII-space-separated token equal to `cls`. |
| `pub fn tag_name(node: Node) -> Option<str>` | Returns the element tag, or `None` for `Text`/`Comment`. |
| `pub fn children_of(node: Node) -> Vec<Node>` | Cloned child list of an element; empty for text/comment nodes. |
| `pub fn first_child(node: Node) -> Option<Node>` | Cloned first child of an element, or `None`. |

### Parsing and entities (`bloodhtml`)

| Signature | Description |
|---|---|
| `pub fn decode_entities(s: str) -> str` | Decodes the six named entities and decimal/hex numeric references described above; malformed references stay literal. |
| `pub fn tokenize(html: str) -> Vec<Token>` | Runs the quote-aware tokenizer, including raw-text block capture and comment/declaration handling. |
| `pub fn parse(html: str) -> Node` | Tokenizes and builds the tolerant DOM; returns an `Element` tagged `#root`. |

### Text and Markdown (`bloodhtml`)

| Signature | Description |
|---|---|
| `pub fn text_content(node: Node, sep: str) -> str` | Joins trimmed non-empty text chunks from the subtree with `sep`; comments ignored. |
| `pub fn to_markdown(node: Node) -> str` | Renders the subtree with the Markdown mapping above, then collapses excess blank lines and trims. |

### Selectors (`bloodhtml`)

| Signature | Description |
|---|---|
| `pub fn select_one(node: Node, selector: str) -> Option<Node>` | Returns the first cloned match for `selector` under `node`, or `None`. |
| `pub fn select_all(node: Node, selector: str) -> Vec<Node>` | Returns all cloned matches, group by group in selector order. |

### Links (`bloodhtml.links`)

```blood
pub struct LinkItem {
    pub text: str,
    pub url: str,
}
```

- `LinkItem.text` — extracted anchor text (collapsed/trimmed; may be empty).
- `LinkItem.url` — resolved, fragment-free HTTP(S) URL (or exact Markdown URL
  for `md_links`).

| Signature | Description |
|---|---|
| `pub fn extract_links(html: str, base: str) -> Vec<LinkItem>` | Parses HTML, resolves and deduplicates HTTP links with 120-byte URL truncation, keeping first occurrence. |
| `pub fn md_links(md: str) -> Vec<LinkItem>` | Extracts deduplicated `http*` inline Markdown links; preserves fragments. |

### Charset (`bloodhtml.charset`)

| Signature | Description |
|---|---|
| `pub fn decode_bytes(content: [u8], content_type: Option<str>, charset_hint: Option<str>) -> str` | Decodes bytes using hint -> Content-Type charset -> strict UTF-8 -> lossy UTF-8; never fails. |

## Full example

The compiled example lives at
[`examples/walkthrough.blood`](examples/walkthrough.blood). It parses a small
page, selects by tag/class/descendant, reads attributes and text, renders
Markdown, extracts links from both HTML and Markdown, decodes Latin-1 bytes and
decodes entities. Its self-checking test runs as part of `blood test`.

```blood
namespace bloodhtml.examples

// End-to-end walkthrough of the bloodhtml API: parse a page, query it, render
// Markdown, extract links and decode bytes.

pub enum ExampleErr { Failed { msg: str } }

fn expect_eq(actual: str, expected: str) fails { ExampleErr } {
    if actual != expected {
        fail ExampleErr.Failed { msg: "expected ${expected}, got ${actual}" }
    }
}

fn expect_contains(hay: str, needle: str) fails { ExampleErr } {
    if !hay.contains(needle) {
        fail ExampleErr.Failed { msg: "expected ${hay} to contain ${needle}" }
    }
}

// Small HTML fixture used by every demo function below.
fn demo_html() -> str {
    "<!doctype html><html><head><title>Fixture &amp; Demo</title></head><body><main><h1 id='headline'>Hello &amp; welcome</h1><p class='intro'>Read the <a href='/guide'>guide</a> and <a href='https://example.test/faq#top'>FAQ</a></p><ul><li>one</li><li>two</li></ul></main></body></html>"
}

// Parse the page into a `bloodhtml.Node` tree whose root has tag `#root`.
pub fn demo_document() -> bloodhtml.Node {
    bloodhtml.parse(demo_html())
}

// Read the document `<title>` text through a selector.
pub fn demo_title() -> str {
    let doc = demo_document()
    let found = bloodhtml.select_one(doc, "title")
    if found is .Some(node) {
        return std.text.trim(bloodhtml.text_content(node, " "))
    }
    ""
}

// Join the text of the paragraph with whitespace using `text_content`.
pub fn demo_intro() -> str {
    let doc = demo_document()
    let found = bloodhtml.select_one(doc, "main .intro")
    if found is .Some(node) {
        return bloodhtml.text_content(node, " ")
    }
    ""
}

// Read an attribute from the first matching `<a>` element.
pub fn demo_first_href() -> str {
    let doc = demo_document()
    let found = bloodhtml.select_one(doc, "p.intro a")
    if found is .Some(node) {
        return bloodhtml.attr(node, "href") ?? ""
    }
    ""
}

// Render the `<main>` subtree as Markdown.
pub fn demo_markdown() -> str {
    let doc = demo_document()
    let found = bloodhtml.select_one(doc, "main")
    if found is .Some(node) {
        return bloodhtml.to_markdown(node)
    }
    bloodhtml.to_markdown(demo_document())
}

// Extract resolved, fragment-free HTTP links relative to a base URL.
pub fn demo_links() -> Vec<bloodhtml.links.LinkItem> {
    bloodhtml.links.extract_links(demo_html(), "https://example.test/docs/page")
}

// Extract HTTP links from the rendered Markdown.
pub fn demo_md_links() -> Vec<bloodhtml.links.LinkItem> {
    bloodhtml.links.md_links(demo_markdown())
}

// Decode Latin-1 bytes (`caf` + 0xE9 = "café") using the Content-Type charset.
pub fn demo_decode_latin1() -> str {
    let bytes = Vec.new<u8>()
    bytes.push(99u8)
    bytes.push(97u8)
    bytes.push(102u8)
    bytes.push(233u8)
    bloodhtml.charset.decode_bytes(bytes, Option.Some("text/html; charset=latin-1"), Option.None)
}

// Decode named and numeric character references.
pub fn demo_entities() -> str {
    bloodhtml.decode_entities("Tom &amp; Jerry &#39;quoted&#39;")
}

test "walkthrough example" {
    expect_eq(demo_title(), "Fixture & Demo")?
    expect_eq(demo_intro(), "Read the guide and FAQ")?
    expect_eq(demo_first_href(), "/guide")?
    expect_contains(demo_markdown(), "# Hello & welcome")?
    expect_contains(demo_markdown(), "- one")?

    let links = demo_links()
    expect_eq("${links.len()}", "2")?
    expect_eq(links[0u64].text, "guide")?
    expect_eq(links[0u64].url, "https://example.test/guide")?
    expect_eq(links[1u64].url, "https://example.test/faq")?

    let md_links = demo_md_links()
    expect_eq("${md_links.len()}", "1")?
    expect_eq(md_links[0u64].url, "https://example.test/faq#top")?

    expect_eq(demo_decode_latin1(), "café")?
    expect_eq(demo_entities(), "Tom & Jerry 'quoted'")?
}
```

## Tests

The package has deterministic, offline tests: `html_tests.blood` covers
entities, tokenizer, parser recovery, DOM helpers, selectors, text content and
Markdown; `links_tests.blood` covers resolution, deduplication, truncation and
Markdown links; `charset_tests.blood` covers encoding aliases, the decoding
priority chain, content-type parsing, BOM handling and UTF-16 edge cases; the
example's own test checks the walkthrough end to end.

From the repository root:

```sh
blood check
blood test
# focus on this package's tests:
blood test libs/blood-html/html_tests.blood libs/blood-html/links_tests.blood \
           libs/blood-html/charset_tests.blood libs/blood-html/examples/walkthrough.blood
```

Inside the package directory, type checking works against the workspace
dependencies:

```sh
cd libs/blood-html
blood check
```

## License

MIT — see [LICENSE](../../LICENSE).
