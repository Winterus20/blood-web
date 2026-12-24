#!/usr/bin/env python
"""web.py (v11) - web ARAMASI + tarayicisiz FETCH (Playwright YOK; browser-use: browser_use.py).

  python web.py search "sorgu" [-n 8] [--engine auto|all|<saglayici>] [--time day|week|month|year]
                              [--site DOMAIN] [--country CC] [--lang LL] [--deadline N] [--json] [--debug]
  python web.py fetch URL [URL2 ...] [--json] [--links] [--no-cache] [--selector CSS] [--raw]
                          [--max-chars N] [--no-remote] [--workers N] [--deadline N] [--async]
                          [--robots] [--allow-private] [-o FILE] [--debug]
  python web.py doctor [--json] [--live]
  python web.py cache stats|clear [all|search|fetch|browse|providers] [--expired]
  python web.py render ...          # browser_use.py render'a devreder (exit code aynen doner)

Arama zinciri (auto): brave -> serper -> exa -> tavily -> querit -> linkup -> firecrawl
                       -> ddgs (varsa) -> searxng (SEARXNG_URL varsa) -> HTTP DDG -> HTTP Bing.
  WEBPY_API_ORDER env'i ile API sirasi degistirilebilir (orn. serper,brave,exa,...).
  --engine all: tum saglayicilari calistirip RRF ile birlestirir + URL dedupe yapar.
Fetch zinciri: httpx+trafilatura (PDF: pypdf) -> curl_cffi (TLS taklidi) ->
               API cikarimi (Firecrawl -> Tavily -> Exa, >800 kr) -> info.needs_browser=True.
JS render / overlay / tarayici aramasi icin: browser_use.py (Playwright + sistem Chrome).

Cikis kodlari: 0 basarili | 2 hic sonuc yok | 3 toplu cekimde kismi basari | 4 -o yazilamadi
Ayrintili dokuman: README.md | surum gecmisi: CHANGELOG.md
"""
import sys, re, json, argparse, urllib.parse, base64, time, os, threading, hashlib, copy, socket, ipaddress
from email.utils import parsedate_to_datetime

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

VERSION = 'v11'

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36')
HDRS = {'User-Agent': UA,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7',
        'Upgrade-Insecure-Requests': '1'}
CHALLENGE = ('just a moment', 'attention required', 'checking your browser',
             'verify you are human', 'prove your humanity', 'are you a robot',
             'human verification', 'bot detection', 'captcha', 'access denied',
             'enable javascript', 'güvenlik doğrulaması', 'kötü niyetli botlara',
             'insan olduğunuzu doğrulayın', 'robot olmadığınızı doğrulayın')
CHALLENGE_HTML_MARKERS = ('cf-chl', '__cf_chl', 'challenges.cloudflare.com', 'cf-turnstile')

TINY_CHARS = 350               # altinda kalan yerel metin "tiny" sayilir (HTML kabugu ise)
TINY_SHELL_MIN_HTML = 2000     # bu boyuttan buyuk HTML + az metin = JS kabugu/cop
TINY_ACCEPT_MIN = 40           # kisa HTML'de bu kadar dolu metin gecerli sayilir
TRAFILATURA_MIN_CHARS = 200    # trafilatura ciktisi bu uzunlugun altindaysa bs4 fallback
REMOTE_MIN_CHARS = 800         # uzak API sonucu bu uzunlugun uzerindeyse kabul edilir
DEFAULT_MAX_CHARS = 20000      # 0 = sinirsiz
DEFAULT_LINKS_LIMIT = 80       # metin ciktisinda gosterilecek link sayisi (JSON'da tamami)
MAX_WORKERS = 4                # auto toplu cekimde paralel isci sayisi
MAX_WORKERS_CAP = 16           # --workers ust siniri
SEARCH_MAX_N = 50              # arama sonucu ust siniri
MAX_BYTES = int(float(os.environ.get('WEBPY_MAX_MB', '5')) * 1024 * 1024)
CACHE_MAX_BYTES = int(float(os.environ.get('WEBPY_CACHE_MAX_MB', '100')) * 1024 * 1024)
HTTP_TIMEOUT = float(os.environ.get('WEBPY_HTTP_TIMEOUT', '20'))
CFFI_TIMEOUT = float(os.environ.get('WEBPY_CFFI_TIMEOUT', '25'))
API_TIMEOUT = float(os.environ.get('WEBPY_API_TIMEOUT', '12'))
REMOTE_TIMEOUT = float(os.environ.get('WEBPY_REMOTE_TIMEOUT', '45'))
ROBOTS_TIMEOUT = 5.0
DEFAULT_SEARCH_DEADLINE = 60.0
DEFAULT_FETCH_DEADLINE = 90.0
HARD_BLOCK_STATUSES = (401, 403, 429, 503)
DEFINITIVE_STATUSES = (400, 404, 410)
CHALLENGE_MAX_HTML = 8000      # challenge kelime taramasi yalnizca kucuk HTML'de
CHALLENGE_MAX_TEXT = 1200

TIME_MAP = {
    'day': {'brave': 'pd', 'google': 'qdr:d', 'tavily': 'day', 'ddgs': 'd', 'searxng': 'day', 'days': 1},
    'week': {'brave': 'pw', 'google': 'qdr:w', 'tavily': 'week', 'ddgs': 'w', 'searxng': 'week', 'days': 7},
    'month': {'brave': 'pm', 'google': 'qdr:m', 'tavily': 'month', 'ddgs': 'm', 'searxng': 'month', 'days': 31},
    'year': {'brave': 'py', 'google': 'qdr:y', 'tavily': 'year', 'ddgs': 'y', 'searxng': 'year', 'days': 366},
}

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_ROOT = os.path.join(HERE, '.cache')
SEARCH_CACHE = os.path.join(CACHE_ROOT, 'search')
FETCH_CACHE = os.path.join(CACHE_ROOT, 'fetch')
BROWSE_CACHE = os.path.join(CACHE_ROOT, 'browse')
PROVIDER_CACHE = os.path.join(CACHE_ROOT, 'providers.json')
PRUNE_MARK = os.path.join(CACHE_ROOT, '.pruned')
SEARCH_TTL = 6 * 3600
FETCH_TTL = 3600
BROWSE_TTL = 3600
PROVIDER_COOLDOWN = 600        # eski ad; yeni geri cekilme plani PROVIDER_BACKOFF
PROVIDER_BACKOFF = (60, 300, 900, 1800)
PERMANENT_COOLDOWN = 6 * 3600  # 401/403/bakiye yok gibi kalici hatalar
PRUNE_EVERY = 6 * 3600

_DEBUG = False


def _debug(msg):
    if _DEBUG:
        print(f'[debug] {msg}', file=sys.stderr)


def _short_err(e, n=160):
    return re.sub(r'\s+', ' ', f'{type(e).__name__}: {e}').strip()[:n]


def _is_challenge(text):
    low = (text or '').lower()[:4000]
    return any(k in low for k in CHALLENGE)


def _strip_html(t):
    return re.sub(r'<[^>]+>', '', t or '').strip()


def _clip(t, n=320):
    return re.sub(r'\s+', ' ', _strip_html(t)).strip()[:n]


# ---------------- cache helpers ----------------
def _read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _write_json(path, obj):
    """Atomik yazim (tmp + os.replace); hata olursa False doner."""
    tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception as e:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        _debug(f'cache yazilamadi ({os.path.basename(path)}): {e}')
        return False


def _read_cache_file(path):
    """fetch cache dosyasi: .json.gz veya eski .json."""
    if path.endswith('.gz'):
        import gzip
        try:
            with gzip.open(path, 'rt', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return None
    return _read_json(path)


def _write_cache_file(path, obj):
    """fetch cache yazimi; .gz uzantisi icin gzip kullanir, atomik."""
    tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if path.endswith('.gz'):
            import gzip
            with gzip.open(tmp, 'wt', encoding='utf-8') as f:
                json.dump(obj, f, ensure_ascii=False)
        else:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except Exception as e:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        _debug(f'cache yazilamadi ({os.path.basename(path)}): {e}')
        return False


def _cache_fresh(path, ttl):
    try:
        return os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl
    except OSError:
        return False


def _cache_files(d):
    try:
        return [fn for fn in os.listdir(d) if fn.endswith('.json') or fn.endswith('.json.gz')]
    except OSError:
        return []


def _prune_dir(d, cutoff):
    removed = 0
    for fn in _cache_files(d):
        p = os.path.join(d, fn)
        try:
            if os.path.getmtime(p) < cutoff:
                os.remove(p)
                removed += 1
        except OSError:
            pass
    return removed


def _enforce_quota(d, max_bytes):
    """d dizinindeki cache toplam boyutu max_bytes'i gecerse en eski dosyalardan siler."""
    if not max_bytes or max_bytes <= 0:
        return 0
    items = []
    for fn in _cache_files(d):
        p = os.path.join(d, fn)
        try:
            items.append((os.path.getmtime(p), os.path.getsize(p), p))
        except OSError:
            pass
    total = sum(sz for _, sz, _ in items)
    if total <= max_bytes:
        return 0
    removed = 0
    for _, sz, p in sorted(items):
        try:
            os.remove(p)
            removed += 1
            total -= sz
        except OSError:
            pass
        if total <= max_bytes:
            break
    if removed:
        _debug(f'cache kotasi: {removed} dosya silindi ({os.path.basename(d)})')
    return removed


def _maybe_prune():
    """6 saatte bir, TTL'in iki katindan eski cache dosyalarini sessizce temizler."""
    try:
        last = os.path.getmtime(PRUNE_MARK) if os.path.exists(PRUNE_MARK) else 0
        now = time.time()
        if now - last < PRUNE_EVERY:
            return 0
        n = (_prune_dir(SEARCH_CACHE, now - 2 * SEARCH_TTL)
             + _prune_dir(FETCH_CACHE, now - 2 * FETCH_TTL)
             + _prune_dir(BROWSE_CACHE, now - 2 * BROWSE_TTL))
        _enforce_quota(FETCH_CACHE, CACHE_MAX_BYTES)
        os.makedirs(CACHE_ROOT, exist_ok=True)
        tmp = f'{PRUNE_MARK}.{os.getpid()}.tmp'
        with open(tmp, 'w') as f:
            f.write(str(int(now)))
        os.replace(tmp, PRUNE_MARK)
        return n
    except Exception:
        return 0


# ---------------- url helpers ----------------
def _url_key(url):
    """Dedupe anahtari: sema/host kucuk harf, utm_* parametreleri ve fragment atilir."""
    try:
        p = urllib.parse.urlsplit((url or '').strip())
        if not p.scheme or not p.netloc:
            return (url or '').strip()
        q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
             if not (k.lower().startswith('utm_') or k.lower() in
                     ('fbclid', 'gclid', 'msclkid', 'mc_cid', 'mc_eid'))]
        path = p.path.rstrip('/') or '/'
        return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), path,
                                        urllib.parse.urlencode(q, doseq=True), ''))
    except Exception:
        return (url or '').strip()


def _normalize_site(site):
    s = (site or '').strip().lower()
    if not s:
        return ''
    if '://' in s:
        s = urllib.parse.urlsplit(s).netloc
    s = s.split('/')[0]
    return s.lstrip('*.')


def _url_matches_site(url, site):
    try:
        host = (urllib.parse.urlsplit(url).hostname or '').lower()
    except Exception:
        return False
    return host == site or host.endswith('.' + site)


def _filter_site(res, site):
    site = _normalize_site(site)
    if not site:
        return res
    return [r for r in res if _url_matches_site(r.get('url', ''), site)]


# ---------------- search ----------------
def _search_cache_path(q, n, engine, extra=None):
    if extra:
        key = hashlib.md5(json.dumps([engine, n, q, extra], sort_keys=True,
                                     ensure_ascii=False).encode('utf-8')).hexdigest()
    else:
        key = hashlib.md5(f'{engine}|{n}|{q}'.encode('utf-8')).hexdigest()
    return os.path.join(SEARCH_CACHE, key + '.json')


_TR_FOLD = str.maketrans('\u0130I\u0131\u015e\u015f\u011e\u011f\u00c7\u00e7\u00d6\u00f6\u00dc\u00fc', 'iiissggccoouu')


