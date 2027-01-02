---
slug: gizlilik
baslik: Gizlilik ve Çerez Politikası
ozet: Hangi verilerin işlendiği, çerez kullanımı ve KVKK kapsamındaki haklar.
---

Son güncelleme: 2 Ocak 2027

## Kısaca

Netaris'i **üye olmadan** kullanırken sizden hiçbir kişisel veri istenmez.
Ziyaret sayımı için iki araç kullanılır: **çerezsiz** çalışan Cloudflare Web
Analytics ve Google Analytics. Google Analytics **onayınız olmadan çerez
yazmaz**: onay vermezseniz yalnızca kimliksiz bir sayfa sayısı tutulur.
Sayfa üstündeki fiyat şeridi ve ziyaret sayımı için tarayıcınız birkaç dış
servise istek gönderir; ayrıntısı aşağıda.

**Üye olduğunuzda** hesabınızı kurmak ve oturumunuzu sürdürmek için ad,
e-posta ve oturum bilgisi işlenir. Bu bölüm yalnızca üye olan ziyaretçiler
için geçerlidir.

## Üyelik ve hesap verileri

Üyelik **isteğe bağlıdır**; sitenin haber, analiz ve veri içeriğinin tamamı
üye olmadan okunabilir.

Üye olduğunuzda aşağıdaki veriler işlenir:

| Veri | Neden | Nerede saklanır |
|---|---|---|
| Ad | Yazı ve senaryolarda künye | Cloudflare D1 (veritabanı) |
| E-posta | Hesap kimliği, doğrulama | Cloudflare D1 |
| Parola özeti | Girişte doğrulama | Cloudflare D1 — parolanın kendisi **saklanmaz** |
| Google hesap kimliği | Google ile giriş seçildiyse | Cloudflare D1 |
| Kayıt ve son giriş anı | Hesap güvenliği | Cloudflare D1 |
| Senaryo ve yazılarınız | Yayımlamak üzere gönderdikleriniz | Cloudflare D1 |

Parolanız düz metin olarak **hiçbir yerde tutulmaz**; yalnızca geri
döndürülemez bir özeti saklanır.

**Google ile giriş.** Bu seçeneği kullanırsanız kimlik doğrulaması Google
tarafından yapılır ve bize yalnızca adınız, e-posta adresiniz ve Google hesap
kimliğiniz iletilir. Google'ın kendi gizlilik politikası bu işlem için
geçerlidir.

## Çerezler

| Çerez | Ne zaman | Amaç | Süre | Özellikler |
|---|---|---|---|---|
| `netaris_oturum` | Giriş yaptığınızda | Oturumunuzu açık tutmak | 30 gün | `HttpOnly`, `Secure`, `SameSite=Lax` |
| `_ga`, `_ga_*` | **Yalnızca çerez onayı verirseniz** | Google Analytics ziyaret ölçümü | 2 yıl | Google tarafından yazılır |

`netaris_oturum` zorunlu bir işlev çerezidir: onsuz giriş yapılamaz. Reklam,
profilleme veya siteler arası takip amacıyla kullanılmaz ve üçüncü taraflarla
paylaşılmaz. Çıkış yaptığınızda silinir.

**Analitik çerezi yalnızca siz onay verirseniz yazılır.** Sitenin altında
çıkan bandda "Sadece gerekli" derseniz `_ga` çerezi hiç oluşturulmaz.
Kararınız tarayıcınızın yerel deposunda saklanır ve her sayfada yeniden
sorulmaz. Fikrinizi değiştirmek isterseniz tarayıcınızın site verilerini
temizlemeniz yeterli; band yeniden çıkar.

**Onay vermeyen ve üye olmayan ziyaretçinin tarayıcısına bu siteye ait
hiçbir çerez yazılmaz.** (Çerez dışında bir istisna vardır: görüntülenme
sayacının aynı sayfayı gün içinde tekrar saymaması için tarayıcınızın yerel
deposuna bir gün işareti yazılır. Ayrıntısı aşağıda.)

## Ziyaret sayımı (analitik)

Site ziyaretleri saymak için iki araç kullanır.

### Cloudflare Web Analytics

Sitenin barındırıldığı Cloudflare'in ölçüm aracıdır. Sayfa açıldığında
tarayıcınız `static.cloudflareinsights.com` adresinden küçük bir betik yükler
ve sayfa görüntülemesini Cloudflare'e bildirir.

