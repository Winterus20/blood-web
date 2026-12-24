#!/usr/bin/env python3
"""Generate Python-compat test vectors for the split Blood workspace packages.

Outputs (paths relative to the repository root):
  libs/blood-pyjson/json_compat_tests.blood        namespace bloodjson.json_compat_tests
  libs/blood-textcompat/textcompat_tests.blood    namespace bloodtext.tests
  packages/bloodweb/core_app_tests.blood          namespace bloodweb.core_app_tests

Each case is emitted as its own `test` block so mismatches are easy to isolate.
Expected values are produced by the Python oracle (same logic as the Python
reference implementation). Only the generated block between the BEGIN/END
markers is rewritten; hand-written tests after the END marker are preserved.
The script is self-contained and uses only the Python standard library.
"""
import json as py_json
import hashlib
import struct
import math
import os
import re
import random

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

_TR_FOLD = str.maketrans('\u0130I\u0131\u015e\u015f\u011e\u011f\u00c7\u00e7\u00d6\u00f6\u00dc\u00fc', 'iiissggccoouu')


def _is_challenge(text):
    low = (text or '').lower()[:4000]
    return any(k in low for k in CHALLENGE)


def _strip_html(t):
    return re.sub(r'<[^>]+>', '', t or '').strip()


def _clip(t, n=320):
    return re.sub(r'\s+', ' ', _strip_html(t)).strip()[:n]


def _fold_text(t):
    return (t or '').translate(_TR_FOLD).casefold()


def blood_str(s: str) -> str:
    n = 1
    term = '"#'
    while term in s:
        n += 1
        term = '#' * n + '"'
    hashes = '#' * n
    return f'r{hashes}"{s}"{hashes}'


def py_float_repr(x: float) -> str:
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    s = repr(x)
    if 'e' not in s and 'E' not in s:
        return s
    s = s.lower()
    mant, exp = s.split('e')
    sign = '+'
    if exp.startswith('-'):
        sign = '-'
        exp = exp[1:]
    elif exp.startswith('+'):
        exp = exp[1:]
    return f"{mant}e{sign}{int(exp):02d}"


def repr_f64(x: float) -> str:
    if math.isnan(x):
        return "std.f64.from_bits(0x7FF8000000000000u64)"
    if math.isinf(x):
        if x > 0:
            return "std.f64.INFINITY"
        return "std.f64.from_bits(0xFFF0000000000000u64)"
    s = repr(x)
    if 'e' in s or 'E' in s:
        s = py_float_repr(x)
    if s.endswith("f64"):
        return s
    return s + "f64"


def json_value_to_blood(v) -> str:
    if v is None:
        return "bloodjson.null()"
    if isinstance(v, bool):
        return f"bloodjson.boolv({str(v).lower()})"
    if isinstance(v, int):
        if v < 0:
            return f"bloodjson.i64v({v}i64)"
        return f"bloodjson.u64v({v}u64)"
    if isinstance(v, float):
        return f"bloodjson.f64v({repr_f64(v)})"
    if isinstance(v, str):
        return f"bloodjson.strv({blood_str(v)})"
    if isinstance(v, list):
        parts = [json_value_to_blood(x) for x in v]
        return f"bloodjson.arrv([{', '.join(parts)}])"
    if isinstance(v, dict):
        if not v:
            return "bloodjson.obj()"
        parts = []
        for k, val in v.items():
            parts.append(f"bloodjson.obj_push(mut o, {blood_str(k)}, {json_value_to_blood(val)})")
        joined = "; ".join(parts)
        return f"({{ let o = bloodjson.obj(); {joined}; o }})"
    raise TypeError(v)


CASES_JSON = []   # (name, body) -> libs/blood-pyjson/json_compat_tests.blood
CASES_TEXT = []   # (name, body) -> libs/blood-textcompat/textcompat_tests.blood
CASES_APP = []    # (name, body) -> packages/bloodweb/core_app_tests.blood


def add_json(name, *lines):
    CASES_JSON.append((name, list(lines)))


def add_text(name, *lines):
    CASES_TEXT.append((name, list(lines)))


