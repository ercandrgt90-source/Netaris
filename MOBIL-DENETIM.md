# Netaris Mobil — Faz 1 Teknik Denetim

Ölçüm tarihi: 2026-10-18. Bu belgedeki her sayı depoda ya da canlı
sitede ölçüldü; tahmin yok. Ölçülemeyen yerler açıkça "ölçülmedi"
diye işaretli.

---

## 1. Mevcut sistemin teknik denetimi

### 1.1 Yığın

| Katman | Teknoloji | Ölçülen |
|---|---|---|
| İçerik üretimi | Python 3.12 + Jinja2 (`site/insa.py`) | 2.063 `index.html` |
| Barındırma | Cloudflare Workers static assets | `site/wrangler.toml` |
| Dinamik uç | `site/worker.js` | 3.156 satır |
| Veritabanı | Cloudflare D1 | `oturum, begeni, senaryo, senaryo_oy, sayac, tel, nobet_izi, deneme, uye, yazi` |
| Otomasyon | GitHub Actions | `otomasyon.yml` (~10-50 dk), `bilanco.yml` (günlük) |
| Yerel araç zinciri | Node 24.18.1 / npm 11.16.0 | Expo derlenebilir |

### 1.2 İçerik envanteri

```
haber          1045
analiz          902
varlik           75
konu             15
olay              7
diğer (sabit)    19
---------------------
toplam         2063
```

### 1.3 Mevcut API — gerçekten ne var

`worker.js` tek bir önek altında çalışıyor: `/api/*`. Ölçülen uçlar:

**Kimlik ve hesap**
`kayit` · `giris` · `giris/google` · `giris/google/ayar` · `cikis`
`dogrula` · `ben` · `parola` · `profil` · `avatar` · `disari-aktar`

**Üye içeriği**
`yazi` (GET/POST/DELETE) · `begeni` · `begenilerim`
`senaryo` (GET/POST/DELETE) · `senaryo/{id}/oy` · `senaryo/acik`
`senaryo/hepsi` · `senaryo/one-cikan`

**Canlı ve ölçüm**
`tel` · `tel/durum` · `nobetci` · `goruntulenme` · `sayaclar`

**Yönetim**
`yonetim/ozet` · `yonetim/karar`

### 1.4 Canlı doğrulama

```
GET https://netaris.net/api/tel?limit=3      HTTP 200   19.798 B
GET https://netaris.net/api/tel/durum        HTTP 200
     öge_sayisi 78 · en_yeni 2026-10-18T14:05:08Z · besleme_sayisi 1
```

Canlı tel akışı **çalışıyor ve JSON dönüyor.** Mobil uygulamanın
"canlı yayın" bölümü için hazır bir uç var; yeniden yazmaya gerek yok.

Bir gözlem: `son_turlar` kayıtlarında FinancialJuice turları
dönüşümlü olarak `http: 429` veriyor (14:40 → 429, 14:30 → 200,
14:20 → 429). Yani tel akışı turların yaklaşık yarısında boş dönüyor.
Bu mobil işini engellemiyor ama ayrı bir kusur olarak kayda geçiyor.

### 1.5 EN ÖNEMLİ BULGU — içerik için makine okunur uç YOK

Haber, analiz, bilanço, makro ve varlık içeriğinin **tamamı yalnızca
HTML.** Makine okunur olarak var olan tek şey:

| Dosya | Boyut | İçerik |
|---|---|---|
| `/arama.json` | 563 KB | 1.276 kayıt: tür, başlık, özet, yol, kategori, kod, tarih |
| `/rss.xml` + 14 konu RSS | — | başlık + özet + bağlantı |
| `/statik/istatistik.json` | — | site geneli sayılar |
| `/tel-kurallari.json` | — | besleme kuralları |

`arama.json` bir içerik beslemesi sayılabilir ama mobil için yetersiz:
alan adları kısaltılmış (`b`, `o`, `y`), tarih **görüntü biçiminde**
(`"14 Ekim 2026"`, ISO değil), gövde yok, görsel yok, sayfalama yok,
bilanço oranları ve skor yok.

**Sonuç: yerel (native) bir uygulama bugün haber ve analiz
gösteremez.** Mobil işinin gerçek ilk adımı arayüz değil, veri
katmanıdır.

### 1.6 Oturum taşıyıcı — mobil için uyarlama gerekiyor

`site/worker.js:323`:

```
oturum=<jeton>; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=...
```

Oturum **HttpOnly çerez.** Veritabanında yalnızca SHA-256 özeti
tutuluyor (iyi tasarım). Ama yerel uygulamada HttpOnly çerez yönetimi
platforma bağlı ve kırılgan: iOS ve Android çerez depoları farklı
davranıyor, uygulama güncellemelerinde temizlenebiliyor.

Gereken **asgari** arka uç değişikliği: `oturumBul()` çerezin yanında
`Authorization: Bearer <jeton>` başlığını da kabul etsin; `giris`
yanıtı istemci istediğinde jetonu gövdede döndürsün. Mevcut web akışı
hiç değişmiyor, çerez olduğu gibi kalıyor.

### 1.7 CORS yok

`worker.js` içinde hiçbir `Access-Control-*` başlığı yok. Yerel
uygulama için sorun değil (yerel `fetch` tarayıcı CORS kurallarına
tabi değil). Ama uygulamanın web/PWA sürümü başka bir kökenden
çalışacaksa engel olur. Kayda geçiyor.

### 1.8 Tasarım sistemi var ve bilinçli kurulmuş

`site/statik/stil.css` — 332 KB, tamamı belirteç tabanlı:

```
--zemin  #f3f2ee     sıcak kâğıt zemin
--panel  #ffffff
--yazi   #17160f
--vurgu  #09726d     Netaris teal
--artis  #2f7a2e   --azalis #bb1f2e
--ust-zemin #15130d  koyu üst şerit
--r 14px   --kabuk 1320px   (yarıçap, tipo ölçeği, boşluk hepsi belirteç)
```

Bu doğrudan mobil tema belirteçlerine çevrilebilir.

### 1.9 LİSANS SINIRI — ana sayfa şartnamesiyle çatışıyor

