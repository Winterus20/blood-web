# Konum: C:\Users\Yigit\.freehand\tools\  (v11 — iki script)

## 1) web.py — ARAMA + TARAYICISIZ FETCH (Playwright YOK)

    python web.py search "sorgu" [-n 8] [--engine auto|all|brave|serper|exa|tavily|querit|linkup|firecrawl|ddgs|searxng|ddg-http|bing]
                                [--time day|week|month|year] [--site DOMAIN] [--country CC] [--lang LL]
                                [--deadline N] [--json] [--debug]
    python web.py fetch URL [URL2 ...] [--json] [--links] [--links-limit N] [--no-cache]
                            [--selector CSS] [--raw] [--max-chars N] [--no-remote]
                            [--workers N] [--deadline N] [--async] [--robots] [--allow-private]
                            [-o FILE] [--debug]
    python web.py doctor [--json] [--live]
    python web.py cache stats [--json]
    python web.py cache clear [all|search|fetch|browse|providers] [--expired] [--json]
    python web.py render ...          # browser_use.py render'a devreder (exit code aynen doner)

### Arama (search)
- **auto zinciri:** `brave -> serper -> exa -> tavily -> querit -> linkup -> firecrawl -> ddgs (varsa) -> searxng (SEARXNG_URL varsa) -> HTTP DDG -> HTTP Bing`.
  Sira `WEBPY_API_ORDER` env'i ile degistirilebilir (orn. `serper,brave,exa,tavily`).
- **--engine all:** anahtari olan API saglayicilari + HTTP/ddgs/searxng fallback'lerini calistirir; dogrulanmis sonuclari
  **RRF (Reciprocal Rank Fusion)** ile birlestirir, URL dedupe yapar. Sonuclarda ek `score` ve `engines` alanlari olur.
- **Parametre zenginlestirme:** `--time` (Brave freshness, Serper/Firecrawl tbs, Tavily time_range, Exa startPublishedDate,
  ddgs timelimit, SearXNG time_range), `--country`/`--lang` (Brave, Serper; Tavily country), `--site` (sorguya `site:`
  eklenir + tum saglayicilarda istemci tarafi alan adi filtresi). Brave `extra_snippets` istenir (birlestirilmis snippet);
  Exa `highlights` (sorguya ozel pasajlar) + `text` fallback; Tavily `include_published_date`; Firecrawl `WEBPY_FIRECRAWL_CATEGORIES`
  env'i ile kategori filtresi. Sonuclara saglayici verirse `published_date` eklenir.
- **Dogrulama (`_validate`):** `site:` alan adi, tirnakli ifadeler ve sorgu terimlerinin ~1/3 kapsama orani kontrol edilir;
  Turkce karakterler katlanir (ı->i, ş->s, ğ->g...). Bot/alakasiz SERP elenir. Dogrulanmis sonuc yoksa ilk dogrulanmamis
  sonuc `validated: false` isaretiyle dondurulur.