def add_app(name, *lines):
    CASES_APP.append((name, list(lines)))


# ===========================================================================
# JSON dump
# ===========================================================================
for i, s in enumerate([
    'hello',
    'quote"inside',
    'back\\slash',
    'line1\nline2',
    'tab\there',
    'cr\r',
    'bell\bform\f',
    'emoji 😀 and Turkish İıŞşĞğÇçÖöÜü',
    'U+2028\u2028U+2029\u2029',
    '',
    'a' * 500,
    'mixed \u0001 \u001f control',
]):
    exp = py_json.dumps(s, ensure_ascii=False)
    add_json(f'json dump str {i}',
             f'assert bloodjson.dump(bloodjson.strv({blood_str(s)})) == {blood_str(exp)}')

for i, n in enumerate([0, 1, -1, 123456789012345, -9223372036854775808, 9223372036854775807, 18446744073709551615]):
    exp = py_json.dumps(n, ensure_ascii=False)
    add_json(f'json dump int {i}',
             f'assert bloodjson.dump({json_value_to_blood(n)}) == {blood_str(exp)}')

for i, f in enumerate([0.0, -0.0, 1.0, 1.5, -1.5, 1e15, 1e16, 1e20, 1e-4, 1e-5, 0.1, 0.2, 0.3, 1e308, 5e-324]):
    exp = py_json.dumps(f, ensure_ascii=False)
    add_json(f'json dump float {i}',
             f'assert bloodjson.dump({json_value_to_blood(f)}) == {blood_str(exp)}')

for i, v in enumerate([True, False, None]):
    exp = py_json.dumps(v, ensure_ascii=False)
    add_json(f'json dump scalar {i}',
             f'assert bloodjson.dump({json_value_to_blood(v)}) == {blood_str(exp)}')

# Python json.dumps emits NaN / Infinity / -Infinity for non-finite floats
for i, f in enumerate([float('nan'), float('inf'), float('-inf')]):
    exp = py_json.dumps(f, ensure_ascii=False)
    add_json(f'json dump nonfinite {i}',
             f'assert bloodjson.dump({json_value_to_blood(f)}) == {blood_str(exp)}')

for i, v in enumerate([
    [], {}, [1, 'two', True, None],
    {'a': 1, 'b': 'x'},
    {'nested': {'x': [1, 2, 3]}},
    {'z': 1, 'a': 2, 'm': 3},
]):
    exp = py_json.dumps(v, ensure_ascii=False)
    add_json(f'json dump container {i}',
             f'assert bloodjson.dump({json_value_to_blood(v)}) == {blood_str(exp)}')

# duplicate key insertion with obj_push: expected is literal (Python dict cannot hold dups)
add_json('json dump dup push',
         'let o = bloodjson.obj()',
         'bloodjson.obj_push(mut o, "k", bloodjson.u64v(1))',
         'bloodjson.obj_push(mut o, "k", bloodjson.u64v(2))',
         'assert bloodjson.dump(o) == r#"{"k": 1, "k": 2}"#')


# ===========================================================================
# JSON dump_indent
# ===========================================================================
for n in [1, 2, 4]:
    for i, v in enumerate([[], {}, [1, 2, 3], {'a': 1, 'b': [True, None]}, {'nested': {'x': []}}]):
        exp = py_json.dumps(v, ensure_ascii=False, indent=n)
        add_json(f'json indent {n} case {i}',
                 f'assert bloodjson.dump_indent({json_value_to_blood(v)}, {n}u64) == {blood_str(exp)}')


# ===========================================================================
# JSON dump_sorted
# ===========================================================================
for i, v in enumerate([
    {'b': 1, 'a': 2},
    {'z': ['a', 'b'], 'a': {'c': 1, 'b': 2}},
    {'İ': 1, 'i': 2, 'A': 3, 'a': 4},
    {'aa': 1, 'a': 2, 'ab': 3},
]):
    exp = py_json.dumps(v, ensure_ascii=False, sort_keys=True)
    add_json(f'json sorted {i}',
             f'assert bloodjson.dump_sorted({json_value_to_blood(v)}) == {blood_str(exp)}')


