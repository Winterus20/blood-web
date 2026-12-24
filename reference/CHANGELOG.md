# web.py / browser_use.py surum gecmisi

## v11 — P0+P1+P2 iyilestirmeleri (23 Ara 2026)
### P0 — hata duzeltmeleri
- **`--selector` duzeltmesi:** root secimi temizlikten once yapilir; `header/nav/footer/form` gibi ogeler artik secilebilir.
  Eslesmeyen selector sessizce yutulmaz: `info.selector_found=false` + metin ciktisinda uyari. Bulunan selector'in kisa metni gecerli sayilir.
- **Kisa gecerli sayfalar:** `tiny` kurali HTML boyutu/oraniyla birlesir (`_is_tiny_text`); `example.com` gibi sayfalar basarili olur,
  buyuk HTML + az metin (JS kabugu) tiny kalir.
- **Kesin hatalar:** 400/404/410 -> `info.definitive` (+`not_found`); curl_cffi/remote atlanir, `needs_browser` konmaz; attempt nedeni `status 404`.
- **Challenge yanlis pozitifi:** kelime taramasi yalniz kucuk HTML/kisa metinde veya 401/403/429/503'te; Cloudflare izleri (`cf-chl`, `cf-turnstile`) kucuk HTML'de kontrol edilir.
- **`n` clamp:** `search()` n'i 1..50 araligina sabitler; `_pack` n<=0 icin None (eskiden `-n 0` 1 sonuc donduruyordu).
- **Import guvenligi:** `sys.stdout.reconfigure` yalnizca varsa cagrilir (redirect_stdout/StringIO altinda import kirilmiyor).
- **`render` devri:** `web.py render ...` artik `browser_use.py render`'a gercekten devreder ve exit code'u aynen doner.
- **UA guncellendi** (Chrome/155); `curl_cffi` yolu da `charset_normalizer` tabanli decode fallback'i kullanir.
- **Negatif `--max-chars`** argparse'ta reddedilir; `-o` yazma hatasi ayri exit code 4.

### P1 — dayaniklilik, maliyet, parametreler
- **Devre kesici v2:** kademeli backoff 60->300->900->1800 sn; `Retry-After` (saniye/HTTP tarihi) uygulanir; 401/402/403 ve
  `INSUFFICIENT_FUNDS/credits` kalici hatalarinda 6 saat cooldown. `providers.json`'da `fails, last_ok_at, last_error, last_error_at`.
  Acik `--engine` secimi de cooldown'a uyar; remote saglayicilar (Firecrawl/Tavily/Exa) ayni kesiciyi kullanir.
- **Remote atlama:** `--selector` veya `--raw` verilirse uzak API atlanir (`info.remote_skipped`); remote denemeleri ayrinti `attempts`'e yazilir.
- **HTTP katmani:** paylasilan `httpx.Client` (TLS/connection pool, `HTTPTransport(retries=2)`), streaming + `MAX_BYTES` (`WEBPY_MAX_MB`, varsayilan 5 MB),
  icerik turu yonlendirmesi (JSON pretty / duz metin / XML / ikili unsupported), `final_url`, `content_type`, `etag`, `last_modified`, `size_capped`.
- **Dogrulama + dedupe:** `_validate` tirnakli ifade + terimlerin ~1/3 kapsama orani (Turkce karakter katlama); unvalidated fallback `validated:false`.
  `_pack` URL dedupe (utm_* temizleme); `run_batch` ayni URL'leri tek istekte ceker; `--workers` ust siniri 16.
- **Saglayici parametreleri:** Brave `count<=20`, `extra_snippets`, `freshness`, `country`, `search_lang`; Serper `gl/hl/tbs/num<=100`;
  Exa `highlights` (+`text` fallback), `startPublishedDate`; Tavily `time_range`, `country`, `include_published_date`, `max_results<=20`;
  Firecrawl `tbs`, `categories` (env), `limit<=50`; Linkup/Querit clamp.
- **Metadata:** `trafilatura.extract_with_metadata` -> ust seviye `meta` (`title, author, published_date, sitename, language, categories, tags, image`).
- **Cache v2:** fetch cache gzip (`.json.gz`, eski `.json` okunur), anahtara `VERSION`, `WEBPY_CACHE_MAX_MB` kotasi, `allow_expired`,
  ETag/Last-Modified kosullu GET + 304 revalidation (`cached, revalidated`), ag/challenge hatasinda `stale:true` fallback (404 gibi kesin hatalar haric).
- **Timeout butcesi:** `--deadline` (search 60 sn, fetch URL basina 90 sn; 0 = sinirsiz), API timeout kalan sureye gore kisilir;
  `WEBPY_*_TIMEOUT` env'leri.

