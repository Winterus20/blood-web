#!/usr/bin/env python3
"""Generate Python-compat test vectors for the bloodweb application package.

Output (path relative to the repository root):
  packages/bloodweb/core_app_tests.blood   namespace bloodweb.core_app_tests

The JSON and text library compatibility vectors that used to be generated here
now live in their standalone library repositories
(https://github.com/Winterus20/bloodjson and
https://github.com/Winterus20/bloodtext); this app repository no longer contains
or writes library sources.

Each case is emitted as its own `test` block so mismatches are easy to isolate.
Expected values are produced by the Python oracle (same logic as the Python
reference implementation). Only the generated block between the BEGIN/END
markers is rewritten; hand-written tests after the END marker are preserved.
The script is self-contained and uses only the Python standard library.
"""
import os
import re

CHALLENGE = ('just a moment', 'attention required', 'checking your browser',
             'verify you are human', 'prove your humanity', 'are you a robot',
             'human verification', 'bot detection', 'captcha', 'access denied',
             'enable javascript', 'güvenlik doğrulaması', 'kötü niyetli botlara',
             'insan olduğunuzu doğrulayın', 'robot olmadığınızı doğrulayın')

CHALLENGE_HTML_MARKERS = ('cf-chl', '__cf_chl', 'challenges.cloudflare.com', 'cf-turnstile')
HDRS = [('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36'),
        ('Accept', 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8'),
        ('Accept-Language', 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7'),
        ('Upgrade-Insecure-Requests', '1')]


def _is_challenge(text):
    low = (text or '').lower()[:4000]
    return any(k in low for k in CHALLENGE)


def blood_str(s: str) -> str:
    n = 1
    term = '"#'
    while term in s:
        n += 1
        term = '#' * n + '"'
    hashes = '#' * n
    return f'r{hashes}"{s}"{hashes}'


CASES_APP = []    # (name, body) -> packages/bloodweb/core_app_tests.blood


def add_app(name, *lines):
    CASES_APP.append((name, list(lines)))


# ===========================================================================
# APP core: is_challenge
# ===========================================================================
challenge_inputs = [
    'Just a moment',
    'Attention Required',
    'Verify you are human',
    'normal text',
    'enable JavaScript now',
    'güvenlik doğrulaması yapılıyor',
    'robot olmadığınızı doğrulayın',
    'CAPTCHA',
    'captcha' + 'x' * 4000,
    'x' * 4000 + 'captcha',
]
for i, s in enumerate(challenge_inputs):
    exp = _is_challenge(s)
    add_app(f'core is_challenge {i}',
             f'assert bloodweb.core.is_challenge({blood_str(s)}) == {str(exp).lower()}')


# ===========================================================================
# APP core: headers / status / markers
# ===========================================================================
hdr_lines = ['let hs = bloodweb.core.default_headers()', 'assert hs.len() == 4u64']
for i, (k, v) in enumerate(HDRS):
    hdr_lines.append(f'assert hs[{i}].0 == {blood_str(k)}')
    hdr_lines.append(f'assert hs[{i}].1 == {blood_str(v)}')
CASES_APP.append(('core default_headers', hdr_lines))

status_lines = []
for s in [401, 403, 429, 503]:
    status_lines.append(f'assert bloodweb.core.status_in({s}u64, [401u64, 403u64, 429u64, 503u64]) == true')
status_lines.append('assert bloodweb.core.status_in(200u64, [401u64, 403u64, 429u64, 503u64]) == false')
status_lines.append('assert bloodweb.core.status_in(0u64, [401u64, 403u64, 429u64, 503u64]) == false')
for s in [400, 404, 410]:
    status_lines.append(f'assert bloodweb.core.status_in3({s}u64, [400u64, 404u64, 410u64]) == true')
status_lines.append('assert bloodweb.core.status_in3(500u64, [400u64, 404u64, 410u64]) == false')
for i, html in enumerate(['<div cf-chl=1></div>', 'x __CF_CHL x', 'challenges.cloudflare.com', 'cf-turnstile', 'no marker', '']):
    exp = any(m in html.lower() for m in CHALLENGE_HTML_MARKERS)
    status_lines.append(f'assert bloodweb.core.in_challenge_markers({blood_str(html)}) == {str(exp).lower()}')
CASES_APP.append(('core status markers', status_lines))


# ===========================================================================
# Emit
# ===========================================================================
BEGIN_MARK = '// BEGIN GENERATED: tools/gen_compat_vectors.py'
END_MARK = '// END GENERATED: tools/gen_compat_vectors.py'
BEGIN_LINE = BEGIN_MARK + '\n'
END_LINE = END_MARK + '\n'

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUTS = [
    # (path, namespace, cases, blank line between generated tests)
    (os.path.join(ROOT, 'packages', 'bloodweb', 'core_app_tests.blood'),
     'bloodweb.core_app_tests', CASES_APP, False),
]


def render_block(cases, blank_between):
    chunks = []
    for name, body in cases:
        lines = [f'test "{name}" {{']
        lines.extend('    ' + b for b in body)
        lines.append('}')
        chunks.append('\n'.join(lines))
    sep = '\n\n' if blank_between else '\n'
    return sep.join(chunks) + ('\n' if chunks else '')


def emit(path, namespace, cases, blank_between):
    """Rewrite only the generated block between the BEGIN/END markers.

    Text before BEGIN (namespace/header) and text after END (hand-written
    tests and comments) are preserved byte-for-byte. A missing file is created
    with the standard header; an existing file without markers is refused
    without writing so hand-written content cannot be clobbered.
    """
    block = BEGIN_LINE + render_block(cases, blank_between) + END_LINE
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = f'namespace {namespace}\n\n' + block
    else:
        with open(path, 'r', encoding='utf-8', newline='') as f:
            text = f.read()
        begin = text.find(BEGIN_LINE)
        end = text.find(END_LINE)
        if begin < 0 or end < 0 or end < begin:
            raise SystemExit(
                f'{os.path.relpath(path, ROOT)}: generated markers not found; '
                'refusing to overwrite a file that may contain hand-written tests')
        text = text[:begin] + block + text[end + len(END_LINE):]
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


if __name__ == '__main__':
    counts = []
    for path, namespace, cases, blank_between in OUTPUTS:
        emit(path, namespace, cases, blank_between)
        counts.append(len(cases))
    print('Wrote {} app tests'.format(*counts))