Şartnamenin 5. bölümü ana sayfada şunları istiyor: *"BIST 100,
S&P 500, Nasdaq, DAX, altın, Brent petrol, USD/TRY ve Bitcoin"* —
son fiyat ve grafikle.

Bunların bir kısmını **yayımlama hakkımız yok.**

`haber_botu/kaynak/makro.py:129-158` bunu zaten belgeliyor ve ilgili
serileri bilinçli olarak yayından çekmiş:

| Seri | Lisans sahibi | Durum |
|---|---|---|
| BIST 100 | Borsa İstanbul | dağıtım lisansı YOK — hiç çekilmiyor |
| S&P 500, Dow Jones | S&P Dow Jones Indices LLC | yayından çekildi |
| Nasdaq Composite | Nasdaq, Inc. | yayından çekildi |
| VIX | Cboe Global Markets | yayından çekildi |
| DAX | Deutsche Börse | lisanslı — ölçülmedi, yayında fiyat yok |

Doğrulandı: `/varlik/bist100/` sayfası **hiçbir fiyat taşımıyor** —
yalnızca tanım, yapısal ilişkiler ve haber arşivi.

Yayımlanabilir olan: USD/TRY, EUR/TRY, EUR/USD (ECB), Brent, WTI
(EIA), FED politika faizi, ABD 2Y/10Y getirileri, DXY, BTC, ETH
(Binance/Kraken), TÜFE ve diğer makro seriler.

Şartnamenin kendi kuralı bu çatışmayı çözüyor: *"Sahte fiyatlar,
uydurma grafikler veya gerçekte çalışmayan canlı veriler üretme."*
Yani ana sayfa göstergeleri **lisansı bizde olan** kümeyle kurulacak;
endeksler için ya hiç fiyat gösterilmeyecek ya da TradingView
gömülüsü kullanılacak.

**TradingView şartları okundu (2026-10-20) — KARAR: uygulamada
TradingView gömülüsü YOK.**

`tradingview.com/policies/` iki maddesi belirleyici:

> **Madde 3:** "Except as otherwise expressly permitted by separate
> agreement, we do not permit commercial usage of any of our services
> or APIs." Aynı madde "creating products or services based on
> TradingView content" ifadesini de yasaklıyor.
>
> **Madde 4:** "The use of any TradingView products outside the
> TradingView website, without a proper attribution of TradingView,
> is not allowed... This extends to any tools (such as widgets)."
> Atıf "as was originally designed and intended" kalmalı; uymayan
> hesaplar **kalıcı olarak kapatılabiliyor.**

Metin yerli uygulamalardan hiç söz etmiyor — yani açıkça izin de
vermiyor, açıkça yasaklamıyor da. Belirleyici olan belirsizliğin
kendisi: Netaris üyelik taşıyan **ticari** bir yayın ve mağazada
dağıtılan bir uygulama, "ayrı anlaşma olmadan ticari kullanım" ile
"TradingView içeriğine dayalı ürün" tanımlarının ikisine de girmeye
aday. Ayrı anlaşma yok.

Bu, deponun fotoğraf lisanslarında verdiği kararın aynısı: ND
lisansları "kırpma türev sayılır mı" tartışmalı olduğu için hiç
alınmadı. *Tartışmalı olanı hiç almamak basit.*

**Sonuç:** Uygulamaya endeks grafiği KONMUYOR. Endeks fiyatı zaten
Borsa İstanbul dağıtım lisansı istiyor (bkz. 1.3) ve o lisans bizde
yok; iki yol da kapalı olduğu için uygulamada endeks fiyatı
gösterilmiyor. **Sitedeki gömülüler olduğu gibi kalıyor** — atıf
yerinde, `test_lisans_atfi.py` bunu zorluyor; madde 4'ü karşılayan
şey o atıf.

### 1.10 Diğer teknik riskler

| Risk | Ölçülen durum |
|---|---|
| Ücretsiz AI kotası | Bilanço sayfası üretimini kısıtlıyor; mobili etkilemiyor |
| `Clodflare token.txt` | Çalışma ağacında var, git'te **takip edilmiyor**, `.gitignore`'da — ama geçmişte duruyor (`06e1975`) |
| Üye verisi | Depo herkese açık; üye verisi asla işlenmeyecek |
| Bilanço sayfalarının 51'i | Onarılamayan eski biçim; kullanıcı kararıyla bırakıldı |

---

## 2. Önerilen teknoloji yığını ve gerekçesi

### Karar: **React Native + Expo**, veriyi **statik JSON beslemesinden** alacak

### 2.1 Neden Expo, neden Flutter değil

| Ölçüt | Expo (RN) | Flutter |
|---|---|---|
| Ekibin mevcut dili | JS zaten var (`worker.js` 3.156 satır, 14 istemci betiği) | Dart sıfırdan |
| Mevcut JS'in yeniden kullanımı | `ara.js` katlama tablosu, `oturum.js` akışı taşınabilir | taşınamaz |
| OTA güncelleme | Expo Updates — mağaza turu olmadan yayın | ek altyapı |
| Derleme makinesi | EAS Build bulutta; **Mac gerekmiyor** | iOS için Mac gerekir |
| Web hedefi | aynı koddan PWA çıkar | ayrı yol |

Belirleyici olan Mac maddesi: iOS derlemesi için EAS Build bulut
kuyruğu kullanılabiliyor, yerel Mac şartı kalkıyor.

### 2.2 Neden TWA/WebView sarmalayıcı değil

Önce bunu önermiştim; şartnamenin 3. bölümü bunu dışlıyor:
*"Uygulama, masaüstü web sitesinin sıkıştırılmış kopyası gibi
görünmemeli."* Ayrıca Google Play'in **Minimum Functionality**
politikası salt web sarmalayıcıları reddediyor. Yerel arayüz hem
şartnameye hem politikaya uyuyor.

### 2.3 Veri katmanı — yeni arka uç KURULMUYOR

Mimarinin özü şu: içerik **zaten** Python hattında üretiliyor. Aynı
hattın ikinci bir temsil daha basması gerekiyor — JSON.

```
haber_botu/  (veri toplama, değişmiyor)
      ↓
site/insa.py ─┬─→ HTML sayfalar        (2.063 — dokunulmuyor)
              ├─→ RSS, sitemap          (dokunulmuyor)
              ├─→ arama.json            (dokunulmuyor)
              └─→ /v1/*.json            ← YENİ, mobil beslemesi
      ↓
Cloudflare static assets + worker.js /api/*  (üye tarafı, neredeyse değişmiyor)
      ↓
Expo uygulaması
```