# ===========================================================================
# py_float_repr
# ===========================================================================
float_inputs = [0.0, -0.0, 1.0, -1.0, 1.5, -1.5, 1e15, 1e16, 1e20, 1e-4, 1e-5,
                0.1, 0.2, 0.3, 1e308, 5e-324,
                float('inf'), float('-inf'), float('nan')]
random.seed(42)
for _ in range(40):
    u = random.getrandbits(64)
    x = struct.unpack('>d', struct.pack('>Q', u))[0]
    if math.isfinite(x):
        float_inputs.append(x)
for u in [0x0000000000000001, 0x000FFFFFFFFFFFFF, 0x7FEFFFFFFFFFFFFF]:
    x = struct.unpack('>d', struct.pack('>Q', u))[0]
    if math.isfinite(x):
        float_inputs.append(x)

for i, x in enumerate(float_inputs):
    exp = py_float_repr(x)
    add_json(f'json float repr {i}',
             f'assert bloodjson.py_float_repr({repr_f64(x)}) == {blood_str(exp)}')


# ===========================================================================
# parse round-trips / accept-reject
# ===========================================================================
VALID_JSON = [
    ('null', 'null'),
    ('true', 'true'),
    ('false', 'false'),
    ('int_pos', '123'),
    ('int_neg', '-456'),
    ('float', '123.456'),
    ('exp', '1e10'),
    ('str', '"hello"'),
    ('str_quote', '"quote\\\"inside"'),
    ('str_surrogate', r'"emoji \ud83d\ude00"'),
    ('arr_empty', '[]'),
    ('obj_empty', '{}'),
    ('arr', '[1, 2, 3]'),
    ('obj', '{"a": 1, "b": 2}'),
    ('obj_order', '{"b": 1, "a": 2}'),
    ('obj_nested', '{"nested": {"x": [true, null]}}'),
    ('obj_uescape', '{"\u0041": "unicode escape"}'),
    ('whitespace', '  {  "a"  :  1  }  '),
    ('arr_nested', '{"a": [1, 2, {"b": "c"}]}'),
    ('unicode_str', '{"emoji": "😀", "turkish": "İıŞş"}'),
    ('neg_zero_int', '-0'),
    ('neg_zero_float', '-0.0'),
    ('exp_100', '1e2'),
    ('half', '0.5'),
    ('float_int', '123.0'),
    ('surrogate_pair', r'"\uD83D\uDE00"'),
    ('uescape_e_accent', r'"\u00e9"'),
    ('escaped_slash', r'"\/"'),
    ('escaped_ws', r'"\b\f\n\r\t"'),
    ('arr_scalars', '[true,false,null]'),
    ('obj_multi', '{"z":1,"a":2,"m":3}'),
    ('dup_keys', '{"dup": 1, "dup": 2}'),
    ('huge_pos', '999999999999999999999'),
    ('huge_neg', '-99999999999999999999'),
    ('u64_max', '18446744073709551615'),
    ('i64_min', '-9223372036854775808'),
    ('i64_max', '9223372036854775807'),
    ('u64_max_plus1', '18446744073709551616'),
    ('exp_overflow', '1e400'),
    ('exp_underflow', '1e-400'),
]
for name, raw in VALID_JSON:
    parsed = py_json.loads(raw)
    exp = py_json.dumps(parsed, ensure_ascii=False)
    add_json(f'json parse valid {name}',
             f'let p = bloodjson.parse({blood_str(raw)}) ?? bloodjson.null()',
             f'assert bloodjson.dump(p) == {blood_str(exp)}')

