# NOTES — extract agent (`html.blood`, `extract.blood`, `links.blood`, `pdftext.blood`, `charset.blood`, `extract_tests.blood`)

## Scope / status
All six modules are implemented in pure Blood. `blood check` is clean and `blood test` passes
(31 tests in `extract_tests.blood`). Oracle examples from `docs/TASK_extract.md` are covered by tests.

## Files
- `html.blood` — lenient HTML tokenizer + tree builder (elements/text/comments/doctype, void tags,
  raw-text script/style/noscript/template/svg/iframe, basic entities), DOM helpers (`attr`,
  `has_class`, `tag_name`, `children_of`, `text_content`), CSS selector matcher (`tag`, `.class`,
  `#id`, `[attr]`/`[attr=value]`, descendant whitespace, child `>`, comma groups), and a
  markdownify-style renderer (`to_markdown`: headings, paragraphs, lists, code fences, blockquote,
  tables, inline emphasis).
- `extract.blood` — `Extracted { title, text, meta }` and `extract(html, url, selector, raw)`.
- `links.blood` — `extract_links(html, base)` (href resolution via `std.url.resolve`, fragment
  stripped, http/https only, skip `#`/`javascript:`/`mailto:`/`tel:`, dedupe by URL, anchor text
  collapsed) and `md_links(md)` (dedupe by URL).
- `pdftext.blood` — `pdf_text(data)` using `pkg/pdf` (`parse_doc`, `collect_pages`,
  `extract_all_text`), per-page extraction joined with `\n\n`, trimmed.
- `charset.blood` — `decode_bytes(content, content_type, charset_hint)` trying hint, then
  content-type charset, then UTF-8, then lossy UTF-8 replacement. Supports utf-8/ascii,
  latin-1/iso-8859-1, windows-1252, utf-16le/be.
- `extract_tests.blood` — tests for extraction (raw/markdown/oracle/metadata/selector), links,
  HTML parser/entities/selectors/markdown, charset decoding, PDF invalid input.

## Deliberate deviations from the Python oracle
1. **No external trafilatura / beautifulsoup / markdownify / charset_normalizer.** Everything is
   hand-written. Exact byte-parity with trafilatura/markdownify on arbitrary real-world pages is a
   stretch goal and not achieved; the oracle cases and common HTML match.
2. **HTML parsing** is a simple stack parser, not the full HTML5 tree-repair algorithm: it does not
   implement implied end tags, foster parenting, `<table>` fixups, `<p>` auto-closing, etc. It
   handles well-formed and common malformed HTML, void elements, raw text, and comments.
3. **Trafilatura path approximation:** we choose a candidate root (`article` → `main` →
   `[role=main]` → `#content/#main/#article` → `body` → whole document), strip chrome tags, render
   markdown; if the result is ≥ `TRAFILATURA_MIN_CHARS` (200) it is normalized, otherwise the
   same cleaned render is used as the markdownify fallback. In Python the two paths can differ
   (trafilatura's readability scoring/boilerplate removal). We also retain the chrome-cleaned
   root in both paths so script/style text never leaks.
4. **Metadata:** `meta` is built only when `selector == None` and `raw == false` (mirroring Python
   where trafilatura is skipped for `selector` or `raw`). `selector_found` is added only when a
   selector was supplied. Implemented keys/order: `title` (first `<h1>`, else `<title>` — an
   approximation of trafilatura `doc.title`), `author` (`<meta name="author">`),
   `published_date` (`article:published_time`, first 10 chars), `sitename` (`og:site_name`, else
   URL host), `language` (`<html lang>`, first segment before `-`), `image` (`og:image`).
   Not implemented: `categories`, `tags`, JSON-LD metadata, `datePublished`/`meta property=date`
   aliases, `description`.
5. **Links/markdown:** anchors are always rendered as plain text (never `[text](url)`), which
   satisfies `include_links=False`; `md_links` still parses `[text](url)` markdown. Table
   markdown formatting is simplified vs. markdownify.
6. **charset_normalizer** is not present; after UTF-8 failure we go straight to lossy UTF-8
   replacement (U+FFFD). Unknown declared encodings are skipped.
7. **PDF:** `pdf_text` returns `""` for parse/pages errors (Python's `PdfReader` may raise). Per-page
   extraction errors are swallowed and still contribute separators/empty text, matching
   `pg.extract_text() or ''` reasonably. The `pdf` package extracts text runs itself; exact
   whitespace versus `pypdf` may differ.

## TODOs / follow-ups
- Add readability scoring (paragraph density, link ratio) to the trafilatura path for better
  parity on large real pages.
- Implement `categories`/`tags`/JSON-LD metadata and `datePublished`/`description` aliases.
- Implement richer CSS selectors (pseudo-classes, `~`/`+`, attribute operators) if fetch/filter
  tasks need them.
- Add a real minimal PDF fixture test for `pdf_text` (currently only invalid-input test).
- Exact markdownify table/code/list formatting parity.

## Orchestrator follow-up (main branch)

After merging, the HTML engine and extraction were hardened for real pages:
- tokenizer now splits tag names on any ASCII whitespace, respects quoted attribute values when
  finding `>` (Wikipedia `data-mw='...'` attributes), and skips raw-text blocks (script/style/…)
  in one scan so JS `<`/quotes cannot swallow closing tags;
- parser attaches implicitly closed elements to their parent instead of discarding them;
- `text_content` uses Python Unicode strip (NBSP), so `--raw` matches BeautifulSoup `get_text`
  byte-for-byte on Wikipedia/docs.python.org;
- non-raw path now always unwraps markdown links/drops images, prunes common boilerplate
  class/id patterns, uses JSON-LD metadata + trafilatura-like title/date priority, inserts the
  h1 title when markdown lacks one, and guesses language from stopwords when `<html lang>` is
  absent (>=100 bytes);
- anchor markdown is emitted before unwrapping (matches Python's regex quirk for `javascript:...`).

Deliberate remaining deviation: exact trafilatura/markdownify parity on arbitrary real pages is
not achieved (see `docs/PORT_REPORT.md`).