def _fold_text(t):
    """Turkce karakterleri katlar (ı->i, ş->s, ...); dogrulama eslesmesi icin."""
    return (t or '').translate(_TR_FOLD).casefold()


def _search_terms(q):
    q2 = re.sub(r'(?i)\b(?:site|intitle|inurl|filetype|ext):\S+', ' ', q or '')
    q2 = _fold_text(q2)
    toks = [t for t in re.findall(r'[^\W_]{3,}', q2, re.UNICODE)]
    return list(dict.fromkeys(toks))


def _validate(q, res):
    """Sonucun sorguyla gercekten ilgili oldugunu dogrular (bot/bozuk SERP elemek icin)."""
    if not res:
        return False
    sites = re.findall(r'site:([^\s]+)', q or '', re.I)
    if sites:
        doms = [x.lower().strip('/') for x in sites]
        pool = res[:4]
        hits = sum(1 for r in pool if any(d in r.get('url', '').lower() for d in doms))
        return hits >= min(2, len(pool))
    phrases = [_fold_text(p) for p in re.findall(r'"([^"]{2,})"', q or '')]
    terms = _search_terms(q)
    if not phrases and not terms:
        return True
    pool = res[:4]
    txt = ' '.join(_fold_text(r.get('title', '') + ' ' + r.get('snippet', '') + ' ' + r.get('url', ''))
                   for r in pool)
    if phrases and not any(p in txt for p in phrases):
        return False
    if not terms:
        return True
    hits = sum(1 for t in terms if t in txt)
    need = max(1, (len(terms) + 2) // 3)      # terimlerin ~1/3'u yeterli
    return hits >= need


def _ddg_results(q, n):
    """HTTP DuckDuckGo HTML (cogu zaman 202/anomaly; dogrulama ile birlikte son care)."""
    from bs4 import BeautifulSoup
    if n <= 0:
        return None
    r = _http_client().post('https://html.duckduckgo.com/html/', data={'q': q, 'kl': 'wt-wt'},
                            timeout=HTTP_TIMEOUT)
    if r.status_code != 200 or 'anomaly' in r.text.lower()[:3000]:
        return None
    s = BeautifulSoup(r.text, 'lxml')
    out = []
    for res in s.select('.result'):
        a = res.select_one('a.result__a')
        if not a:
            continue
        href = a.get('href', '')
        m = re.search(r'uddg=([^&]+)', href)
        url = urllib.parse.unquote(m.group(1)) if m else (href if href.startswith('http') else '')
        if not url:
            continue
        sn = res.select_one('.result__snippet')
        out.append({'title': a.get_text(' ', strip=True), 'url': url,
                    'snippet': sn.get_text(' ', strip=True) if sn else '', 'engine': 'ddg-http'})
        if len(out) >= n:
            break
    return out or None


def _bing_decode(u):
    if 'bing.com/ck/a' in u:
        m = re.search(r'[?&]u=a1([^&]+)', u)
        if m:
            b = m.group(1)
            b += '=' * (-len(b) % 4)
            try:
                return base64.urlsafe_b64decode(b).decode('utf-8', 'replace')
            except Exception:
                pass
    return u


def _bing_results(q, n):
    from bs4 import BeautifulSoup
    if n <= 0:
        return None
    r = _http_client().get('https://www.bing.com/search', params={'q': q, 'count': max(n, 10)},
                           timeout=HTTP_TIMEOUT)
    if r.status_code != 200:
        return None
    s = BeautifulSoup(r.text, 'lxml')
    out = []
    for it in s.select('li.b_algo'):
        a = it.select_one('h2 a')
        if not a:
            continue
        url = _bing_decode(a.get('href', ''))
        if not url.startswith('http'):
            continue
        cap = it.select_one('.b_caption p') or it.select_one('p')
        out.append({'title': a.get_text(' ', strip=True), 'url': url,
                    'snippet': cap.get_text(' ', strip=True) if cap else '', 'engine': 'bing'})
        if len(out) >= n:
            break
    return out or None


def _ddgs_results(q, n, opts=None):
    """Opsiyonel ddgs kutuphanesi (pip install ddgs): 10 arka uc, auto failover."""
    if n <= 0:
        return None
    try:
        from ddgs import DDGS
    except Exception as e:
        _debug(f'ddgs yok: {_short_err(e)}')
        return None
    kwargs = {'max_results': n, 'backend': 'auto'}
    if opts and opts.get('time_range') in TIME_MAP:
        kwargs['timelimit'] = TIME_MAP[opts['time_range']]['ddgs']
    rows = None
    last_err = None
    for backend in ('auto', 'bing', 'brave', 'google'):
        try:
            kw = dict(kwargs, backend=backend) if backend != 'auto' else kwargs
            rows = DDGS().text(q, **kw)
            if rows:
                break
        except TypeError:
            try:
                rows = DDGS().text(q, backend=backend)
                if rows:
                    break
            except Exception as e:
                last_err = e
        except Exception as e:
            last_err = e
    if not rows:
        _debug(f'ddgs HATA {_short_err(last_err) if last_err else "bos sonuc"}')
        return None
    out = []
    seen = set()
    for x in rows or []:
        url = (x.get('href') or x.get('url') or '').strip()
        if not url.startswith('http'):
            continue
        k = _url_key(url)
        if k in seen:
            continue
        seen.add(k)
        out.append({'title': _clip(x.get('title', '')), 'url': url,
                    'snippet': _clip(x.get('body') or x.get('snippet') or ''), 'engine': 'ddgs'})
        if len(out) >= n:
            break
    return out or None


def _searxng_results(q, n, opts=None):
    """Lokal SearXNG JSON API (SEARXNG_URL env). Public instance'larda JSON kapali olabilir."""
    if n <= 0:
        return None
    base = os.environ.get('SEARXNG_URL')
    if not base:
        return None
    params = {'q': q, 'format': 'json'}
    if opts:
        if opts.get('time_range') in TIME_MAP:
            params['time_range'] = TIME_MAP[opts['time_range']]['searxng']
        if opts.get('lang'):
            params['language'] = opts['lang']
    try:
        r = _http_client().get(base.rstrip('/') + '/search', params=params, timeout=HTTP_TIMEOUT)
        if r.status_code != 200:
            _debug(f'searxng: status {r.status_code}')
            return None
        j = r.json()
    except Exception as e:
        _debug(f'searxng HATA {_short_err(e)}')
        return None
    arr = j.get('results') or []
    return _pack('searxng', ((x.get('title'), x.get('url'),
                              x.get('content') or x.get('snippet'), x.get('publishedDate'))
                             for x in arr), n)


# --- arama API saglayicilari ---
API_ENV = {
    'brave': ('BRAVE_API_KEY', 'BRAVE_SEARCH_API_KEY'),
    'serper': ('SERPER_API_KEY',),
    'exa': ('EXA_API_KEY',),
    'tavily': ('TAVILY_API_KEY',),
    'querit': ('QUERIT_API_KEY',),
    'linkup': ('LINKUP_API_KEY',),
    'firecrawl': ('FIRECRAWL_API_KEY',),
}
API_ORDER = ['brave', 'serper', 'exa', 'tavily', 'querit', 'linkup', 'firecrawl']
SEARCH_ENGINES = ['auto', 'all'] + API_ORDER + ['ddgs', 'searxng', 'ddg-http', 'bing']
PROVIDER_MAX_N = {'brave': 20, 'serper': 100, 'exa': 100, 'tavily': 20,
                  'querit': 50, 'linkup': 50, 'firecrawl': 50}


class ApiError(RuntimeError):
    """Saglayici/uzak API hatalari: status, govde, Retry-After ve kalicilik bilgisi tasir."""

    def __init__(self, status, body='', retry_after=None):
        self.status = int(status)
        self.body = body or ''
        self.retry_after = retry_after
        super().__init__(f'{self.status}: {self.body[:100]}')

    @property
    def permanent(self):
        low = self.body.lower()
        if self.status in (401, 402, 403):
            return True
        return any(k in low for k in ('insufficient_funds', 'insufficient funds',
                                      'insufficient credit', 'credit balance'))


def _parse_retry_after(v):
    if v is None:
        return None
    s = str(v).strip()
    try:
        return max(0, int(float(s)))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(s)
        if dt is not None:
            return max(0, int(dt.timestamp() - time.time()))
    except Exception:
        pass
    return None


def _api_key(engine):
    for name in API_ENV.get(engine, ()):
        v = os.environ.get(name)
        if v:
            return v
    return None


def _api_order():
    raw = os.environ.get('WEBPY_API_ORDER', '').strip()
    if raw:
        names = [x.strip().lower() for x in raw.split(',') if x.strip()]
        valid = [x for x in names if x in API_ENV]
        if valid:
            return valid
    return list(API_ORDER)


# --- paylasilan httpx istemcisi ---
_HTTP_CLIENT = None
_HTTP_CLIENT_LOCK = threading.Lock()


def _http_client():
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None:
        with _HTTP_CLIENT_LOCK:
            if _HTTP_CLIENT is None:
                import httpx
                _HTTP_CLIENT = httpx.Client(
                    timeout=HTTP_TIMEOUT, follow_redirects=True, headers=HDRS,
                    transport=httpx.HTTPTransport(retries=2),
                    limits=httpx.Limits(max_connections=16, max_keepalive_connections=8))
    return _HTTP_CLIENT


def _api_json(url, *, method='POST', headers=None, params=None, body=None, timeout=API_TIMEOUT):
    import httpx
    h = dict(headers or {})
    h.setdefault('Content-Type', 'application/json')
    c = _http_client()
    try:
        if method == 'GET':
            r = c.get(url, params=params, headers=h, timeout=timeout)
        else:
            r = c.post(url, params=params, json=body, headers=h, timeout=timeout)
    except httpx.TimeoutException as e:
        raise ApiError(0, f'timeout: {_short_err(e)}')
    if r.status_code != 200:
        raise ApiError(r.status_code, r.text[:400], _parse_retry_after(r.headers.get('retry-after')))
    try:
        return r.json()
    except Exception as e:
        raise ApiError(r.status_code, f'gecersiz json: {_short_err(e)}')


def _opt_timeout(opts):
    try:
        return max(1.0, float((opts or {}).get('_timeout') or API_TIMEOUT))
    except (TypeError, ValueError):
        return API_TIMEOUT


def _req_n(name, n):
    return max(1, min(int(n), PROVIDER_MAX_N.get(name, SEARCH_MAX_N)))


def _pack(engine, items, n):
    """API sonuc satirlarini ortak bicime cevirir: (title, url, snippet[, published_date])."""
    if not n or n <= 0:
        return None
    out = []
    seen = set()
    for row in items:
        if not isinstance(row, (tuple, list)) or len(row) < 3:
            continue
        title, url, snippet = row[0], row[1], row[2]
        pub = row[3] if len(row) > 3 else None
        url = (url or '').strip()
        if not url.startswith('http'):
            continue
        k = _url_key(url)
        if k in seen:
            continue
        seen.add(k)
        item = {'title': _clip(title), 'url': url, 'snippet': _clip(snippet), 'engine': engine}
        if pub:
            item['published_date'] = _clip(str(pub), 40)
        out.append(item)
        if len(out) >= n:
            break
    return out or None


def _brave_snippet(x):
    parts = [x.get('description') or '']
    ex = x.get('extra_snippets')
    if isinstance(ex, list):
        parts.extend(str(p) for p in ex if p)
    return ' '.join(p for p in parts if p)


def _api_brave(q, n, opts=None):
    key = _api_key('brave')
    if not key:
        return None
    o = opts or {}
    params = {'q': q, 'count': _req_n('brave', n), 'extra_snippets': 'true', 'text_decorations': 'false'}
    if o.get('time_range') in TIME_MAP:
        params['freshness'] = TIME_MAP[o['time_range']]['brave']
    if o.get('country'):
        params['country'] = o['country']
    if o.get('lang'):
        params['search_lang'] = o['lang']
    j = _api_json('https://api.search.brave.com/res/v1/web/search', method='GET',
                  headers={'Accept': 'application/json', 'X-Subscription-Token': key},
                  params=params, timeout=_opt_timeout(opts))
    return _pack('brave', ((x.get('title'), x.get('url'), _brave_snippet(x), x.get('page_age'))
                           for x in j.get('web', {}).get('results', [])), n)


def _api_serper(q, n, opts=None):
    key = _api_key('serper')
    if not key:
        return None
    o = opts or {}
    body = {'q': q, 'num': _req_n('serper', n)}
    if o.get('country'):
        body['gl'] = o['country']
    if o.get('lang'):
        body['hl'] = o['lang']
    if o.get('time_range') in TIME_MAP:
        body['tbs'] = TIME_MAP[o['time_range']]['google']
    j = _api_json('https://google.serper.dev/search', headers={'X-API-KEY': key}, body=body,
                  timeout=_opt_timeout(opts))
    return _pack('serper', ((x.get('title'), x.get('link'), x.get('snippet'))
                            for x in j.get('organic', [])), n)


def _exa_snippet(x):
    h = x.get('highlights')
    if isinstance(h, list):
        s = ' '.join(str(i) for i in h if i)
        if s:
            return s
    if isinstance(h, str) and h:
        return h
    return x.get('text') or x.get('summary') or ''


def _api_exa(q, n, opts=None):
    key = _api_key('exa')
    if not key:
        return None
    o = opts or {}
    body = {'query': q, 'numResults': _req_n('exa', n), 'type': 'auto',
            'contents': {'highlights': True, 'text': {'maxCharacters': 300}}}
    if o.get('time_range') in TIME_MAP:
        from datetime import datetime, timedelta, timezone
        start = datetime.now(timezone.utc) - timedelta(days=TIME_MAP[o['time_range']]['days'])
        body['startPublishedDate'] = start.strftime('%Y-%m-%dT%H:%M:%S.000Z')
    j = _api_json('https://api.exa.ai/search', headers={'x-api-key': key}, body=body,
                  timeout=_opt_timeout(opts))
    return _pack('exa', ((x.get('title'), x.get('url'), _exa_snippet(x), x.get('publishedDate'))
                         for x in j.get('results', [])), n)


def _api_tavily(q, n, opts=None):
    key = _api_key('tavily')
    if not key:
        return None
    o = opts or {}
    body = {'query': q, 'max_results': _req_n('tavily', n), 'search_depth': 'basic',
            'include_published_date': True}
    if o.get('time_range') in TIME_MAP:
        body['time_range'] = TIME_MAP[o['time_range']]['tavily']
    if o.get('country'):
        body['country'] = o['country']
    j = _api_json('https://api.tavily.com/search',
                  headers={'Authorization': 'Bearer ' + key},
                  body=body, timeout=_opt_timeout(opts))
    return _pack('tavily', ((x.get('title'), x.get('url'), x.get('content'), x.get('published_date'))
                            for x in j.get('results', [])), n)


def _api_querit(q, n, opts=None):
    key = _api_key('querit')
    if not key:
        return None
    j = _api_json('https://api.querit.ai/v1/search',
                  headers={'Authorization': 'Bearer ' + key},
                  body={'query': q, 'q': q, 'limit': _req_n('querit', n), 'top_k': _req_n('querit', n)},
                  timeout=_opt_timeout(opts))
    arr = (j.get('results') or {}).get('result', [])
    return _pack('querit', ((x.get('title'), x.get('url'), x.get('snippet')) for x in arr), n)


def _api_linkup(q, n, opts=None):
    key = _api_key('linkup')
    if not key:
        return None
    j = _api_json('https://api.linkup.so/v1/search',
                  headers={'Authorization': 'Bearer ' + key},
                  body={'q': q, 'depth': 'standard', 'outputType': 'searchResults'},
                  timeout=_opt_timeout(opts))
    return _pack('linkup', ((x.get('name') or x.get('title'), x.get('url'),
                             x.get('snippet') or x.get('content'))
                            for x in (j.get('results') or [])), n)


def _api_firecrawl(q, n, opts=None):
    key = _api_key('firecrawl')
    if not key:
        return None
    o = opts or {}
    body = {'query': q, 'limit': _req_n('firecrawl', n)}
    if o.get('time_range') in TIME_MAP:
        body['tbs'] = TIME_MAP[o['time_range']]['google']
    cats = [c.strip() for c in os.environ.get('WEBPY_FIRECRAWL_CATEGORIES', '').split(',') if c.strip()]
    if cats:
        body['categories'] = cats
    j = _api_json('https://api.firecrawl.dev/v2/search',
                  headers={'Authorization': 'Bearer ' + key},
                  body=body, timeout=_opt_timeout(opts))
    data = j.get('data') or {}
    arr = data.get('web', []) if isinstance(data, dict) else data
    return _pack('firecrawl', ((x.get('title'), x.get('url'), x.get('description'), x.get('publishedTime'))
                               for x in arr), n)


API_SEARCH = {'brave': _api_brave, 'serper': _api_serper, 'exa': _api_exa,
              'tavily': _api_tavily, 'querit': _api_querit, 'linkup': _api_linkup,
              'firecrawl': _api_firecrawl}


def _provider_call(fn, q, n, opts):
    """Testlerdeki 2-arg fake fonksiyonlarla uyumlu: opts yalnizca destekleyen fonksiyona gecilir."""
    if opts:
        try:
            import inspect
            if 'opts' in inspect.signature(fn).parameters:
                return fn(q, n, opts=opts)
        except (TypeError, ValueError):
            pass
    return fn(q, n)


# --- saglayici devre kesici ---
def _provider_state():
    st = _read_json(PROVIDER_CACHE)
    return st if isinstance(st, dict) else {}


def _provider_skip(name):
    """Saglayici gecici olarak devre disiysa nedenini (str), degilse None dondurur."""
    ent = _provider_state().get(name)
    if isinstance(ent, dict) and ent.get('until', 0) > time.time():
        return ent.get('reason') or 'cooldown'
    return None


def _provider_fail(name, reason, exc=None):
    st = _provider_state()
    ent = st.get(name) if isinstance(st.get(name), dict) else {}
    now = time.time()
    fails = int(ent.get('fails') or 0) + 1
    cd = None
    if isinstance(exc, ApiError):
        if exc.permanent:
            cd = PERMANENT_COOLDOWN
        elif exc.retry_after is not None:
            cd = max(30, min(int(exc.retry_after), PERMANENT_COOLDOWN))
    if cd is None:
        cd = PROVIDER_BACKOFF[min(fails - 1, len(PROVIDER_BACKOFF) - 1)]
    st[name] = {'until': now + cd, 'reason': (reason or '')[:160], 'at': now, 'fails': fails,
                'last_error': (reason or '')[:160], 'last_error_at': now,
                'last_ok_at': ent.get('last_ok_at')}
    _write_json(PROVIDER_CACHE, st)


def _provider_ok(name):
    st = _provider_state()
    ent = st.get(name) if isinstance(st.get(name), dict) else {}
    now = time.time()
    st[name] = {'until': 0, 'reason': '', 'at': now, 'fails': 0, 'last_ok_at': now,
                'last_error': ent.get('last_error'), 'last_error_at': ent.get('last_error_at')}
    _write_json(PROVIDER_CACHE, st)


def _remaining(deadline_ts):
    if deadline_ts is None:
        return None
    return deadline_ts - time.time()


def _time_limit(default, deadline_ts):
    rem = _remaining(deadline_ts)
    if rem is None:
        return default
    return min(default, rem)


def _augment_query(q, opts):
    site = (opts or {}).get('site')
    if site and 'site:' not in (q or '').lower():
        return f'{q} site:{site}'
    return q


def _provider_opts_for_call(opts, deadline_ts):
    rem = _remaining(deadline_ts)
    if rem is None:
        return opts or {}
    if rem <= 0:
        return None
    o = dict(opts or {})
    o['_timeout'] = max(1.0, min(API_TIMEOUT, rem))
    return o


def _free_fallback_specs(opts):
    def _ddgs(q, n):
        return _ddgs_results(q, n, opts)
    def _searx(q, n):
        return _searxng_results(q, n, opts)
    return [('ddgs', _ddgs), ('searxng', _searx), ('ddg-http', _ddg_results), ('bing', _bing_results)]


def _search_auto(q, n, opts=None, deadline_ts=None):
    attempts = []
    fallback = None
    for name in _api_order():
        fn = API_SEARCH.get(name)
        if not fn:
            continue
        if not _api_key(name):
            attempts.append({'engine': name, 'ok': False, 'reason': 'no key'})
            continue
        skip = _provider_skip(name)
        if skip:
            attempts.append({'engine': name, 'ok': False, 'reason': f'cooldown: {skip}'})
            _debug(f'{name}: atlandi (cooldown: {skip})')
            continue
        call_opts = _provider_opts_for_call(opts, deadline_ts)
        if call_opts is None:
            attempts.append({'engine': name, 'ok': False, 'reason': 'deadline'})
            _debug(f'{name}: deadline doldu')
            break
        t0 = time.time()
        try:
            r = _provider_call(fn, q, n, call_opts)
        except Exception as e:
            reason = _short_err(e)
            _provider_fail(name, reason, e)
            attempts.append({'engine': name, 'ok': False, 'reason': reason,
                             'ms': int((time.time() - t0) * 1000)})
            _debug(f'{name}: HATA {reason}')
            continue
        if r and _validate(q, r):
            _provider_ok(name)
            attempts.append({'engine': name, 'ok': True, 'results': len(r),
                             'ms': int((time.time() - t0) * 1000)})
            _debug(f'{name}: {len(r)} sonuc (dogrulandi)')
            return r
        reason = 'empty' if not r else 'validation failed'
        attempts.append({'engine': name, 'ok': False, 'reason': reason,
                         'ms': int((time.time() - t0) * 1000)})
        _debug(f'{name}: {reason}')
        if r and fallback is None:
            fallback = r
    for name, fn in _free_fallback_specs(opts):
        rem = _remaining(deadline_ts)
        if rem is not None and rem <= 0:
            attempts.append({'engine': name, 'ok': False, 'reason': 'deadline'})
            break
        if name == 'ddgs':
            try:
                import ddgs as _ddgs_mod  # noqa: F401
            except Exception:
                attempts.append({'engine': name, 'ok': False, 'reason': 'not installed'})
                continue
        if name == 'searxng' and not os.environ.get('SEARXNG_URL'):
            attempts.append({'engine': name, 'ok': False, 'reason': 'no SEARXNG_URL'})
            continue
        t0 = time.time()
        try:
            r = fn(q, n)
        except Exception as e:
            attempts.append({'engine': name, 'ok': False, 'reason': _short_err(e),
                             'ms': int((time.time() - t0) * 1000)})
            _debug(f'{name}: HATA {_short_err(e)}')
            continue
        if r and _validate(q, r):
            attempts.append({'engine': name, 'ok': True, 'results': len(r),
                             'ms': int((time.time() - t0) * 1000)})
            _debug(f'{name}: {len(r)} sonuc (dogrulandi)')
            return r
        attempts.append({'engine': name, 'ok': False, 'reason': 'empty' if not r else 'validation failed',
                         'ms': int((time.time() - t0) * 1000)})
        _debug(f'{name}: {"empty" if not r else "validation failed"}')
        if r and fallback is None:
            fallback = r
    if fallback:
        for item in fallback:
            if isinstance(item, dict):
                item['validated'] = False
        _debug('dogrulanmis sonuc yok; ilk dogrulanmamis sonuc donduruluyor')
    _debug('denemeler: ' + json.dumps(attempts, ensure_ascii=False))
    return fallback or []


def _rrf_merge(batches, n):
    """Reciprocal Rank Fusion: ayni URL'yi tekillestirir, siralamayi birlestirir."""
    merged = {}
    for batch in batches:
        for rank, item in enumerate(batch):
            url = (item.get('url') or '').strip()
            if not url:
                continue
            key = _url_key(url)
            ent = merged.get(key)
            eng = item.get('engine', '')
            if ent is None:
                ent = {'title': item.get('title', ''), 'url': url, 'snippet': item.get('snippet', ''),
                       'engine': eng, 'engines': [eng] if eng else [], 'score': 0.0}
                if item.get('published_date'):
                    ent['published_date'] = item['published_date']
                merged[key] = ent
            else:
                if eng and eng not in ent['engines']:
                    ent['engines'].append(eng)
                if not ent.get('snippet') and item.get('snippet'):
                    ent['snippet'] = item['snippet']
                if not ent.get('published_date') and item.get('published_date'):
                    ent['published_date'] = item['published_date']
            ent['score'] += 1.0 / (60 + rank + 1)
    out = sorted(merged.values(), key=lambda x: (-x['score'], x['url']))
    for x in out[:n]:
        x['score'] = round(x['score'], 4)
    return out[:n]


def _search_all(q, n, opts=None, deadline_ts=None):
    """Tum saglayicilari dener, dogrulanmis sonuclari RRF ile birlestirir."""
    attempts = []
    batches = []
    raw_batches = []
    for name in _api_order():
        fn = API_SEARCH.get(name)
        if not fn:
            continue
        if not _api_key(name):
            attempts.append({'engine': name, 'ok': False, 'reason': 'no key'})
            continue
        skip = _provider_skip(name)
        if skip:
            attempts.append({'engine': name, 'ok': False, 'reason': f'cooldown: {skip}'})
            continue
        call_opts = _provider_opts_for_call(opts, deadline_ts)
        if call_opts is None:
            attempts.append({'engine': name, 'ok': False, 'reason': 'deadline'})
            break
        t0 = time.time()
        try:
            r = _provider_call(fn, q, n, call_opts)
        except Exception as e:
            reason = _short_err(e)
            _provider_fail(name, reason, e)
            attempts.append({'engine': name, 'ok': False, 'reason': reason,
                             'ms': int((time.time() - t0) * 1000)})
            continue
        ok = bool(r)
        if r and _validate(q, r):
            _provider_ok(name)
            batches.append(r)
            attempts.append({'engine': name, 'ok': True, 'results': len(r),
                             'ms': int((time.time() - t0) * 1000)})
        else:
            attempts.append({'engine': name, 'ok': False,
                             'reason': 'empty' if not r else 'validation failed',
                             'ms': int((time.time() - t0) * 1000)})
            if r:
                raw_batches.append(r)
    for name, fn in _free_fallback_specs(opts):
        rem = _remaining(deadline_ts)
        if rem is not None and rem <= 0:
            attempts.append({'engine': name, 'ok': False, 'reason': 'deadline'})
            break
        if name == 'ddgs':
            try:
                import ddgs as _ddgs_mod  # noqa: F401
            except Exception:
                attempts.append({'engine': name, 'ok': False, 'reason': 'not installed'})
                continue
        if name == 'searxng' and not os.environ.get('SEARXNG_URL'):
            attempts.append({'engine': name, 'ok': False, 'reason': 'no SEARXNG_URL'})
            continue
        t0 = time.time()
        try:
            r = fn(q, n)
        except Exception as e:
            attempts.append({'engine': name, 'ok': False, 'reason': _short_err(e)})
            continue
        if r and _validate(q, r):
            batches.append(r)
            attempts.append({'engine': name, 'ok': True, 'results': len(r),
                             'ms': int((time.time() - t0) * 1000)})
        else:
            attempts.append({'engine': name, 'ok': False,
                             'reason': 'empty' if not r else 'validation failed'})
            if r:
                raw_batches.append(r)
    if not batches and raw_batches:
        batches = raw_batches
        for b in batches:
            for item in b:
                if isinstance(item, dict):
                    item['validated'] = False
    merged = _rrf_merge(batches, n)
    _debug('denemeler: ' + json.dumps(attempts, ensure_ascii=False))
    return merged


def search(q, n=8, engine='auto', *, time_range=None, site=None, country=None, lang=None,
           deadline=DEFAULT_SEARCH_DEADLINE):
    n = max(1, min(int(n), SEARCH_MAX_N))
    opts = {}
    if time_range:
        tr = str(time_range).lower()
        if tr in TIME_MAP:
            opts['time_range'] = tr
    if site:
        s = _normalize_site(site)
        if s:
            opts['site'] = s
    if country:
        opts['country'] = str(country).strip().upper()[:2]
    if lang:
        opts['lang'] = str(lang).strip().lower()[:8]
    extra = opts or None
    ck = _search_cache_path(q, n, engine, extra)
    if _cache_fresh(ck, SEARCH_TTL):
        cached = _read_json(ck)
        if isinstance(cached, list) and cached:   # eski bos kayitlari yok say
            _debug(f'cache: {q!r} ({len(cached)} sonuc)')
            return cached
    q_eff = _augment_query(q, opts)
    end = time.time() + deadline if deadline and deadline > 0 else None
    res = []
    if engine == 'auto':
        res = _search_auto(q_eff, n, opts or None, end)
    elif engine == 'all':
        res = _search_all(q_eff, n, opts or None, end)
    elif engine in API_SEARCH:
        if not _api_key(engine):
            _debug(f'{engine}: API anahtari yok')
        else:
            skip = _provider_skip(engine)
            if skip:
                _debug(f'{engine}: atlandi (cooldown: {skip})')
            else:
                call_opts = _provider_opts_for_call(opts or None, end)
                if call_opts is None:
                    _debug(f'{engine}: deadline doldu')
                else:
                    try:
                        res = _provider_call(API_SEARCH[engine], q_eff, n, call_opts) or []
                    except Exception as e:
                        _debug(f'{engine}: HATA {_short_err(e)}')
                        _provider_fail(engine, _short_err(e), e)
                        res = []
                    else:
                        if res:
                            _provider_ok(engine)
    elif engine == 'ddgs':
        res = _ddgs_results(q_eff, n, opts or None) or []
    elif engine == 'searxng':
        res = _searxng_results(q_eff, n, opts or None) or []
    elif engine == 'ddg-http':
        res = _ddg_results(q_eff, n) or []
    elif engine == 'bing':
        res = _bing_results(q_eff, n) or []
    if opts.get('site') and res:
        res = _filter_site(res, opts['site'])
    if res:
        _write_json(ck, res)
        _maybe_prune()
    else:
        _debug(f"sonuc yok, cache'lenmedi: {q!r}")
    return res


# ---------------- extraction ----------------
def _extract_links(html, base):
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin
    s = BeautifulSoup(html, 'lxml')
    out = []
    seen = set()
    for a in s.find_all('a', href=True):
        href = (a.get('href') or '').strip()
        if not href or href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
            continue
        u = urljoin(base, href).split('#')[0]
        if not u.startswith('http') or u in seen:
            continue
        seen.add(u)
        out.append({'text': a.get_text(' ', strip=True)[:120], 'url': u})
    return out


def _md_links(md):
    out = []
    seen = set()
    for m in re.finditer(r'\[([^\]]{0,120})\]\((https?://[^)\s]+)\)', md or ''):
        u = m.group(2)
        if u in seen:
            continue
        seen.add(u)
        out.append({'text': re.sub(r'\s+', ' ', m.group(1)).strip(), 'url': u})
    return out


def _doc_meta(doc, fallback_title=''):
    meta = {}
    try:
        title = getattr(doc, 'title', None) or fallback_title
        if title:
            meta['title'] = str(title)[:300]
        for key, attr, lim in (('author', 'author', 200), ('published_date', 'date', 60),
                               ('sitename', 'sitename', 200), ('language', 'language', 40),
                               ('image', 'image', 500)):
            v = getattr(doc, attr, None)
            if v:
                meta[key] = str(v)[:lim]
        cats = getattr(doc, 'categories', None)
        tags = getattr(doc, 'tags', None)
        if cats:
            meta['categories'] = [str(x)[:60] for x in list(cats)[:10]]
        if tags:
            meta['tags'] = [str(x)[:60] for x in list(tags)[:15]]
    except Exception:
        pass
    return meta


def _extract(html, url, selector=None, raw=False, meta=None):
    """HTML -> (title, clean text/markdown). Yerel, bs4 + markdownify / trafilatura."""
    from bs4 import BeautifulSoup
    from markdownify import markdownify as to_md
    s = BeautifulSoup(html, 'lxml')
    title = s.title.get_text(' ', strip=True) if s.title else ''
    doc = None
    root = None
    if selector:
        root = s.select_one(selector)
        if meta is not None:
            meta['selector_found'] = root is not None
        if root is None:
            root = (s.find('article') or s.find('main') or s.find(attrs={'role': 'main'})
                    or s.find(id=re.compile(r'content|main|article', re.I)) or s.body or s)
    elif not raw:
        try:
            import trafilatura
            try:
                doc = trafilatura.extract_with_metadata(
                    html, url=url, output_format='markdown', include_links=False,
                    include_images=False, include_tables=True, deduplicate=True)
            except AttributeError:
                doc = trafilatura.extract(
                    html, url=url, output_format='markdown', include_links=False,
                    include_images=False, include_tables=True)
            tm = getattr(doc, 'text', None) if doc is not None else None
            if isinstance(tm, str):
                tm = re.sub(r'^---\s*\n.*?\n---\s*\n', '', tm, count=1, flags=re.S)
                tm = re.sub(r'\n{3,}', '\n\n', tm).strip()
                if len(tm) >= TRAFILATURA_MIN_CHARS:
                    if meta is not None and doc is not None:
                        meta.update(_doc_meta(doc, title))
                    new_title = (getattr(doc, 'title', None) or title) if doc is not None else title
                    return new_title, tm
        except Exception:
            doc = None
    if root is None:
        root = (s.find('article') or s.find('main') or s.find(attrs={'role': 'main'})
                or s.find(id=re.compile(r'content|main|article', re.I)) or s.body or s)
    for t in root(['script', 'style', 'noscript', 'svg', 'template', 'iframe', 'form',
                   'nav', 'footer', 'header', 'aside', 'button', 'select', 'dialog']):
        t.decompose()
    if raw:
        md = root.get_text('\n', strip=True)
    else:
        md = to_md(str(root), heading_style='ATX')
    md = re.sub(r'\n[ \t]*\n[ \t]*\n+', '\n\n', md)
    md = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', md)           # resim linkleri
    md = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', md)       # linkleri duz metne indir (temiz veri)
    md = '\n'.join(ln.rstrip() for ln in md.splitlines() if ln.strip() or ln == '')
    if meta is not None and doc is not None:
        meta.update(_doc_meta(doc, title))
    return title, md.strip()


def _pdf_text(data):
    import io
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(data))
    out = []
    for pg in rd.pages:
        try:
            out.append(pg.extract_text() or '')
        except Exception:
            pass
    return '\n\n'.join(out).strip()


