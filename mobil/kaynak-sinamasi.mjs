// UYGULAMA KAYNAGINDA, OLCULEMEYEN DALLARIN KURALLARI
//
// NEDEN STATIK
// Uygulamayi dogrulama yolum web cikisini gercek Chrome'da kosmak.
// YERLI dal (WebView, `onShouldStartLoadWithRequest`) o yolda hic
// calismiyor, yani orada bir gerileme OLCULEMEZ. Olculemeyen yuzey,
// kusurun saklandigi yerdir; bu dosya o yuzeyin kurallarini metin
// ve AST duzeyinde tutuyor.
//
// KOSTURMA
//   node mobil/kaynak-sinamasi.mjs

import fs from "node:fs";
import path from "node:path";
import process from "node:process";

// `--kok <dizin>` ILE BASKA BIR AGACA BAKABILIYOR.
//
// NEDEN: bu dosyadaki kurallar BIRER KAPI ve kapilarin kendisi de
// sinanmali. Olculdu (2026-11-19, mutasyon M12): bir kurali "her
// zaman gecer" hale getiren mutasyon KACTI -- hicbir sey onu
// tutmuyordu. `sozlesme-sinamasi.mjs` ayni ihtiyac icin `--kok`
// aliyor ve `test_mobil_besleme.py` beslemeyi BOZUP kirmizi donmesini
// bekliyor; ayni desen buraya tasindi (`test_mobil_kaynak.py`).
//
// Varsayilan DEGISMIYOR: argumansiz cagri kendi dizinine bakiyor.
const _kokArg = process.argv.indexOf("--kok");
const KOK = _kokArg >= 0 && process.argv[_kokArg + 1]
  ? path.resolve(process.argv[_kokArg + 1])
  : path.resolve(import.meta.dirname);
let gecti = 0;
const dusen = [];

function dogru(aciklama, kosul) {
  if (kosul) {
    gecti += 1;
    console.log(`  gecti  ${aciklama}`);
  } else {
    dusen.push(aciklama);
    console.log(`  DUSTU  ${aciklama}`);
  }
}

console.log("");
console.log("Govde: iki kabuk, tek belge");

const govde = fs.readFileSync(path.join(KOK, "src", "govde.tsx"), "utf8");

// TEK BELGE: webde olculen sey, yerlide sevk edilenle AYNI olmali.
// Iki ayri HTML uretici olsaydi, Chrome'da olctugum belge urunde
// kosmayan bir belge olurdu.
const belgeCagrisi = (govde.match(/belge\(html, tema\)/g) || []).length;
dogru("HTML tek yerde uretiliyor (belge() bir kez cagriliyor)",
  belgeCagrisi === 1);
dogru("web dali iframe kullaniyor", /srcDoc: kaynak/.test(govde));
dogru("yerli dal WebView kullaniyor", /<WebView/.test(govde));
dogru("iframe ayni kaynagi basiyor (srcDoc: kaynak)",
  /srcDoc:\s*kaynak/.test(govde));

// IFRAME YALITIMI: `allow-same-origin` VERILMEMELI. Verilirse
// besleme govdesindeki bir betik ebeveyn DOM'una erisir.
// OLCUT NITELIGIN DEGERI, DOSYANIN TAMAMI DEGIL.
// Ilk yazimda butun dosyada "allow-same-origin" ariyordu ve KENDI
// aciklama yorumumdaki gecisi yakalayip kirmizi dondu -- bu depoda
// ayni tuzak bugun bir kez daha yasandi (bir kural dosya adini
// yorumda bulup "cagriliyor" sanmisti).
const _sandbox = (govde.match(/sandbox:\s*"([^"]*)"/) || [])[1];
dogru("iframe sandbox yalnizca allow-scripts",
  _sandbox === "allow-scripts");