- **Çerez kullanmaz** ve tarayıcınıza hiçbir kayıt yazmaz.
- **Kişisel veri toplamaz**: size kimlik atamaz, sizi siteler arasında veya
  ziyaretler boyunca izlemez, parmak izi çıkarmaz.
- Yalnızca toplu sayılar üretir: **sayfa görüntüleme ve ziyaret sayısı**,
  hangi sayfaların açıldığı, yönlendiren site, ülke ve cihaz türü.
- Çerez yazmadığı için onay bandındaki seçiminizden etkilenmez.

### Google Analytics 4

Ölçüm kimliği `G-LSJK3F2FC5`. Google Analytics **onay moduyla** çalışır ve varsayılan durumu
**reddedilmiştir**:

| | Onay vermeden | Onay verdikten sonra |
|---|---|---|
| Çerez | **yazılmaz** | `_ga`, `_ga_*` yazılır |
| Kalıcı kimlik | **atanmaz** | atanır |
| Toplanan | kimliksiz sayfa sayısı | oturum, yönlendiren, ülke, cihaz |

Her iki durumda da tarayıcınız Google'ın sunucusuna (`googletagmanager.com`)
istek gönderir ve bu istekte **IP adresiniz Google'a ulaşır**. Google IP'yi
konum tahmini için kullanıp saklamadan atar, ancak isteğin kendisi
engellenemez — bunu bilerek kabul etmeniz gerekir.

Reklam ve kişiselleştirme sinyalleri (`ad_storage`, `ad_user_data`,
`ad_personalization`) **her durumda kapalıdır**; onay verseniz bile
açılmaz. Netaris reklam göstermiyor.

Bandda "Sadece gerekli" seçeneği Google Analytics çerezlerini engeller.
Ziyaret ölçümünün tamamını (Cloudflare Web Analytics dahil) kapatmak
isterseniz tarayıcınızın betik veya izleyici engelleme özelliği yeterlidir;
sitenin işleyişi etkilenmez.

## Görüntülenme ve beğeni sayacı

Haber ve analiz sayfalarında **görüntülenme** ve **beğeni** sayısı gösterilir.
Bu sayım Netaris'in kendi sunucusunda tutulur; üçüncü bir tarafa gitmez.

**Ne saklanır:** yalnızca sayfanın adresi ve o adresin açılma sayısı.
IP adresiniz, tarayıcı bilginiz veya size ait herhangi bir kimlik
**saklanmaz**. Kim olduğunuz sorulmaz ve kaydedilmez.

**Bu sayı tekil ziyaretçi sayısı değildir**, sayfa açılış sayısıdır. Aynı
kişi farklı günlerde açarsa birden çok kez sayılır. Daha kesin bir sayım
için ziyaretçiyi tanımak gerekirdi ve bunu tercih etmiyoruz.

**Tarayıcınızda tutulan tek şey:** aynı sayfayı gün içinde yenilediğinizde
sayacın şişmemesi için tarayıcınızın *yerel deposuna* (`localStorage`) bir
gün işareti yazılır. Bu bir çerez değildir, sunucuya gönderilmez ve
yalnızca sizin cihazınızda kalır. Tarayıcı verilerini temizlerseniz silinir.

**Beğeni üyelik gerektirir.** Beğendiğiniz sayfaların listesi hesabınıza
bağlı olarak saklanır; hesabınızı silerseniz beğenileriniz de silinir.
Üye değilseniz beğeni düğmesi sizi giriş sayfasına yönlendirir ve
tarayıcınıza hiçbir kayıt yazılmaz.

## Barındırma kaynaklı teknik kayıtlar

Site Cloudflare üzerinde yayımlanmaktadır. Bu tür hizmetler teknik zorunluluk
gereği isteklere ilişkin kayıt (IP adresi, tarayıcı bilgisi, istenen sayfa,
zaman damgası) tutabilir. Bu kayıtlar sağlayıcının güvenlik ve altyapı
amaçlarıyla tuttuğu teknik kayıtlardır.

## Fiyat şeridi ve dış servisler

Sayfaların üstündeki fiyat şeridi güncel verileri göstermek için tarayıcınızdan
şu adreslere istek gönderir:

- **api.binance.com** — kripto para ve USDT/TRY paritesi için, gerçek zamanlı
- **api.frankfurter.app** — Avrupa Merkez Bankası referans döviz kurları için,
  günlük