def _decode_bytes(content, content_type=None, charset_hint=None):
    candidates = []
    if charset_hint:
        candidates.append(charset_hint)
    m = re.search(r'charset=["\']?([\w.-]+)', content_type or '', re.I)
    if m:
        candidates.append(m.group(1))
    for enc in candidates:
        try:
            return content.decode(enc)
        except Exception:
            pass
    try:
        return content.decode('utf-8')
    except UnicodeDecodeError:
        try:
            from charset_normalizer import from_bytes
            best = from_bytes(content).best()
            if best is not None:
                return str(best)
        except Exception:
            pass
        return content.decode('utf-8', 'replace')


def _is_tiny_text(text, html):
    """Kisa ama gecerli sayfa (orn. example.com) tiny sayilmaz; buyuk HTML + az metin = kabuk."""
    n = len(text or '')
    if n >= TINY_CHARS:
        return False
    h = len(html or '')
    if n == 0:
        return True
    if h >= TINY_SHELL_MIN_HTML:
        return True
    if n >= TINY_ACCEPT_MIN:
        return False
    return h > max(4 * max(n, 1), 800)


# ---------------- local fetch ----------------
def _build_local_result(url, content, html_text, content_type, status, selector, raw, links):
    """httpx / curl_cffi yanitindan ortak (title, text, info, links) uretir."""
    ct = (content_type or '').lower()
    ct_main = ct.split(';')[0].strip()
    if 'pdf' in ct or url.lower().split('?')[0].endswith('.pdf') or content[:4] == b'%PDF':
        txt = _pdf_text(content)
        info = {'status': status, 'html_len': len(content), 'text_len': len(txt),
                'blocked': False, 'tiny': len(txt) < TINY_CHARS, 'url': url, 'pdf': True}
        return '', txt, info, []
    if ct_main in ('application/json', 'text/json') or ct_main.endswith('+json'):
        txt = _decode_bytes(content, content_type).strip()
        try:
            txt = json.dumps(json.loads(txt), ensure_ascii=False, indent=2)
        except Exception:
            pass
        info = {'status': status, 'html_len': len(content), 'text_len': len(txt),
                'blocked': False, 'tiny': len(txt) == 0, 'url': url, 'json': True}
        return '', txt, info, []
    if (ct_main.startswith('text/plain') or ct_main in
            ('text/markdown', 'text/csv', 'text/tab-separated-values',
             'application/xml', 'text/xml') or ct_main.endswith('+xml')):
        txt = _decode_bytes(content, content_type).strip()
        info = {'status': status, 'html_len': len(content), 'text_len': len(txt),
                'blocked': False, 'tiny': len(txt) == 0, 'url': url}
        return '', txt, info, []
    if (ct_main.startswith(('image/', 'audio/', 'video/')) or ct_main in
            ('application/zip', 'application/gzip', 'application/x-tar', 'application/octet-stream',
             'application/x-msdownload', 'application/msword', 'application/vnd.ms-excel')):
        info = {'status': status, 'html_len': len(content), 'text_len': 0, 'blocked': False,
                'tiny': True, 'url': url, 'unsupported': ct_main or 'binary'}
        return '', '', info, []
    meta = {}
    title, md = _extract(html_text, url, selector=selector, raw=raw, meta=meta)
    if selector and 'selector_found' not in meta:
        meta['selector_found'] = True
    challenge_hit = (status == 200 and len(html_text) < CHALLENGE_MAX_HTML
                     and len(md) < CHALLENGE_MAX_TEXT
                     and (_is_challenge((title or '') + ' ' + (md or '')[:800])
                          or any(m in html_text.lower() for m in CHALLENGE_HTML_MARKERS)))
    blocked = status in HARD_BLOCK_STATUSES or challenge_hit
    sel_found = bool(meta.get('selector_found', True)) if selector else True
    if selector and sel_found:
        # kullanici acikca kucuk bir oge sectiyse kisa metin basarisizlik degildir
        tiny = len(md) == 0
    else:
        tiny = _is_tiny_text(md, html_text)
    info = {'status': status, 'html_len': len(html_text), 'text_len': len(md),
            'blocked': blocked, 'tiny': tiny, 'url': url}
    if selector:
        info['selector_found'] = bool(meta.pop('selector_found', True))
    if meta:
        info['meta'] = meta
    return title, md, info, (_extract_links(html_text, url) if links else [])