// BAGLANTI YAKALAMA YALNIZCA WEBDE OLMALI.
//
// Yerlide bu isi `onShouldStartLoadWithRequest` yapiyor. Enjekte
// edilen betik her iki kabukta da `preventDefault` cagirsaydi, o
// yerli kanca HIC tetiklenmez ve govdedeki baglantilar olurdu.
// Bunu web cikisinda olcmek IMKANSIZ: yerli dal orada kosmuyor.
const yakalamaDali = /if \(!window\.ReactNativeWebView\) \{[\s\S]{0,400}?preventDefault/
  .test(govde);
dogru("baglanti yakalama `!window.ReactNativeWebView` dalinda",
  yakalamaDali);
dogru("yerli dal onShouldStartLoadWithRequest ile baglantiyi yonetiyor",
  /onShouldStartLoadWithRequest/.test(govde));

// MESAJ KANALI IKI KABUKTA DA CALISMALI.
dogru("gonder() ReactNativeWebView yoksa parent'a yaziyor",
  /window\.parent\.postMessage/.test(govde)
  && /window\.ReactNativeWebView\.postMessage/.test(govde));
// Yukseklik dogrudan degil `gonder()` uzerinden bildirilmeli;
// aksi halde webde hic ulasmaz ve govde 320 pikselde kirpilir.
dogru("yukseklik gonder() uzerinden bildiriliyor",
  /gonder\(String\(h\)\)/.test(govde));

// OLCUM SINIRI: `react-native-webview` webde islenmiyor ve yerine
// Ingilizce bir satir basiyor. O satirin uygulamada GORUNMEMESI
// gerekiyor -- web dali eklenmeden once goruyordu.
dogru("Platform ayrimi var (web dali gercekten ayri)",
  /Platform\.OS === "web"/.test(govde));

console.log("");
console.log("Bolum listesi: olcumden geliyor, tahminden degil");

const ekran = fs.readFileSync(
  path.join(KOK, "app", "analiz", "[slug].tsx"), "utf8");

// CAPA KONUMLARI OLCULEREK geliyor. Govde bir WebView/iframe
// icinde isleniyor ve yuksekligi yazi tipi yuklendikce degisiyor;
// konumu disaridan TAHMIN etmek, baslige dokunan okuru yanlis
// yere goturur.
dogru("govde capa konumlarini bildiriyor",
  /gonder\(.capa:. \+ JSON\.stringify\(kon\)\)/.test(govde));
// Olcut: `capa:` gonderimi `bildir()` govdesinin ICINDE olmali.
// Pencere genisligi tahminle degil, govdenin gercek uzunluguyla
// belirleniyor -- ilk yazimda 600 karakter yetmedi ve kural
// kodu degil KENDINI dusurdu.
const _bildir = govde.slice(govde.indexOf("function bildir()"));
const _bildirSonu = _bildir.indexOf(String.fromCharCode(10) + "  }");
dogru("capalar YUKSEKLIKLE AYNI olcumde gonderiliyor",
  _bildirSonu > 0 && _bildir.slice(0, _bildirSonu).includes("capa:"));
dogru("ekran capalari aliyor (onCapalar)", /onCapalar=\{/.test(ekran));
dogru("kaydirma OLCULEN konuma gidiyor",
  /govdeY\.current \+ ic/.test(ekran));

// LISTE YALNIZCA OLCUM GELDIYSE cizilmeli: konumu bilinmeyen bir
// bolum dokunulamaz bir dugme olurdu.
// IKI YERDE suzuluyor: listenin CIZILIP cizilmeyecegine karar
// veren kosulda ve ogeleri ureten `map` zincirinde. Yalnizca
// birini sormak yetmiyor -- otekini silen mutasyon kacti.
const _suzgec = (ekran.match(/capalar\[b\.capa\] !== undefined/g)
  || []).length;
dogru(`olcumu olmayan bolum IKI yerde de eleniyor (${_suzgec})`,
  _suzgec >= 2);
dogru("tek bolumde liste cizilmiyor", /\.length > 1 \?/.test(ekran));

// DOKUNMA HEDEFI 44 PIKSEL. Alt sekmelerde tam bu kusur olculmustu
// (etiket 10 piksellik kutuda 15 piksel) -- yukseklik SABIT degil,
// dolguyla veriliyor ki etiket kirpilmasin.
// OLCUT `bolum:` STILININ ICI. Dosyada baska bir `minHeight: 44`
// daha var (metodoloji baglantisi) ve serbest arama onu
// yakalayip mutasyonu kacirdi.
const _bolumStil = (ekran.match(/\n  bolum: \{[\s\S]*?\},/) || [""])[0];
dogru("bolum dugmesi minHeight 44",
  /minHeight:\s*44/.test(_bolumStil));

// MESAJ COZUMU TEK YERDE: iki kabuk ayrilirsa webde olctugum
// davranis yerlide gecerli olmaz.
// Olcut sayi degil, IKI CAGRI YERI: web dinleyicisi ve yerli
// `onMessage`. Sayi esigi (">= 3") kodu degil kendini dusurdu.
dogru("web dinleyicisi ortak cozucuyu cagiriyor",
  /dinle = \(o: MessageEvent\)[\s\S]{0,200}?mesaj\(/.test(govde));
dogru("yerli onMessage ortak cozucuyu cagiriyor",
  /onMessage=\{\(o\)[\s\S]{0,400}?mesaj\(/.test(govde));
console.log("");
console.log("Etiket veriyle celismemeli");

const piyasaEkran = fs.readFileSync(
  path.join(KOK, "app", "(sekmeler)", "piyasalar.tsx"), "utf8");

// `veri_tarihi` "EN YENI" DEGIL.
//
// Olculdu (2026-11-01): deger 2026-10-30 iken seritte 2026-11-02
// tarihli USD/TRY duruyordu. Uretici ileri tarihli kalemi bilerek
// disliyor (TCMB sonraki is gununun kurunu onceden yayimliyor),
// yani deger seridin EN YENISI degil. Uygulama onu "seritteki en
// yeni veri" diye sunuyordu ve bu cumle YANLISTI.
//
// Beslemenin anlami `sozlesme-sinamasi.mjs`de sabitlendi; burada
// o anlama aykiri CUMLE tutuluyor.
dogru("piyasa etiketi `en yeni` iddiasinda bulunmuyor",
  !/en yeni veri/i.test(piyasaEkran));
dogru("piyasa etiketi ileri tarihli kalemi ACIKCA soyluyor",
  /ileri tarihli kalemler kendi tarihini/.test(piyasaEkran));
console.log("");
console.log("Amblem: SVG YOLU DEGIL, VERI");

// NEDEN BURADA -- OLCULEMEYEN DAL.
//
// Besleme `amblem` alaninda bir SVG yolu tasiyor. O yolu
// `<Image source={{uri}}>` ile basmak WEB CIKISINDA CALISIR -- yani
// benim dogrulama yuzeyimde dogru gorunur -- ama React Native'in
// yerlesik `Image`i SVG basmiyor ve bu projede `react-native-svg`
// ya da `expo-image` YOK. Yani iOS/Android'de kart SESSIZCE bos
// kalirdi ve bunu olcemezdim. Tam olarak bu dosyanin konusu.
//
// YORUMLAR AYIKLANIYOR. Bu depoda IKI KEZ ayni tuzaga dusuldu:
// bir kural dosya adini YORUMDA bulup "cagriliyor" sandi, bir
// digeri `allow-same-origin`i kendi aciklamasinda yakaladi. Olcut
// daima KOD olmali.
const _yorumsuz = (m) =>
  m.replace(/\/\*[\s\S]*?\*\//g, " ")
    .replace(/\{\s*\/\*[\s\S]*?\*\/\s*\}/g, " ")
    .replace(/^\s*\/\/.*$/gm, " ");

const bilesen = fs.readFileSync(path.join(KOK, "src", "bilesen.tsx"), "utf8");
const bilesenKod = _yorumsuz(bilesen);

// `Amblem` govdesi: tanimdan sonraki ilk `export function`a kadar.
const _amBas = bilesenKod.indexOf("export function Amblem(");
const _amSon = bilesenKod.indexOf("export function", _amBas + 10);
const amblemGovde = _amBas >= 0
  ? bilesenKod.slice(_amBas, _amSon > _amBas ? _amSon : undefined)
  : "";

dogru("Amblem bileseni VAR", amblemGovde.length > 0);
dogru("Amblem View+Text ile ciziliyor",
  /<View/.test(amblemGovde) && /<Text/.test(amblemGovde));
// ASIL KURAL: govdede Image/SVG/varlik adresi GECMIYOR.
dogru("Amblem `Image` KULLANMIYOR (yerlide SVG basmaz)",
  !/\bImage\b/.test(amblemGovde));
dogru("Amblem `varlikAdresi` CAGIRMIYOR (dosya degil veri)",
  !/varlikAdresi/.test(amblemGovde));
dogru("Amblem govdesinde `.svg` GECMIYOR",
  !/\.svg/.test(amblemGovde));
// EKSIK VERIDE KARO BASILMIYOR.
//
// Besleme kapisi (sozlesme) bos renk/etiket tasiyan kaydi zaten
// eliyor; ama bilesen BUNA GUVENMEMELI -- ikinci bir besleme yolu
// ya da onbellekten gelen eski bir kayit, icinde yazi olmayan
// renkli bir kutu ya da saydam bir bosluk basardi.
//
// Mutasyon (M6) tam buradan kacmisti: gercek veride iki alan hep
// dolu oldugu icin korumayi sokmek hicbir sinamayi dusurmuyordu.
dogru("Amblem eksik veride `null` donuyor",
  /if\s*\(\s*!\s*kod\s*\|\|\s*!\s*renk\s*\)\s*return null/
    .test(amblemGovde));

// AMBLEM ALANI HICBIR YERDE GORSEL KAYNAGI OLMUYOR.
//
// Yukaridaki kural yalnizca bilesenin KENDISINE bakiyor; alan baska
// bir ekranda dogrudan `Image`a verilebilirdi. Olcut `varlikAdresi`
// cagrilarinin ARGUMANI -- dosyanin tamami degil.
const _ekranlar = [];
const _gez = (dizin) => {
  for (const ad of fs.readdirSync(dizin)) {
    const tam = path.join(dizin, ad);
    if (fs.statSync(tam).isDirectory()) {
      if (ad !== "node_modules") _gez(tam);
    } else if (/\.tsx?$/.test(ad)) _ekranlar.push(tam);
  }
};
for (const d of ["src", "app"]) {
  const tam = path.join(KOK, d);
  if (fs.existsSync(tam)) _gez(tam);
}
let amblemGorsel = 0;
for (const f of _ekranlar) {
  const k = _yorumsuz(fs.readFileSync(f, "utf8"));
  for (const m of k.matchAll(/varlikAdresi\(([^)]*)\)/g)) {
    if (/amblem(?!_)/.test(m[1])) amblemGorsel += 1;
  }
}
dogru("`amblem` alani hicbir yerde gorsel kaynagi DEGIL",
  amblemGorsel === 0);
// ATILLIK: tarayici gercekten dosya buldu mu ve `varlikAdresi`
// cagrisi gercekten var mi? Yoksa ustteki iddia bos gecer.
dogru(`tarayici ${_ekranlar.length} kaynak dosyasi gordu`,
  _ekranlar.length >= 5);
let _vaCagri = 0;
for (const f of _ekranlar) {
  _vaCagri += (_yorumsuz(fs.readFileSync(f, "utf8"))
    .match(/varlikAdresi\(/g) || []).length;
}
dogru(`varlikAdresi gercekten cagriliyor (${_vaCagri})`, _vaCagri >= 1);

// SVG CIZEN PAKET YOKSA KURAL GECERLI KALIR.
//
// Birisi `react-native-svg` eklerse bu kuralin gerekcesi degisir ve
// o zaman BILINCLI olarak gozden gecirilmeli. Bu yuzden varsayim
// sinaniyor, sessizce dogru kabul edilmiyor.
const _pkg = JSON.parse(
  fs.readFileSync(path.join(KOK, "package.json"), "utf8"));
const _bag = Object.keys(_pkg.dependencies || {});
dogru("SVG cizen paket yok -- kuralin dayanagi duruyor",
  !_bag.includes("react-native-svg") && !_bag.includes("expo-image"));

console.log("");
console.log("Bilanco serisi: kalem secici");

// NEDEN BURADA, OLCUMDE DEGIL
// Secicinin KENDISI web cikisinda olculebilir (dokunma hedefi,
// erisilebilir ad) ama olcum CANLI beslemeyi cekiyor: `TABAN` sabit.
// Yani olcum, yayindaki beslemenin durumuna bagli ve bugun yeni alan
// henuz yayimlanmamissa secici hic cizilmez. Kural o yuzden kaynakta.
//
// OLCULDU (2026-12-16): besleme donem basina bes kalem tasiyor,
// ekran yalnizca hasilati gosteriyordu -- 8.586 degerin 6.653'u
// (%77) cekilip hicbir yerde gorunmuyordu.
const bilEkran = fs.readFileSync(
  path.join(KOK, "app", "bilanco", "[kod].tsx"), "utf8");

// TABLO VE CIZIM SECILI KALEMI OKUYOR, SABIT BIR ALANI DEGIL.
// Mutasyonun en sinsi hali budur: secici cizilir, dokunulur, sayac
// degisir ama tablo hep hasilati gosterir.
dogru("seri tablosu SECILI kalemi basiyor",
  /s\.metin\?\.\[secili\]/.test(bilEkran));
dogru("kivilcim SECILI kalemden cizilyor",
  /\.map\(\(s\) => s\[secili\]\)/.test(bilEkran));
dogru("kutu basligi SECILI kalemin adini yaziyor",
  /seciliAd\.toLocaleUpperCase/.test(bilEkran));

// TAKVIM GERCEKLESENI HAM BASILMIYOR. Olculdu (2026-12-16, gercek
// tarayici): "AÇIKLANAN 5.744303361711701 %" ve "2026-11-01". Metin
// beslemeden (`gerceklesen.metin`, sitenin `olcum` suzgeci) geliyor.
{
  // `KOK`, `import.meta.dirname` DEGIL: mutasyon kapisi agacin bozulmus
  // KOPYASINI `--kok` ile veriyor. Ilk yazimda gercek dizine bakildi ve
  // kapi "ELEMEDI" dedi -- kural bozmaya kordu.
  const _tk = fs.readFileSync(path.join(KOK, "app", "takvim.tsx"), "utf8");
  dogru("takvim gerceklesen degeri HAM basmiyor",
    !/\{o\.gerceklesen\.deger\b/.test(_tk));
  dogru("takvim gerceklesen metnini beslemeden basiyor",
    /o\.gerceklesen\.metin/.test(_tk));
  dogru("takvim donemi ISO basmiyor",
    !/\{o\.gerceklesen\.donem\}/.test(_tk));
  // ACIKLANMIS YAYININ "SU OLURSA" DALLARI. Olculdu (2026-12-17): iki
  // gun once aciklanmis UFE iki dali birden gosteriyordu.
  dogru("takvim dallari gorunenDallar'dan ciziyor",
    /\{dallar\.map\(\(dal/.test(_tk) && !/o\.dallar\.map\(\(dal/.test(_tk)
    && /if \(!o\.aciklandi\) return o\.dallar/.test(_tk));
  // SURPRIZ YONU HAM KARSILASTIRILMIYOR. Uretici "ust"/"alt"/"tam"
  // yaziyor; "ustunde" ile ham karsilastirma her surprizi "altında"
  // basiyordu.
  dogru("takvim surpriz yonunu ham karsilastirmiyor",
    !/o\.surpriz\.yon ===/.test(_tk));
  // SAATI GECEN, SONUCU GELMEYEN KALEM ISARETLI. Olculdu (2026-12-18):
  // seri bagi olmayan ECB karari ertesi gun yaklasan gibi duruyordu.
  // Kontrol cihaz saatiyle: besleme bayatlasa da dogru kalmali.
  // OLCUM DAL BLOGUNUN DISINDA. Icindeyken aciklanmis yayinda (dal
  // kalmayinca) cumle de kayboluyordu (olculdu, 2026-12-18). Ölçüt:
  // dal blogu acilisindan olcum satirina kadar her "? (" kapanmis olmali.
  {
    const i = _tk.indexOf("{dallar.length > 0 ? (");
    const j = _tk.indexOf("{olcum ? (");
    const ara = i >= 0 && j > i ? _tk.slice(i, j) : "";
    const acik = (ara.match(/\? \(/g) || []).length;
    const kapali = (ara.match(/\) : null\}/g) || []).length;
    dogru("takvim olcumu dal blogunun disinda", ara && acik === kapali);
  }
  dogru("takvim saati gecen kalemi isaretliyor",
    /!o\.aciklandi && saatiGecti\(o\.an\)/.test(_tk)
      && /Date\.now\(\)/.test(_tk));
}

// ISO GUN OKURA HAM GITMIYOR. Olculdu (2026-12-16, gercek tarayici):
// senaryo karti "2026-08-06", ana sayfa "İçerik 2026-12-16 tarihinde",
// profil gecmisi ayni bicim -- uc ekran, ayni kalip. Ekranda
// `.slice(0, 10)` ile kesilen bir an `tarihTR(...)` icinde olmali.
{
  const _ham = [];
  const yig = [path.join(KOK, "app"), path.join(KOK, "src")];
  while (yig.length) {
    const y = yig.pop();
    if (!fs.existsSync(y)) continue;
    for (const g of fs.readdirSync(y, { withFileTypes: true })) {
      const tam = path.join(y, g.name);
      if (g.isDirectory()) { yig.push(tam); continue; }
      if (!g.name.endsWith(".tsx")) continue;
      fs.readFileSync(tam, "utf8").split("\n").forEach((s, i) => {
        if (/\.slice\(0, ?10\)/.test(s) && !/tarihTR\(.*\.slice\(0, ?10\)/.test(s))
          _ham.push(`${g.name}:${i + 1}`);
      });
    }
  }
  dogru("ekranlarda ISO gun tarihTR'siz basilmiyor" +
    (_ham.length ? " -- " + _ham.join(", ") : ""), _ham.length === 0);
}

// BOS DONEM KIVILCIMDA YERINI KORUYOR. Olculdu (2026-12-16, gercek
// tarayici): bos donem diziden ATILIYORDU; ATLAS'ta FAVÖK son
// ceyrekte bos, cubuklar sikisti ve VURGU tablonun "—" yazdigi son
// donem yerine 2026 2. ceyrege dustu. Hasilat her donemde dolu
// oldugu icin secici gelene kadar gorunmedi.
dogru("kivilcim bos donemi ATMIYOR (null yuva olarak tasiniyor)",
  /\? x : null\)\)/.test(bilEkran)
  && !/cizim = seri[\s\S]{0,200}\.filter\(/.test(bilEkran));
dogru("kivilcim null yuvayi cubuksuz bos alan olarak ciziyor",
  /v === null \?/.test(bilEkran));

// SECENEKLER BESLEMEDEN, TURETILEREK DEGIL. `olcumler` EN SON
// DONEMDEN kuruluyor; seri onceki donemleri de tasiyor (olculdu:
// ATLAS ve SANEL'de FAVÖK son ceyrekte bos, seride dolu).
dogru("secenekler `seri_alanlari` alanindan okunuyor",
  /v\?\.seri_alanlari\?\.length/.test(bilEkran));

// SURUM KAYMASI: alan yoksa ESKI DAVRANIS kalmali, kutu kaybolmamali.
// Uygulama canli beslemeyi cekiyor ve magaza surumu ile besleme ayni
// anda degismiyor.
dogru("alan yoksa hasilata dusen geri dusus var",
  /o\.alan === SERI_ALANI/.test(bilEkran));

// KUTU CIZIME DEGIL SERIYE BAGLI. Kosul `cizim.length >= 3` olsaydi,
// noktasi az olan bir kalem secildiginde kutu -- ve icindeki SECICI --
// kaybolur, okur geri DONEMEZDI.
dogru("kutu kosulu secili kalemin nokta sayisina bagli DEGIL",
  /alanlar\.length > 0 && seri\.length > 0/.test(bilEkran));

// TEK KALEMDE SECICI CIZILMIYOR: secenegi olmayan bir secici
// dokunulabilir gorunup hicbir sey yapmaz.
dogru("secici yalnizca birden cok kalem varken ciziliyor",
  /alanlar\.length > 1 \?/.test(bilEkran));

// DOKUNMA HEDEFI 44x44 (WCAG 2.5.8) -- bu deponun kendi kurali.
// Yazi 13 px oldugundan yukseklik DOLGUDAN gelmez; `erisim_olcumu`
// bir kez 34x35 olcmustu ve kaynakta hicbir sey yanlis gorunmuyordu.
const _sec = bilEkran.slice(bilEkran.indexOf("  secici: {"));
const _secSonu = _sec.indexOf("},");
dogru("secici dokunma hedefi minHeight 44",
  _secSonu > 0 && /minHeight:\s*44/.test(_sec.slice(0, _secSonu)));
dogru("secici dokunma hedefi minWidth 44",
  _secSonu > 0 && /minWidth:\s*44/.test(_sec.slice(0, _secSonu)));

// ERISILEBILIR AD VE SECILI DURUMU. Adsiz bir dugme ekran
// okuyucuda "dugme" diye okunur; secili durumu bildirilmezse
// gormeyen okur hangi kalemin acik oldugunu bilemez.
dogru("secici erisilebilir ad tasiyor",
  /accessibilityLabel=\{`\$\{a\.ad\}/.test(bilEkran));
dogru("secici secili durumunu bildiriyor",
  /accessibilityState=\{\{ selected: acik \}\}/.test(bilEkran));

// ROL "tab" OLMALI VE `aria-selected` VERILMELI -- OLCULDU.
//
// Ilk yazimda rol "button" ve yalnizca `accessibilityState` vardi.
// GERCEK TARAYICIDA olctugumde `aria-selected` DOM'a HIC yazilmamisti
// (oznitelikler: aria-label, role, tabindex, type, style). Yani
// secili kalemin tek isareti RENKTI ve ekran okuyucu hangisinin
// acik oldugunu soyleyemiyordu.
//
// Iki sebep, ikisi de olcumle bulundu:
//   1. react-native-web `accessibilityState`i DEGIL duz
//      `aria-selected` propunu okuyor (`createDOMProps`).
//   2. `aria-selected` `role="button"` uzerinde GECERSIZ ARIA --
//      yalnizca tab/option/row/gridcell'de anlamli.
//
// Bu iki iddia tam o kusuru tutuyor; renk tabanli "secili" izlenimi
// bir daha sessizce geri gelemez.
dogru("secici rolu tab (button DEGIL)",
  /accessibilityRole="tab"/.test(bilEkran)
  && !/accessibilityRole="button"[^]{0,400}setSecilenAlan/.test(bilEkran));
dogru("secici `aria-selected` veriyor (web bunu okuyor)",
  /aria-selected=\{acik\}/.test(bilEkran));
dogru("secici satiri tablist",
  /accessibilityRole="tablist"/.test(bilEkran));

console.log("");
console.log("Olcum araci uygulamanin ROLLERINI kapsiyor mu");

// OLCULDU (2026-12-16). Secici satirina `accessibilityRole="tab"`
// eklendi ve `erisim_olcumu.mjs` o bes dugmeyi HIC GORMEDI: secicisi
// yalnizca button/link/button/a/input sorguluyordu. Arac "0 adsiz,
// 0 kucuk hedef" yaziyordu -- dogru bir cumle degil, SAYMADIGI
// hedefler hakkinda sessizlik.
//
// Olcum aracinin kor noktasi, kusurun saklandigi yerdir. Bu iddia
// uygulamada KULLANILAN her rolun arac tarafindan SORGULANDIGINI
// tutuyor: yeni bir rol eklenip araca yazilmazsa kirmizi yanar.
//
// Rol listesi KAYNAKTAN cikariliyor, elle yazilmiyor -- elle yazilan
// bir liste tam da burada ayrisirdi.
const _olcumKaynagi = fs.readFileSync(
  path.join(KOK, "erisim_olcumu.mjs"), "utf8");
const _roller = new Set();
for (const d of ["app", "src"]) {
  const kok = path.join(KOK, d);
  const yig = [kok];
  while (yig.length) {
    const y = yig.pop();
    if (!fs.existsSync(y)) continue;
    for (const g of fs.readdirSync(y, { withFileTypes: true })) {
      const tam = path.join(y, g.name);
      if (g.isDirectory()) { yig.push(tam); continue; }
      if (!/\.(tsx|ts)$/.test(g.name)) continue;
      const metin = fs.readFileSync(tam, "utf8");
      for (const m of metin.matchAll(/accessibilityRole="([a-z]+)"/g)) {
        _roller.add(m[1]);
      }
    }
  }
}
// Sarmalayici roller dokunulabilir DEGIL: olculecek bir hedef
// uretmiyorlar, yalnizca yapi bildiriyorlar.
const _YAPISAL = new Set(["tablist", "header", "summary", "list",
                          "none", "image", "text", "heading", "alert"]);
const _olculmeyen = [..._roller].filter(
  (r) => !_YAPISAL.has(r) && !_olcumKaynagi.includes(`[role="${r}"]`));
dogru(`olcum araci dokunulabilir rollerin HEPSINI sorguluyor `
  + `(${[..._roller].sort().join(", ")})`, _olculmeyen.length === 0);
if (_olculmeyen.length) {
  console.log(`         olcum disinda kalan rol: ${_olculmeyen.join(", ")}`);
}

console.log("");
if (dusen.length) {
  console.error(`DUSTU (${dusen.length}):`);
  for (const d of dusen) console.error(`  - ${d}`);
  process.exit(1);
}
console.log(`TUM KAYNAK SINAMALARI GECTI (${gecti})`);