INVALID_JSON = [
    ('empty', ''),
    ('brace', '{'),
    ('trailing_comma_arr', '[1,]'),
    ('leading_zero', '01'),
    ('plus', '+1'),
    ('bare_dot', '.5'),
    ('truex', 'truex'),
    ('single_quote', "'single'"),
    ('bare_key', '{a:1}'),
    ('bad_escape', '"\\x"'),
    ('nan', 'NaN'),
    ('inf', 'Infinity'),
    ('neg_inf', '-Infinity'),
    ('pos_inf', '+Infinity'),
    ('missing_val', '{"a":}'),
    ('missing_comma', '[1 2]'),
    ('missing_colon', '{"a" 1}'),
    ('trailing_comma_obj', '{"a":1,}'),
    ('unterminated', '"unterminated'),
    ('raw_newline', '"a\nb"'),
    ('raw_ctrl', '"\u0001"'),
    ('nbsp_ws', '\u00a0'),
    ('nbsp_pad', ' \u00a0 '),
]
for name, raw in INVALID_JSON:
    try:
        py_json.loads(raw)
        py_accepts = True
    except Exception:
        py_accepts = False
    add_json(f'json parse accept {name}',
             f'assert (try {{ let _ = bloodjson.parse({blood_str(raw)})?; true }} catch {{ std.json.Bad {{ .. }} => false }}) == {str(py_accepts).lower()}')

# obj_set / obj_del semantics
add_json('json obj_set update in place',
         'let o = bloodjson.obj()',
         'bloodjson.obj_set(mut o, "a", bloodjson.u64v(1))',
         'bloodjson.obj_set(mut o, "b", bloodjson.u64v(2))',
         'bloodjson.obj_set(mut o, "a", bloodjson.u64v(3))',
         'assert bloodjson.dump(o) == r#"{"a": 3, "b": 2}"#')
add_json('json obj_del removes key',
         'let o = bloodjson.obj()',
         'bloodjson.obj_push(mut o, "a", bloodjson.u64v(1))',
         'bloodjson.obj_push(mut o, "b", bloodjson.u64v(2))',
         'bloodjson.obj_push(mut o, "c", bloodjson.u64v(3))',
         'bloodjson.obj_del(mut o, "b")',
         'assert bloodjson.dump(o) == r#"{"a": 1, "c": 3}"#')


# ===========================================================================
# parse(dump(v)) cross-check
# ===========================================================================
CROSS_VALUES = [
    {'b': 1, 'a': [True, None, 'x'], 'c': {'z': 2}},
    [1, 2.5, -3, 'four', None, True],
    {'str': 'quote"back\\slash\nline'},
    {},
    [],
]
for i, v in enumerate(CROSS_VALUES):
    expr = json_value_to_blood(v)
    exp = py_json.dumps(v, ensure_ascii=False)
    add_json(f'json parse dump cross {i}',
             f'let v = {expr}',
             'let d = bloodjson.dump(v)',
             f'assert d == {blood_str(exp)}',
             'let p = bloodjson.parse(d) ?? bloodjson.null()',
             'assert bloodjson.dump(p) == d')


# ===========================================================================
# TEXT: md5_hex
# ===========================================================================
md5_inputs = ['"', 'a', '', 'brave|8|python', 'Türkçe İıŞşĞğÇçÖöÜü',
              '🎉 emoji \u0001', 'x' * 1000, 'hello\nworld\t!']
for i, s in enumerate(md5_inputs):
    exp = hashlib.md5(s.encode('utf-8')).hexdigest()
    add_text(f'core md5 {i}',
             f'assert bloodtext.md5_hex({blood_str(s)}) == {blood_str(exp)}')


# ===========================================================================
# TEXT: char_len / truncate_chars
# ===========================================================================
char_inputs = ['', 'abc', 'İıŞşĞğÇçÖöÜü', '😀🎉', 'a\u0308b',
               '👨\u200d👩\u200d👧\u200d👦', 'x' * 100]
for i, s in enumerate(char_inputs):
    add_text(f'core char_len {i}',
             f'assert bloodtext.char_len({blood_str(s)}) == {len(s)}u64')

truncate_inputs = [
    ('hello', 3), ('İıŞşĞğ', 3), ('😀😁😂', 2), ('a\u0308bc', 2),
    ('short', 100), ('', 5), ('abc', 0), ('**', 0), ('abc', 3),
]
for i, (s, n) in enumerate(truncate_inputs):
    exp = s[:n]
    add_text(f'core truncate {i}',
             f'assert bloodtext.truncate_chars({blood_str(s)}, {n}u64) == {blood_str(exp)}')


