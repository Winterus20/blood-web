#!/usr/bin/env python
"""web.py cevrimdisi birim testleri (ag yok; unittest).

  python -m unittest -v test_web.py
"""
import base64
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import web  # noqa: E402


def _res_item(url='https://docs.python.org/3/library/asyncio.html', title='Python asyncio timeout',
              snippet='asyncio timeout docs', engine='brave'):
    return {'title': title, 'url': url, 'snippet': snippet, 'engine': engine}


class TempCacheCase(unittest.TestCase):
    """Her testte cache yollarini gecici klasore yonlendirir."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='web_test_')
        self._orig = {k: getattr(web, k) for k in
                      ('CACHE_ROOT', 'SEARCH_CACHE', 'FETCH_CACHE', 'BROWSE_CACHE',
                       'PROVIDER_CACHE', 'PRUNE_MARK', '_DEBUG')}
        web.CACHE_ROOT = self.tmp
        web.SEARCH_CACHE = os.path.join(self.tmp, 'search')
        web.FETCH_CACHE = os.path.join(self.tmp, 'fetch')
        web.BROWSE_CACHE = os.path.join(self.tmp, 'browse')
        web.PROVIDER_CACHE = os.path.join(self.tmp, 'providers.json')
        web.PRUNE_MARK = os.path.join(self.tmp, '.pruned')
        web._DEBUG = False

    def tearDown(self):
        for k, v in self._orig.items():
            setattr(web, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)


class ValidateTests(unittest.TestCase):
    def test_site_operator(self):
        q = 'site:docs.python.org asyncio timeout'
        good = [_res_item(), _res_item(url='https://docs.python.org/3/library/asyncio-task.html')]
        self.assertTrue(web._validate(q, good))
        bad = [_res_item(url='https://example.com/a'), _res_item(url='https://example.org/b')]
        self.assertFalse(web._validate(q, bad))

    def test_terms(self):
        self.assertTrue(web._validate('python asyncio', [_res_item()]))
        self.assertFalse(web._validate('kubernetes helm', [_res_item()]))
        self.assertFalse(web._validate('python', []))
        self.assertTrue(web._validate('a b', [_res_item(title='x', snippet='', url='https://x.test/1')]))


class BingDecodeTests(unittest.TestCase):
    def test_decodes_bing_redirect(self):
        url = 'https://example.com/bir?x=1'
        enc = base64.urlsafe_b64encode(url.encode()).decode().rstrip('=')
        self.assertEqual(web._bing_decode(f'https://www.bing.com/ck/a?!&&u=a1{enc}&ntb=1'), url)

    def test_plain_url_unchanged(self):
        self.assertEqual(web._bing_decode('https://example.com/x'), 'https://example.com/x')


class ExtractionTests(unittest.TestCase):
    HTML = ('<html><head><title>Test Baslik</title></head><body>'
            '<nav>MENU</nav><article><h1>Baslik</h1><p>Merhaba dunya</p>'
            '<script>bad()</script><a href="/x">link</a></article><footer>FOOT</footer></body></html>')

    def test_raw_strips_chrome_and_scripts(self):
        title, txt = web._extract(self.HTML, 'https://ornek.test', raw=True)
        self.assertEqual(title, 'Test Baslik')
        self.assertIn('Merhaba dunya', txt)
        for bad in ('MENU', 'FOOT', 'bad()'):
            self.assertNotIn(bad, txt)

    def test_markdown_path_unwraps_links(self):
        _title, md = web._extract(self.HTML, 'https://ornek.test')
        self.assertIn('Merhaba dunya', md)
        self.assertIn('Baslik', md)
        self.assertNotIn('](' , md)

    def test_selector(self):
        html = '<html><body><div class="a">A metni</div><div class="b">B metni</div></body></html>'
        _title, txt = web._extract(html, 'https://x.test', selector='.b', raw=True)
        self.assertEqual(txt.strip(), 'B metni')

    def test_extract_links(self):
        html = ('<a href="/rel">Rel</a><a href="https://x.test/abs#frag">Abs</a>'
                '<a href="javascript:void(0)">JS</a><a href="mailto:a@b.c">Mail</a>'
                '<a href="/rel">Rel tekrar</a><a href="../up">Up</a>')
        out = web._extract_links(html, 'https://ornek.test/dir/sayfa')
        urls = [x['url'] for x in out]
        self.assertEqual(urls, ['https://ornek.test/rel', 'https://x.test/abs', 'https://ornek.test/up'])
        self.assertEqual(out[0]['text'], 'Rel')

    def test_md_links_dedupe(self):
        md = '[a](https://x.test/1) [b](https://x.test/1) [c](https://y.test/2)'
        out = web._md_links(md)
        self.assertEqual([x['url'] for x in out], ['https://x.test/1', 'https://y.test/2'])


class PackTests(unittest.TestCase):
    def test_filters_clips_and_limits(self):
        good = [('T1', 'https://a.test', 'snip 1'), ('bad', 'ftp://x', ''),
                ('T2', 'https://b.test', '  <b>snip</b> 2  '), ('T3', 'http://c.test', 'snip 3')]
        out = web._pack('brave', good, 2)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[1]['snippet'], 'snip 2')
        self.assertEqual(out[0]['engine'], 'brave')
        self.assertIsNone(web._pack('brave', [('x', 'not-a-url', '')], 5))
        self.assertIsNone(web._pack('brave', [], 5))


class SearchTests(TempCacheCase):
    def _patch_net(self, ddg=None, bing=None):
        return [mock.patch.object(web, '_ddgs_results', lambda q, n, opts=None: ddg),
                mock.patch.object(web, '_searxng_results', lambda q, n, opts=None: None),
                mock.patch.object(web, '_ddg_results', lambda q, n: ddg),
                mock.patch.object(web, '_bing_results', lambda q, n: bing)]

    def test_empty_result_not_cached(self):
        calls = []
        def fake(q, n):
            calls.append(q); return None
        patches = [mock.patch.object(web, 'API_ORDER', ['brave']),
                   mock.patch.object(web, 'API_SEARCH', {'brave': fake}),
                   mock.patch.object(web, '_api_key', lambda e: 'k')] + self._patch_net()
        for p in patches: p.start()
        try:
            self.assertEqual(web.search('bos sorgu'), [])
            self.assertEqual(web.search('bos sorgu'), [])
            self.assertEqual(len(calls), 2)
            self.assertFalse(os.path.isdir(web.SEARCH_CACHE) and
                             [f for f in os.listdir(web.SEARCH_CACHE) if f.endswith('.json')])
        finally:
            for p in patches: p.stop()

    def test_cached_nonempty_result(self):
        calls = []
        good = [_res_item()]
        def fake(q, n):
            calls.append(q); return list(good)
        patches = [mock.patch.object(web, 'API_ORDER', ['brave']),
                   mock.patch.object(web, 'API_SEARCH', {'brave': fake}),
                   mock.patch.object(web, '_api_key', lambda e: 'k')] + self._patch_net()
        for p in patches: p.start()
        try:
            r1 = web.search('python asyncio')
            r2 = web.search('python asyncio')
            self.assertEqual(r1, good)
            self.assertEqual(r2, good)
            self.assertEqual(len(calls), 1)          # ikinci cagri cache'ten
            files = [f for f in os.listdir(web.SEARCH_CACHE) if f.endswith('.json')]
            self.assertEqual(len(files), 1)
            # farkli n -> farkli cache anahtari
            web.search('python asyncio', n=2)
            self.assertEqual(len(calls), 2)
        finally:
            for p in patches: p.stop()

    def test_legacy_empty_cache_ignored(self):
        good = [_res_item()]
        ck = web._search_cache_path('python asyncio', 8, 'auto')
        web._write_json(ck, [])
        calls = []
        def fake(q, n):
            calls.append(q); return list(good)
        patches = [mock.patch.object(web, 'API_ORDER', ['brave']),
                   mock.patch.object(web, 'API_SEARCH', {'brave': fake}),
                   mock.patch.object(web, '_api_key', lambda e: 'k')] + self._patch_net()
        for p in patches: p.start()
        try:
            r = web.search('python asyncio')
            self.assertEqual(r, good)
            self.assertEqual(len(calls), 1)
            self.assertEqual(web._read_json(ck), good)
        finally:
            for p in patches: p.stop()

    def test_circuit_breaker_skips_failing_provider(self):
        calls = []
        def boom(q, n):
            calls.append(q); raise RuntimeError('Boom 429')
        patches = [mock.patch.object(web, 'API_ORDER', ['brave']),
                   mock.patch.object(web, 'API_SEARCH', {'brave': boom}),
                   mock.patch.object(web, '_api_key', lambda e: 'k')] + self._patch_net()
        for p in patches: p.start()
        try:
            web.search('ilk sorgu')
            st = web._provider_state()
            self.assertIn('brave', st)
            self.assertIn('Boom 429', st['brave']['reason'])
            web.search('ikinci sorgu')          # ayni sorgu degil; yine de atlanmali
            self.assertEqual(len(calls), 1)     # saglayici tekrar cagrilmadi
            ok_skip = web._provider_skip('brave')
            self.assertIn('Boom', ok_skip)
        finally:
            for p in patches: p.stop()

    def test_provider_ok_clears_breaker(self):
        web._provider_fail('serper', 'gecici')
        self.assertIsNotNone(web._provider_skip('serper'))
        web._provider_ok('serper')
        self.assertIsNone(web._provider_skip('serper'))

    def test_explicit_engine_without_key(self):
        with mock.patch.object(web, '_api_key', lambda e: None):
            self.assertEqual(web.search('python', engine='brave'), [])
        self.assertFalse(os.path.isdir(web.SEARCH_CACHE) and
                         [f for f in os.listdir(web.SEARCH_CACHE) if f.endswith('.json')])

    def test_ddg_http_explicit_engine(self):
        good = [_res_item(engine='ddg-http')]
        with mock.patch.object(web, '_ddg_results', lambda q, n: list(good)):
            self.assertEqual(web.search('python asyncio', engine='ddg-http'), good)


class FinalizeTests(unittest.TestCase):
    def test_truncation_flags(self):
        r = {'text': 'abcdef', 'info': {'status': 200}}
        web._finalize_fetch(r, 3)
        self.assertEqual(r['text'], 'abc')
        self.assertEqual(r['chars'], 6)
        self.assertTrue(r['truncated'])
        self.assertTrue(r['ok'])
        r2 = web._finalize_fetch({'text': 'abcdef', 'info': {'status': 200}}, 0)
        self.assertEqual(r2['text'], 'abcdef')
        self.assertFalse(r2['truncated'])
        r3 = web._finalize_fetch({'text': 'abcdef', 'info': {'status': 200}}, 10)
        self.assertFalse(r3['truncated'])

    def test_result_ok(self):
        base = {'text': 'yeterli metin', 'engine': 'httpx', 'info': {'status': 200}}
        self.assertTrue(web._result_ok(base))
        self.assertFalse(web._result_ok({'text': '  ', 'engine': 'httpx', 'info': {}}))
        self.assertFalse(web._result_ok({**base, 'info': {'needs_browser': True}}))
        self.assertFalse(web._result_ok({**base, 'info': {'challenge': True}}))
        self.assertFalse(web._result_ok({**base, 'engine': 'httpx-error'}))
        self.assertFalse(web._result_ok({**base, 'info': {'error': 'boom'}}))


class FetchAttemptsTests(unittest.TestCase):
    def test_attempt_reason(self):
        now = time.time()
        a = web._attempt('httpx', False, {'status': 200, 'blocked': False, 'tiny': True}, 100, now)
        self.assertTrue(a['reason'].startswith('tiny'))
        a = web._attempt('httpx', False, {'status': 403, 'blocked': True, 'tiny': False}, 100, now)
        self.assertEqual(a['reason'], 'blocked/challenge')
        a = web._attempt('httpx', False, {'error': 'TimeoutError: x'}, None, now)
        self.assertIn('TimeoutError', a['reason'])
        a = web._attempt('httpx', True, {'status': 200, 'blocked': False, 'tiny': False}, 900, now)
        self.assertTrue(a['ok'])
        self.assertNotIn('reason', a)
        self.assertEqual(a['chars'], 900)

    def test_fallback_to_cffi_records_attempts(self):
        tiny = ('T', 'kisa', {'status': 200, 'blocked': False, 'tiny': True}, [])
        good = ('T', 'curl ile gelen uzun metin', {'status': 200, 'blocked': False, 'tiny': False}, [])
        with mock.patch.object(web, 'httpx_fetch', lambda *a, **k: tiny), \
             mock.patch.object(web, 'cffi_fetch', lambda *a, **k: good):
            r = web.fetch('https://x.test')
        self.assertEqual(r['engine'], 'curl_cffi')
        self.assertEqual(r['text'], 'curl ile gelen uzun metin')
        self.assertEqual(len(r['attempts']), 2)
        self.assertFalse(r['attempts'][0]['ok'])
        self.assertTrue(r['attempts'][0]['reason'].startswith('tiny'))
        self.assertTrue(r['attempts'][1]['ok'])

    def test_remote_stage_links(self):
        blocked = ('', '', {'status': 403, 'blocked': True, 'tiny': False}, [])
        rr = {'url': 'https://x.test', 'title': 'Uzak', 'engine': 'exa', 'api': [],
              'text': '[a](https://x.test/1) ve ' + ('uzun metin ' * 60),
              'info': {'status': 200, 'remote': True}}
        with mock.patch.object(web, 'httpx_fetch', lambda *a, **k: blocked), \
             mock.patch.object(web, 'cffi_fetch', lambda *a, **k: blocked), \
             mock.patch.object(web, 'remote_extract', lambda u, *a, **k: dict(rr)):
            r = web.fetch('https://x.test', links=True)
        self.assertEqual(r['engine'], 'exa')
        self.assertEqual(r['links'][0]['url'], 'https://x.test/1')
        self.assertEqual(r['attempts'][-1]['engine'], 'remote:exa')
        self.assertTrue(r['attempts'][-1]['ok'])

    def test_needs_browser_when_all_fail(self):
        def err(*a, **k):
            raise RuntimeError('baglanti hatasi')
        with mock.patch.object(web, 'httpx_fetch', err), \
             mock.patch.object(web, 'cffi_fetch', err), \
             mock.patch.object(web, 'remote_extract', lambda u, *a, **k: None):
            r = web.fetch('https://x.test')
        self.assertTrue(r['info']['needs_browser'])
        self.assertFalse(web._result_ok(r))
        engines = [a['engine'] for a in r['attempts']]
        self.assertEqual(engines, ['httpx', 'curl_cffi', 'remote'])
        self.assertFalse(any(a['ok'] for a in r['attempts']))


class CacheTests(TempCacheCase):
    OPTS = dict(selector=None, raw=False, remote=True, links=False)

    def test_put_skips_bad_results(self):
        web._cache_put('https://x.test/1', self.OPTS,
                       {'text': 'yeterli', 'engine': 'httpx', 'info': {'status': 200}})
        web._cache_put('https://x.test/2', self.OPTS,
                       {'text': 'yeterli', 'engine': 'httpx', 'info': {'needs_browser': True}})
        web._cache_put('https://x.test/3', self.OPTS,
                       {'text': 'yeterli', 'engine': 'httpx', 'info': {'challenge': True}})
        web._cache_put('https://x.test/4', self.OPTS,
                       {'text': '   ', 'engine': 'httpx', 'info': {'status': 200}})
        web._cache_put('https://x.test/5', self.OPTS,
                       {'text': 'yeterli', 'engine': 'httpx-error', 'info': {}})
        files = web._cache_files(web.FETCH_CACHE)
        self.assertEqual(len(files), 1)
        self.assertIsNotNone(web._cache_get('https://x.test/1', self.OPTS))
        self.assertIsNone(web._cache_get('https://x.test/2', self.OPTS))

    def test_fetch_key_ignores_max_chars(self):
        opts = web._fetch_opts(selector=None, raw=False, remote=True, links=False)
        self.assertNotIn('max', opts)
        k1 = web._fetch_key('https://x.test', opts)
        k2 = web._fetch_key('https://x.test', web._fetch_opts(None, False, True, False))
        k3 = web._fetch_key('https://x.test', web._fetch_opts('.a', False, True, False))
        self.assertEqual(k1, k2)
        self.assertNotEqual(k1, k3)

    def test_expired_cache_miss(self):
        p = os.path.join(web.FETCH_CACHE, web._fetch_key('https://x.test', self.OPTS) + '.json')
        web._write_json(p, {'text': 'eski', 'engine': 'httpx', 'info': {'status': 200}})
        old = time.time() - web.FETCH_TTL - 10
        os.utime(p, (old, old))
        self.assertIsNone(web._cache_get('https://x.test', self.OPTS))

    def _fake_fetch(self, u, selector=None, raw=False, remote=True, links=False):
        return {'url': u, 'title': 'T', 'text': 'metin-' + u, 'engine': 'httpx',
                'info': {'status': 200}, 'api': [], 'links': [], 'attempts': []}

    def test_run_batch_parallel_order_and_cache(self):
        urls = ['https://x.test/1', 'https://x.test/2', 'https://x.test/3', 'https://x.test/4']
        with mock.patch.object(web, 'fetch', self._fake_fetch):
            r = web.run_batch(urls, workers=3)
        self.assertEqual([x['url'] for x in r], urls)
        self.assertEqual([x['text'] for x in r], ['metin-' + u for u in urls])
        self.assertTrue(all(x['ok'] and not x['truncated'] for x in r))
        self.assertTrue(all(x['chars'] == len('metin-' + x['url']) for x in r))
        # ikinci cagri: fetch HIC cagrilmamali; max_chars=4 uygulanir, tam metin cache'ten gelir
        def must_not_call(*a, **k):
            raise AssertionError('cache hit olmasina ragmen fetch cagrildi')
        with mock.patch.object(web, 'fetch', must_not_call):
            r2 = web.run_batch(urls, max_chars=4, workers=3)
        self.assertEqual([x['text'] for x in r2], ['meti'] * 4)
        self.assertTrue(all(x.get('cached') for x in r2))
        self.assertTrue(all(x['truncated'] for x in r2))
        self.assertTrue(all(x['chars'] == len('metin-' + x['url']) for x in r2))

    def test_run_batch_workers_one_sequential(self):
        order = []
        def rec(u, **k):
            order.append(u)
            return self._fake_fetch(u)
        with mock.patch.object(web, 'fetch', rec):
            web.run_batch(['https://x.test/a', 'https://x.test/b'], workers=1, use_cache=False)
        self.assertEqual(order, ['https://x.test/a', 'https://x.test/b'])

    def test_run_batch_failure_kept_not_cached(self):
        def bad(u, **k):
            return {'url': u, 'title': '', 'text': '', 'engine': 'httpx-error',
                    'info': {'error': 'boom'}, 'api': [], 'links': [], 'attempts': []}
        with mock.patch.object(web, 'fetch', bad):
            r = web.run_batch(['https://x.test/1'], workers=1)
        self.assertFalse(r[0]['ok'])
        self.assertFalse(os.path.isdir(web.FETCH_CACHE) and
                         [f for f in os.listdir(web.FETCH_CACHE) if f.endswith('.json')])
        self.assertEqual(web._exit_code(r), 2)
        self.assertEqual(web._exit_code([self._fake_fetch('https://x.test/1')]), 0)
        self.assertEqual(web._exit_code([self._fake_fetch('https://x.test/1'), r[0]]), 3)

    def test_cache_stats_clear_expired(self):
        now = time.time()
        old = now - 7 * 3600
        p_old = os.path.join(web.SEARCH_CACHE, 'old.json')
        p_new = os.path.join(web.SEARCH_CACHE, 'new.json')
        web._write_json(p_old, [])
        web._write_json(p_new, [_res_item()])
        os.utime(p_old, (old, old))
        p_fetch = os.path.join(web.FETCH_CACHE, 'f.json')
        web._write_json(p_fetch, {'text': 'abc', 'engine': 'httpx', 'info': {'status': 200}})
        p_br = os.path.join(web.BROWSE_CACHE, 'b.json')
        web._write_json(p_br, {'text': 'abc'})
        os.utime(p_br, (old, old))
        web._write_json(web.PROVIDER_CACHE, {
            'brave': {'until': now + 300, 'reason': 'x', 'at': now},
            'linkup': {'until': now - 300, 'reason': 'y', 'at': now - 900}})
        st = web.cache_stats()
        self.assertEqual(st['search']['files'], 2)
        self.assertEqual(st['search']['fresh'], 1)
        self.assertEqual(st['search']['expired'], 1)
        self.assertEqual(st['search']['empty'], 1)
        self.assertEqual(st['fetch']['files'], 1)
        self.assertEqual(st['browse']['expired'], 1)
        r = web.cache_clear('all', expired_only=True)
        self.assertEqual(r, {'search': 1, 'fetch': 0, 'browse': 1, 'providers': 1})
        self.assertEqual(os.listdir(web.SEARCH_CACHE), ['new.json'])
        self.assertEqual(list(web._provider_state().keys()), ['brave'])
        r2 = web.cache_clear('all')
        self.assertEqual(r2, {'search': 1, 'fetch': 1, 'browse': 0, 'providers': 1})
        self.assertFalse(os.path.exists(web.PROVIDER_CACHE))

    def test_maybe_prune(self):
        p_old = os.path.join(web.SEARCH_CACHE, 'old.json')
        web._write_json(p_old, [_res_item()])
        old = time.time() - 2 * web.SEARCH_TTL - 100
        os.utime(p_old, (old, old))
        self.assertEqual(web._maybe_prune(), 1)
        self.assertFalse(os.path.exists(p_old))
        self.assertTrue(os.path.exists(web.PRUNE_MARK))
        self.assertEqual(web._maybe_prune(), 0)     # 6 saat gecmeden tekrar calismaz


class DoctorTests(TempCacheCase):
    def test_offline_report(self):
        env = {'SERPER_API_KEY': 'test', 'BRAVE_SEARCH_API_KEY': 'test'}
        with mock.patch.dict(os.environ, env, clear=True):
            d = web.doctor(live=False)
        self.assertEqual(d['version'], web.VERSION)
        self.assertTrue(d['providers']['serper']['key'])
        self.assertEqual(d['providers']['serper']['env'], 'SERPER_API_KEY')
        self.assertTrue(d['providers']['brave']['key'])
        self.assertEqual(d['providers']['brave']['env'], 'BRAVE_SEARCH_API_KEY')
        self.assertFalse(d['providers']['exa']['key'])
        self.assertTrue(d['deps']['httpx']['installed'])
        self.assertEqual(set(d['cache'].keys()), {'search', 'fetch', 'browse'})
        self.assertNotIn('live', d['providers']['serper'])

    def test_cooldown_shown(self):
        web._provider_fail('linkup', '429 kredi yok')
        with mock.patch.dict(os.environ, {}, clear=True):
            d = web.doctor(live=False)
        p = d['providers']['linkup']
        self.assertGreater(p['cooldown_s'], 0)
        self.assertIn('429', p['cooldown_reason'])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            web._print_doctor(d)
        self.assertIn('cooldown', buf.getvalue())

    def test_live_marks_no_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            d = web.doctor(live=True)
        for p in d['providers'].values():
            self.assertEqual(p['live'], 'no key')


class CliTests(TempCacheCase):
    def setUp(self):
        super().setUp()
        self.ap = web.build_parser()

    def parse(self, argv):
        with contextlib.redirect_stderr(io.StringIO()):
            return self.ap.parse_args(argv)

    def test_search_defaults_and_flags(self):
        a = self.parse(['search', 'sorgu'])
        self.assertEqual(a.engine, 'auto')
        self.assertEqual(a.n, 8)
        self.assertFalse(a.json)
        self.assertFalse(a.debug)
        a = self.parse(['search', 'sorgu', '-n', '3', '--engine', 'ddg-http', '--json', '--debug'])
        self.assertEqual(a.engine, 'ddg-http')
        self.assertTrue(a.json)
        self.assertTrue(a.debug)
        for eng in ('auto', 'brave', 'serper', 'exa', 'tavily', 'querit', 'linkup',
                    'firecrawl', 'ddg-http', 'bing'):
            self.assertEqual(self.parse(['search', 'q', '--engine', eng]).engine, eng)
        with self.assertRaises(SystemExit):
            self.parse(['search', 'q', '--engine', 'ddg'])     # tarayici arama browser_use.py'de

    def test_fetch_defaults_and_flags(self):
        a = self.parse(['fetch', 'https://x.test/1', 'https://x.test/2'])
        self.assertTrue(a.remote)
        self.assertEqual(a.max_chars, 20000)
        self.assertEqual(a.workers, 4)
        self.assertEqual(a.links_limit, 80)
        self.assertFalse(a.links)
        self.assertFalse(a.debug)
        a = self.parse(['fetch', 'u', '--no-remote', '--max-chars', '0', '--workers', '1',
                        '--links', '--links-limit', '5', '--no-cache', '--raw', '--json'])
        self.assertFalse(a.remote)
        self.assertEqual(a.max_chars, 0)
        self.assertEqual(a.workers, 1)
        self.assertTrue(a.links)
        self.assertEqual(a.links_limit, 5)
        self.assertTrue(a.no_cache)
        self.assertTrue(a.raw)
        self.assertTrue(a.json)
        with self.assertRaises(SystemExit):
            self.parse(['fetch', 'u', '--no-render'])          # kaldirildi: Playwright yok

    def test_doctor_cache_parsers(self):
        a = self.parse(['doctor', '--live', '--json'])
        self.assertTrue(a.live); self.assertTrue(a.json)
        a = self.parse(['cache', 'stats', '--json'])
        self.assertEqual(a.cache_cmd, 'stats'); self.assertTrue(a.json)
        a = self.parse(['cache', 'clear', 'fetch', '--expired'])
        self.assertEqual(a.cache_cmd, 'clear'); self.assertEqual(a.which, 'fetch')
        self.assertTrue(a.expired)
        a = self.parse(['cache', 'clear'])
        self.assertEqual(a.which, 'all')

    def test_main_search_exit_codes(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(web, 'search', lambda *a, **k: []), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                web.main(['search', 'bos'])
        self.assertEqual(cm.exception.code, 2)
        self.assertIn('sonuc yok', err.getvalue())
        out = io.StringIO()
        with mock.patch.object(web, 'search', lambda *a, **k: [_res_item()]), \
             contextlib.redirect_stdout(out):
            web.main(['search', 'python'])
        self.assertEqual(json.loads(out.getvalue()), [_res_item()])

    def test_main_fetch_exit_codes(self):
        ok_res = {'url': 'https://x.test/1', 'title': 'T', 'text': 'metin', 'engine': 'httpx',
                  'info': {'status': 200}, 'api': [], 'links': [], 'attempts': []}
        for res, code in (([ok_res], None), ([ok_res, dict(ok_res, text='')], 3)):
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(web, 'run_batch', lambda *a, **k: [dict(x) for x in res]), \
                 contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                if code is None:
                    web.main(['fetch', 'https://x.test/1', '--json'])
                else:
                    with self.assertRaises(SystemExit) as cm:
                        web.main(['fetch', 'https://x.test/1', 'https://x.test/2', '--json'])
                    self.assertEqual(cm.exception.code, code)

    def test_render_redirects(self):
        fake = mock.Mock()
        fake.return_value.returncode = 0
        with mock.patch.object(web.subprocess, 'run', fake) if hasattr(web, 'subprocess') else mock.patch('subprocess.run', fake):
            with self.assertRaises(SystemExit) as cm:
                web.main(['render', 'https://x.test', '--scroll'])
        self.assertEqual(cm.exception.code, 0)
        argv = fake.call_args[0][0]
        self.assertIn('browser_use.py', argv[1])
        self.assertEqual(argv[2:], ['render', 'https://x.test', '--scroll'])



class V11SelectionTinyTests(unittest.TestCase):
    def test_selector_header_kept(self):
        html = ('<html><head><title>T</title></head><body><header><h1>HEADER TEXT</h1></header>'
                '<main><p>' + ('main content ' * 80) + '</p></main></body></html>')
        _t, md = web._extract(html, 'https://x.test', selector='header', raw=True)
        self.assertIn('HEADER TEXT', md)
        self.assertNotIn('main content', md)

    def test_selector_missing_flag(self):
        html = '<html><body><div class="a">A metni</div></body></html>'
        meta = {}
        _t, md = web._extract(html, 'https://x.test', selector='#none', raw=True, meta=meta)
        self.assertFalse(meta['selector_found'])
        self.assertIn('A metni', md)

    def test_selector_short_content_valid(self):
        html = '<html><body><h1>Title</h1><p>' + ('uzun govde ' * 100) + '</p></body></html>'
        _t, md, info, _l = web._build_local_result('https://x.test', html.encode(), html,
                                                   'text/html', 200, 'h1', False, False)
        self.assertEqual(md.strip(), '# Title')
        self.assertTrue(info['selector_found'])
        self.assertFalse(info['tiny'])
        self.assertTrue(web._stage_ok(info))

    def test_selector_missing_in_info(self):
        html = '<html><body><div class="b">B metni</div></body></html>'
        _t, md, info, _l = web._build_local_result('https://x.test', html.encode(), html,
                                                   'text/html', 200, '.missing', True, False)
        self.assertFalse(info['selector_found'])
        self.assertIn('B metni', md)

    def test_tiny_short_valid_page(self):
        self.assertFalse(web._is_tiny_text('x' * 156, 'h' * 1256))
        self.assertTrue(web._is_tiny_text('az', 'h' * 3000))
        self.assertTrue(web._is_tiny_text('', '<html></html>'))
        self.assertFalse(web._is_tiny_text('kisa ama dolu bir metin' * 3, '<html>' + 'h' * 1200 + '</html>'))

    def test_challenge_false_positive_article(self):
        html = ('<html><head><title>How CAPTCHA Works</title></head><body><article>'
                '<h1>How CAPTCHA Works</h1><p>'
                + ('This article explains captcha systems and how they detect bots. ' * 30)
                + '</p></article></body></html>')
        _t, md, info, _l = web._build_local_result('https://blog.test/captcha', html.encode(), html,
                                                   'text/html', 200, None, False, False)
        self.assertGreater(len(md), 1000)
        self.assertFalse(info['blocked'])
        self.assertFalse(info['tiny'])

    def test_short_challenge_page_blocked(self):
        html = ('<html><head><title>Just a moment...</title></head><body>'
                '<p>Checking your browser before accessing the site.</p></body></html>')
        _t, md, info, _l = web._build_local_result('https://x.test', html.encode(), html,
                                                   'text/html', 200, None, False, False)
        self.assertTrue(info['blocked'])


class ContentTypeTests(unittest.TestCase):
    def test_json_pretty(self):
        body = json.dumps({'a': 1, 'b': 'x'}).encode()
        t, txt, info, _l = web._build_local_result('https://x.test/api', body, body.decode(),
                                                   'application/json; charset=utf-8', 200, None, False, False)
        self.assertTrue(info['json'])
        self.assertIn('"a": 1', txt)
        self.assertEqual(t, '')

    def test_plain_text(self):
        body = b'hello plain'
        _t, txt, info, _l = web._build_local_result('https://x.test/a.txt', body, 'hello plain',
                                                    'text/plain', 200, None, False, False)
        self.assertEqual(txt, 'hello plain')
        self.assertFalse(info['tiny'])

    def test_binary_unsupported(self):
        _t, txt, info, _l = web._build_local_result('https://x.test/img.png', b'\x89PNG....', '',
                                                    'image/png', 200, None, False, False)
        self.assertTrue(info['unsupported'])
        self.assertEqual(txt, '')


class FetchV11Tests(TempCacheCase):
    def test_404_definitive_no_browser(self):
        r404 = ('', '', {'status': 404, 'blocked': False, 'tiny': True, 'url': 'https://x.test/404'}, [])
        with mock.patch.object(web, 'httpx_fetch', lambda *a, **k: r404), \
             mock.patch.object(web, 'cffi_fetch', side_effect=AssertionError('cffi cagrilmamali')), \
             mock.patch.object(web, 'remote_extract', side_effect=AssertionError('remote cagrilmamali')):
            r = web.fetch('https://x.test/404')
        self.assertFalse(r['info'].get('needs_browser'))
        self.assertTrue(r['info']['not_found'])
        self.assertTrue(r['info']['definitive'])
        self.assertEqual(r['attempts'][0]['reason'], 'status 404')
        self.assertEqual(len(r['attempts']), 1)

    def test_short_valid_page_ok(self):
        short_ok = ('Example', 'x' * 156, {'status': 200, 'blocked': False, 'tiny': False,
                                          'url': 'https://x.test'}, [])
        with mock.patch.object(web, 'httpx_fetch', lambda *a, **k: short_ok), \
             mock.patch.object(web, 'cffi_fetch', side_effect=AssertionError('cffi cagrilmamali')):
            r = web.fetch('https://x.test')
        self.assertTrue(web._result_ok(r))
        self.assertEqual(r['engine'], 'httpx')

    def test_remote_skipped_with_selector(self):
        blocked = ('', '', {'status': 403, 'blocked': True, 'tiny': False}, [])
        with mock.patch.object(web, 'httpx_fetch', lambda *a, **k: blocked), \
             mock.patch.object(web, 'cffi_fetch', lambda *a, **k: blocked), \
             mock.patch.object(web, 'remote_extract', side_effect=AssertionError('remote cagrilmamali')):
            r = web.fetch('https://x.test', selector='.x')
        self.assertEqual(r['info'].get('remote_skipped'), 'selector')
        self.assertFalse(any('remote' in a['engine'] for a in r['attempts']))

    def test_stale_fallback_on_block(self):
        stale = {'url': 'https://x.test', 'title': 'Eski', 'text': 'eski metin ' * 50,
                 'engine': 'httpx', 'info': {'status': 200}, 'api': [], 'links': []}
        blocked = ('', '', {'status': 403, 'blocked': True, 'tiny': False}, [])
        with mock.patch.object(web, 'httpx_fetch', lambda *a, **k: blocked), \
             mock.patch.object(web, 'cffi_fetch', lambda *a, **k: blocked), \
             mock.patch.object(web, 'remote_extract', lambda u, *a, **k: None):
            r = web.fetch('https://x.test', stale=stale, remote=False)
        self.assertTrue(r.get('stale'))
        self.assertEqual(r['text'], stale['text'])
        self.assertEqual(r['attempts'][-1]['engine'], 'stale-cache')
        self.assertFalse(r['info'].get('needs_browser'))

    def test_stale_revalidated_304(self):
        stale = {'url': 'https://x.test', 'title': 'Eski', 'text': 'eski metin ' * 50,
                 'engine': 'httpx', 'info': {'status': 200, 'etag': '"v1"'},
                 'api': [], 'links': []}
        seen = {}

        def fake_httpx(url, **kw):
            seen.update(kw)
            return ('', '', {'status': 304, 'final_url': url, 'text_len': 0}, [])

        with mock.patch.object(web, 'httpx_fetch', fake_httpx), \
             mock.patch.object(web, 'cffi_fetch', side_effect=AssertionError('cffi cagrilmamali')):
            r = web.fetch('https://x.test', stale=stale)
        self.assertTrue(r.get('cached'))
        self.assertTrue(r.get('revalidated'))
        self.assertEqual(seen['headers'].get('If-None-Match'), '"v1"')
        self.assertEqual(r['attempts'][-1]['status'], 304)

    def test_stale_not_used_for_404(self):
        stale = {'url': 'https://x.test', 'title': 'Eski', 'text': 'eski metin ' * 50,
                 'engine': 'httpx', 'info': {'status': 200}, 'api': [], 'links': []}
        r404 = ('', '', {'status': 404, 'blocked': False, 'tiny': True}, [])
        with mock.patch.object(web, 'httpx_fetch', lambda *a, **k: r404):
            r = web.fetch('https://x.test', stale=stale)
        self.assertFalse(r.get('stale'))
        self.assertTrue(r['info'].get('not_found'))

    def test_private_host_blocked(self):
        with mock.patch.object(web, 'httpx_fetch', side_effect=AssertionError('ag cagrisi yapilmamali')):
            r = web.fetch('http://127.0.0.1:8080/secret')
        self.assertFalse(web._result_ok(r))
        self.assertIn('ozel/yerel', r['info']['error'])
        self.assertTrue(r['info']['definitive'])
        with mock.patch.object(web, 'httpx_fetch',
                               lambda *a, **k: ('', 'ok', {'status': 200, 'blocked': False, 'tiny': False}, [])):
            r2 = web.fetch('http://127.0.0.1:8080/secret', allow_private=True)
        self.assertTrue(web._result_ok(r2))

    def test_bad_scheme_blocked(self):
        r = web.fetch('file:///C:/Windows/win.ini')
        self.assertIn('desteklenmeyen', r['info']['error'])

    def test_robots_denied(self):
        with mock.patch.object(web, '_robots_allowed', lambda u: False), \
             mock.patch.object(web, 'httpx_fetch', side_effect=AssertionError('ag cagrisi yapilmamali')):
            r = web.fetch('https://x.test/page', robots=True)
        self.assertTrue(r['info'].get('robots_disallowed'))
        self.assertFalse(web._result_ok(r))

    def test_robots_permits_parser(self):
        txt = 'User-agent: *\nDisallow: /private\nAllow: /\n'
        self.assertTrue(web._robots_permits(txt, 'https://x.test/public'))
        self.assertFalse(web._robots_permits(txt, 'https://x.test/private/x'))

    def test_host_is_private_literals(self):
        for h in ('127.0.0.1', '10.1.2.3', '192.168.1.5', '169.254.1.1', '::1', 'localhost'):
            self.assertTrue(web._host_is_private(h), h)
        self.assertFalse(web._host_is_private('8.8.8.8'))


class SearchV11Tests(TempCacheCase):
    def _patch_free_none(self):
        return [mock.patch.object(web, '_ddgs_results', lambda q, n, opts=None: None),
                mock.patch.object(web, '_searxng_results', lambda q, n, opts=None: None),
                mock.patch.object(web, '_ddg_results', lambda q, n: None),
                mock.patch.object(web, '_bing_results', lambda q, n: None)]

    def test_n_zero_clamped(self):
        calls = []

        def fake(q, n):
            calls.append((q, n))
            return [_res_item()]

        patches = [mock.patch.object(web, 'API_ORDER', ['brave']),
                   mock.patch.object(web, 'API_SEARCH', {'brave': fake}),
                   mock.patch.object(web, '_api_key', lambda e: 'k')] + self._patch_free_none()
        for p in patches:
            p.start()
        try:
            r = web.search('python asyncio', n=0)
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(calls[0][1], 1)
        self.assertEqual(len(r), 1)
        self.assertIsNone(web._pack('x', [], 0))

    def test_pack_dedupe_and_published(self):
        rows = [('A', 'https://a.test/x?utm_source=1', 's'),
                ('B', 'https://a.test/x', 's2'),
                ('C', 'https://c.test', 's3', '2026-01-02')]
        out = web._pack('brave', rows, 5)
        self.assertEqual([x['url'] for x in out], ['https://a.test/x?utm_source=1', 'https://c.test'])
        self.assertEqual(out[1]['published_date'], '2026-01-02')

    def test_validate_quoted_and_ratio(self):
        q = '"machine learning" tutorial guide basics'
        good = [_res_item(title='Machine learning tutorial', snippet='guide', url='https://a.test')]
        self.assertTrue(web._validate(q, good))
        bad = [_res_item(title='cooking tutorial', snippet='guide recipes', url='https://a.test')]
        self.assertFalse(web._validate(q, bad))
        self.assertTrue(web._validate('ekşi turk kahvesi markasi',
                                      [_res_item(title='En iyi Türk kahvesi markası', snippet='', url='https://a.test')]))

    def test_api_error_classification(self):
        e = web.ApiError(429, 'INSUFFICIENT_FUNDS_CREDITS', 30)
        self.assertTrue(e.permanent)
        self.assertEqual(e.retry_after, 30)
        e2 = web.ApiError(429, 'rate limited', 120)
        self.assertFalse(e2.permanent)
        self.assertEqual(web._parse_retry_after('45'), 45)
        self.assertEqual(web._parse_retry_after('Wed, 01 Jan 2026 00:00:00 GMT'), 0)
        self.assertIsNone(web._parse_retry_after('xyz'))

    def test_provider_backoff_and_permanent(self):
        web._provider_fail('brave', 'x')
        st = web._provider_state()['brave']
        self.assertEqual(st['fails'], 1)
        self.assertGreater(st['until'], time.time() + 50)
        web._provider_fail('brave', 'x')
        st2 = web._provider_state()['brave']
        self.assertGreater(st2['until'] - time.time(), 250)
        web._provider_fail('brave', 'x')
        web._provider_fail('brave', 'x')
        st4 = web._provider_state()['brave']
        self.assertGreater(st4['until'] - time.time(), 1700)
        web._provider_fail('exa', 'bakiye yok', web.ApiError(403, 'forbidden'))
        self.assertGreater(web._provider_state()['exa']['until'] - time.time(), 5 * 3600)
        self.assertIn('bakiye', web._provider_skip('exa'))
        web._provider_fail('tavily', 'rate', web.ApiError(429, 'x', 120))
        self.assertGreater(web._provider_state()['tavily']['until'] - time.time(), 100)

    def test_explicit_engine_skips_cooldown_and_records_ok(self):
        web._provider_fail('brave', 'gecici')
        calls = []

        def fake(q, n):
            calls.append(q)
            return [_res_item()]

        patches = [mock.patch.object(web, '_api_key', lambda e: 'k'),
                   mock.patch.object(web, 'API_SEARCH', {'brave': fake})]
        for p in patches:
            p.start()
        try:
            self.assertEqual(web.search('python asyncio', engine='brave'), [])
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(calls, [])
        web._provider_ok('brave')
        for p in patches:
            p.start()
        try:
            r = web.search('python asyncio', engine='brave')
        finally:
            for p in patches:
                p.stop()
        self.assertTrue(r)
        self.assertEqual(len(calls), 1)

    def test_search_opts_passed_to_provider(self):
        seen = []

        def fake(q, n, opts=None):
            seen.append((q, n, dict(opts or {})))
            return [_res_item()]

        patches = [mock.patch.object(web, '_api_key', lambda e: 'k'),
                   mock.patch.object(web, 'API_SEARCH', {'brave': fake}),
                   mock.patch.object(web, '_provider_skip', lambda n: None),
                   mock.patch.object(web, '_provider_ok', lambda n: None)] + self._patch_free_none()
        for p in patches:
            p.start()
        try:
            r = web.search('python asyncio', engine='auto', time_range='week',
                           site='docs.python.org', country='tr', lang='tr')
        finally:
            for p in patches:
                p.stop()
        self.assertTrue(r)
        q, n, opts = seen[0]
        self.assertIn('site:docs.python.org', q)
        self.assertEqual(opts.get('time_range'), 'week')
        self.assertEqual(opts.get('country'), 'TR')
        self.assertEqual(opts.get('lang'), 'tr')
        k1 = web._search_cache_path('q', 8, 'auto')
        k2 = web._search_cache_path('q', 8, 'auto', {'site': 'a.test'})
        self.assertNotEqual(k1, k2)

    def test_site_filter_post(self):
        res = [_res_item(url='https://docs.python.org/a'), _res_item(url='https://evil.test/b')]
        self.assertEqual([x['url'] for x in web._filter_site(res, 'docs.python.org')],
                         ['https://docs.python.org/a'])

    def test_engine_all_rrf_merge(self):
        def a(q, n):
            return [_res_item(url='https://shared.test/1', title='S', engine='brave'),
                    _res_item(url='https://only-a.test/2', title='A', engine='brave')]

        def b(q, n):
            return [_res_item(url='https://shared.test/1', title='S2', engine='serper'),
                    _res_item(url='https://only-b.test/3', title='B', engine='serper')]

        patches = [mock.patch.object(web, 'API_ORDER', ['brave', 'serper']),
                   mock.patch.object(web, 'API_SEARCH', {'brave': a, 'serper': b}),
                   mock.patch.object(web, '_api_key', lambda e: 'k'),
                   mock.patch.object(web, '_provider_skip', lambda n: None),
                   mock.patch.object(web, '_provider_ok', lambda n: None)] + self._patch_free_none()
        for p in patches:
            p.start()
        try:
            r = web.search('python asyncio', engine='all', n=5)
        finally:
            for p in patches:
                p.stop()
        self.assertEqual(r[0]['url'], 'https://shared.test/1')
        self.assertEqual(set(r[0]['engines']), {'brave', 'serper'})
        self.assertEqual(len(r), 3)
        self.assertEqual(sum(1 for x in r if x['url'].startswith('https://shared')), 1)

    def test_unvalidated_fallback_marked(self):
        def fake(q, n):
            return [_res_item(title='alakasiz', snippet='', url='https://x.test', engine='brave')]

        patches = [mock.patch.object(web, 'API_ORDER', ['brave']),
                   mock.patch.object(web, 'API_SEARCH', {'brave': fake}),
                   mock.patch.object(web, '_api_key', lambda e: 'k')] + self._patch_free_none()
        for p in patches:
            p.start()
        try:
            r = web.search('kubernetes helm chart', engine='auto')
        finally:
            for p in patches:
                p.stop()
        self.assertTrue(r)
        self.assertIs(r[0].get('validated'), False)

    def test_api_order_env(self):
        with mock.patch.dict(os.environ, {'WEBPY_API_ORDER': 'serper, exa ,bogus'}, clear=False):
            self.assertEqual(web._api_order(), ['serper', 'exa'])
        with mock.patch.dict(os.environ, {'WEBPY_API_ORDER': ''}, clear=False):
            self.assertEqual(web._api_order(), web.API_ORDER)

    def test_brave_params_and_snippet(self):
        captured = {}

        def fake_json(url, **kw):
            captured[url] = kw
            return {'web': {'results': [{'title': 'T', 'url': 'https://x.test', 'description': 'd',
                                         'extra_snippets': ['e1', 'e2'], 'page_age': '2026-01-01'}]}}

        with mock.patch.object(web, '_api_key', lambda e: 'k'), \
             mock.patch.object(web, '_api_json', fake_json):
            r = web._api_brave('q', 30, {'time_range': 'week', 'country': 'tr', 'lang': 'tr'})
        params = captured['https://api.search.brave.com/res/v1/web/search']['params']
        self.assertEqual(params['count'], 20)
        self.assertEqual(params['freshness'], 'pw')
        self.assertEqual(params['country'], 'tr')
        self.assertEqual(params['search_lang'], 'tr')
        self.assertIn('e1', r[0]['snippet'])
        self.assertEqual(r[0]['published_date'], '2026-01-01')
        self.assertEqual(captured['https://api.search.brave.com/res/v1/web/search']['timeout'],
                         web.API_TIMEOUT)

    def test_exa_highlights(self):
        def fake_json(url, **kw):
            return {'results': [{'title': 'T', 'url': 'https://x.test', 'highlights': ['h1', 'h2'],
                                 'text': 'fallback', 'publishedDate': '2026-02-02'}]}

        with mock.patch.object(web, '_api_key', lambda e: 'k'), \
             mock.patch.object(web, '_api_json', fake_json):
            r = web._api_exa('q', 5, None)
        self.assertEqual(r[0]['snippet'], 'h1 h2')
        self.assertEqual(r[0]['published_date'], '2026-02-02')

    def test_tavily_and_firecrawl_params(self):
        captured = {}

        def fake_json(url, **kw):
            captured[url] = kw
            if 'tavily' in url:
                return {'results': [{'title': 'T', 'url': 'https://x.test', 'content': 'c',
                                     'published_date': '2026-01-01'}]}
            return {'data': {'web': [{'title': 'F', 'url': 'https://f.test', 'description': 'd'}]}}

        with mock.patch.object(web, '_api_key', lambda e: 'k'), \
             mock.patch.object(web, '_api_json', fake_json), \
             mock.patch.dict(os.environ, {'WEBPY_FIRECRAWL_CATEGORIES': 'research,pdf'}, clear=False):
            rt = web._api_tavily('q', 30, {'time_range': 'day', 'country': 'tr'})
            rf = web._api_firecrawl('q', 99, {'time_range': 'month'})
        tb = captured['https://api.tavily.com/search']['body']
        self.assertEqual(tb['max_results'], 20)
        self.assertEqual(tb['time_range'], 'day')
        self.assertEqual(tb['country'], 'tr')
        fb = captured['https://api.firecrawl.dev/v2/search']['body']
        self.assertEqual(fb['limit'], 50)
        self.assertEqual(fb['tbs'], 'qdr:m')
        self.assertEqual(fb['categories'], ['research', 'pdf'])

    def test_ddgs_results_maps(self):
        import types

        class FakeDDGS:
            def text(self, q, **kw):
                return [{'title': 'T', 'href': 'https://x.test/a', 'body': 'B'},
                        {'title': 'T2', 'href': 'https://x.test/a', 'body': 'dup'}]

        fake_mod = types.SimpleNamespace(DDGS=FakeDDGS)
        with mock.patch.dict(sys.modules, {'ddgs': fake_mod}):
            r = web._ddgs_results('q', 5)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]['engine'], 'ddgs')

    def test_searxng_results(self):
        class R:
            status_code = 200

            def json(self):
                return {'results': [{'title': 'T', 'url': 'https://x.test', 'content': 'C',
                                     'publishedDate': '2026-01-01'}]}

        fake_client = mock.Mock(get=mock.Mock(return_value=R()))
        with mock.patch.dict(os.environ, {'SEARXNG_URL': 'http://localhost:8888'}, clear=False):
            with mock.patch.object(web, '_http_client', lambda: fake_client):
                r = web._searxng_results('q', 3, {'time_range': 'day'})
        self.assertEqual(r[0]['engine'], 'searxng')
        self.assertEqual(r[0]['published_date'], '2026-01-01')


class RemoteV11Tests(TempCacheCase):
    def test_remote_provider_cooldown_skips(self):
        web._provider_fail('firecrawl', 'bakiye yok', web.ApiError(402, 'payment'))
        with mock.patch.dict(os.environ, {'FIRECRAWL_API_KEY': 'k', 'TAVILY_API_KEY': '',
                                          'EXA_API_KEY': ''}, clear=False):
            atts = []
            r = web.remote_extract('https://x.test', atts)
        self.assertIsNone(r)
        self.assertEqual(atts[0]['engine'], 'remote:firecrawl')
        self.assertIn('cooldown', atts[0]['reason'])

    def test_remote_failure_recorded_in_breaker(self):
        with mock.patch.dict(os.environ, {'FIRECRAWL_API_KEY': 'k', 'TAVILY_API_KEY': '',
                                          'EXA_API_KEY': ''}, clear=False):
            with mock.patch.object(web, '_post_json', side_effect=web.ApiError(429, 'rate', None)):
                atts = []
                r = web.remote_extract('https://x.test', atts)
        self.assertIsNone(r)
        self.assertEqual(atts[0]['engine'], 'remote:firecrawl')
        st = web._provider_state()
        self.assertIn('firecrawl', st)
        self.assertEqual(st['firecrawl']['fails'], 1)

    def test_remote_extract_params_and_meta(self):
        captured = {}

        def fake_post(url, headers, body, timeout):
            captured[url] = {'headers': headers, 'body': dict(body), 'timeout': timeout}
            if 'firecrawl' in url:
                return {'data': {'metadata': {'title': 'FT', 'publishedTime': '2026-01-01',
                                              'language': 'en'},
                                 'markdown': 'x' * 1000}}
            return {}

        with mock.patch.dict(os.environ, {'FIRECRAWL_API_KEY': 'k'}, clear=False), \
             mock.patch.object(web, '_post_json', fake_post):
            r = web.remote_extract('https://x.test')
        self.assertEqual(r['engine'], 'firecrawl')
        self.assertEqual(r['meta']['published_date'], '2026-01-01')
        self.assertEqual(r['meta']['language'], 'en')
        self.assertTrue(r['text'])
        self.assertEqual(captured['https://api.firecrawl.dev/v2/scrape']['body']['formats'], ['markdown'])


class CacheV11Tests(TempCacheCase):
    OPTS = dict(selector=None, raw=False, remote=True, links=False)

    def test_gzip_roundtrip_and_legacy_read(self):
        res = {'text': 'merhaba ' * 200, 'engine': 'httpx', 'info': {'status': 200}}
        web._cache_put('https://x.test', self.OPTS, res)
        files = web._cache_files(web.FETCH_CACHE)
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].endswith('.json.gz'))
        got = web._cache_get('https://x.test', self.OPTS)
        self.assertEqual(got['text'], res['text'])

    def test_legacy_plain_json_readable(self):
        key = web._fetch_key('https://x.test', self.OPTS)
        p = os.path.join(web.FETCH_CACHE, key + '.json')
        web._write_json(p, {'text': 'eski duz', 'engine': 'httpx', 'info': {'status': 200}})
        got = web._cache_get('https://x.test', self.OPTS)
        self.assertEqual(got['text'], 'eski duz')

    def test_allow_expired_and_touch(self):
        res = {'text': 'bayat', 'engine': 'httpx', 'info': {'status': 200}}
        web._cache_put('https://x.test', self.OPTS, res)
        gz = web._cache_paths('https://x.test', self.OPTS)[0]
        old = time.time() - web.FETCH_TTL - 50
        os.utime(gz, (old, old))
        self.assertIsNone(web._cache_get('https://x.test', self.OPTS))
        self.assertEqual(web._cache_get('https://x.test', self.OPTS, allow_expired=True)['text'], 'bayat')
        self.assertTrue(web._touch_cache('https://x.test', self.OPTS))
        self.assertIsNotNone(web._cache_get('https://x.test', self.OPTS))

    def test_quota_enforced(self):
        old_cap = web.CACHE_MAX_BYTES
        web.CACHE_MAX_BYTES = 500
        try:
            for i in range(5):
                web._cache_put(f'https://x.test/{i}', self.OPTS,
                               {'text': 'x' * 400, 'engine': 'httpx', 'info': {'status': 200}})
                time.sleep(0.01)
            files = web._cache_files(web.FETCH_CACHE)
            total = sum(os.path.getsize(os.path.join(web.FETCH_CACHE, f)) for f in files)
            self.assertLessEqual(total, 500)
            self.assertLess(len(files), 5)
        finally:
            web.CACHE_MAX_BYTES = old_cap


class BatchV11Tests(TempCacheCase):
    def _fake_fetch(self, u, **kw):
        return {'url': u, 'title': 'T', 'text': 'metin-' + u, 'engine': 'httpx',
                'info': {'status': 200}, 'api': [], 'links': [], 'attempts': []}

    def test_duplicate_urls_fetched_once(self):
        calls = []

        def fake(u, **kw):
            calls.append(u)
            return self._fake_fetch(u)

        with mock.patch.object(web, 'fetch', fake):
            r = web.run_batch(['https://x.test/a', 'https://x.test/a', 'https://x.test/b'], workers=2)
        self.assertEqual(calls.count('https://x.test/a'), 1)
        self.assertEqual([x['url'] for x in r],
                         ['https://x.test/a', 'https://x.test/a', 'https://x.test/b'])
        self.assertTrue(all(x['ok'] for x in r))
        with mock.patch.object(web, 'fetch', side_effect=AssertionError('cache hit olmali')):
            r2 = web.run_batch(['https://x.test/a', 'https://x.test/a'], workers=2)
        self.assertTrue(all(x.get('cached') for x in r2))

    def test_async_batch_order_and_cache(self):
        async def fake_async(client, u, **kw):
            return self._fake_fetch(u)

        with mock.patch.object(web, '_fetch_async', fake_async):
            r = web.run_batch_async(['https://x.test/1', 'https://x.test/2', 'https://x.test/1'],
                                    workers=2)
        self.assertEqual([x['url'] for x in r],
                         ['https://x.test/1', 'https://x.test/2', 'https://x.test/1'])
        self.assertEqual(r[0]['text'], 'metin-https://x.test/1')
        self.assertEqual(r[2]['text'], 'metin-https://x.test/1')
        with mock.patch.object(web, '_fetch_async', side_effect=AssertionError('cache hit olmali')):
            r2 = web.run_batch_async(['https://x.test/1'], workers=2)
        self.assertTrue(r2[0].get('cached'))
        self.assertTrue(r2[0]['ok'])
        self.assertEqual(len(web._cache_files(web.FETCH_CACHE)), 2)


class DoctorV11Tests(TempCacheCase):
    def test_stats_fields_and_api_order(self):
        web._provider_fail('brave', 'x')
        web._provider_ok('brave')
        with mock.patch.dict(os.environ, {'WEBPY_API_ORDER': 'serper,brave'}, clear=False):
            d = web.doctor(live=False)
        self.assertEqual(d['api_order'], ['serper', 'brave'])
        p = d['providers']['brave']
        self.assertEqual(p['fails'], 0)
        self.assertIsNotNone(p['last_ok_age_s'])


class CliV11Tests(TempCacheCase):
    def setUp(self):
        super().setUp()
        self.ap = web.build_parser()

    def parse(self, argv):
        with contextlib.redirect_stderr(io.StringIO()):
            return self.ap.parse_args(argv)

    def test_new_search_flags(self):
        a = self.parse(['search', 'q', '--time', 'week', '--site', 'docs.python.org',
                        '--country', 'tr', '--lang', 'tr', '--deadline', '30', '--engine', 'all'])
        self.assertEqual(a.time_range, 'week')
        self.assertEqual(a.site, 'docs.python.org')
        self.assertEqual(a.country, 'tr')
        self.assertEqual(a.lang, 'tr')
        self.assertEqual(a.deadline, 30)
        self.assertEqual(a.engine, 'all')

    def test_new_fetch_flags(self):
        a = self.parse(['fetch', 'https://x.test', '--async', '--robots', '--allow-private',
                        '--deadline', '20'])
        self.assertTrue(a.async_mode)
        self.assertTrue(a.robots)
        self.assertTrue(a.allow_private)
        self.assertEqual(a.deadline, 20)
        with self.assertRaises(SystemExit):
            self.parse(['fetch', 'https://x.test', '--max-chars', '-1'])

    def test_main_passes_search_flags(self):
        captured = {}

        def fake_search(*a, **k):
            captured.update(k)
            return [_res_item()]

        out = io.StringIO()
        with mock.patch.object(web, 'search', fake_search), contextlib.redirect_stdout(out):
            web.main(['search', 'python', '--time', 'week', '--site', 'docs.python.org'])
        self.assertEqual(captured.get('time_range'), 'week')
        self.assertEqual(captured.get('site'), 'docs.python.org')

    def test_output_write_error_exit_4(self):
        ok = {'url': 'https://x.test', 'title': 'T', 'text': 'metin', 'engine': 'httpx',
              'info': {'status': 200}, 'api': [], 'links': [], 'attempts': []}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(web, 'run_batch', lambda *a, **k: [dict(ok)]), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                web.main(['fetch', 'https://x.test', '--json', '-o',
                          os.path.join(self.tmp, 'no', 'dir', 'out.json')])
        self.assertEqual(cm.exception.code, 4)


class MetadataTests(unittest.TestCase):
    def test_trafilatura_metadata(self):
        html = ('<html lang="tr"><head><title>Baslik Deneme</title>'
                '<meta name="author" content="Yazar Adi">'
                '<meta property="article:published_time" content="2026-03-04T10:00:00Z">'
                '<meta property="og:site_name" content="Ornek Site"></head><body><article>'
                '<h1>Baslik Deneme</h1><p>'
                + ' '.join(f'Cumle {i} uzun bir paragraf metnidir.' for i in range(40))
                + '</p></article></body></html>')
        meta = {}
        title, md = web._extract(html, 'https://ornek.test/a', meta=meta)
        self.assertEqual(meta.get('author'), 'Yazar Adi')
        self.assertEqual(meta.get('published_date'), '2026-03-04')
        self.assertEqual(meta.get('sitename'), 'Ornek Site')
        self.assertEqual(meta.get('language'), 'tr')
        self.assertTrue(md)
        self.assertNotIn('fingerprint:', md[:200])
        self.assertIn('uzun bir paragraf', md)


if __name__ == '__main__':
    unittest.main(verbosity=2)