Bunun avantajları ölçülebilir:

* **Yeni sunucu yok, yeni çalışma zamanı maliyeti yok.** JSON dosyaları
  HTML ile aynı statik dağıtımdan servis ediliyor.
* **Tazelik otomatik.** İçerik hattı zaten 10-50 dakikada bir koşuyor;
  JSON aynı koşuda tazeleniyor.
* **Mevcut hiçbir şey bozulmuyor.** Yalnızca yeni dosya yazılıyor; tek
  bir HTML, tek bir URL değişmiyor.
* **Tek doğruluk kaynağı.** Oranlar `oranlar.py`'den geliyor; JSON
  yeniden hesaplamıyor. (Bu kural depoda pahalı öğrenildi: aynı şeyi
  iki yerde hesaplamak yayında yanlış sayı üretti.)

### 2.4 Dışlanan seçenek: ayrı bir REST arka ucu

Şartnamenin 13. kuralı: *"Mevcut backend'i incelemeden yeni bir
backend oluşturma."* İnceledim; gerek yok. İçerik statik ve günde
birkaç kez değişiyor — bir veritabanı sorgusuyla servis etmek ek
maliyet ve ek kusur yüzeyi, ek değer yok.

---

## 3. Ekran ve gezinme haritası

Alt gezinmede beş bölüm (şartname 4. bölüm):

```
┌─ Ana Sayfa
│    piyasa şeridi (lisanslı küme) · günün önemli gelişmesi
│    öne çıkan analiz · canlı tel akışı · takip edilenler
│    → Haber detayı · Analiz detayı · Tel arşivi
│
├─ Piyasalar
│    Döviz · Emtia · Tahvil getirileri · Kripto · Makro seriler
│    (Hisse endeksleri: lisans doğrulanana kadar fiyatsız)
│    → Varlık detayı (tanım · yapısal ilişkiler · haberler · analizler)
│
├─ Araştırma
│    süzgeçler: tür · şirket · sektör · tarih
│    A. Bilanço analizi   B. Makro   C. Teknik   D. İmzalı yorum
│    → Bilanço detayı (seviye tablosu · oranlar · sektör medyanı · AI yorumu)
│
├─ Senaryolar
│    açık senaryolar · oylama · kendi senaryom · sonuçlanmışlar
│    → Senaryo detayı · Yeni senaryo
│
└─ Profil
     favoriler · kaydedilenler · okuma geçmişi · senaryolarım
     bildirim tercihleri · hesap · gizlilik
```

İkincil erişim: üstteki arama her ekranda; ekonomik takvim Ana
Sayfa'daki "Yaklaşan veriler" kartından ve Piyasalar'dan.

---

## 4. API ↔ ekran eşleştirme tablosu

`YENİ` = bu planda `insa.py`'ye eklenecek statik JSON.
`VAR` = bugün çalışan uç.

| Ekran / bileşen | Uç | Durum |
|---|---|---|
| Ana sayfa piyasa şeridi | `/v1/piyasa.json` | YENİ |
| Günün önemli gelişmeleri | `/v1/one-cikan.json` | YENİ |
| Canlı tel akışı | `/api/tel?limit=` | **VAR** |
| Tel sağlık göstergesi | `/api/tel/durum` | **VAR** |
| Haber listesi | `/v1/haber/sayfa-{n}.json` | YENİ |
| Haber detayı | `/v1/haber/{slug}.json` | YENİ |
| Araştırma listesi + süzgeç | `/v1/analiz/sayfa-{n}.json` | YENİ |
| Analiz / bilanço detayı | `/v1/analiz/{slug}.json` | YENİ |
| Sektör medyanı kıyası | analiz JSON'u içinde | YENİ |
| Varlık dizini | `/v1/varlik.json` | YENİ |
| Varlık detayı | `/v1/varlik/{kod}.json` | YENİ |
| Ekonomik takvim | `/v1/takvim.json` | YENİ |
| Arama | `/v1/arama.json` (ISO tarihli, genişletilmiş) | YENİ |
| Site istatistikleri | `/statik/istatistik.json` | **VAR** |
| Kayıt | `POST /api/kayit` | **VAR** |
| Giriş (e-posta) | `POST /api/giris` | **VAR** + Bearer eki |
| Giriş (Google) | `POST /api/giris/google` | **VAR** + Bearer eki |
| Oturum bilgisi | `GET /api/ben` | **VAR** + Bearer eki |
| Çıkış | `POST /api/cikis` | **VAR** |
| Profil / parola / avatar | `POST /api/profil` vb. | **VAR** |
| Beğeni / favori | `POST /api/begeni`, `GET /api/begenilerim` | **VAR** |
| Senaryo listesi | `GET /api/senaryo`, `/api/senaryo/acik` | **VAR** |
| Senaryo oluştur / sil | `POST`/`DELETE /api/senaryo` | **VAR** |
| Senaryo oy | `POST /api/senaryo/{id}/oy` | **VAR** |
| Öne çıkan senaryo | `GET /api/senaryo/one-cikan` | **VAR** |
| Üye yazıları | `/api/yazi` | **VAR** |
| Veri dışa aktarma (KVKK) | `GET /api/disari-aktar` | **VAR** |
| Görüntülenme sayacı | `POST /api/goruntulenme` | **VAR** |
| Cihaz kaydı (bildirim) | `POST /api/cihaz` · `DELETE /api/cihaz` | **VAR** |
| Bildirim gönderimi | `haber_botu/bildirim_gonder.py` | **VAR**, anahtar bekliyor |
| AI araştırma sohbeti | — | **ENGELLİ**, aşağıya bakın |

### Engellenen iki özellik

**Bildirimler — arka uç artık VAR (2026-10-19), tek eksik anahtar.**

Bu paragraf daha önce "hiçbir arka uç parçası yok" diyordu; artık
doğru değil. Yapılanlar:

