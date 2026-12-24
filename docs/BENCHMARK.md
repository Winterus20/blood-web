# Python web.py vs Blood port — yan yana kıyas (2026-12-24, aynı makine)

Ölçüm: `bloodweb` (native binary, release build) vs `/root/.freehand/tools/.venv/bin/python reference/web.py`.
Her iki taraf aynı ortam, aynı argümanlar, izole cache (`BLOODWEB_CACHE_DIR` / symlink'li `web.py` temp dizini).
Süreler duvar saati; fixture fetch'lerde 5, startup'da 7, gerçek ağda 2 koşunun medyanı.
Fixture'lar `harness/server.py` yerel ThreadingHTTPServer'ı; tüm fetch'ler `--no-cache --no-remote --max-chars 200 --json`.

## Performans

| İş | Python | Blood | Oran |
|---|---:|---:|---:|
| `doctor --json` (offline) | 108.7 ms | 1.2 ms | ~90x |
| `cache stats --json` | 72.9 ms | 1.5 ms | ~49x |
| `search --engine brave` (anahtar yok, startup+dispatch) | 79.5 ms | 1.0 ms | ~80x |
| fixture `/article` nonraw | 388.1 ms | 3.7 ms | ~105x |
| fixture `/article` raw | 263.4 ms | 2.9 ms | ~91x |
| fixture `/small` | 376.2 ms | 3.7 ms | ~102x |
| fixture `/links --links` | 361.3 ms | 2.9 ms | ~125x |
| fixture `/json` | 196.0 ms | 2.5 ms | ~78x |
| fixture `/pdf` | 251.1 ms | 3.2 ms | ~78x |
| fixture `/binary` | 189.7 ms | 1.9 ms | ~100x |
| fixture `/404` | 197.4 ms | 2.4 ms | ~82x |
| batch 4 fixture URL (`--workers 4`) | 429.6 ms | 5.8 ms | ~74x |
| gerçek ağ `example.com` | 433.6 ms | 27.4 ms | ~16x |
| gerçek ağ Wikipedia `--raw` (1 MB HTML) | 2089.4 ms | 1355.3 ms | ~1.5x |
| gerçek ağ Wikipedia nonraw | 3028.0 ms | 2045.2 ms | ~1.5x |
| gerçek ağ docs.python.org nonraw | 791.1 ms | 229.6 ms | ~3.4x |
| Brave canlı arama (soğuk, ağ) | 805.0 ms | 740.9 ms | ~1.1x |
| Brave arama (sıcak cache) | 77.8 ms | 1.21 ms | ~64x |

Kısa yerel işlerde fark büyük çünkü Python her komutta yorumlayıcı + httpx/bs4/trafilatura/lxml
import ediyor (~75-390 ms), Blood binary doğrudan çalışıyor (~1-4 ms). Uzun/ağ-baskın işlerde fark
ağ gecikmesine yaklaşıyor.

### Bellek (max RSS, `/usr/bin/time -f %M`)

| İş | Python | Blood |
|---|---:|---:|
| Wikipedia nonraw | 102,156 KB (~100 MB) | 69,740 KB (~68 MB) |
| fixture `/article` nonraw | 52,812 KB (~52 MB) | 5,632 KB (~5.5 MB) |

### Çıktı parity (aynı koşularda)

- Fixture fetch'lerin 8'i + batch: exit code ve normalize JSON **birebir** (yalnız `attempts[].ms` maskeli).
- Gerçek ağ: `example.com` title/meta/text/chars birebir; Wikipedia `--raw` 87,089 karakter birebir;
  Wikipedia nonraw 79,634 (Py) vs 87,360 (Blood), docs.python.org 17,122 vs 17,246 karakter.
- Brave arama: stdout 856 bayt **byte-equal**, cache dosyası 813 bayt **byte-equal** (aynı md5 adı).
- Diferansiyel harness: **40/40** vaka birebir.

## İşlev karşılaştırması

| Yetenek | Python | Blood | Durum |
|---|---|---|---|
| CLI komutları/flags/exit kodları | search/fetch/doctor/cache/render | aynı | eşdeğer (argparse hata metni farklı) |
| Arama sağlayıcıları | 7 API + ddgs + searxng + ddg-http + bing | 7 API + searxng + ddg-http + bing | **ddgs yok** (Blood'ta "not installed") |
| Arama: cache, RRF, breaker/backoff, site filtresi, deadline | var | var | birebir |
| Fetch zinciri | httpx → curl_cffi → Firecrawl/Tavily/Exa → stale → needs_browser | aynı aşama/etiketler | eşdeğer; cffi TLS taklidi yok |
| İçerik türleri | HTML/PDF/JSON/plain/XML/binary | aynı | birebir |
| Çıkarım | bs4 + markdownify + trafilatura | kendi HTML motoru + sezgisel readability | raw ve fixture'lar birebir; nonraw karmaşık sayfalarda yaklaşık |
| Selector / links / link limiti | var | var | birebir |
| Cache | gzip+legacy JSON, TTL, prune, quota, stats, clear | aynı dosya/anahtar formatı | birebir |
| Güvenlik | SSRF/DNS, robots.txt, allow-private | aynı + Python 3.12 robotparser semantiği | birebir |
| doctor | Python sürümü + pip paketleri | "blood" + Blood yetenekleri (`ddgs:false`) | runtime/deps farkı belgeli; sağlayıcı/cache alanları birebir |
| JSON | Python `json` | aynı dump/indent/sort, NaN/Inf, duplicate key | büyük (>64-bit) tam sayılar f64'e düşer |
| Batch paralellik | thread pool / asyncio | sıralı; `--async` `run_batch`'e delege | sonuç/order/cache aynı, duvar saati farkı |
| Test | 92 referans testi (0.55 s, bu ortamda 1 hata) | 445 test (6-10 s, hepsi geçiyor) + 40/40 harness | Blood kapsamı daha geniş |

## Notlar

- Ölçüm betiği: `/tmp/bench.py` (bu raporun üretildiği geçici betik; harness fixture sunucusunu kullanır).
- `--workers 4` batch'te Blood sıralı çalışır; yerel fixture'lar çok hızlı olduğundan Blood yine de
  Python'dan ~74x hızlı. Yavaş/uzak sunucularda Python'un 4 paralel işçisi avantaj sağlayabilir.
- Soğuk Brave çağrıları hız sınırına (429) takılabilir; tabloda başarılı ilk çağrılar kullanıldı.
- RSS, `/usr/bin/time` ile tek koşuda ölçüldü; Linux sayfa önbelleği ve ağ koşulları değişebilir.