### P2 — yeni yetenekler
- **`--engine all`:** tum saglayicilar + RRF birlestirme + URL dedupe; `score`/`engines` alanlari.
- **`WEBPY_API_ORDER`:** API saglayici sirasi ortamdan yapilandirilir.
- **`ddgs`** opsiyonel kutuphanesi (kurulu: 9.16.1): auto + bing/brave/google backend fallback'leri; **SearXNG** JSON API (`SEARXNG_URL`).
- **Arama bayraklari:** `--time`, `--site`, `--country`, `--lang` (provider parametreleri + istemci site filtresi + cache anahtari).
- **`--async`:** `httpx.AsyncClient` + asyncio toplu cekim (ilk asama async, kalan asama thread).
- **Guvenlik:** `--robots` (opt-in robots.txt uyumu), varsayilan SSRF korumasi (localhost/ozel IP engeli; `--allow-private`/`WEBPY_ALLOW_PRIVATE`),
  scheme dogrulamasi.
- **Testler:** 40 -> 92 cevrimdisi test (tum yeni davranislar icin regresyon testleri).

## v10 — temizlik, gorunurluk, dayaniklilik (23 Ara 2026)
- **README** guncel duruma gore yeniden yazildi; eski v4-v8 changelog yigini bu dosyaya tasindi.
- **Kod tekrarlari kaldirildi:** `_build_local_result` (httpx + curl_cffi ortak sonuc kurucu), `_remote_result` /
  `_post_json` (Firecrawl/Tavily/Exa ortak kalip), `_pack` (7 API saglayicisi ortak sonuc bicimi).
- **Bos arama sonucu artik cache'lenmiyor**; eski bos `[]` kayitlari yok sayilir.
- **Saglayici devre kesici:** hata alan API saglayicisi 10 dk atlanir (`.cache/providers.json`); basarili cagrida kapanir.
- **`--debug`** (search/fetch/doctor/cache): saglayici ve asama denemeleri stderr'e yazilir.
- **`attempts` alani (fetch):** her sonucta hangi asamanin (httpx/curl_cffi/remote) neden gectigi gorunur.
- **Kirpma gorunur:** `chars`, `truncated`, metin ciktisinda uyari; `--max-chars 0` = sinirsiz.
  Cache anahtari `max_chars`'tan bagimsiz (tam metin saklanir); cache hit'te `cached: true`.
- **`--links-limit`** (metin ciktisi; JSON'da tamami). **`--workers`** (auto toplu cekimde ThreadPoolExecutor, varsayilan 4).
- **Cikis kodlari:** 0 / 2 (sonuc yok) / 3 (toplu kismi basari); JSON'da `ok` alani.
- **`doctor [--json] [--live]`** ve **`cache stats|clear [--expired]`** komutlari; 6 saatte bir otomatik budama.
- `search --engine` listesi `SEARCH_ENGINES`'ten uretilir; `ddg-http` secilebilir; `search --json` kabul edilir; `--no-render` kaldirildi.
- Atomik cache yazimi (tmp + `os.replace`), context manager'li okuma, isimli esik sabitleri (`TINY_CHARS`, `REMOTE_MIN_CHARS`...).
- **`test_web.py`:** 40 cevrimdisi birim testi.

## v9 — browser-use ayri script (23 Ara 2026)
- `web.py` yalnizca ARAMA + TARAYICISIZ FETCH; Playwright/yeniden acma kodlari `browser_use.py`'ye tasindi.
- `web.py render` -> `browser_use.py render`'a yonlendirir. `.cache/browse` browser_use.py'nin cache'i (1 saat).

## v8 — fetch cache + toplu cekim + --links
- Cache: `.cache/fetch/<md5>.json`, TTL 1 saat; `--no-cache` atlar.
- `fetch` `nargs='+'`: tek URL'de JSON obje, cokluda liste.
- `--links`: `<a href>` (metin+mutlak URL, dedupe) / remote'da markdown linkleri.

## v7 — Playwright yalnizca acik browser-use modunda
- fetch auto: httpx+trafilatura -> curl_cffi -> API (Firecrawl -> Tavily -> Exa; `--no-remote`) -> `needs_browser=True`.
- search auto: API zinciri -> HTTP DDG -> HTTP Bing; Playwright-DDG/Google yalnizca acik istekde.

## v6 — yerel + uzak cikarim + PDF
- trafilatura 2.4.0 ana metin; `--selector`/`--raw`'da bs4. PDF: pypdf.
- `--remote` API cikarimi (>800 karakter sarti). Reddit/W3C challenge=True.

## v5 — arama API saglayicilari
- brave -> serper -> exa -> tavily -> querit -> linkup -> firecrawl; her adim `_validate` ile dogrulanir.
- Ilk surum notu (v4): yerel httpx + bs4 + markdownify; DDG/Bing HTML; overlay kapatma; `--api`, `--scroll`, `--selector`.

## Test notlari (ozet)
- v8: `--links` 37 link 1,4 sn; cache hit 0,11 sn; 3 URL batch 2,98 sn.
- v10: 3 URL paralel batch 2,5 sn; cache hit 0,2 sn; 40 birim testi 0,6 sn.