| Parça | Nerede |
|---|---|
| D1 `cihaz` tablosu | `site/worker.js` → `CIHAZ_SEMA` (worker kendi şemasını kuruyor; "adım yeşil" ile "göç koştu" aynı şey değil) |
| Cihaz kaydı / silme | `cihazKaydet`, `cihazSil` — **oturum kapısından ÖNCE** yönlendiriliyor |
| Gönderim hattı | `haber_botu/bildirim_gonder.py` (Expo Push) |
| Tetikleyici | Bilanço ve senaryo hattına bağlı; `sayfasi_var()` sayfası olmayan olayı **göndermiyor** |

Şartnamenin kuralı korunuyor: *"Gerçek bir olay veya doğrulanmış
tetikleyici olmadan bildirim gönderme."* Ölçüldü: 20 olayın 8'i
sayfası olmayan içeriğe işaret ediyordu ve o 8'i elendi.

**Kalan tek şey bir anahtar ve bir bayrak:** iş akışında
`BILDIRIM_ETKIN: "1"` tanımlanması (kapalıyken hat D1'e hiç
dokunmuyor). FCM/APNs kimlik bilgileri GitHub Secrets ya da
`wrangler secret put` ile konacak — **asla depoya ya da sohbete
yazılmayacak.** Uygulama içi izin akışı mağaza derlemesiyle açılıyor.

**AI araştırma deneyimi.** Mevcut AI yalnızca üretim hattında, yorum
yazmak için kullanılıyor; etkileşimli bir uç yok. Dahası bugünkü
ücretsiz sağlayıcı ölçülen oranda sayı uyduruyor (25 denemenin 24'ü
"girdide olmayan sayı" diye reddedildi), yani kullanıcıya doğrudan
açılamaz. Sohbet arayüzü **sahte cevapla doldurulmayacak**; ya ödemeli
sağlayıcı kararı verilir ya da özellik Faz 4'e kalır.

---

## 5. Önceliklendirilmiş geliştirme planı

| Faz | İş | Mevcut yapıya dokunuyor mu |
|---|---|---|
| **1** | Teknik denetim (bu belge) | hayır |
| **2a** | `/v1/*.json` beslemesi `insa.py` içinde + koruma sınaması | **sadece yeni dosya** |
| **2b** | Tema belirteçlerini `stil.css`'ten çıkarıp paylaşılan JSON'a | hayır |
| **3a** | Expo iskeleti, gezinme, tasarım sistemi | hayır |
| **3b** | Ana Sayfa + Haber + Araştırma, gerçek veriyle | hayır |
| **3c** | Bearer oturum desteği (`worker.js`, çerez korunarak) | **geriye dönük uyumlu ek** |
| **3d** | Giriş, profil, favoriler | hayır |
| **4a** | Piyasalar ekranı (lisanslı küme) | hayır |
| **4b** | Senaryolar + oylama | hayır |
| **4c** | Ekonomik takvim | hayır |
| **4d** | Bildirimler (D1 `cihaz` tablosu + FCM) | **yeni tablo** |
| **5** | Erişilebilirlik, performans, mağaza hazırlığı | hayır |

### Google Play — bireysel hesap (kullanıcı kararı, 2026-10-18)

| Madde | Durum |
|---|---|
| Play geliştirici hesabı | 25 USD, bir kez |
| **12 test kullanıcısı × 14 gün** | Bireysel hesaplar için **zorunlu** — kapalı test şartı |
| Uygulama imzalama | Play App Signing, ücretsiz |
| EAS Build | ücretsiz kademe var; öncelikli kuyruk ücretli |
| Veri güvenliği formu | üyelik + sayaç + bildirim verisi bildirilecek |
| Haber uygulaması politikası | kaynak ve yazar görünürlüğü zaten korunuyor |
| AI içerik bildirimi | otomatik analizler açıkça etiketli olacak |
| Apple App Store | 99 USD/yıl — **iOS yayını ayrı karar** |

Takvimdeki gerçek darboğaz 12 test kullanıcısı × 14 gün: teknik iş
bitse bile Play yayını en az iki hafta sonra mümkün.

### Tasarım kimliği — ölçüm kararı değiştirdi

İlk bakışta şartnamenin koyu lacivert + elektrik mavisi paletini
(`#0A0E14`, `#2563EB`) uyarlamayı önerecektim. Ölçüm başka bir şey
gösterdi: **sitenin zaten tam bir koyu teması var** ve bilinçli
kurulmuş.

`stil.css` dört ayrı blokta tema tanımlıyor — taban `:root`,
`@media (prefers-color-scheme: dark)` içindeki
`:root:not([data-tema="light"])`, `:root[data-tema="dark"]` ve
`:root[data-tema="light"]`. Çıkarılan palet:

| Jeton | Açık | Koyu |
|---|---|---|
| `--zemin` | `#f3f2ee` | `#14130f` |
| `--panel` | `#ffffff` | `#1e1c17` |
| `--yazi` | `#17160f` | `#f3f1ea` |
| `--vurgu` | `#09726d` | `#2dd4bf` |
| `--artis` | `#2f7a2e` | `#5fc45c` |
| `--azalis` | `#bb1f2e` | `#fa6b73` |

Koyu tema sıcak bir siyaha ve parlak teal vurguya dayanıyor;
artış/azalış renkleri koyu zeminde erişilebilirlik için ayrıca
parlatılmış. Yani uygulama için yeni bir palet **uydurmaya gerek
yok** — karar verilmiş ve yayında sınanmış.

**Uygulanan çözüm:** renkler uygulamaya gömülmedi. `tema_belirtec.py`
`stil.css`i ayrıştırıp `/v1/tema.json` yazıyor; uygulama onu okuyor.
İlk açılış için `mobil/src/tema-yedek.ts` **üretiliyor** (elle
yazılmıyor) ve `test_tema_belirtec.py` dosyanın CSS ile bire bir aynı
olduğunu sınıyor. Böylece palet tek yerde duruyor; ayrışırsa sınama
kırmızıya dönüyor.

Şartnamenin paleti istenirse `stil.css` üzerinden değiştirilir ve
uygulamaya kendiliğinden geçer.

---

---

## Faz 2 ve 3a — yapılan iş (2026-10-18)

### Yazılan dosyalar

