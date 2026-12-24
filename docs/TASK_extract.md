# Task: HTML extraction pipeline (`html.blood`, `extract.blood`, `links.blood`, `pdftext.blood`, `charset.blood`, `extract_tests.blood`)

Read first: `docs/PORT_SPEC.md`, `reference/web.py` lines 1137–1370 (extract, links, meta, pdf, decode, tiny),
plus `_doc_meta` around 1167–1190, and `reference/test_web.py`:
ExtractionTests (76–113), MetadataTests (1212–1235), V11SelectionTinyTests (562–618), ContentTypeTests (618–640).
Your files: the five modules + `extract_tests.blood` + `NOTES_extract.md`. Do not edit shared files.

You must deliver a pure-Blood HTML engine and text extraction that matches the Python pipeline
(BeautifulSoup+lxml + markdownify fallback + trafilatura fast path) on the reference tests and
common HTML. No external HTML library is available; `pkg/regex` and std are. Design suggestion:
1. `html.blood`: a lenient HTML tokenizer + DOM tree (elements, attributes, text, comments; void elements;
   raw text for script/style; basic entity decoding `&amp; &lt; &gt; &quot; &#39; &nbsp; &#NNN; &#xHH;`),
   helpers to walk/find nodes, `text_content(separator)`, and a CSS-selector matcher for at least
   tag, `.class`, `#id`, `[attr]`/`[attr=value]`, descendant (` `), child (`>`), and comma groups.
2. `extract.blood`:
   ```blood
   pub struct Extracted { pub title: str, pub text: str, pub meta: bloodweb.json.JVal }
   pub fn extract(html: str, url: str, selector: Option<str>, raw: bool) -> Extracted
   ```
   Mirrors Python `_extract(html, url, selector=None, raw=False, meta=None)`:
   - title = `<title>` text (whitespace collapsed), '' if none.
   - selector: pick first matching node; meta `selector_found` bool; when missing fall back to
     article → main → role=main → id matching (?i content|main|article) → body → root. If selector set,
     skip trafilatura.
   - raw: root.get_text('\n', strip=True) after removing script/style/noscript/svg/template/iframe/form/
     nav/footer/header/aside/button/select/dialog from the root.
   - non-raw: first the trafilatura-compatible main-content path: if it yields ≥ `TRAFILATURA_MIN_CHARS` (200)
     chars, normalize markdown (strip YAML front matter, collapse 3+ newlines, trim) and use it.
     Otherwise (or when it yields less) markdownify-style fallback: remove the same chrome tags, convert
     the root to markdown (headings `#`, paragraphs, lists, code fences, tables with `include_tables`),
     collapse 3+ newlines, drop image links, unwrap `[text](url)` → `text`, rstrip lines, trim.
   - Metadata (`Escaped` meta object, keys only when present/non-empty, in Python `_doc_meta` order which
     starts with `title` if non-empty, then author, published_date, sitename, language, categories, tags, image):
     from `<meta name=author>`, `article:published_time`/`datePublished`/etc → first 10 chars `YYYY-MM-DD`,
     `og:site_name`, `<html lang>` (language first segment or full attr like Python), `<meta name=description>`?,
     JSON-LD (`@type Article` author/datePublished/publisher) when easy. Follow `_doc_meta` exactly.
   - `selector_found` goes into meta only when selector was given (Python `meta['selector_found']=root is not None`
     before fallback, then `_build_local_result` pops it into `info`); our `Extracted.meta` should include it.
   - Keep no YAML "fingerprint:" line and no link markdown in the non-raw path.
3. `links.blood`:
   - `pub struct LinkItem { pub text: str, pub url: str }`
   - `pub fn extract_links(html: str, base: str) -> Vec<LinkItem>`: `<a href>` resolution via
     `std.url`/manual urljoin (relative, `../`, root-relative, fragment stripped, only http/https,
     skip javascript:/mailto:), text = collapsed anchor text, dedupe by URL keeping first, same order.
     Test expects `[{'text':'Rel','url':'https://ornek.test/rel'}, {'text':'Abs', ...}, {'text':'Up', ...}]`.
   - `pub fn md_links(md: str) -> Vec<LinkItem>`: markdown links `[text](url)` with URL dedupe (first wins).
4. `pdftext.blood`: `pub fn pdf_text(data: Vec<u8>) -> str` using the `pdf` package (`blood pkg add` already
   in manifest; inspect API with `blood map --sig 'pdf.*'`). Join page texts with `\n\n`, trim.
5. `charset.blood`: `pub fn decode_bytes(content: [u8], content_type: Option<str>, charset_hint: Option<str>) -> str`
   mirroring `_decode_bytes`: try hint, then charset from content-type, then UTF-8, then lossy UTF-8
   replacement (replacement char U+FFFD). Support at least utf-8, ascii, latin-1/iso-8859-1, windows-1252,
   utf-16le/be when declared.

Oracle examples (computed with Python trafilatura/markdownify; keep these passing):
- small HTML from ExtractionTests non-raw → title `Test Baslik`, text `# Baslik\n\nMerhaba dunya\n\nlink`,
  meta has no selector_found (not given) and (from trafilatura) `title: Baslik`, `sitename: ornek.test` in
  the non-raw path; raw → title `Test Baslik`, text `Baslik\nMerhaba dunya\nlink`; none of MENU/FOOT/bad() present.
- selector `.b` raw on `<div class="a">A metni</div><div class="b">B metni</div>` → text `B metni`,
  selector_found true, title ''.
- metadata article HTML: meta author `Yazar Adi`, published_date `2026-03-04`, sitename `Ornek Site`,
  language `tr`, title `Baslik Deneme`; text length ≥ 200, contains `uzun bir paragraf`, starts with
  `# Baslik Deneme` (trafilatura path, includes the h1), no `fingerprint:`.
- links HTML → exact 3 items above; md_links dedupe → `[https://x.test/1, https://y.test/2]`.

Testing: `extract_tests.blood` should cover the Python tests above plus html parser/selector/entity cases,
raw vs markdown fallback, metadata variants, link edge cases, decode_bytes cases. Use
`provide { std.sys.Host }` if needed (temp files not required).
Note: exact trafilatura byte-parity is a stretch goal; aim first for the oracle cases + sane readability
(scoring main/article, paragraph density, heading/list/table markdown), and document deviations in
`NOTES_extract.md`. Make `extract` deterministic.

Acceptance: `blood check` clean, `blood test` green, commit on branch `agent/extract`. Report files/tests/deviations.