def _response_to_local(url, status, content, headers, final_url, selector, raw, links, charset_hint=None):
    ct = (headers.get('content-type') or '') if headers else ''
    html = _decode_bytes(content, ct, charset_hint)
    title, md, info, lnk = _build_local_result(url, content, html, ct, status, selector, raw, links)
    info['final_url'] = final_url or url
    info['content_type'] = (ct.split(';')[0].strip().lower()) if ct else ''
    if headers:
        et = headers.get('etag')
        lm = headers.get('last-modified')
        if et:
            info['etag'] = str(et)[:200]
        if lm:
            info['last_modified'] = str(lm)[:200]
    return title, md, info, lnk


def httpx_fetch(url, selector=None, raw=False, links=False, headers=None):
    h = dict(HDRS)
    if headers:
        h.update(headers)
    client = _http_client()
    with client.stream('GET', url, headers=h, timeout=HTTP_TIMEOUT) as r:
        status = r.status_code
        ct = r.headers.get('content-type', '')
        final = str(r.url)
        charset = getattr(r, 'charset_encoding', None)
        hdr_copy = {'content-type': ct, 'etag': r.headers.get('etag'),
                    'last-modified': r.headers.get('last-modified')}
        content = b''
        capped = False
        if status != 304:
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf.extend(chunk)
                if len(buf) > MAX_BYTES:
                    del buf[MAX_BYTES:]
                    capped = True
                    break
            content = bytes(buf)
    if status == 304:
        info = {'status': 304, 'final_url': final, 'text_len': 0}
        if hdr_copy['etag']:
            info['etag'] = str(hdr_copy['etag'])[:200]
        if hdr_copy['last-modified']:
            info['last_modified'] = str(hdr_copy['last-modified'])[:200]
        return '', '', info, []
    title, md, info, lnk = _response_to_local(url, status, content, hdr_copy, final,
                                              selector, raw, links, charset_hint=charset)
    if capped:
        info['size_capped'] = True
    return title, md, info, lnk