Bu istekler doğrudan sizin tarayıcınızdan yapılır ve bizim sunucumuzdan geçmez.
Teknik zorunluluk gereği ilgili servisler bu isteklerde **IP adresinizi ve
tarayıcı bilgilerinizi** görür. Bu servislere tarafımızca herhangi bir kişisel
veri gönderilmez; istek yalnızca fiyat verisi talebinden ibarettir.

Şeritte çerez kullanılmaz ve hiçbir bilgi saklanmaz. Tarayıcınızda JavaScript
kapalıysa ya da bu adresler engellenmişse şerit yalnızca resmî istatistik
kurumlarının günlük verileriyle çalışmaya devam eder; sitenin geri kalanı
etkilenmez.

Bu servislerin kendi gizlilik politikaları geçerlidir.

## Canlı başlık akışı (tel)

Gündem sayfasında, sitenin son kurulumundan sonra düşen başlıklar
"canlı" etiketiyle gösterilir. Bu başlıkları **sunucumuz** toplar:

- **financialjuice.com** — haber beslemesi (RSS)

Yukarıdaki fiyat şeridinden **önemli bir farkı var**: bu adrese
istek **sizin tarayıcınızdan değil, bizim sunucumuzdan** gider. Yani
bu servis sizin IP adresinizi veya tarayıcı bilgilerinizi görmez.

Tarayıcınız bu özellik için yalnızca **netaris.net** adresine istek
gönderir. JavaScript kapalıysa canlı başlıklar hiç yüklenmez ve
sayfa basıldığı hâliyle çalışmaya devam eder.

Canlı başlıklar **özgün dilinde** gösterilir ve kaynağa bağlantı her
zaman verilir; işlenmiş ve çevrilmiş sürümleri site bir sonraki kez
kurulduğunda yayımlanır.

## Borsa İstanbul verisi (TradingView)

Ana sayfadaki **Borsa İstanbul** şeridi ve bilanço analizlerindeki hisse
fiyat grafiği **TradingView** tarafından sağlanmaktadır. Sebebi hukuki:
BIST verisini kendimiz yayımlamak Borsa İstanbul veri dağıtım lisansı
gerektiriyor; TradingView'in widget'ında lisans sağlayıcıdadır.

Bu içerik **tarayıcınıza doğrudan TradingView'dan yüklenir** ve teknik
zorunluluk gereği TradingView **IP adresinizi ve tarayıcı bilgilerinizi**
görür. TradingView kendi çerezlerini yazabilir ve kendi gizlilik
politikası geçerlidir.

Önemli iki nokta:

- **Widget yalnızca ekranınıza girerse yüklenir.** O bölüme hiç
  inmezseniz TradingView'a hiçbir istek gitmez.
- **Veri 15 dakika gecikmelidir** ve Netaris'in kendi ölçümü değildir.
  Sitenin kendi fiyat şeridi ayrı bir kutudadır ve kamu kaynaklı
  verilerden (Fed, ECB, EIA, TCMB) oluşur.

Bu içeriği hiç yüklememek isterseniz tarayıcınızın betik engelleme
özelliğini kullanabilirsiniz; sitenin geri kalanı etkilenmez.

## Mobil uygulamanın cihazınızda sakladıkları

Netaris mobil uygulaması iki şeyi **yalnızca telefonunuzda** saklar. İkisi de
bize gönderilmez, hesabınıza bağlanmaz ve sunucularımızda karşılığı yoktur.

| Ne | Niçin | Nasıl silinir |
|---|---|---|
| Son görülen içerik (önbellek) | Bağlantı yokken okuyabilmek ve uygulamanın boş ekranla açılmaması için | Profil → Çevrimdışı okuma → *Kayıtlı içeriği sil* |
| Okuma geçmişi | Açtığınız haber ve analizleri kendiniz tekrar bulabilesiniz diye | Profil → Okuma geçmişi → *Geçmişi sil* |

Okuma geçmişi **sunucuda tutulmaz.** Bu bir eksiklik değil, bilinçli bir
karardır: ne okuduğunuzun bizde birikmesi, bu sayfanın "profilleme amaçlı
izleme bulunmamaktadır" cümlesiyle bağdaşmazdı.

Canlı başlık akışı, oturum bilgisi ve üye verisi **önbelleğe alınmaz.**
Uygulamayı silmeniz hâlinde her ikisi de cihazla birlikte gider.

## Mobil uygulama bildirimleri

Bildirimler **kendiliğinden açılmaz.** Profil → Bildirim ayarları
bölümünden bir türü açtığınızda telefonunuz izin sorar; izin verirseniz
sunucumuzda şu kayıt tutulur:

| Ne | Niçin |
|---|---|
| Cihazın bildirim jetonu | Bildirimi bu cihaza ulaştırabilmek için |
| Platform (iOS / Android) ve dil | Bildirimin doğru biçimde gönderilmesi için |
| Seçtiğiniz bildirim türleri | Yalnızca istediğiniz bildirimi göndermek için |
| Kaydın oluşturulma ve son görülme zamanı | 90 gündür açılmamış cihaza gönderim yapmamak için |
| Giriş yaptıysanız hesabınız | Kaydın hesabınızla birlikte silinebilmesi için |

Jeton bir cihaz kimliğidir; adınızı, telefon numaranızı ya da konumunuzu
içermez. Bildirimler Expo'nun bildirim servisi aracılığıyla, oradan da
Google (Firebase Cloud Messaging) veya Apple (APNs) üzerinden cihazınıza
iletilir; bu servisler yalnızca jetonu ve bildirimin metnini görür.

Yalnızca gerçek bir olay olduğunda (yeni bir bilanço analizi, saati
kesinleşmiş yüksek etkili bir veri açıklaması) ve her olay için bir kez
gönderilir. Reklam veya pazarlama bildirimi gönderilmez.

**Nasıl silinir:** bildirim türlerinin hepsini kapattığınızda kayıt
sunucudan **silinir**. Uygulamayı kaldırdığınızda jeton geçersizleşir ve
ilk gönderim denemesinde kayıt silinir. Hesabınızı sildiğinizde hesabınıza
bağlı kayıt da silinir.

## Reklam ve profilleme

Sitede reklam ağı, davranışsal reklam kodu veya profilleme amaçlı izleme
**bulunmamaktadır**. Verileriniz üçüncü taraflara satılmaz veya pazarlama
amacıyla aktarılmaz.

## Saklama süresi

Hesap verileriniz üyeliğiniz sürdüğü sürece saklanır. Hesabınızın silinmesini
talep ettiğinizde hesap kaydınız ve ona bağlı oturum bilgisi silinir.
Yayımlanmış katkılarınız (senaryo, yazı) talebiniz üzerine künyeden ayrılır
veya kaldırılır.

### Hesabınızı kendiniz silebilirsiniz

Netaris mobil uygulamasında **Profil → Hesabımı sil** yolundan hesabınızı
kendiniz, aracısız silebilirsiniz. İşlem geri alınamaz ve şunları kalıcı
olarak kaldırır:

- Hesap kaydınız: e-posta, ad, soyad, unvan, kısa özgeçmiş, profil fotoğrafı
- Açık oturumlarınız
- Beğenileriniz
- Yazdığınız senaryolar — **yayımlanmış olanlar dahil**
- Senaryolara verdiğiniz oylar
- Gönderdiğiniz yazılar
- Hesabınıza bağlı bildirim cihaz kaydı

Silme işlemi kimlik doğrulaması ister: parolayla açılmış hesaplarda parola,
Google ile açılmış hesaplarda açık bir onay metni. Böylece çalınmış bir
oturumla hesabınız silinemez.

Silmeden önce verilerinizin bir kopyasını panelden dışa aktarabilirsiniz.
Silme sonrası içeriğin tamamına erişiminiz sürer; okumak için üyelik
gerekmiyor.

## KVKK kapsamındaki haklarınız

6698 sayılı Kişisel Verilerin Korunması Kanunu kapsamında; kişisel
verilerinizin işlenip işlenmediğini öğrenme, işlenmişse bilgi talep etme,
işlenme amacını öğrenme, düzeltilmesini veya silinmesini isteme ve işlemeye
itiraz etme haklarına sahipsiniz.

Talep ve sorularınızı [künye](/kunye/) sayfasındaki e-posta adresine
iletebilirsiniz.

## Dış bağlantılar

İçeriklerimizde Kamuyu Aydınlatma Platformu gibi dış kaynaklara bağlantı
verilebilir. Bu sitelerin gizlilik uygulamalarından sorumlu değiliz; ziyaret
ettiğinizde ilgili sitenin kendi politikası geçerlidir.

## Değişiklikler

Bu politikada değişiklik yapılması durumunda güncel metin bu sayfada yayımlanır
ve yukarıdaki "son güncelleme" tarihi yenilenir. Sitenin veri işleme
uygulamalarını değiştiren bir ekleme yapılması hâlinde, değişiklik uygulamaya
alınmadan **önce** bu sayfa güncellenir.