| Dosya | İş |
|---|---|
| `site/mobil_besleme.py` | `/v1/*.json` beslemesini kuran saf modül |
| `site/test_mobil_besleme.py` | 63 sınama; 10 mutasyon yakalandı |
| `site/tema_belirtec.py` | `stil.css` → tema belirteçleri |
| `site/test_tema_belirtec.py` | 57 sınama, yedek paletin ayrışmasını da yakalıyor |
| `site/tema_yedek_yaz.py` | Yedek paleti yeniden üretir |
| `site/insa.py` | Besleme hatta bağlandı (+ öne çıkan seçimi tek değişkene) |
| `mobil/` | Expo SDK 58 · RN 0.88 · React 19.3 · TypeScript 6 |
| `mobil/sozlesme-sinamasi.mjs` | Besleme ↔ uygulama alan sözleşmesi |

### Ölçülen sonuç

```
mobil beslemesi: 1360 dosya (/v1/)
  haber   1069 kayıt · 45 sayfa
  analiz   233 kayıt · 10 sayfa
  piyasa    10 kalem · lisanssız kaçak YOK
  boyut    7,9 MB
site sınamaları: 72/72 yeşil
Android paketi: 1.155 modül · 2,6 MB Hermes bytecode
TypeScript: hata yok
```

Mevcut yapıya etkisi: **tek bir HTML, tek bir URL değişmedi.**
Besleme yalnızca yeni dosya yazıyor ve site haritasına girmiyor.

### Bu turda bulunan ve düzeltilen kusurlar

1. **Besleme boş slug'lı analizi listeye alıyordu.** `Analiz.yol`
   slug'dan türetiliyor, yani slug boşken yol boş değil — `/analiz//`
   oluyor. Yalnızca yolu denetlemek bu kaydı geçiriyordu: kart
   listede görünür, detay dosyası yazılmaz, okur 404 görür. Kendi
   sınamam yakaladı.
2. **Gerçek veri sınaması atıldı.** 120 haberden 0 kayıt üretti ve
   `if _kayitlar:` yüzünden bölümün tamamı sessizce atlandı — sınama
   yeşil yazıyordu. Sebep: `yol` alanı `gundem.json`da yok, inşa
   anında atanıyor. Artık **sıfır kayıt bir başarısızlık.**
3. **CSS ayrıştırıcısı `@media print` paletini sitenin paleti sandı.**
   İlk çıktı `--zemin #fff`, `--yazi #000` verdi. İki sebep: 610
   yorumun 17'sinde süslü parantez var, ve `:root` dosyada sekiz
   yerde geçiyor — biri baskı, biri koyu tema medya sorgusu içinde.
   Ayrıştırıcı artık yorumları soyuyor ve at-kural bağlamını takip
   ediyor; `print`, `prefers-contrast`, `forced-colors` dışlanıyor.
4. **Üretilen TypeScript derlenmedi.** CSS'te yazı tipi yığını birden
   çok satıra yayılmış, yani jeton değeri gerçek satır sonu
   taşıyordu (TS1002). Ayrıştırıcı artık boşluk dizilerini tek
   boşluğa indiriyor.
5. **`react` 19.3.0 ile `react-dom` 19.3.1 çakışıyordu** ve
   `react-native-webview` kurulumunu engelliyordu. `react-dom`
   şablonun seçtiği sürüme sabitlendi.

Bir de yanlış teşhis kayda geçiyor: `ticari` alanını dizge sanıp
"gerçek bir kusur" dedim. `repr()` ile okuduğum için `True` bool'u
dizge gibi göründü. Alan sağlam — JSON'da gerçek `true`/`false`.

### O gün (2026-10-18) henüz yapılmayanlar

> **Tarihsel kayıt — güncel liste değil.** Bugünkü durum belgenin
> sonundaki *Henüz yapılmayanlar* bölümünde. Bu satırlar olduğu gibi
> duruyor çünkü günlüğü geriye dönük düzeltmek, işin nasıl ilerlediğini
> silmek olurdu. Aşağıdaki yedi maddenin **yedisi de** o tarihten sonra
> yapıldı.

* ~~Bearer oturum desteği (`worker.js`)~~ — yapıldı
* ~~Uygulama içi giriş, favoriler, senaryo yazma~~ — yapıldı
* ~~Ekonomik takvim beslemesi ve ekranı~~ — yapıldı (`app/takvim.tsx`)
* ~~Bildirimler — arka uç gerekiyor~~ — arka uç yapıldı; anahtar ve
  bayrak bekliyor
* ~~Varlık detay beslemesi (`/v1/varlik/*`)~~ — yapıldı; üretimde 75
  varlık detayı 200 dönüyor (2026-10-20 ölçümü)
* ~~Marka ikon seti (şu an Expo şablon ikonları duruyor)~~ — yapıldı;
  ikonlar artık vektör marka aslından çiziliyor
* ~~Uygulama mağaza görselleri ve metinleri~~ — yapıldı (8 ekran
  görüntüsü + öne çıkan görsel + mağaza metinleri)

### Dağıtım — doğrulandı (2026-10-18 16:09 UTC)

`/v1/` beslemesi **canlıda**. Üretim üzerinde, yerel çıktıda değil:

```
/v1/surum.json          HTTP 200    382 B   üretildi 16:09:48Z
/v1/tema.json           HTTP 200  3.979 B
/v1/piyasa.json         HTTP 200  1.497 B
/v1/haber/sayfa-1.json  HTTP 200 19.343 B
/v1/analiz/sayfa-1.json HTTP 200 18.895 B

haber 1.077 kayıt / 45 sayfa · analiz 233 kayıt
```

Canlı veri üzerinde kural denetimi (3 haber sayfası, 72 kayıt):

```
lisanssız seri                 0
atıfsız fotoğraf               0
atıfsız ticari kayıt           0
ISO olmayan tarih              0
slug'ı boş analiz              0
her piyasa kalemi veri tarihli EVET
canli_degil bayrağı            True
tel akışı statik               False
tema: zorunlu jetonlar iki temada da  TAM
```

Worker tarafı da doğrulandı: oturumsuz `/api/ben` yine `401` +
`{"uye":null}` (değişmedi), geçersiz Bearer jetonu reddediliyor,
bozuk başlık biçimi reddediliyor, canlı tel akışı ve senaryo uçları
çalışıyor.