def cffi_fetch(url, selector=None, raw=False, links=False, headers=None, timeout=CFFI_TIMEOUT):
    """curl_cffi ile TLS parmak izi taklidi (tarayici yok)."""
    from curl_cffi import requests as cr
    kw = {'impersonate': 'chrome', 'timeout': timeout}
    if headers:
        kw['headers'] = headers
    r = cr.get(url, **kw)
    hdr = {'content-type': r.headers.get('content-type', ''), 'etag': r.headers.get('etag'),
           'last-modified': r.headers.get('last-modified')}
    final = getattr(r, 'url', None) or url
    return _response_to_local(url, r.status_code, r.content, hdr, str(final), selector, raw, links)


# ---------------- remote extract ----------------
def _post_json(url, headers, body, timeout=REMOTE_TIMEOUT):
    r = _http_client().post(url, headers=headers, json=body, timeout=timeout)
    if r.status_code != 200:
        raise ApiError(r.status_code, r.text[:400], _parse_retry_after(r.headers.get('retry-after')))
    try:
        return r.json()
    except Exception as e:
        raise ApiError(r.status_code, f'gecersiz json: {_short_err(e)}')


def _try_remote_provider(name, url, call, attempts, timeout):
    if not _api_key(name):
        return None
    skip = _provider_skip(name)
    if skip:
        _debug(f'{name} (remote): atlandi (cooldown: {skip})')
        if attempts is not None:
            attempts.append({'engine': 'remote:' + name, 'ok': False, 'reason': f'cooldown: {skip}'})
        return None
    t0 = time.time()
    try:
        title, md, meta = call(max(1.0, float(timeout)))
    except Exception as e:
        reason = _short_err(e)
        _provider_fail(name, reason, e)
        _debug(f'{name} (remote): HATA {reason}')
        if attempts is not None:
            attempts.append({'engine': 'remote:' + name, 'ok': False,
                             'ms': int((time.time() - t0) * 1000), 'reason': reason})
        return None
    md = (md or '').strip()
    if len(md) <= REMOTE_MIN_CHARS:
        _debug(f'{name}: metin cok kisa ({len(md)} <= {REMOTE_MIN_CHARS})')
        if attempts is not None:
            attempts.append({'engine': 'remote:' + name, 'ok': False,
                             'ms': int((time.time() - t0) * 1000),
                             'reason': f'short (<= {REMOTE_MIN_CHARS} chars)'})
        return None
    _provider_ok(name)
    res = {'url': url, 'title': title or '', 'text': md, 'engine': name, 'api': [],
           'info': {'status': 200, 'remote': True, 'text_len': len(md)}}
    if meta:
        res['meta'] = meta
    return res


def remote_extract(url, attempts=None, timeout=REMOTE_TIMEOUT):
    """API ile uzak cikarim: firecrawl -> tavily -> exa (devre kesici + Retry-After destekli)."""
    k = _api_key('firecrawl')
    if k:
        def fc(to):
            body = {'url': url, 'formats': ['markdown'], 'onlyMainContent': True}
            age = os.environ.get('WEBPY_FIRECRAWL_MAX_AGE_MS')
            if age:
                try:
                    body['maxAge'] = int(age)
                except ValueError:
                    pass
            j = _post_json('https://api.firecrawl.dev/v2/scrape',
                           {'Authorization': 'Bearer ' + k, 'Content-Type': 'application/json'},
                           body, to)
            d = j.get('data') or {}
            md_meta = d.get('metadata') or {}
            meta = {}
            for key, attr, lim in (('title', 'title', 300), ('language', 'language', 40),
                                   ('published_date', 'publishedTime', 60),
                                   ('description', 'description', 300), ('final_url', 'sourceURL', 500)):
                if md_meta.get(attr):
                    meta[key] = str(md_meta[attr])[:lim]
            return md_meta.get('title', ''), d.get('markdown') or '', meta
        res = _try_remote_provider('firecrawl', url, fc, attempts, timeout)
        if res:
            return res
    k = _api_key('tavily')
    if k:
        def tv(to):
            body = {'urls': [url], 'format': 'markdown',
                    'extract_depth': os.environ.get('WEBPY_TAVILY_EXTRACT_DEPTH', 'advanced')}
            j = _post_json('https://api.tavily.com/extract',
                           {'Authorization': 'Bearer ' + k, 'Content-Type': 'application/json'},
                           body, to)
            arr = j.get('results') or []
            if not arr:
                raise ApiError(200, 'bos results')
            it = arr[0]
            meta = {}
            if it.get('title'):
                meta['title'] = str(it['title'])[:300]
            if it.get('published_date'):
                meta['published_date'] = str(it['published_date'])[:60]
            return it.get('title', ''), it.get('raw_content') or '', meta
        res = _try_remote_provider('tavily', url, tv, attempts, timeout)
        if res:
            return res
    k = _api_key('exa')
    if k:
        def ex(to):
            j = _post_json('https://api.exa.ai/contents',
                           {'x-api-key': k, 'Content-Type': 'application/json'},
                           {'urls': [url], 'text': {'maxCharacters': 8000}}, to)
            arr = j.get('results') or []
            if not arr:
                raise ApiError(200, 'bos results')
            it = arr[0]
            meta = {}
            for key, attr, lim in (('title', 'title', 300), ('published_date', 'publishedDate', 60),
                                   ('author', 'author', 120)):
                if it.get(attr):
                    meta[key] = str(it[attr])[:lim]
            return it.get('title', ''), it.get('text') or '', meta
        res = _try_remote_provider('exa', url, ex, attempts, timeout)
        if res:
            return res
    return None


# ---------------- guvenlik / robots / ssrf ----------------
_HOST_PRIVATE_CACHE = {}
_HOST_PRIVATE_LOCK = threading.Lock()
_MISSING = object()
_ROBOTS_CACHE = {}
_ROBOTS_LOCK = threading.Lock()
ROBOTS_UA = 'web.py'


def _host_is_private(host):
    h = (host or '').strip().strip('[]').lower().rstrip('.')
    if not h:
        return True
    if h in ('localhost', 'localhost.localdomain') or h.endswith('.localhost'):
        return True
    with _HOST_PRIVATE_LOCK:
        if h in _HOST_PRIVATE_CACHE:
            return _HOST_PRIVATE_CACHE[h]
    res = False
    try:
        ip = ipaddress.ip_address(h)
        res = not ip.is_global
    except ValueError:
        try:
            infos = socket.getaddrinfo(h, None)
            ips = set()
            for _, _, _, _, sock in infos:
                try:
                    ips.add(ipaddress.ip_address(sock[0]))
                except ValueError:
                    pass
            res = bool(ips) and any(not ip.is_global for ip in ips)
        except OSError:
            res = False
    with _HOST_PRIVATE_LOCK:
        _HOST_PRIVATE_CACHE[h] = res
    return res


def _allow_private_flag(allow_private=None):
    if allow_private:
        return True
    return os.environ.get('WEBPY_ALLOW_PRIVATE', '').strip().lower() in ('1', 'true', 'yes', 'on')


def _robots_permits(robots_text, url, ua=ROBOTS_UA):
    from urllib.robotparser import RobotFileParser
    rp = RobotFileParser()
    rp.parse((robots_text or '').splitlines())
    return rp.can_fetch(ua, url)


def _robots_allowed(url):
    p = urllib.parse.urlsplit(url)
    origin = f'{p.scheme}://{p.netloc}'
    with _ROBOTS_LOCK:
        entry = _ROBOTS_CACHE.get(origin, _MISSING)
    if entry is _MISSING:
        entry = True
        try:
            r = _http_client().get(origin + '/robots.txt', timeout=ROBOTS_TIMEOUT)
            if r.status_code == 200:
                from urllib.robotparser import RobotFileParser
                rp = RobotFileParser()
                rp.parse((r.text or '').splitlines())
                entry = rp
            elif r.status_code in (401, 403):
                entry = False
        except Exception:
            entry = True
        with _ROBOTS_LOCK:
            _ROBOTS_CACHE[origin] = entry
    if entry is True:
        return True
    if entry is False:
        return False
    try:
        return bool(entry.can_fetch(ROBOTS_UA, url))
    except Exception:
        return True