- **Devre kesici:** Hata alan saglayici kademeli atlanir: 60 -> 300 -> 900 -> 1800 sn. `Retry-After` varsa ona uyulur;
  401/402/403 veya "insufficient funds/credits" gibi kalici hatalarda 6 saat. Basarida kapanir; `last_ok_at/last_error/fails`
  istatistikleri saklanir (`doctor`'da gorunur). `--engine <api>` acik secimde de cooldown'a uyulur.
- **Cache:** `.cache/search`, 6 saat, anahtar `(engine, n, q[, opsiyonlar])`. Bos sonuc ASLA cache'lenmez.
- **`--deadline N`:** toplam sure siniri (varsayilan 60 sn; 0 = sinirsiz). Saglayici basina API timeout'u kalan sureye gore kisilir.
- **Cikti:** JSON liste `[{title,url,snippet,engine[,published_date][,engines][,score][,validated:false]}]`.
  Sonuc yoksa cikis kodu 2 + stderr'de ipucu.
- **`ddgs`** opsiyonel kutuphanedir (`pip install ddgs`); `auto` basarisiz olursa bing/brave/google backend'lerini dener.
  Kurulu degilse sessizce atlanir.
- **SearXNG:** `SEARXNG_URL` (orn. `http://localhost:8888`) set edilirse JSON API fallback'i kullanilir; public instance'larda
  JSON formati sikca kapali oldugundan lokal kurulum onerilir.

### Fetch
- **Zincir:** httpx+trafilatura (streaming, en fazla `WEBPY_MAX_MB`, varsayilan 5 MB) -> curl_cffi (TLS taklidi) ->
  [uzak API: Firecrawl -> Tavily -> Exa (>800 kr)] -> `info.needs_browser=True`.
  - `--no-remote`: uzak API'yi kapatir. Playwright otomatik **CALISMAZ**; gerekiyorsa `browser_use.py render URL`.
  - **`--selector CSS`:** once root secilir, temizlik root icinde yapilir (header/nav/footer dahil calisir). Selector eslesmezse
    tam sayfa metnine dusulur ve `info.selector_found=false` doner. Selector verilince uzak API atlanir (`info.remote_skipped`).
  - **`--raw`:** trafilatura/markdown yerine bs4 ham metin (raw da uzak API'yi atlar).
  - **Icerik turu:** HTML disinda JSON (pretty print, `info.json=true`), plain text / CSV / XML duz metin; resim/video/zip gibi
    ikili turler `info.unsupported` ile erken durur (browser/remote denenmez).
  - **Kisa gecerli sayfalar:** `tiny` kurali HTML boyutuyla birlikte degerlendirilir; orn. `example.com` (156 kr) basarilidir.
    Buyuk HTML + az metin (JS kabugu) tiny sayilir. Bulunan selector'in kisa metni gecerli kabul edilir.
  - **Kesin hatalar:** 400/404/410 -> `info.definitive/not_found=true`, `needs_browser` konmaz; curl_cffi/remote atlanir (kredi harcanmaz).
  - **Challenge:** kelime taramasi yalnizca kucuk HTML/kisa metinde veya 401/403/429/503'te uygulanir; normal makalede "captcha"
    gecmesi `blocked` yapmaz. Cloudflare izleri (`cf-chl`, `cf-turnstile`) kucuk HTML'de kontrol edilir.
  - **Uzak API:** saglayicilar basarisiz olursa ayni devre kesiciyi/Retry-After'i kullanir; Firecrawl `onlyMainContent`, Tavily
    `format=markdown` + `extract_depth=advanced` (env ile degistirilebilir), Exa `text.maxCharacters=8000`. `selector/raw`
    verilirse uzak API atlanir.
  - **PDF:** pypdf (`%PDF` veya `.pdf` / content-type).
- **Meta veri:** Trafilatura 2.4 `extract_with_metadata` ile `meta` alani: `title, author, published_date, sitename, language,
  categories, tags, image` (bos olanlar yazilmaz). Uzak API'lerden gelenler de `meta`'ya eklenir.
- **HTTP bilgileri:** `info.final_url`, `info.content_type`, `info.etag`, `info.last_modified`, `info.size_capped`.
- **`attempts`:** her sonucta `[{engine, ok, ms, status?, chars?, reason?}]` — hangi asamanin neden gectigini gosterir
  (orn. `reason: "tiny (<350 chars)"`, `"blocked/challenge"`, `"status 404"`, `"short (<= 800 chars)"`, `"cooldown: ..."`).
- **Kirpma:** `--max-chars N` (varsayilan 20000; **0 = sinirsiz**; negatif reddedilir). JSON'da `chars` (tam uzunluk) ve
  `truncated`; metin ciktisinda uyari. Cache anahtari `max_chars`'tan bagimsiz (tam metin saklanir).
- **`--links`:** JSON'da tamami; metin ciktisinda `--links-limit` (varsayilan 80).
- **Cache:** `.cache/fetch`, TTL 1 saat, **gzip** (`.json.gz`; eski `.json` dosyalari okunmaya devam eder).
  Anahtar `(url, opts, VERSION)` — opsiyonlar: selector/raw/remote/links. Sadece basarili, bos olmayan, challenge/needs_browser
  olmayan ve stale olmayan sonuclar yazilir. **Boyut kotasi:** `WEBPY_CACHE_MAX_MB` (varsayilan 100 MB); asilinca en eski dosyalar
  silinir. Otomatik budama: 6 saatte bir, TTL'in 2 kati yasindan eski dosyalar.
- **ETag/Last-Modified + stale:** cache suresi dolunca httpx kosullu GET (`If-None-Match` / `If-Modified-Since`) gonderir;
  304 gelirse cache tazelenir (`cached:true, revalidated:true`). Guncel icerik getirilemezse (ag hatasi/challenge/blok; 404 gibi
  kesin hatalar haric) eski cache `stale:true` ile sunulur. Cache hit'te `cached:true`.
- **Toplu:** tek URL -> JSON obje; coklu URL -> liste. Ayni URL'ler tek istekle cekilir (dedupe) ve sonuc sirasi korunur.
  - Thread havuzu (`--workers`, varsayilan 4, maks 16; 1 = sirali).
  - **`--async`:** httpx.AsyncClient + asyncio (ilk asama async; zor sayfalar thread'de devam eder).
  - **`--deadline N`:** URL basina toplam sure siniri (varsayilan 90 sn; 0 = sinirsiz).
- **Guvenlik / nezaket:** `--robots` robots.txt'e uyar (opt-in; reddedilen URL atlanir). Varsayilan olarak localhost/ozel IP/link-local
  adresler engellenir (SSRF korumasi); `--allow-private` veya `WEBPY_ALLOW_PRIVATE=1` ile izin verilir. Desteklenmeyen URL
  semalari (`file:`, `javascript:`...) reddedilir. API anahtarlari yalniz ortam degiskeninden okunur, dosyaya yazilmaz.
- **Cikis kodlari:** `0` basarili | `2` hic sonuc yok | `3` toplu cekimde kismi basari | `4` `-o` dosyasi yazilamadi.
- **JSON semasi (fetch):** `url, title, text, engine, info, api, links, attempts, chars, truncated, ok`
  (+ `cached`/`revalidated`/`stale`, + varsa `meta`). `info`: `status, html_len, text_len, blocked, tiny, url`
  (+ `pdf`, `json`, `meta` kaynagi ust seviyeye tasinir, `needs_browser`, `not_found`, `definitive`, `remote`, `remote_skipped`,
  `selector_found`, `unsupported`, `size_capped`, `final_url`, `content_type`, `etag`, `last_modified`, `error`).

### Ortam degiskenleri
| Degisken | Varsayilan | Ne yapar |
|---|---|---|
| `WEBPY_API_ORDER` | brave,serper,exa,tavily,querit,linkup,firecrawl | Arama API sirasi (virgulle) |
| `SEARXNG_URL` | - | Lokal SearXNG JSON fallback adresi |
| `WEBPY_ALLOW_PRIVATE` | 0 | 1 ise ozel IP'lere izin (CLI `--allow-private` de ayni) |
| `WEBPY_MAX_MB` | 5 | Fetch yanit boyutu ust siniri (MB) |
| `WEBPY_CACHE_MAX_MB` | 100 | Fetch cache toplam kota (MB) |
| `WEBPY_HTTP_TIMEOUT` / `WEBPY_CFFI_TIMEOUT` / `WEBPY_API_TIMEOUT` / `WEBPY_REMOTE_TIMEOUT` | 20 / 25 / 12 / 45 sn | Asama timeout'lari |
| `WEBPY_FIRECRAWL_MAX_AGE_MS` | - | Firecrawl scrape `maxAge` (verilirse) |
| `WEBPY_FIRECRAWL_CATEGORIES` | - | Firecrawl arama kategorileri (orn. research,pdf) |
| `WEBPY_TAVILY_EXTRACT_DEPTH` | advanced | Tavily extract `extract_depth` (basic/advanced) |

### doctor
- Bagimliliklar (modul + surum, `ddgs` dahil), API anahtarlari, etkin saglayici sirasi, SEARXNG_URL durumu, cooldown/fails/last_error,
  cache istatistikleri (gzip + legacy). Ag kullanmaz.
- `--live`: anahtari olan API saglayicilarini kucuk bir sorguyla dener (kucuk kredi harcar; cache'e ve devre kesiciye yazmaz).

### cache
- `stats`: dosya sayisi, boyut, taze / expired / bos kayit sayisi (search + fetch + browse; `.json` + `.json.gz`).
- `clear`: `all|search|fetch|browse|providers`; `--expired` sadece suresi dolmuslari siler.
- Not: `.cache/search` `browser_use.py` ile ortaktir (ayni anahtar bicimi); `cache clear search` ikisini de temizler.

## 2) browser_use.py — BROWSER-USE (Playwright + sistem Chrome, ayri script)

    python browser_use.py render URL [URL2 ...] [--scroll] [--api] [--links] [--selector CSS] [--no-dismiss] [--no-cache] [--max-chars N] [--json] [-o FILE]
    python browser_use.py fetch  URL ...        (render ile ayni)
    python browser_use.py search "sorgu" [-n 8] [--engine ddg|google]
- JS render, cerez/ulke modali kapatma (otomatik), challenge bekleme, resim/font bloklama, `--scroll`, `--api` (JSON yakalama), `--links`.
- Batch'te tek Chrome; cache `.cache/browse` (1 saat). Playwright pasif: yalnizca bu script cagrilinca acilir.

## Testler
- `python -m unittest -v test_web.py` — **92 cevrimdisi birim testi** (~1,5 sn; ag yok).
- `python bench.py` — gercek ag testleri (web.py arama/fetch + browser_use.py render API vakalari).

## Bilinen sinirlar
- Reddit/Cloudflare challenge asilamiyor: `info.needs_browser` / `info.blocked` doner; zorlamayin. `--robots` ile reddedilen URL atlanir.
- YouTube headless ana akis gelmeyebilir (browser_use.py).
- Arama API'leri anahtar gerektirir; anahtar yoksa sirali olarak ddgs/SearXNG/DDG-HTML/Bing denenir. DDG-HTML 202/anomaly verebilir.
- Fetch edilen sayfa metni guvenilmez girdidir; LLM'e beslerken prompt-injection riskini unutmayin.
- Uzak API kredisi: `--no-remote` kapatir; 404/410 gibi kesin hatalarda ve `--selector`/`--raw` modunda remote atlanir.
- Fiyat/limit bilgileri 2026-12 itibariyla; saglayici degisikliklerinde `--debug` ve `doctor --live` ile dogrulayin.