Site bozulmadı: ana sayfa, araştırmalar, bilançolar, makro, arama,
giriş ve panel `HTTP 200`. Besleme **site haritasına girmiyor**
(makine için, okur için değil) — doğrulandı, `sitemap.xml` içinde
`/v1/` geçmiyor.

**Not:** Cloudflare, Python `urllib`'in varsayılan kullanıcı aracını
`403` ile reddediyor; aynı adres `curl` ile `200` dönüyor. Beslemeyi
betikle doğrulayan herkes bir `User-Agent` başlığı göndermeli.

---

## Faz 3-4 — 2026-10-19 durumu

### Uygulamada çalışan ekranlar

| Ekran | Durum |
|---|---|
| Ana Sayfa | piyasa şeridi, günün gelişmeleri, canlı akış, yaklaşan veriler, öne çıkan araştırmalar |
| Haberler | iki sekme: yayımlananlar (konu süzgeçli, sayfalamalı) + canlı ajans akışı |
| Piyasalar | gruplu tablo, gecikmeli uyarısı, lisans notu |
| Araştırma | tür süzgeci (bilanço/makro/teknik/imzalı), sayfalama |
| Senaryolar | yayımlanmış senaryolar, "tahmin değildir" uyarısı |
| Profil | giriş, favoriler, sayımlar, hesap silme |
| Ekonomik takvim | koşullu dallar, saat dilimi, beklenti/önceki ayrımı |
| Varlıklar | 75 varlık dizini + detay (tanım, değer, yapısal ilişkiler, haber arşivi) |
| Arama | tür süzgeçli, Türkçe diakritik katlamalı |
| Senaryo yazma | çapa haber/varlıktan, ölçülebilir tetikleyiciyle |
| Haber / analiz detayı | atıf, kaynak bağlantısı, bilanço tabloları |

### Besleme (canlı, doğrulandı 2026-10-18 22:48 UTC)

```
haber   1075 kayıt / 45 sayfa     takvim    8 kayıt
analiz   233 kayıt / 10 sayfa     varlık   75 kayıt
arama   1383 kayıt (264 KB)       senaryo  kurallar + uç
tema     76 jeton × 2 tema        piyasa   10 kalem
```

Canlı veride kural denetimi (75 varlık detayı + 72 haber tarandı):
lisanssız seri 0 · atıfsız fotoğraf 0 · atıfsız ticari kayıt 0 ·
ISO olmayan tarih 0 · konsensüs yokken sürpriz 0.

### Uygulama gerçek tarayıcıda çalıştırıldı

Expo web çıkışı + Chrome, 390×844 telefon ölçüsü, besleme dosyaları
enjekte edilerek **gerçek veriyle**. Çalışma zamanı hatası yok,
yatay taşma yok, kırpılan öge yok. Açık ve koyu tema ayrı ayrı
doğrulandı.

İki kusur buldu, ikisi de kaynağa bakarak görülemezdi: alt sekme
etiketleri beş sekmenin beşinde kırpılıyordu, ve besleme metninde
ham Markdown işareti vardı.

### Bu turda bulunan yayın kusurları

1. **Dağıtım üç saattir sessizce durmuştu.** `test_harita.py`
   "bugünden büyük lastmod hatadır" diyor ve UTC'yi evrensel
   sayıyordu; Yeni Zelanda (UTC+13) ve Türkiye (UTC+3) kaynaklı
   haberler doğru olarak "yarınki" tarihi taşıyordu. Her gece
   21:00–00:00 UTC arasında tetikleniyordu. Koşu **yeşil**
   dönüyordu çünkü dağıtımı durduran kapılar `KRITIK` listesinde
   değildi ve atlanan dağıtım hiç işaretlenmiyordu. İkisi de
   düzeltildi, `site/test_dagitim_kapisi.py` sınıfı kapattı.

2. **Senaryoda ölçülemeyen tetikleyici.** Bitcoin ve altın
   ölçütleri sunuluyordu ama çözücü yalnızca `gosterge` tablosuna
   bakıyordu; o veriler `fiyat` tablosunda. Kullanıcı ölçülebilir
   tetikleyici kurduğunu sanıyor, aylar sonra senaryo "belirsiz"
   kapanıyordu. 15 ölçütün 15'i artık çözülebiliyor.

### Henüz yapılmayanlar

* Bildirim GÖNDERİMİ — uygulama tarafı da artık hazır (aşağıda);
  açılması için üç şey depo sahibinde: EAS projesinin bağlanması
  (`app.json` → `extra.eas.projectId`), FCM kimlik bilgisinin EAS'a
  yüklenmesi ve iş akışında `BILDIRIM_ETKIN: "1"`
* AI araştırma deneyimi — sağlayıcı kararı bekliyor
* Google ile giriş uygulama içinde — şimdilik sitede

**Bu listeden çıkanlar:**