def _preflight_info(url, allow_private=None, robots=False):
    try:
        p = urllib.parse.urlsplit(url)
    except Exception:
        return {'error': 'gecersiz URL', 'definitive': True, 'tiny': True, 'blocked': False,
                'skip_reason': 'gecersiz URL'}
    if p.scheme not in ('http', 'https') or not p.netloc:
        return {'error': f'desteklenmeyen URL semasi: {p.scheme or "?"}', 'definitive': True,
                'tiny': True, 'blocked': False, 'skip_reason': 'gecersiz URL'}
    if not _allow_private_flag(allow_private) and _host_is_private(p.hostname):
        return {'error': f'ozel/yerel adres engellendi: {p.hostname} (--allow-private ile izin ver)',
                'definitive': True, 'tiny': True, 'blocked': False, 'blocked_url': True,
                'skip_reason': 'private address blocked'}
    if robots and not _robots_allowed(url):
        return {'error': 'robots.txt izin vermiyor', 'definitive': True, 'tiny': True,
                'blocked': False, 'robots_disallowed': True, 'skip_reason': 'robots.txt disallowed'}
    return None


# ---------------- fetch ----------------
def _stage_ok(info):
    return (info.get('status') == 200 and not info.get('blocked') and not info.get('tiny')
            and not info.get('error') and not info.get('unsupported'))


def _is_definitive(info):
    if info.get('definitive') or info.get('unsupported'):
        return True
    return info.get('status') in DEFINITIVE_STATUSES


def _mark_definitive(res):
    inf = res.get('info') or {}
    st = inf.get('status')
    if st in DEFINITIVE_STATUSES:
        inf['definitive'] = True
        if st in (404, 410):
            inf['not_found'] = True
    res['info'] = inf
    return res


def _attempt(name, ok, info, chars, t0):
    a = {'engine': name, 'ok': bool(ok), 'ms': int((time.time() - t0) * 1000)}
    if info.get('status') is not None:
        a['status'] = info.get('status')
    if chars is not None:
        a['chars'] = chars
    if not ok:
        if info.get('error'):
            a['reason'] = str(info['error'])[:160]
        elif info.get('blocked'):
            a['reason'] = 'blocked/challenge'
        elif info.get('skip_reason'):
            a['reason'] = str(info['skip_reason'])[:160]
        elif ((info.get('definitive') or info.get('status') in DEFINITIVE_STATUSES)
              and info.get('status') is not None and info.get('status') != 200):
            a['reason'] = f"status {info.get('status')}"
        elif info.get('unsupported'):
            a['reason'] = f"unsupported ({info.get('unsupported')})"
        elif info.get('tiny'):
            a['reason'] = f'tiny (<{TINY_CHARS} chars)'
        elif info.get('status') != 200:
            a['reason'] = f"status {info.get('status')}"
        else:
            a['reason'] = 'failed'
    return a


def _with_attempts(res, attempts):
    res['attempts'] = attempts
    return res


def _prepare_best(url, title, md, info, lnk, engine):
    meta = info.pop('meta', None) or {}
    best = {'url': url, 'title': title, 'text': md, 'engine': engine, 'info': info,
            'api': [], 'links': lnk}
    if meta:
        best['meta'] = meta
    return best


def _spawn_fail_result(url, info):
    info.setdefault('tiny', True)
    info.setdefault('blocked', False)
    res = {'url': url, 'title': '', 'text': '', 'engine': 'preflight', 'info': info,
           'api': [], 'links': []}
    attempts = [_attempt('preflight', False, info, 0, time.time())]
    return _with_attempts(res, attempts)


def _continue_fetch(url, selector, raw, remote, links, stale, end, attempts, best):
    # --- curl_cffi ---
    t0 = time.time()
    timeout = _time_limit(CFFI_TIMEOUT, end)
    if timeout <= 0:
        attempts.append({'engine': 'curl_cffi', 'ok': False, 'ms': 0, 'reason': 'deadline'})
    else:
        try:
            t2, m2, i2, l2 = cffi_fetch(url, selector=selector, raw=raw, links=links, timeout=max(1.0, timeout))
        except Exception as e:
            t2, m2, l2 = '', '', []
            i2 = {'error': _short_err(e)}
        ok2 = _stage_ok(i2)
        attempts.append(_attempt('curl_cffi', ok2, i2, len(m2), t0))
        res2 = _prepare_best(url, t2, m2, i2, l2, 'curl_cffi')
        if ok2:
            return _with_attempts(res2, attempts)
        if _is_definitive(i2):
            _mark_definitive(res2)
            return _with_attempts(res2, attempts)
        if len(m2) > len(best.get('text') or ''):
            best = res2
    # --- uzak API ---
    remote_skipped = False
    if remote and (selector or raw):
        remote_skipped = True
    elif remote:
        rto = _time_limit(REMOTE_TIMEOUT, end)
        if rto is not None and rto <= 0:
            attempts.append({'engine': 'remote', 'ok': False, 'ms': 0, 'reason': 'deadline'})
        else:
            t0 = time.time()
            r_atts = []
            rr = remote_extract(url, r_atts, timeout=max(1.0, rto if rto is not None else REMOTE_TIMEOUT))
            attempts.extend(r_atts)
            if rr:
                attempts.append({'engine': 'remote:' + rr['engine'], 'ok': True,
                                 'ms': int((time.time() - t0) * 1000),
                                 'chars': len(rr.get('text') or '')})
                rr['links'] = _md_links(rr['text']) if links else []
                return _with_attempts(rr, attempts)
            attempts.append({'engine': 'remote', 'ok': False,
                             'ms': int((time.time() - t0) * 1000),
                             'reason': 'firecrawl/tavily/exa basarisiz veya <800 kr'})
    # --- bayat cache fallback (yalniz kesin olmayan hatalarda) ---
    if stale is not None and not _is_definitive(best.get('info') or {}):
        r = copy.deepcopy(stale)
        r['stale'] = True
        inf = r.setdefault('info', {})
        inf['stale'] = True
        inf.pop('needs_browser', None)
        attempts.append({'engine': 'stale-cache', 'ok': True, 'ms': 0,
                         'reason': 'guncel getirilemedi; bayat cache'})
        _debug('stale cache kullanildi')
        return _with_attempts(r, attempts)
    if remote_skipped:
        best.setdefault('info', {})['remote_skipped'] = 'selector' if selector else 'raw'
    best.setdefault('links', [])
    best.setdefault('info', {})['needs_browser'] = True
    return _with_attempts(best, attempts)


def fetch(url, selector=None, raw=False, remote=True, links=False, stale=None,
          deadline=DEFAULT_FETCH_DEADLINE, allow_private=None, robots=False):
    """Tarayicisiz fetch: httpx+trafilatura -> curl_cffi -> API (Firecrawl->Tavily->Exa).
    Acilamayan sayfada info.needs_browser=True doner; browser-use icin browser_use.py kullanilir.
    Metin KIRPILMAZ; kirpma ve chars/truncated/ok alanlari _finalize_fetch'te uygulanir."""
    t_start = time.time()
    end = t_start + deadline if deadline and deadline > 0 else None
    attempts = []
    pre = _preflight_info(url, allow_private, robots)
    if pre is not None:
        return _spawn_fail_result(url, pre)
    cond = {}
    if stale:
        sinfo = stale.get('info') or {}
        if sinfo.get('etag'):
            cond['If-None-Match'] = sinfo['etag']
        if sinfo.get('last_modified'):
            cond['If-Modified-Since'] = sinfo['last_modified']
    t0 = time.time()
    if end is not None and _remaining(end) <= 0:
        title, md, lnk = '', '', []
        info = {'error': 'deadline', 'definitive': False}
        engine = 'httpx-error'
    else:
        try:
            kw = {'selector': selector, 'raw': raw, 'links': links}
            if cond:
                kw['headers'] = cond
            title, md, info, lnk = httpx_fetch(url, **kw)
            engine = 'httpx'
        except Exception as e:
            title, md, lnk = '', '', []
            info = {'error': _short_err(e)}
            engine = 'httpx-error'
    if info.get('status') == 304 and stale:
        r = copy.deepcopy(stale)
        r['cached'] = True
        r['revalidated'] = True
        attempts.append({'engine': 'httpx', 'ok': True, 'status': 304,
                         'ms': int((time.time() - t0) * 1000),
                         'chars': len(r.get('text') or '')})
        _debug('httpx 304: cache tazelendi')
        return _with_attempts(r, attempts)
    ok = _stage_ok(info)
    attempts.append(_attempt('httpx', ok, info, len(md), t0))
    best = _prepare_best(url, title, md, info, lnk, engine)
    if ok:
        return _with_attempts(best, attempts)
    if _is_definitive(info):
        _mark_definitive(best)
        return _with_attempts(best, attempts)
    return _continue_fetch(url, selector, raw, remote, links, stale, end, attempts, best)


def _result_ok(res):
    if not (res.get('text') or '').strip():
        return False
    inf = res.get('info') or {}
    if inf.get('challenge') or inf.get('needs_browser') or inf.get('error'):
        return False
    return not str(res.get('engine') or '').endswith('error')


def _finalize_fetch(res, max_chars=DEFAULT_MAX_CHARS):
    """max_chars'i uygular; chars (toplam), truncated ve ok alanlarini ekler. max_chars=0 -> sinirsiz."""
    txt = res.get('text') or ''
    res['chars'] = len(txt)
    if max_chars and max_chars > 0 and len(txt) > max_chars:
        res['text'] = txt[:max_chars]
        res['truncated'] = True
    else:
        res['truncated'] = False
    res['ok'] = _result_ok(res)
    return res


# ---------------- fetch cache + toplu cekim ----------------
def _fetch_opts(selector, raw, remote, links):
    """Cache anahtarina giren cikarim secenekleri (max_chars ve --no-cache GIRMEZ)."""
    return {'selector': selector, 'raw': raw, 'remote': remote, 'links': links}


def _fetch_key(url, opts):
    return hashlib.md5(json.dumps([url, opts, VERSION], sort_keys=True,
                                  ensure_ascii=False).encode('utf-8')).hexdigest()


def _cache_paths(url, opts):
    base = os.path.join(FETCH_CACHE, _fetch_key(url, opts))
    return base + '.json.gz', base + '.json'


def _cache_get(url, opts, allow_expired=False):
    gz, js = _cache_paths(url, opts)
    for p in (gz, js):
        if not os.path.exists(p):
            continue
        if not allow_expired and not _cache_fresh(p, FETCH_TTL):
            continue
        obj = _read_cache_file(p)
        if isinstance(obj, dict) and (obj.get('text') or '').strip():
            return obj
    return None


def _cache_put(url, opts, res):
    if not res or not (res.get('text') or '').strip():
        return
    if res.get('stale'):
        return
    if (res.get('engine') or '').endswith('error'):
        return
    inf = res.get('info') or {}
    if inf.get('needs_browser') or inf.get('challenge') or inf.get('error'):
        return
    gz, js = _cache_paths(url, opts)
    _write_cache_file(gz, res)
    try:
        if os.path.exists(js):
            os.remove(js)
    except OSError:
        pass
    _enforce_quota(FETCH_CACHE, CACHE_MAX_BYTES)


def _touch_cache(url, opts):
    gz, js = _cache_paths(url, opts)
    for p in (gz, js):
        try:
            if os.path.exists(p):
                os.utime(p, None)
                return True
        except OSError:
            pass
    return False


def _error_result(u, e):
    return {'url': u, 'title': '', 'text': '', 'engine': 'fetch-error',
            'info': {'error': _short_err(e)}, 'api': [], 'links': [],
            'attempts': [{'engine': 'fetch', 'ok': False, 'reason': _short_err(e)}]}