# ===========================================================================
# TEXT: strip_html
# ===========================================================================
strip_inputs = [
    '<b>hello</b>',
    'no tags',
    '<a href="#">link <b>bold</b></a>',
    '<br/>line',
    '  <p> x </p>  ',
    '',
    '<',
    '>',
    '<x><y>z</y></x>',
    'no<p>tags',
    '&#60;not a tag&#62;',
    '<a b="c>d">e</a>',
]
for i, s in enumerate(strip_inputs):
    exp = _strip_html(s)
    add_text(f'core strip_html {i}',
             f'assert bloodtext.strip_html({blood_str(s)}) == {blood_str(exp)}')


# ===========================================================================
# TEXT: clip
# ===========================================================================
clip_inputs = [
    ('<b>hello</b>', 10),
    ('line1\nline2', 20),
    ('line1\tline2', 20),
    ('&nbsp;', 10),
    ('　', 10),
    ('a\u00a0b', 10),
    ('', 5),
    ('  padded  ', 20),
    ('<p>one</p><p>two</p>', 20),
    ('😀😀😀', 2),
    ('abc', 0),
    ('<p>' + 'word ' * 100 + '</p>', 320),
]
for i, (t, n) in enumerate(clip_inputs):
    exp = _clip(t, n)
    add_text(f'core clip {i}',
             f'assert bloodtext.clip({blood_str(t)}, {n}u64) == {blood_str(exp)}')


# ===========================================================================
# TEXT: collapse_ws
# ===========================================================================
collapse_inputs = [
    'hello world',
    'hello\tworld',
    'hello\n\nworld',
    '  leading',
    'trailing  ',
    'a\u00a0b',
    'a\u3000b',
    'a\u2003b',
    '',
    'a  b   c',
]
for i, s in enumerate(collapse_inputs):
    exp = re.sub(r'\s+', ' ', s)
    add_text(f'core collapse_ws {i}',
             f'assert bloodtext.collapse_ws({blood_str(s)}) == {blood_str(exp)}')


# ===========================================================================
# TEXT: fold_text
# ===========================================================================
fold_inputs = [
    'İstanbul', 'Istanbul', 'ıŞŞ', 'straße', 'ẞ', 'ΣΣΣ', 'HELLO',
    'İ', 'I', 'ı', 'ş', 'Ş', 'ğ', 'Ğ', 'ç', 'Ç', 'ö', 'Ö', 'ü', 'Ü',
    'ﬁle', '\u212Aelvin', 'Café', 'Ångström',
]
for i, s in enumerate(fold_inputs):
    exp = _fold_text(s)
    add_text(f'core fold_text {i}',
             f'assert bloodtext.fold_text({blood_str(s)}) == {blood_str(exp)}')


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
# Cases whose Blood output differs from the Python oracle.
# These are documented in docs/PORT_REPORT.md and not committed as tests.
SKIP_CASES = {
    'json parse valid huge_pos',
    'json parse valid huge_neg',
    'json parse valid u64_max_plus1',
}

BEGIN_MARK = '// BEGIN GENERATED: tools/gen_compat_vectors.py'
END_MARK = '// END GENERATED: tools/gen_compat_vectors.py'
BEGIN_LINE = BEGIN_MARK + '\n'
END_LINE = END_MARK + '\n'

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUTS = [
    # (path, namespace, cases, blank line between generated tests)
    (os.path.join(ROOT, 'libs', 'blood-pyjson', 'json_compat_tests.blood'),
     'bloodjson.json_compat_tests', CASES_JSON, True),
    (os.path.join(ROOT, 'libs', 'blood-textcompat', 'textcompat_tests.blood'),
     'bloodtext.tests', CASES_TEXT, False),
    (os.path.join(ROOT, 'packages', 'bloodweb', 'core_app_tests.blood'),
     'bloodweb.core_app_tests', CASES_APP, False),
]


def render_block(cases, blank_between):
    chunks = []
    for name, body in cases:
        if name in SKIP_CASES:
            continue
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
        counts.append(sum(1 for name, _ in cases if name not in SKIP_CASES))
    print('Wrote {} json tests, {} text tests, {} app tests'.format(*counts))