* ~~Uygulama içi bildirim izni ve ayarları~~ — yapıldı (2027-01-02).
  `mobil/src/bildirim.ts` + `app/bildirimler.tsx`: izin, Expo jetonu,
  tür başına tercih, hepsi kapanınca kaydın sunucudan **silinmesi**,
  açılışta tazeleme (hat 90 gün görülmeyen cihaza göndermiyor) ve
  dokunulan bildirimin doğru ekranı açması. Yalnızca hattın gerçekten
  ürettiği iki tür (bilanço, takvim) sunuluyor; worker'ın tanıdığı
  öteki ikisi okura gösterilmiyor çünkü hiçbir şey getirmezdi. Destek
  olmayan ortamda (web, Expo Go, emülatör, EAS'a bağlanmamış derleme)
  anahtarlar kapalı ve sebep yazılı. `site/test_mobil_bildirim.py`
  32 sınama, 8/8 mutasyon yakalandı. Gizlilik metnine "Mobil uygulama
  bildirimleri" bölümü eklendi.

* ~~Çevrimdışı okuma~~ — yapıldı (2026-10-19). AsyncStorage ile; gerçek
  tarayıcıda, ağ kesik olarak doğrulandı. `expo-file-system` web'de
  bozuk olduğu için seçilmedi: doğrulanamayan paket sevk edilmez.
* ~~Okuma geçmişi — arka uç gerekiyor~~ — yapıldı (2026-10-20) ve
  **arka uç gerekmiyordu.** Geçmiş okurun kendi cihazında işine
  yarayan bir liste; sunucuda tutmak hem bir tablo hem de "ne
  okuduğunun bizde durması" demekti. İkincisi gizlilik metnindeki
  "profilleme yapılmıyor" cümlesini aşındırırdı. Yani eksik olan bir
  arka uç değil, bir **karardı**. `mobil/src/gecmis.ts` + `app/gecmis.tsx`;
  `site/test_mobil_gecmis.py` modülde ağ çağrısı olmadığını ve
  "yapılmış işi henüz yok diye gösterme" kuralını tutuyor.

---

## Kalan sorular ve engeller

1. ~~TradingView uygulama içi şartları doğrulanmadı.~~ **Kapandı
   (2026-10-20):** şartlar okundu, ayrı anlaşma olmadan ticari
   kullanım yasak. Uygulamaya endeks grafiği konmuyor; sitedeki
   gömülüler atfıyla birlikte duruyor. Gerekçe 1.9'da.
2. **AI sohbeti sağlayıcı kararı bekliyor.** Ücretsiz model sayı
   uyduruyor; ölçüldü.
3. **Bildirimler için FCM kimlik bilgisi gerekecek.** Sırası geldiğinde
   GitHub Secrets / `wrangler secret put` ile konacak, sohbete
   yazılmayacak.
4. **iOS yayını ayrı karar** (99 USD/yıl).

---

## Çekirdek Web Ölçütleri — ölçüldü (2026-10-23)

Gerçek Chrome, telefon ölçüsü (390×844, 2×), **yavaş 4G + 4× CPU
yavaşlatma**. Betik depoda: `site/cwv_olcumu.mjs`.

| Sayfa | LCP | CLS | Aktarılan | LCP öğesi |
|---|---|---|---|---|
| `/makro/` | 2928 ms | 0,003 | 152 KB | metin |
| `/` | **4112 ms** | 0,003 | 435 KB | kapak fotoğrafı |
| haber sayfası | **4252 ms** | 0,004 | 384 KB | fotoğraf |
| `/gundem/` | **6108 ms** | 0,003 | 756 KB | kart fotoğrafı |

Google eşiği: ≤2500 ms iyi, ≤4000 ms geliştirilmeli, **>4000 ms
zayıf.** CLS her yerde çok iyi.

**Dördünde de LCP öğesi bir fotoğraf.** Boyut seçimi doğru çalışıyor:
ölçüldü, `/gundem/` dört görselinin hiçbiri gereğinden büyük değil
(`srcset` + `sizes` doğru adayı seçiyor). Ana sayfadaki "israf" 45
KB'lık 120 px küçük resimler — dokunmaya değmez.

Yani sorun boyutta değil, **bayt sayısında**.

### Yapıldı — ve biri işe yaramadı

**1. `fetchpriority="high"` kapak görseline.** Ölçüm LCP'nin
rakiplerini gösteriyordu: gtag.js 1532 ms, yazı tipi 1348 ms.
`loading="eager"` tarayıcıya "erteleme" der ama "öncelikli" demez.

**Dağıtımdan sonra ölçüldü: fark yok.** Ana sayfa medyanı 4168 ms
(öncesi 4112), üç ölçümün dağılımı 3060–4428. Etki varsa gürültünün
altında. Şaşırtıcı değil — görsel zaten erken keşfediliyor; öncelik
sıralamayı değiştirir, bant genişliği eklemez. Öznitelik yine de
yerinde kaldı: doğru uygulama ve zararsız. Ama **"yaptım, iyileşti"
demek yanlış olurdu.**

**2. Analitik LCP penceresinden çıkarıldı.** Deney (dörder örnek,
ayrı süreçlerde):

| | LCP örnekleri | Medyan | Yayılım |
|---|---|---|---|
| Temel | 3524 · 4384 · 4424 · 4484 | 4424 ms | 960 ms |
| Analitiksiz | 3576 · 3780 · 3824 · 3840 | **3824 ms** | 264 ms |

gtag ~**600 ms** LCP'ye mal oluyor ve dağılımı da genişletiyor. Sebep
bayt değil (çapraz köken, boyutu ölçümde görünmüyor) — **sıra**:
betik, kapak fotoğrafıyla aynı anda bant genişliği istiyor.

`onay.js` artık gtag'i **`load` olayından sonra** yüklüyor — bütün görseller bittikten sonra, yani LCP'nin geçtiği garanti. (İlk yazımda `requestIdleCallback` kullandım ve yanlıştı: yavaş bağlantıda ana iş parçacığı ağ beklerken boşta kalır, yani tam da görsel inerken tetiklenebilirdi.)
`consent` çağrıları değişmedi, çerez davranışı aynı, sayfa görünümü
yine çerezsiz gidiyor.

**Bedeli açık:** sayfayı `load` olayından önce terk eden ziyaretçi
sayılmaz (yavaş bağlantıda ~5 sn). Küçük bir ölçüm kaybı karşılığında okura her sayfada
~600 ms. Geri almak tek bir bloğu eski hâline çevirmek.

#### Dağıtımdan sonra doğrulandı (2026-10-26)

| | LCP örnekleri | Medyan |
|---|---|---|
| Üretim (ertelenmiş) | 2896 · 3116 · 3156 · 3216 | 3156 ms |
| Analitik tamamen engelli | 2272 · 3096 · 3108 · 3192 | 3108 ms |

Fark **48 ms** — analitik artık LCP'ye neredeyse hiç mal olmuyor.
Değişiklikten önce aynı karşılaştırma **600 ms** veriyordu.

**Ölçüt bilinçli olarak "boşluk", mutlak sayı değil.** Mutlak LCP
günler arası ağ koşullarıyla da değişti (engelli hâl bile 3824'ten
3108'e indi); "4424 → 3156" demek değişikliğe hak etmediği payı
vermek olurdu. Aynı oturumda ölçülen *açık ile engelli arasındaki
fark* gün değişiminden etkilenmiyor — kazancı o gösteriyor.

### Ölçülen ama YAPILMAYAN: WebP
40 dosyalık örnekte ölçüldü:

| Biçim | Boyut | Kazanç |
|---|---|---|
| Özgün JPEG | 11,22 MB | — |
| JPEG q82 | 9,61 MB | %14,4 |
| **WebP q80** | **6,41 MB** | **%42,9** |
| WebP q72 | 5,01 MB | %55,3 |

JPEG'i yeniden sıkıştırmak işe yaramıyor (%14) — Commons'ın kodlayıcısı
zaten makul. WebP ise `/gundem/` sayfasını 756 KB'den ~460 KB'ye
indirirdi.

**Yapılmadı, çünkü karar sizin:** bu bir biçim göçü. Yol desenleri,
atıf sınamaları ve lisans denetimleri `.jpg` varsayıyor — ve bu depoda
tam bu sınıftan bir kusur yaşandı (48 fotoğraf atıfsız kaldı, bkz.
`yol-deseni-varsayimi`). Atıf eksikliği `hata` ağırlığında.

Riski düşüren yol var: `<picture>` + `<source type="image/webp">`
**eklemeli** olur, hiçbir `.jpg` yolu değişmez, WebP yoksa JPEG
servis edilir; üretim inşa zamanında `site/cikti` içine yapılır, yani
git ağırlığı artmaz. Yine de 5 şablonu ve `foto_kaynak_kumesi`'ni
değiştirmek gerekiyor.

### 2026-10-27 eki: ARA BOY, WebP'den daha kârlı — ama Commons vermiyor

Canlı ölçüm (telefon 390px, DPR 2, 1,6 Mbps, 150 ms gecikme, CPU 4× yavaş):

| sayfa | LCP | aktarılan | DOM |
|---|---|---|---|
| **`/gundem/`** | **5.052 ms** | **693 KB** | 1.783 |
| `/` | 3.412 ms | 332 KB | 1.346 |
| `/makro/` | 2.352 ms | 154 KB | 2.618 |
| `/makro/arsiv/` | 2.044 ms | 153 KB | 1.825 |

Google'ın "kötü" eşiği 4.000 ms; `/gundem/` onun üstünde.

**Sebep ölçüldü:** kart görseli telefonda 356 CSS piksel çiziliyor,
DPR 2 ile **712 piksel** gerekiyor. Elimizdeki boylar 500 (`o/`) ve
960 (`y/`). 500 yetmediği için tarayıcı **doğru olarak** 960'ı
seçiyor — yani gereğinden %35 fazla piksel, ~%80 fazla bayt.

**Ara boy (720) kazancı — ölçüldü, 30 örnek:** 151 KB → 72 KB, yani
**%52**. `/gundem/` 693 KB → ~380 KB. Bu, WebP'nin kazancından
*fazla*.

**Ama Commons o boyu vermiyor.** `iiurlwidth` istenen sayıyı
bildiriyor, kovaya yuvarlanmış dosyayı veriyor (iki dosyada
ölçüldü, orijinalleri 3060×4080 ve 3110×4491 — yani küçültebilirdi):

| istenen | API beyanı | GERÇEK gelen |
|---|---|---|
| 500 | 500 | 500 ✓ |
| 640 | 640 | **960** |
| 720 | 720 | **960** |
| 800 | 800 | **960** |
| 960 | 960 | 960 ✓ |
| 1024 | 1024 | **1280** |

Dönen `thumburl`un kendisi `960px-...` oluyor. `thumbwidth` alanına
güvenip `srcset`e "720w" yazılsaydı tarayıcı 720'lik bir aday sanıp
onu seçer, 960'lık dosya iner ve **hiçbir kazanç olmazdı** — üstelik
hiçbir yerde hata görünmezdi. Bu depoda aynı sınıf bir kez yayına
çıktı (`srcset` genişlikleri sabitten yazılıyordu, ikisi de yanlıştı).

**Geriye kalan tek yol yerel küçültme** (Pillow ya da sharp) ve bu
yeni bir bağımlılık. `requirements.txt` bunun *bilinçli olarak küçük
tutulduğunu* yazıyor, o yüzden tek taraflı eklenmedi.

İki seçeneğin ölçülmüş hâli:

| seçenek | kazanç | bağımlılık | not |
|---|---|---|---|
| ara boy 720 (yerel) | **%52** (30 örnek) | Pillow/sharp | en kârlı |
| WebP q80 | %42,9 (yukarıdaki 40 örnek) / %35,3 (ayrı 40 örnek, q82) | Pillow/sharp | biçim göçü riski de var |
| ikisi birlikte | ~%69 | Pillow/sharp | |

İki WebP ölçümü farklı örneklemlerden; aradaki fark örneklem farkı,
biri ötekini geçersiz kılmıyor.

### 2026-10-28: bağımlılıksız kazanç — LCP görseli tembel yüklenmiyor

Ara boy/WebP kararı beklerken **bağımlılık gerektirmeyen** bir kusur
bulundu ve düzeltildi: LCP adayı görsellere 
veriliyordu. Tarayıcı tembel görseli düşük öncelikli sayar ve
keşfini erteler — ilk ekrandaki bir görselde bu doğrudan LCP
gecikmesi.

Kapsam ölçüldü: üretilen 2.276 sayfanın yalnızca **birinde** (ana
sayfa) ilk görsel eager, **164'ünde** lazy.

| sayfa | taban (lazy) | düzeltme (eager+high) | bayt |
|---|---|---|---|
| haber (üretilen görselli, 160 sayfa) | 4.284 ms | **3.328 ms** | 346 KB → 346 KB |
| `/gundem/` | 4.548 ms | **4.040 ms** | 586 → 668 KB |

Haber sayfasındaki ölçüm temiz: **bayt değişmedi**, aynı sayfa, tek
değişken öncelik. ~956 ms (%22) kazanç ve sayfa Google'ın "kötü"
bölgesinden (4.000 ms) çıktı. `/gundem/` ölçümünde sayfa bu arada
ağırlaştı (içerik değişti), yani oradaki %11 kazanç alt sınır.

Kalan 6 liste sayfasında LCP öğesi **metin** (2.044–2.504 ms, "iyi"
bölge) — ölçüldü, düzeltme gereksiz.

**Ara boy / WebP kararı hâlâ geçerli:** `/gundem/` 4.040 ms ile eşiğin
sınırında ve oradaki darboğaz artık öncelik değil **görsel baytı**.

**Karar sizin.** Bağımlılık eklenirse en kârlı adım ara boy; WebP
ondan sonra gelir.