def _auto_one(u, selector, raw, remote, links, stale=None, deadline=DEFAULT_FETCH_DEADLINE,
              allow_private=None, robots=False):
    try:
        kw = {'selector': selector, 'raw': raw, 'remote': remote, 'links': links}
        if stale is not None:
            kw['stale'] = stale
        if deadline != DEFAULT_FETCH_DEADLINE:
            kw['deadline'] = deadline
        if allow_private:
            kw['allow_private'] = allow_private
        if robots:
            kw['robots'] = robots
        return fetch(u, **kw)
    except Exception as e:   # fetch normalde yakalar; yine de guvenli
        return _error_result(u, e)


def _batch_plan(urls, opts, max_chars, use_cache):
    results = [None] * len(urls)
    unique = []
    index_map = {}
    stale_map = {}
    for i, u in enumerate(urls):
        if use_cache:
            c = _cache_get(u, opts)
            if c is not None:
                c['cached'] = True
                results[i] = _finalize_fetch(c, max_chars)
                continue
        if u not in index_map:
            index_map[u] = []
            unique.append(u)
            if use_cache:
                st = _cache_get(u, opts, allow_expired=True)
                if st is not None:
                    stale_map[u] = st
        index_map[u].append(i)
    return results, unique, index_map, stale_map


def _batch_store(results, url, res, indices, opts, use_cache, max_chars):
    if use_cache and res.get('revalidated'):
        _touch_cache(url, opts)         # 304: mevcut cache tazelendi, yeniden yazma
    elif use_cache and not res.get('stale'):
        _cache_put(url, opts, res)      # tam metin saklanir (max_chars'tan bagimsiz)
    if len(indices) == 1:
        results[indices[0]] = _finalize_fetch(res, max_chars)
    else:
        for idx in indices:
            results[idx] = _finalize_fetch(copy.deepcopy(res), max_chars)


def run_batch(urls, max_chars=DEFAULT_MAX_CHARS, selector=None, raw=False, remote=True,
              links=False, use_cache=True, workers=MAX_WORKERS, deadline=DEFAULT_FETCH_DEADLINE,
              allow_private=None, robots=False):
    """URL listesini ceker; cache'lenmis olanlari atlar; tarayici ACILMAZ.
    auto modda bekleyen URL'ler ThreadPoolExecutor ile paralel cekilir (workers=1 -> sirali)."""
    _maybe_prune()
    opts = _fetch_opts(selector, raw, remote, links)
    results, unique, index_map, stale_map = _batch_plan(urls, opts, max_chars, use_cache)
    if not unique:
        return results
    nw = max(1, min(int(workers or 1), MAX_WORKERS_CAP, len(unique)))
    if nw == 1:
        done = [(u, _auto_one(u, selector, raw, remote, links, stale=stale_map.get(u),
                              deadline=deadline, allow_private=allow_private, robots=robots))
                for u in unique]
    else:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        done = []
        with ThreadPoolExecutor(max_workers=nw) as ex:
            futs = {ex.submit(_auto_one, u, selector, raw, remote, links, stale_map.get(u),
                              deadline, allow_private, robots): u for u in unique}
            for fut in as_completed(futs):
                done.append((futs[fut], fut.result()))
    by_url = dict(done)
    for u in unique:
        _batch_store(results, u, by_url[u], index_map[u], opts, use_cache, max_chars)
    return results


# ---------------- async batch ----------------
async def _fetch_async(client, url, selector=None, raw=False, remote=True, links=False,
                       stale=None, deadline=DEFAULT_FETCH_DEADLINE, allow_private=None, robots=False):
    import asyncio
    t_start = time.time()
    end = t_start + deadline if deadline and deadline > 0 else None
    pre = await asyncio.to_thread(_preflight_info, url, allow_private, robots)
    if pre is not None:
        return _spawn_fail_result(url, pre)
    cond = {}
    if stale:
        sinfo = stale.get('info') or {}
        if sinfo.get('etag'):
            cond['If-None-Match'] = sinfo['etag']
        if sinfo.get('last_modified'):
            cond['If-Modified-Since'] = sinfo['last_modified']
    h = dict(HDRS)
    h.update(cond)
    attempts = []
    t0 = time.time()
    try:
        timeout = min(HTTP_TIMEOUT, max(1.0, _remaining(end))) if end is not None else HTTP_TIMEOUT
        async with client.stream('GET', url, headers=h, timeout=timeout) as r:
            status = r.status_code
            ct = r.headers.get('content-type', '')
            final = str(r.url)
            hdr_copy = {'content-type': ct, 'etag': r.headers.get('etag'),
                        'last-modified': r.headers.get('last-modified')}
            content = b''
            capped = False
            if status != 304:
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_BYTES:
                        del buf[MAX_BYTES:]
                        capped = True
                        break
                content = bytes(buf)
        if status == 304 and stale:
            rr = copy.deepcopy(stale)
            rr['cached'] = True
            rr['revalidated'] = True
            attempts.append({'engine': 'httpx', 'ok': True, 'status': 304,
                             'ms': int((time.time() - t0) * 1000),
                             'chars': len(rr.get('text') or '')})
            return _with_attempts(rr, attempts)
        title, md, info, lnk = _response_to_local(url, status, content, hdr_copy, final,
                                                  selector, raw, links)
        if capped:
            info['size_capped'] = True
        engine = 'httpx'
    except Exception as e:
        title, md, info, lnk = '', '', {'error': _short_err(e)}, []
        engine = 'httpx-error'
    ok = _stage_ok(info)
    attempts.append(_attempt('httpx', ok, info, len(md), t0))
    best = _prepare_best(url, title, md, info, lnk, engine)
    if ok:
        return _with_attempts(best, attempts)
    if _is_definitive(info):
        _mark_definitive(best)
        return _with_attempts(best, attempts)
    return await asyncio.to_thread(_continue_fetch, url, selector, raw, remote, links,
                                   stale, end, attempts, best)


def run_batch_async(urls, max_chars=DEFAULT_MAX_CHARS, selector=None, raw=False, remote=True,
                    links=False, use_cache=True, workers=MAX_WORKERS, deadline=DEFAULT_FETCH_DEADLINE,
                    allow_private=None, robots=False):
    """httpx.AsyncClient + asyncio ile toplu cekim (ilk asama async, zor sayfalar thread'de)."""
    import asyncio
    import httpx
    _maybe_prune()
    opts = _fetch_opts(selector, raw, remote, links)
    results, unique, index_map, stale_map = _batch_plan(urls, opts, max_chars, use_cache)
    if not unique:
        return results
    nw = max(1, min(int(workers or 1), MAX_WORKERS_CAP, len(unique)))

    async def runner():
        limits = httpx.Limits(max_connections=max(4, nw * 2), max_keepalive_connections=nw)
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT, follow_redirects=True, headers=HDRS,
                                     limits=limits) as client:
            sem = asyncio.Semaphore(nw)

            async def one(u):
                async with sem:
                    try:
                        return await _fetch_async(
                            client, u, selector=selector, raw=raw, remote=remote, links=links,
                            stale=stale_map.get(u), deadline=deadline, allow_private=allow_private,
                            robots=robots)
                    except Exception as e:
                        return _error_result(u, e)
            return await asyncio.gather(*(one(u) for u in unique))

    fetched = asyncio.run(runner())
    by_url = dict(zip(unique, fetched))
    for u in unique:
        _batch_store(results, u, by_url[u], index_map[u], opts, use_cache, max_chars)
    return results


# ---------------- cache yonetimi ----------------
def cache_stats():
    now = time.time()
    out = {}
    for name, d, ttl in (('search', SEARCH_CACHE, SEARCH_TTL), ('fetch', FETCH_CACHE, FETCH_TTL),
                         ('browse', BROWSE_CACHE, BROWSE_TTL)):
        st = {'files': 0, 'bytes': 0, 'fresh': 0, 'expired': 0, 'empty': 0,
              'oldest_age_s': None, 'newest_age_s': None}
        paths = [os.path.join(d, fn) for fn in _cache_files(d)]
        ages = []
        for p in paths:
            try:
                sz = os.path.getsize(p)
                age = now - os.path.getmtime(p)
            except OSError:
                continue
            st['files'] += 1
            st['bytes'] += sz
            ages.append(age)
            if age < ttl:
                st['fresh'] += 1
            else:
                st['expired'] += 1
            obj = _read_cache_file(p)
            if obj in ([], None) or (isinstance(obj, dict) and not obj.get('text')):
                st['empty'] += 1
        if ages:
            st['oldest_age_s'] = int(max(ages))
            st['newest_age_s'] = int(min(ages))
        out[name] = st
    return out


def _cache_remove(d, expired_only, ttl, now):
    n = 0
    for fn in _cache_files(d):
        p = os.path.join(d, fn)
        try:
            if expired_only and now - os.path.getmtime(p) < ttl:
                continue
            os.remove(p)
            n += 1
        except OSError:
            pass
    return n


def cache_clear(which='all', expired_only=False):
    now = time.time()
    res = {'search': 0, 'fetch': 0, 'browse': 0, 'providers': 0}
    if which in ('all', 'search'):
        res['search'] = _cache_remove(SEARCH_CACHE, expired_only, SEARCH_TTL, now)
    if which in ('all', 'fetch'):
        res['fetch'] = _cache_remove(FETCH_CACHE, expired_only, FETCH_TTL, now)
    if which in ('all', 'browse'):
        res['browse'] = _cache_remove(BROWSE_CACHE, expired_only, BROWSE_TTL, now)
    if which in ('all', 'providers'):
        if expired_only:
            st = _provider_state()
            keep = {k: v for k, v in st.items() if isinstance(v, dict) and v.get('until', 0) > now}
            if len(keep) != len(st):
                _write_json(PROVIDER_CACHE, keep)
            res['providers'] = len(st) - len(keep)
        elif os.path.exists(PROVIDER_CACHE):
            try:
                os.remove(PROVIDER_CACHE)
                res['providers'] = 1
            except OSError:
                pass
    return res


# ---------------- doctor ----------------
DEP_MODULES = [('httpx', 'httpx'), ('bs4', 'beautifulsoup4'), ('trafilatura', 'trafilatura'),
               ('markdownify', 'markdownify'), ('curl_cffi', 'curl_cffi'), ('pypdf', 'pypdf'),
               ('ddgs', 'ddgs')]
LIVE_QUERY = 'python programming language'


def doctor(live=False):
    """Ortam raporu (ag kullanmaz; live=True ise saglayicilari kucuk sorguyla dener)."""
    import importlib.util
    from importlib import metadata
    info = {'version': VERSION, 'python': sys.version.split()[0], 'deps': {}, 'providers': {},
            'api_order': _api_order(), 'searxng': bool(os.environ.get('SEARXNG_URL')),
            'allow_private': _allow_private_flag(None)}
    for mod, dist in DEP_MODULES:
        e = {'installed': False, 'version': None}
        try:
            e['installed'] = importlib.util.find_spec(mod) is not None
        except Exception:
            pass
        if e['installed']:
            try:
                e['version'] = metadata.version(dist)
            except Exception:
                pass
        info['deps'][mod] = e
    state = _provider_state()
    now = time.time()
    for name in API_ORDER:
        env = next((x for x in API_ENV[name] if os.environ.get(x)), None)
        p = {'key': bool(env), 'env': env, 'cooldown_s': None, 'cooldown_reason': None,
             'fails': 0, 'last_ok_age_s': None, 'last_error': None}
        ent = state.get(name)
        if isinstance(ent, dict):
            if ent.get('until', 0) > now:
                p['cooldown_s'] = int(ent['until'] - now)
                p['cooldown_reason'] = ent.get('reason')
            p['fails'] = int(ent.get('fails') or 0)
            if ent.get('last_ok_at'):
                p['last_ok_age_s'] = int(now - ent['last_ok_at'])
            if ent.get('last_error'):
                p['last_error'] = ent.get('last_error')
        info['providers'][name] = p
    info['cache'] = cache_stats()
    if live:
        for name in API_ORDER:
            p = info['providers'][name]
            if not p['key']:
                p['live'] = 'no key'
                continue
            t0 = time.time()
            try:
                r = API_SEARCH[name](LIVE_QUERY, 2)
                p['live'] = {'ok': bool(r), 'results': len(r or []),
                             'ms': int((time.time() - t0) * 1000)}
            except Exception as e:
                p['live'] = {'ok': False, 'error': _short_err(e),
                             'ms': int((time.time() - t0) * 1000)}
    return info


def _print_doctor(d):
    print(f"web.py {d['version']} | Python {d['python']}")
    print('Bagimliliklar:')
    for mod, e in d['deps'].items():
        ver = e.get('version') or ''
        print(f"  {mod:12s} {'OK ' if e['installed'] else 'YOK'} {ver}".rstrip())
    print(f"Saglayici sirasi: {','.join(d.get('api_order') or [])}"
          + (f" | SEARXNG_URL var" if d.get('searxng') else ''))
    print('Saglayicilar:')
    for name, p in d['providers'].items():
        line = f"  {name:10s} " + (f"key: {p['env']}" if p['key'] else 'key yok')
        if p.get('cooldown_s'):
            line += f" | cooldown {p['cooldown_s']}sn ({p['cooldown_reason']})"
        if p.get('fails'):
            line += f" | fails={p['fails']} son hata: {(p.get('last_error') or '')[:60]}"
        lv = p.get('live')
        if isinstance(lv, dict):
            if lv.get('ok'):
                line += f" | canli: OK {lv.get('results')} sonuc {lv.get('ms')}ms"
            else:
                line += f" | canli: HATA {lv.get('error')}"
        elif lv:
            line += f" | canli: {lv}"
        print(line)
    print('Cache:')
    for name, s in d['cache'].items():
        print(f"  {name:6s} {s['files']} dosya, {s['bytes'] / 1024:.1f} KB, taze={s['fresh']}, "
              f"expired={s['expired']}, bos={s['empty']}")


# ---------------- CLI ----------------
def _print_results(results, a):
    cap = a.max_chars if a.max_chars and a.max_chars > 0 else None
    for n_, r in enumerate(results):
        inf = r.get('info') or {}
        head = (f"# {r.get('title', '')}\nURL: {r['url']} | engine: {r.get('engine', '')} "
                f"| status: {inf.get('status', '')}")
        if r.get('cached'):
            head += ' | cached'
        if r.get('revalidated'):
            head += ' | revalidated'
        if r.get('stale'):
            head += ' | STALE'
        print(head)
        print()
        print((r.get('text') or '')[:cap])
        if r.get('stale'):
            print('\n[bilgi] Guncel icerik getirilemedi; bayat cache kullanildi.')
        if inf.get('needs_browser'):
            print('\n[bilgi] Yerel HTTP/API ile acilamadi (JS/engel). Browser-use icin: browser_use.py render URL')
        if inf.get('challenge'):
            print('\n[bilgi] Challenge/guvenlik dogrulamasi tespit edildi; icerik guvenilir olmayabilir.')
        if inf.get('not_found'):
            print('\n[bilgi] Sayfa bulunamadi (404/410); browser denemeyin.')
        if inf.get('selector_found') is False:
            print('\n[bilgi] CSS selector eslesmedi; tam sayfa metni donduruldu.')
        if inf.get('remote_skipped'):
            print(f"\n[bilgi] Uzak API atlandi ({inf['remote_skipped']} modu).")
        if inf.get('size_capped'):
            print(f"\n[bilgi] Yanit boyut siniri ({MAX_BYTES // 1024} KB); ilk kisim kullanildi.")
        if inf.get('unsupported'):
            print(f"\n[bilgi] Desteklenmeyen icerik turu: {inf['unsupported']}")
        if inf.get('error'):
            print(f"\n[hata] {inf['error']}")
        if r.get('truncated'):
            print(f"\n[bilgi] Metin kirpildi: {a.max_chars}/{r.get('chars')} karakter (--max-chars 0 = sinirsiz)")
        if a.links and r.get('links'):
            total = len(r['links'])
            lim = a.links_limit if a.links_limit and a.links_limit > 0 else total
            print(f"\n## Linkler ({total}, gosterilen {min(lim, total)}):")
            for x in r['links'][:lim]:
                print(f"  {x['text'][:50]:50s} -> {x['url']}")
        if _DEBUG and r.get('attempts'):
            print('\n## Denemeler:')
            for at in r['attempts']:
                print('  ' + json.dumps(at, ensure_ascii=False))
        if len(results) > 1 and n_ < len(results) - 1:
            print('\n' + '=' * 70 + '\n')


def _exit_code(results):
    oks = sum(1 for r in results if _result_ok(r))
    if oks == len(results):
        return 0
    return 2 if oks == 0 else 3


def _nonneg_int(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f'tam sayi degil: {v}')
    if n < 0:
        raise argparse.ArgumentTypeError('negatif olamaz')
    return n


def build_parser():
    ap = argparse.ArgumentParser(prog='web', description=f'web.py {VERSION} - arama + tarayicisiz sayfa cekme')
    sub = ap.add_subparsers(dest='cmd', required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--debug', action='store_true',
                        help='asama/saglayici denemelerini stderr\'e yaz')

    s = sub.add_parser('search', parents=[common], help='web aramasi (JSON listesi)')
    s.add_argument('query')
    s.add_argument('-n', type=int, default=8, help='sonuc sayisi (varsayilan 8; maks 50)')
    s.add_argument('--engine', default='auto', choices=SEARCH_ENGINES,
                   help='auto | all | API saglayicilari | ddgs | searxng | ddg-http | bing')
    s.add_argument('--time', dest='time_range', choices=sorted(TIME_MAP),
                   help='zaman filtresi (day/week/month/year)')
    s.add_argument('--site', help='site:domain filtresi (operatore desteklemeyen saglayicida istemci filtresi)')
    s.add_argument('--country', help='ulke kodu (orn. tr, us)')
    s.add_argument('--lang', help='dil kodu (orn. tr, en)')
    s.add_argument('--deadline', type=float, default=DEFAULT_SEARCH_DEADLINE,
                   help=f'toplam sure siniri sn (varsayilan {DEFAULT_SEARCH_DEADLINE:.0f}; 0 = sinirsiz)')
    s.add_argument('--json', action='store_true', help='cikti zaten JSON; uyumluluk icin kabul edilir')

    f = sub.add_parser('fetch', parents=[common], help='sayfa cek (httpx -> curl_cffi -> uzak API)')
    f.add_argument('urls', nargs='+')
    f.add_argument('--selector', help='sadece bu CSS ogesinin metni')
    f.add_argument('--no-remote', dest='remote', action='store_false',
                   help='uzak API cikarimini (Firecrawl/Tavily/Exa) kapat')
    f.add_argument('--raw', action='store_true', help='bs4 ham metin (trafilatura/markdown yerine)')
    f.add_argument('--links', action='store_true',
                   help='sayfa linklerini cikar (JSON: tamami; metin: --links-limit)')
    f.add_argument('--links-limit', type=int, default=DEFAULT_LINKS_LIMIT,
                   help=f'metin ciktisinda gosterilecek link sayisi (varsayilan {DEFAULT_LINKS_LIMIT})')
    f.add_argument('--no-cache', action='store_true')
    f.add_argument('--max-chars', type=_nonneg_int, default=DEFAULT_MAX_CHARS,
                   help=f'metin siniri (varsayilan {DEFAULT_MAX_CHARS}; 0 = sinirsiz)')
    f.add_argument('--workers', type=int, default=MAX_WORKERS,
                   help=f'toplu cekimde paralel isci sayisi (varsayilan {MAX_WORKERS}; 1 = sirali; maks {MAX_WORKERS_CAP})')
    f.add_argument('--deadline', type=float, default=DEFAULT_FETCH_DEADLINE,
                   help=f'URL basina toplam sure siniri sn (varsayilan {DEFAULT_FETCH_DEADLINE:.0f}; 0 = sinirsiz)')
    f.add_argument('--async', dest='async_mode', action='store_true',
                   help='httpx.AsyncClient + asyncio ile toplu cekim')
    f.add_argument('--robots', action='store_true',
                   help='robots.txt kurallarina uy (reddedilen URL atlanir)')
    f.add_argument('--allow-private', action='store_true',
                   help='localhost/ozel IP adreslerine izin ver (SSRF korumasi kapali)')
    f.add_argument('--json', action='store_true')
    f.add_argument('-o', '--output', help='JSON sonucu dosyaya yaz')

    rn = sub.add_parser('render', help='browser_use.py render komutuna devreder')
    rn.add_argument('rest', nargs=argparse.REMAINDER)

    d = sub.add_parser('doctor', parents=[common], help='ortam, bagimlilik, saglayici ve cache durumu')
    d.add_argument('--json', action='store_true')
    d.add_argument('--live', action='store_true',
                   help='anahtari olan saglayicilari kucuk bir sorguyla dene (kucuk kredi harcar)')

    c = sub.add_parser('cache', parents=[common], help='cache istatistikleri / temizleme')
    cs = c.add_subparsers(dest='cache_cmd', required=True)
    cst = cs.add_parser('stats', help='cache istatistikleri')
    cst.add_argument('--json', action='store_true')
    ccl = cs.add_parser('clear', help='cache temizle')
    ccl.add_argument('which', nargs='?', default='all',
                     choices=['all', 'search', 'fetch', 'browse', 'providers'])
    ccl.add_argument('--expired', action='store_true', help='sadece suresi dolmuslari sil')
    ccl.add_argument('--json', action='store_true')
    return ap


def main(argv=None):
    global _DEBUG
    ap = build_parser()
    a = ap.parse_args(argv)
    _DEBUG = bool(getattr(a, 'debug', False))

    if a.cmd == 'search':
        res = search(a.query, a.n, a.engine, time_range=a.time_range, site=a.site,
                     country=a.country, lang=a.lang, deadline=a.deadline)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        if not res:
            print('web.py: sonuc yok. --debug ile saglayici denemelerini gorebilirsin.', file=sys.stderr)
            sys.exit(2)
        return

    if a.cmd == 'render':
        import subprocess
        bu = os.path.join(HERE, 'browser_use.py')
        if not os.path.exists(bu):
            print(f'browser_use.py bulunamadi: {bu}', file=sys.stderr)
            sys.exit(2)
        argv2 = [sys.executable, bu, 'render', *(a.rest or [])]
        _debug('render -> ' + ' '.join(argv2))
        sys.exit(subprocess.run(argv2).returncode)

    if a.cmd == 'doctor':
        d = doctor(live=a.live)
        if a.json:
            print(json.dumps(d, ensure_ascii=False, indent=1))
        else:
            _print_doctor(d)
        return

    if a.cmd == 'cache':
        if a.cache_cmd == 'stats':
            st = cache_stats()
            if a.json:
                print(json.dumps(st, ensure_ascii=False, indent=1))
            else:
                for name, s_ in st.items():
                    print(f"{name:6s} {s_['files']} dosya, {s_['bytes'] / 1024:.1f} KB, "
                          f"taze={s_['fresh']}, expired={s_['expired']}, bos={s_['empty']}")
        else:
            r = cache_clear(a.which, expired_only=a.expired)
            if a.json:
                print(json.dumps(r, ensure_ascii=False))
            else:
                print('silindi: ' + ', '.join(f'{k}={v}' for k, v in r.items()))
        return

    kw = dict(max_chars=a.max_chars, selector=a.selector, raw=a.raw,
              remote=a.remote, links=a.links, use_cache=not a.no_cache,
              workers=a.workers, deadline=a.deadline)
    if a.robots:
        kw['robots'] = True
    if a.allow_private:
        kw['allow_private'] = True
    if a.async_mode:
        results = run_batch_async(a.urls, **kw)
    else:
        results = run_batch(a.urls, **kw)
    out = results[0] if len(results) == 1 else results
    if a.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        _print_results(results, a)
    if a.output:
        try:
            with open(a.output, 'w', encoding='utf-8') as fh:
                json.dump(out, fh, ensure_ascii=False, indent=1)
        except OSError as e:
            print(f'web.py: {a.output} yazilamadi: {e}', file=sys.stderr)
            sys.exit(4)
        print('\n[kaydedildi]', a.output, file=sys.stderr)
    code = _exit_code(results)
    if code:
        n_ok = sum(1 for r in results if _result_ok(r))
        print(f'web.py: {len(results) - n_ok}/{len(results)} URL basarisiz (exit {code})', file=sys.stderr)
        sys.exit(code)


if __name__ == '__main__':
    main()
