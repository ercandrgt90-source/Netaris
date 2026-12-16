// BESLEME <-> UYGULAMA SOZLESMESI
//
// NEDEN BU SINAMA VAR
// Uygulama `/v1/*.json` icindeki alan adlarina gore yaziliyor.
// Python tarafinda bir alan adi degisirse ya da bir alan dusurulurse
// TypeScript BUNU GORMEZ: JSON calisma aninda geliyor, tip denetimi
// derleme aninda kosuyor. Sonuc sessiz: ekranda bos bir satir, ya da
// `undefined` yazisi.
//
// Bu depoda tam bu sinif birkac kez yasandi: kural bir yerde
// duzeldi, ona bagli oteki yer sessizce ayristi.
//
// NE SINANIYOR
// Uretilmis gercek cikti (`site/cikti/v1/`) okunuyor ve uygulamanin
// OKUDUGU her alanin var oldugu dogrulaniyor. Ag kullanilmiyor.
//
// KOSTURMA
//   node mobil/sozlesme-sinamasi.mjs

import fs from "node:fs";
import path from "node:path";
import process from "node:process";

// VARSAYILAN: yerel uretilmis cikti. `--kok <dizin>` ile BASKA bir
// besleme kopyasi da sinanabilir -- ornegin uretimden indirilmis
// olani. Yerelde gecip CANLIDA bozuk olan bir besleme mumkun:
// dagitim eksik dosya yukleyebilir, eski surum kalabilir. "Yerelde
// calisiyor" bu depoda yeterli bir cumle degil.
const _i = process.argv.indexOf("--kok");
const KOK = _i > 0 && process.argv[_i + 1]
  ? path.resolve(process.argv[_i + 1])
  : path.resolve(import.meta.dirname, "..", "site", "cikti", "v1");
// Gelir tablosu akisi -- `bilanco_besleme.SERI_ALANLARI` ile AYNI
// sira. Burada yeniden sıralamak degil, beslemenin sirasini
// DOGRULAMAK icin duruyor.
const AKIS = ["hasilat", "brut_kar", "faaliyet_kari", "favok", "net_kar"];
let gecti = 0;
const dusen = [];

function oku(goreli) {
  const p = path.join(KOK, goreli);
  if (!fs.existsSync(p)) return null;
  return JSON.parse(fs.readFileSync(p, "utf8"));
}

function dogrula(ad, nesne, alanlar) {
  if (!nesne) {
    dusen.push(`${ad}: dosya YOK`);
    return;
  }
  for (const [alan, tur] of Object.entries(alanlar)) {
    const d = nesne[alan];
    if (d === undefined) {
      dusen.push(`${ad}: "${alan}" alani YOK`);
      continue;
    }
    // `null` bilincli olarak izinli oldugu yerler var (skor, sonraki).
    if (d === null && tur.endsWith("?")) {
      gecti += 1;
      continue;
    }
    const gercek = Array.isArray(d) ? "array" : typeof d;
    const beklenen = tur.replace(/\?$/, "");
    if (gercek !== beklenen) {
      dusen.push(
        `${ad}: "${alan}" turu ${gercek}, beklenen ${beklenen}`,
      );
      continue;
    }
    gecti += 1;
  }
}

if (!fs.existsSync(KOK)) {
  console.error(`besleme bulunamadi: ${KOK}`);
  console.error("Once siteyi uretin: python site/insa.py");
  process.exit(1);
}

console.log("");
console.log("1. surum.json");
const surum = oku("surum.json");
dogrula("surum", surum, {
  surum: "number",
  uretildi: "string",
  onek: "string",
  sayfa_boyu: "number",
  beslemeler: "object",
});
if (surum) {
  for (const b of ["haber", "analiz", "piyasa", "one_cikan", "tel",
                   "bilanco"]) {
    if (!surum.beslemeler[b]) dusen.push(`surum: "${b}" beslemesi bildirilmemis`);
    else gecti += 1;
  }
  // TEL AKISI STATIK OLMAMALI: kopyalanmis bir "canli" akis, insa
  // aninda donmus demektir.
  if (surum.beslemeler.tel?.statik !== false) {
    dusen.push("surum: tel beslemesi statik isaretli -- canli akis kopyalanmis");
  } else gecti += 1;
}

console.log("2. piyasa.json");
const piyasa = oku("piyasa.json");
dogrula("piyasa", piyasa, {
  veri_tarihi: "string",
  canli_degil: "boolean",
  aciklama: "string",
  kalemler: "array",
});
if (piyasa) {
  // CANLI IDDIA EDILMEMELI.
  if (piyasa.canli_degil !== true) {
    dusen.push("piyasa: canli_degil true DEGIL -- gecikmeli veri canli sunulur");
  } else gecti += 1;

  // LISANSSIZ SERI KACMAMALI. Kume Python tarafindan eleniyor; bu
  // sinama ciktida IKINCI bir kapi.
  // `veri_tarihi` NE DEMEK -- anlami burada sabitleniyor.
  //
  // Olculdu (2026-11-01): `veri_tarihi` 2026-10-30 iken seritte
  // 2026-11-02 tarihli USD/TRY duruyordu. Uretici bilincli
  // davraniyor -- TCMB bir sonraki is gununun kurunu ONCEDEN
  // yayimliyor ve ILERI tarihli bir kalem butun seridi
  // etiketlememeli (gerekce `insa.serit_veri_tarihi` icinde).
  //
  // Ama uygulama bu degeri "seritteki EN YENI veri" diye
  // sunuyordu; ileri tarihli kalem varken bu cumle YANLIS. Once
  // anlami sabitliyoruz, sonra etiket ona gore yazilabilir:
  //
  //   veri_tarihi = GELECEK OLMAYAN kalemlerin en yenisi
  //   veri_tarihi'nden YENI her kalem ILERI tarihli olmali
  // OLCUT "BUGUN" DEGIL, BESLEMENIN KENDI INSA TARIHI.
  //
  // Besleme statik bir eser: 1 Kasim'da uretilen bir kopya gunlerce
  // yayinda kalabiliyor. TCMB bir sonraki is gununun kurunu onceden
  // yayimladigi icin, insa aninda ILERI tarihli olan kalem ertesi
  // gun GECMIS tarihli oluyor ve "bugun"e gore olcen kural, dogru
  // uretilmis bir beslemeyi kirmizi gosteriyordu (olculdu: 1 Kasim
  // ciktisi 3 Kasim'da dort sinamayi dusurdu).
  //
  // Dogru soru: URETILDIGI ANDA etiket dogru muydu?
  const _insa = String((surum && surum.uretildi) || "").slice(0, 10);
  const _bugun = _insa || new Date().toISOString().slice(0, 10);
  const _tarihler = piyasa.kalemler
    .map((k) => String(k.tarih || "")).filter(Boolean);
  const _gecmis = _tarihler.filter((t) => t <= _bugun);
  if (_gecmis.length) {
    const _enYeni = _gecmis.reduce((a, b) => (a > b ? a : b));
    if (piyasa.veri_tarihi !== _enYeni) {
      dusen.push(`piyasa: veri_tarihi ${piyasa.veri_tarihi}, gelecek `
        + `olmayan kalemlerin en yenisi ${_enYeni}`);
    } else gecti += 1;
  }
  const _sonrakiler = _tarihler.filter((t) => t > String(piyasa.veri_tarihi));
  const _gecmiste = _sonrakiler.filter((t) => t <= _bugun);
  if (_gecmiste.length) {
    dusen.push(`piyasa: veri_tarihi'nden YENI ama ileri tarihli DEGIL `
      + `${_gecmiste.length} kalem -- etiket gercekten yanlis`);
  } else gecti += 1;

  const YASAK = ["SP500", "DJIA", "NASDAQCOM", "VIXCLS"];
  const kacak = piyasa.kalemler.filter((k) => YASAK.includes(k.kod));
  if (kacak.length) {
    dusen.push(
      `piyasa: LISANSSIZ seri ciktida: ${kacak.map((k) => k.kod).join(", ")}`,
    );
  } else gecti += 1;

  if (piyasa.kalemler.length === 0) {
    dusen.push("piyasa: hic kalem yok");
  } else {
    dogrula("piyasa.kalem[0]", piyasa.kalemler[0], {
      kod: "string",
      ad: "string",
      deger: "string",
      fark: "string",
      yon: "string",
      tarih: "string",
      bayat: "boolean",
      gun: "number",
      ritim: "string",
    });
    // HER KALEM KENDI VERI TARIHINI TASIMALI: sayi tek basina canli
    // fiyat izlenimi veriyor.
    const tarihsiz = piyasa.kalemler.filter((k) => !k.tarih);
    if (tarihsiz.length) {
      dusen.push(
        `piyasa: ${tarihsiz.length} kalem veri tarihi tasimiyor ` +
          `(${tarihsiz.map((k) => k.kod).join(", ")})`,
      );
    } else gecti += 1;
  }
}

console.log("3. one-cikan.json");
const one = oku("one-cikan.json");
dogrula("one-cikan", one, {
  surum: "number",
  uretildi: "string",
  kaynak: "string",
  haberler: "array",
  analizler: "array",
});

console.log("4. haber listesi ve detayi");
const hliste = oku("haber/sayfa-1.json");
dogrula("haber/sayfa-1", hliste, {
  surum: "number",
  sayfa: "number",
  sayfa_sayisi: "number",
  toplam_kayit: "number",
  sonraki: "string?",
  ogeler: "array",
});
if (hliste?.ogeler?.length) {
  dogrula("haber ozeti", hliste.ogeler[0], {
    tur: "string",
    slug: "string",
    yol: "string",
    baslik: "string",
    ozet: "string",
    konu: "string",
    kurum: "string",
    kurum_tam: "string",
    ticari: "boolean",
    kaynak_adres: "string",
    tarih: "string",
    foto: "string",
    foto_atif: "string",
  });
  const detay = oku(`haber/${hliste.ogeler[0].slug}.json`);
  dogrula("haber detayi", detay, {
    baslik_kaynak: "string",
    kaynak_ozeti: "string",
    neden_onemli: "string",
    kanallar: "array",
    cevrildi: "boolean",
    dil: "string",
    tarih_gorunur: "string",
  });

  // ATIF KURALLARI CIKTIDA DA GECERLI.
  const atifsizFoto = hliste.ogeler.filter((h) => h.foto && !h.foto_atif);
  if (atifsizFoto.length) {
    dusen.push(`haber: ${atifsizFoto.length} kayitta atifsiz fotograf`);
  } else gecti += 1;

  const atifsizTicari = hliste.ogeler.filter(
    (h) => h.ticari && !(h.kurum && h.kaynak_adres),
  );
  if (atifsizTicari.length) {
    dusen.push(`haber: ${atifsizTicari.length} ticari kayit atifsiz`);
  } else gecti += 1;

  // TARIH ISO OLMALI: uygulama siralama ve bicimlendirme icin ISO
  // bekliyor. Gorüntü bicimli tarih sessizce yanlis sira uretir.
  const ISO = /^\d{4}-\d{2}-\d{2}$/;
  const bozukTarih = hliste.ogeler.filter((h) => h.tarih && !ISO.test(h.tarih));
  if (bozukTarih.length) {
    dusen.push(`haber: ${bozukTarih.length} kayitta ISO olmayan tarih`);
  } else gecti += 1;
}

console.log("5. analiz listesi ve detayi");
const aliste = oku("analiz/sayfa-1.json");
dogrula("analiz/sayfa-1", aliste, {
  sayfa: "number",
  sayfa_sayisi: "number",
  ogeler: "array",
});
if (aliste?.ogeler?.length) {
  dogrula("analiz ozeti", aliste.ogeler[0], {
    tur: "string",
    slug: "string",
    yol: "string",
    baslik: "string",
    ozet: "string",
    sirket: "string",
    kod: "string",
    sektor: "string",
    donem: "string",
    kategori: "string",
    tarih: "string",
    skor: "string?",
    okuma_dk: "number",
    yazar: "string",
    unvan: "string",
    imzali: "boolean",
    kurgusal: "boolean",
    amblem: "string",
    amblem_renk: "string",
    amblem_kod: "string",
    foto: "string",
    foto_atif: "string",
  });
  const detay = oku(`analiz/${aliste.ogeler[0].slug}.json`);
  dogrula("analiz detayi", detay, {
    govde_html: "string",
    kapsam: "string",
    veri_kaynagi: "string",
    kaynaklar: "array",
    kriterler: "array",
    bolumler: "array",
    sayimlar: "array",
    kelime: "number",
  });
  // SLUG BOS OLAMAZ: bos slug "/analiz//" gibi bozuk bir adres ve
  // detay dosyasi da yazilmiyor -- karta dokunan okur 404 gorur.
  const slugsuz = aliste.ogeler.filter((a) => !a.slug);
  if (slugsuz.length) {
    dusen.push(`analiz: ${slugsuz.length} kayitta slug bos`);
  } else gecti += 1;

  // BOLUM BASLIGI BOS OLAMAZ.
  //
  // "Alan var" ile "alan dolu" ayri seyler. Tip denetimi `bolumler`i
  // dizi diye gordu ve gecti; icindeki her baslik BOSTU. Olculdu
  // (2026-11-01): 241 analiz kaydinin 241'inde, 1438 bolumun
  // 1438'inde. Sebep anahtar uyusmazligiydi -- uretici `ad` yaziyor,
  // besleme `baslik` okuyordu -- ve eksik anahtar bos dizgeye
  // dondugu icin hicbir yerde hata vermedi.
  //
  // Govdede baslik VARSA bolum listesi de dolu olmali: ikisi ayni
  // kaynaktan uretiliyor.
  // ORNEK DEGIL TUM URETILEN ESER TARANIYOR.
  //
  // Once yalnizca `sayfa-1.json` icindeki 24 kayda bakiyordu.
  // Olculdu: beslemede 285 analiz detayi var, yani kapi %92'sini
  // hic gormuyordu -- bozuk bir kaydi bilerek yerlestirip sinadim,
  // sinama YESIL dondu. Bir kapinin ornekleme bakmasi, bakmamasina
  // yakin bir guvence veriyor.
  let bosBaslik = 0;
  let bolumlu = 0;
  let govdeliAmaBolumsuz = 0;
  let taranan = 0;
  const _ad = path.join(KOK, "analiz");
  const _dosyalar = fs.existsSync(_ad)
    ? fs.readdirSync(_ad).filter(
        (f) => f.endsWith(".json") && !f.startsWith("sayfa-"))
    : [];
  for (const f of _dosyalar) {
    const d = oku(`analiz/${f}`);
    if (!d) continue;
    taranan += 1;
    const h2 = ((d.govde_html || "").match(/<h2[\s>]/g) || []).length;
    const b = Array.isArray(d.bolumler) ? d.bolumler : [];
    if (b.length) {
      bolumlu += 1;
      bosBaslik += b.filter((x) => !((x && x.baslik) || "").trim()).length;
    } else if (h2 > 0) {
      govdeliAmaBolumsuz += 1;
    }
  }
  if (bosBaslik) {
    dusen.push(`analiz: ${bosBaslik} bolum basligi BOS `
      + `(${bolumlu} kayitta bolum listesi var)`);
  } else gecti += 1;
  if (govdeliAmaBolumsuz) {
    dusen.push(`analiz: ${govdeliAmaBolumsuz} kayitta govdede <h2> var `
      + `ama bolum listesi bos`);
  } else gecti += 1;
  // ATILLIK: hic bolum gormediysek yukaridaki iki kontrol bos gecer.
  if (bolumlu === 0) {
    dusen.push("analiz: hicbir kayitta bolum listesi yok -- "
      + "kontrol bos donuyor");
  } else gecti += 1;
  // KAPSAM: LISTELENEN her kaydin detayi VAR MI.
  //
  // Once "taranan < sayfa-1'deki kayit sayisi" diye soruluyordu ve
  // bu YANLIS soruydu: butun dosyalarin sayisini TEK sayfanin
  // kaydiyla kiyasliyor. Olculdu -- iki detay dosyasi silindi,
  // kural otmedi (283 >= 24). Dogru soru, listedeki her slug'in
  // dosyasinin durup durmadigi; eksik detay, karta dokunan okur
  // icin dogrudan bos ekran demek.
  const _sayfaSayisi = Number(aliste.sayfa_sayisi) || 1;
  const _listelenen = new Set();
  for (let _s = 1; _s <= _sayfaSayisi; _s += 1) {
    const _sf = _s === 1 ? aliste : oku(`analiz/sayfa-${_s}.json`);
    for (const _o of (_sf && _sf.ogeler) || []) {
      if (_o && _o.slug) _listelenen.add(String(_o.slug));
    }
  }
  const _eksik = [..._listelenen].filter(
    (sl) => !fs.existsSync(path.join(_ad, sl + ".json")));
  if (_eksik.length) {
    dusen.push(`analiz: listelenen ${_eksik.length} kaydin detayi YOK: `
      + _eksik.slice(0, 5).join(", "));
  } else gecti += 1;
  // TARAMA, BULDUGU HER DOSYAYI KAPSAMALI.
  //
  // Bu, yukaridaki kuralla ayni sey DEGIL ve ikisi bilerek ayri:
  // "listelenen her kaydin dosyasi var mi" veriye, "buldugum her
  // dosyaya baktim mi" TARAYICININ KENDISINE bakiyor. Once ikisi
  // tek kosulda birlesikti ve ayni senaryoda ikisi de otuyordu --
  // yani birini sokmek hicbir sinamayi dusurmuyordu (olculdu, iki
  // mutasyon kacti).
  if (taranan !== _dosyalar.length) {
    dusen.push(`analiz: ${_dosyalar.length} detay dosyasi bulundu ama `
      + `${taranan} tanesi tarandi`);
  } else gecti += 1;
  // AMBLEM VERISI EKSIKSE KART SESSIZCE GORSELSIZ KALIR.
  //
  // Beslemedeki 373 analizin 373'unde `foto` BOS; kartin tek gorseli
  // amblem. Uygulama onu SVG'den degil VERIDEN ciziyor
  // (`bilesen.Amblem`) cunku React Native'in `Image`i SVG basmiyor
  // ve bu projede SVG cizen paket yok.
  //
  // Bilesen iki alandan biri eksikse `null` donuyor -- yani eksik
  // alan HATA VERMEZ, kart yalnizca gorselsiz kalir. Tam olarak bu
  // yuzden kapi burada: "alan var" ile "alan DOLU" ayri seyler ve bu
  // depoda bolum basliklari tam boyle sessizce bos gitti (1438 adet).
  //
  // ORNEK DEGIL TUM SAYFALAR taraniyor.
  let amblemli = 0;
  let renksiz = 0;
  let kodsuz = 0;
  let bozukRenk = 0;
  let kayitTaranan = 0;
  const _sayfaN = Number(aliste.sayfa_sayisi) || 1;
  for (let _s = 1; _s <= _sayfaN; _s += 1) {
    const _sf = _s === 1 ? aliste : oku(`analiz/sayfa-${_s}.json`);
    for (const o of (_sf && _sf.ogeler) || []) {
      if (!o) continue;
      kayitTaranan += 1;
      if (!String(o.amblem || "").trim()) continue;
      amblemli += 1;
      const r = String(o.amblem_renk || "").trim();
      const k = String(o.amblem_kod || "").trim();
      // IKI KURAL AYRI, `else if` DEGIL -- OLCULDU (mutasyon M7).
      //
      // Once "bos mu" ile "gecerli mi" tek zincirdeydi ve bos deger
      // ZATEN duzenli ifadeyi de dusuruyordu. Yani "bos" kuralini
      // sokmek hicbir senaryoyu kirmiziya dondurmuyordu: mutasyon
      // KACTI. Bu depoda ayni tuzaktan daha once iki mutasyon
      // kacmisti (kapsam kurallari).
      //
      // Ayrildiklarinda her birinin KENDI senaryosu oluyor: bos
      // deger yalnizca `renksiz`i, dolu-ama-gecersiz deger yalnizca
      // `bozukRenk`i otturuyor.
      if (!r) renksiz += 1;
      if (r && !/^#[0-9a-fA-F]{6}$/.test(r)) bozukRenk += 1;
      if (!k) kodsuz += 1;
    }
  }
  if (renksiz) {
    dusen.push(`analiz: amblemi olan ${renksiz} kayitta amblem_renk BOS `
      + "-- uygulamada kart gorselsiz kalir");
  } else gecti += 1;
  if (bozukRenk) {
    dusen.push(`analiz: ${bozukRenk} kayitta amblem_renk gecerli bir `
      + "#rrggbb degil");
  } else gecti += 1;
  if (kodsuz) {
    dusen.push(`analiz: amblemi olan ${kodsuz} kayitta amblem_kod BOS `
      + "-- icinde yazi olmayan renkli kutu basilmaz");
  } else gecti += 1;
  // ATILLIK: hic amblemli kayit gormediysek ustteki uc kontrol bos
  // gecer. Olcut sifirdan BUYUK olmasi -- `foto`su olmayan analiz
  // beslemede cogunluk, yani sifir gormek olcumun bozuldugunu
  // gosterir.
  if (amblemli === 0) {
    dusen.push(`analiz: ${kayitTaranan} kayitta hic amblem yok -- `
      + "amblem kontrolleri bos donuyor");
  } else gecti += 1;
  console.log(`    ${taranan} analiz detayi bolum acisindan tarandi`);
  console.log(`    ${amblemli}/${kayitTaranan} kayitta amblem verisi tarandi`);
}

console.log("6. takvim.json");
const takvim = oku("takvim.json");
dogrula("takvim", takvim, {
  surum: "number",
  uretildi: "string",
  saat_dilimi: "string",
  aciklama: "string",
  ogeler: "array",
});
if (takvim) {
  // SAAT DILIMI BESLEMEDE YAZILI OLMALI: bir veri aciklamasinin
  // saati, hangi dilimde oldugu yazilmadan anlamsiz.
  if (!takvim.saat_dilimi) {
    dusen.push("takvim: saat_dilimi BOS -- saatler yorumlanamaz");
  } else gecti += 1;

  if (takvim.ogeler.length === 0) {
    // Bos takvim bir kusur DEGIL (o hafta buyuk yayin olmayabilir),
    // ama sessizce gecilmemeli.
    console.log("    (takvim bos -- alan denetimi atlandi)");
  } else {
    const o = takvim.ogeler[0];
    dogrula("takvim ogesi", o, {
      ad: "string",
      ulke: "string",
      seri: "string",
      onem: "number",
      an: "string",
      yerel: "string",
      gun: "string",
      saat: "string",
      saat_dilimi: "string",
      kesin: "boolean",
      kaynak: "string",
      aciklandi: "boolean",
      dallar: "array",
    });

    // HER OGE KENDI SAAT DILIMINI TASIMALI.
    const dilimsiz = takvim.ogeler.filter((x) => !x.saat_dilimi);
    if (dilimsiz.length) {
      dusen.push(`takvim: ${dilimsiz.length} ogede saat_dilimi yok`);
    } else gecti += 1;

    // SURPRIZ YALNIZCA GERCEK KONSENSUS VARKEN OLMALI.
    //
    // Esik onceki degerse "beklentinin ustunde geldi" demek yanlis:
    // ortada bir beklenti YOK, yalnizca bir onceki rakam var.
    const yanlisSurpriz = takvim.ogeler.filter(
      (x) => x.surpriz && x.esik_kaynak !== "beklenti",
    );
    if (yanlisSurpriz.length) {
      dusen.push(
        `takvim: ${yanlisSurpriz.length} ogede KONSENSUS YOKKEN surpriz`,
      );
    } else gecti += 1;

    // ACIKLANMAMIS VERIDE `gerceklesen` OLMAMALI.
    const sahteAciklama = takvim.ogeler.filter(
      (x) => !x.aciklandi && x.gerceklesen,
    );
    if (sahteAciklama.length) {
      dusen.push(
        `takvim: ${sahteAciklama.length} ogede aciklanmadan gerceklesen var`,
      );
    } else gecti += 1;

    // SIRALAMA: en yakin once.
    const anlar = takvim.ogeler.map((x) => x.an);
    if (anlar.join("|") !== [...anlar].sort().join("|")) {
      dusen.push("takvim: ogeler zamana gore SIRALI DEGIL");
    } else gecti += 1;
  }
}

console.log("7. varlik.json ve varlik detayi");
const vdizin = oku("varlik.json");
dogrula("varlik dizini", vdizin, {
  surum: "number",
  uretildi: "string",
  toplam: "number",
  ogeler: "array",
});
if (vdizin?.ogeler?.length) {
  dogrula("varlik dizin ogesi", vdizin.ogeler[0], {
    kod: "string",
    yol: "string",
    ad: "string",
    tur: "string",
    haber_sayisi: "number",
    veri_var: "boolean",
    deger: "string",
    // Birim LISTEDE de olmali: "29,00" tek basina ne oldugunu
    // soylemiyor. Bos olabilir (oran serilerinde deger zaten "%"
    // tasiyor) ama ALAN bulunmali -- dususu sessiz kalmasin.
    birim: "string",
    yon: "string",
    tarih: "string",
    dosya: "string",
  });

  // DIZIN DETAYIN TAMAMINI TASIMAMALI: 75 varligin butun baglarini
  // ve haberlerini ilk acilista indirmek olurdu.
  const sismis = vdizin.ogeler.filter((x) => x.baglar || x.haberler);
  if (sismis.length) {
    dusen.push(`varlik dizini: ${sismis.length} ogede detay alanlari var`);
  } else gecti += 1;

  // DIZIN HABER SAYISINA GORE SIRALI.
  const say = vdizin.ogeler.map((x) => x.haber_sayisi);
  const sirali = [...say].sort((a, b) => b - a);
  if (say.join("|") !== sirali.join("|")) {
    dusen.push("varlik dizini: haber sayisina gore SIRALI DEGIL");
  } else gecti += 1;

  // DEGERI OLMAYAN OGEDE `deger` BOS OLMALI -- tersi, yayimlanmamasi
  // gereken bir degeri dizinde sizdirmak demek.
  const celiski = vdizin.ogeler.filter((x) => !x.veri_var && x.deger);
  if (celiski.length) {
    dusen.push(
      `varlik dizini: ${celiski.length} ogede veri_var=false AMA deger dolu`,
    );
  } else gecti += 1;

  // DETAY DOSYALARI: ilk ucu acilabilmeli.
  for (const o of vdizin.ogeler.slice(0, 3)) {
    const yol = o.dosya.replace(/^\/v1\//, "");
    const det = oku(yol);
    if (!det) {
      dusen.push(`varlik detayi YOK: ${yol}`);
      continue;
    }
    dogrula(`varlik detayi ${o.kod}`, det, {
      kod: "string",
      yol: "string",
      ad: "string",
      tur: "string",
      aciklama: "string",
      haber_sayisi: "number",
      seri_kodu: "string",
      veri_var: "boolean",
      baglar: "array",
      haberler: "array",
    });
  }

  // LISANS: LISANSSIZ SERIYE BAGLI VARLIGIN DEGERI OLMAMALI.
  //
  // Olculdu (yayinda, duzeltildi): /varlik/nasdaq/, /varlik/sp500/
  // ve /varlik/vix/ sayfalari "26.180 endeks +%0,4" yaziyordu --
  // seriyi yeniden yayimliyorduk ve lisans bizde degil.
  const LISANSSIZ = ["SP500", "DJIA", "NASDAQCOM", "VIXCLS"];
  const kacak = [];
  let bakilan = 0;
  for (const o of vdizin.ogeler) {
    const det = oku(o.dosya.replace(/^\/v1\//, ""));
    if (!det) continue;
    bakilan += 1;
    if (LISANSSIZ.includes(det.seri_kodu) && det.veri) {
      kacak.push(det.kod);
    }
  }
  if (kacak.length) {
    dusen.push(`varlik: LISANSSIZ serinin DEGERI yayimlanmis: ${kacak}`);
  } else {
    gecti += 1;
    console.log(`    ${bakilan} varlik detayi lisans acisindan tarandi`);
  }
}

console.log("8. senaryo-kurallari.json");
const skur = oku("senaryo-kurallari.json");
dogrula("senaryo kurallari", skur, {
  surum: "number",
  olcutler: "array",
  yonler: "array",
  ufuklar: "array",
  sinirlar: "object",
  notlar: "object",
});
if (skur) {
  // HER OLCUTUN OKUNABILIR ADI OLMALI: ciplak "TP.FE25.OKTG04"
  // kullaniciya hicbir sey anlatmiyor.
  const adsiz = skur.olcutler.filter((o) => !o.kod || !o.ad);
  if (adsiz.length) {
    dusen.push(`senaryo: ${adsiz.length} olcutte kod ya da ad eksik`);
  } else gecti += 1;

  if (skur.olcutler.length < 5) {
    dusen.push(
      `senaryo: yalnizca ${skur.olcutler.length} olcut --` +
        " web formu ayristirilamamis olabilir",
    );
  } else gecti += 1;

  // UZUNLUK SINIRLARI UYGULAMAYA ULASMALI: kullanicinin sunucudan
  // hata almasi, girdide uyarilmasindan kotu.
  for (const alan of ["kosul", "sonuc", "gerekce", "curutme"]) {
    const s = skur.sinirlar[alan];
    if (!s || typeof s.en_cok !== "number" || s.en_cok <= 0) {
      dusen.push(`senaryo: "${alan}" uzunluk siniri yok`);
    } else gecti += 1;
  }

  // YON KODLARI worker'in kabul ettikleri olmali.
  const yonKod = skur.yonler.map((y) => y.kod).sort().join(",");
  if (yonKod !== "altinda,ustunde") {
    dusen.push(`senaryo: yon kodlari beklenmedik: ${yonKod}`);
  } else gecti += 1;

  // CURUTME NOTU TASINMALI: bir senaryoyu bir gorusten ayiran tek
  // sey, yazarin kendi kendini yanlislayabilecek gelismeyi
  // onceden yazmasi. Not dusmezse o alan anlamsiz gorunur.
  if (!skur.notlar.curutme || !skur.notlar.olcut) {
    dusen.push("senaryo: aciklama notlari eksik");
  } else gecti += 1;
}

console.log("9. arama.json");
const arama = oku("arama.json");
dogrula("arama", arama, {
  surum: "number",
  uretildi: "string",
  katlama: "object",
  toplam: "number",
  kayitlar: "array",
});
if (arama?.kayitlar?.length) {
  dogrula("arama kaydi", arama.kayitlar[0], {
    t: "string",
    b: "string",
    s: "string",
    d: "string",
    k: "string",
  });

  // KATLAMA TABLOSU BOS OLMAMALI: bos olursa uygulama yedek
  // tabloya duser ve site ile uygulama FARKLI sonuc verebilir.
  if (Object.keys(arama.katlama).length < 10) {
    dusen.push(
      `arama: katlama tablosu eksik (${Object.keys(arama.katlama).length})` +
        " -- uygulama yedege duser, site ile ayrisir",
    );
  } else gecti += 1;

  // TURKCE HARFLERIN HEPSI TABLODA OLMALI.
  const gerekli = ["ı", "ş", "ğ", "ü", "ö", "ç"];
  const eksik = gerekli.filter((h) => !arama.katlama[h]);
  if (eksik.length) {
    dusen.push(`arama: katlama tablosunda eksik harf: ${eksik.join(", ")}`);
  } else gecti += 1;

  // ARANAMAZ KAYIT OLMAMALI.
  const aranamaz = arama.kayitlar.filter((k) => !k.b || !k.s);
  if (aranamaz.length) {
    dusen.push(`arama: ${aranamaz.length} kayitta baslik ya da slug yok`);
  } else gecti += 1;

  // UC TUR DE BULUNMALI: biri dusesse arama sessizce eksilirdi.
  const turler = new Set(arama.kayitlar.map((k) => k.t));
  for (const tur of ["haber", "analiz", "varlik"]) {
    if (!turler.has(tur)) {
      dusen.push(`arama: "${tur}" turunden HIC kayit yok`);
    } else gecti += 1;
  }

  // DIZIN OZET TASIMAMALI -- boyutu iki katina cikarirdi.
  const sismis = arama.kayitlar.filter((k) => k.o || k.ozet);
  if (sismis.length) {
    dusen.push(`arama: ${sismis.length} kayitta ozet var (dizin sismis)`);
  } else gecti += 1;
}

console.log("9b. bilanco.json, liste ve detay");
const bdizin = oku("bilanco.json");
dogrula("bilanco dizini", bdizin, {
  surum: "number",
  uretildi: "string",
  toplam: "number",
  defterli: "number",
  sayfa_boyu: "number",
  sayfa_sayisi: "number",
  liste: "string",
  sektorler: "array",
});
if (bdizin) {
  // LISTE SAYFALANMIS OLMALI. Sinirsiz bir liste bu depoda uc kez
  // ayni esige carpti; ders her seferinde ayni -- kusur kart sayisi
  // degil, listenin sinirsiz olmasi.
  if (!(bdizin.sayfa_sayisi >= 1)) {
    dusen.push("bilanco dizini: sayfa_sayisi en az 1 olmali");
  } else gecti += 1;

  const ilk = oku(path.join("bilanco", "sayfa-1.json"));
  dogrula("bilanco listesi", ilk, {
    surum: "number",
    sayfa: "number",
    sayfa_sayisi: "number",
    toplam_kayit: "number",
    ogeler: "array",
  });
  if (ilk && ilk.ogeler.length) {
    dogrula("bilanco liste ogesi", ilk.ogeler[0], {
      kod: "string",
      unvan: "string",
      sektor: "string",
      donem: "string",
      donem_bitis: "string",
      net_marj_metin: "string",
      roe_metin: "string",
      derinlik: "string",
      dosya: "string",
    });

    // SAYFA BOYU ASILMAMALI.
    const asan = [];
    for (let n = 1; n <= bdizin.sayfa_sayisi; n += 1) {
      const sf = oku(path.join("bilanco", `sayfa-${n}.json`));
      if (!sf) { dusen.push(`bilanco listesi: sayfa-${n}.json YOK`); continue; }
      if (sf.ogeler.length > bdizin.sayfa_boyu) asan.push(n);
    }
    if (asan.length) {
      dusen.push(`bilanco listesi: ${asan.length} sayfa boyu asiyor`);
    } else gecti += 1;

    // LISTE DETAYI TASIMAMALI -- 384 sirketin seviye tablosunu
    // liste icin indirmek ~2 MB olurdu.
    const sismis = ilk.ogeler.filter((o) => o.olcumler || o.seri);
    if (sismis.length) {
      dusen.push(`bilanco listesi: ${sismis.length} ogede detay alanlari var`);
    } else gecti += 1;

    // DERINLIK SAYIMI DIZINLE TUTARLI OLMALI.
    //
    // ATILLIK KORUMASI DEGIL: `defterli` MESRU olarak sifir
    // olabilir (defter henuz dolmamis). Sinanan sey tutarlilik --
    // dizinin soyledigi sayi, listede sayilanla ayni mi.
    let defterli = 0;
    let bakilan = 0;
    for (let n = 1; n <= bdizin.sayfa_sayisi; n += 1) {
      const sf = oku(path.join("bilanco", `sayfa-${n}.json`));
      for (const o of sf?.ogeler ?? []) {
        bakilan += 1;
        if (o.derinlik === "defter") defterli += 1;
      }
    }
    if (bakilan !== bdizin.toplam) {
      dusen.push(
        `bilanco: dizin ${bdizin.toplam} diyor, listelerde ${bakilan} oge var`,
      );
    } else gecti += 1;
    if (defterli !== bdizin.defterli) {
      dusen.push(
        `bilanco: dizin defterli=${bdizin.defterli}, listede ${defterli}`,
      );
    } else gecti += 1;

    // DETAY DOSYALARI VE DONEM TUTARLILIGI.
    //
    // SAYFA BAGI AYNI DONEMIN OLMALI. Olculdu (2026-11-22): sayfa
    // haritasi koda gore kuruldugunda 379 bagin 316'si YANLIS
    // DONEMI gosteriyordu -- bag calisiyor, sayfa aciliyor, yalnizca
    // bir onceki ceyregi gosteriyor. Hicbir hata uretmiyor.
    const ceyrek = /-(\d{4})-(\d)-ceyrek\/?$/;
    const yanlisDonem = [];
    let detayBakilan = 0;
    for (const o of ilk.ogeler.slice(0, 40)) {
      const det = oku(path.join("bilanco", `${o.kod.toLowerCase()}.json`));
      if (!det) { dusen.push(`bilanco detayi YOK: ${o.kod}`); continue; }
      detayBakilan += 1;
      dogrula(`bilanco detayi ${o.kod}`, det, {
        kod: "string",
        unvan: "string",
        donem: "string",
        derinlik: "string",
        oranlar: "array",
        olcumler: "array",
        seri: "array",
      });
      if (det.sayfa) {
        const m = ceyrek.exec(det.sayfa);
        if (m && `${m[1]} ${m[2]}. çeyrek` !== det.donem) {
          yanlisDonem.push(`${o.kod}: ${det.donem} -> ${det.sayfa}`);
        }
      }
      // ISARET DEGISIMINDE YUZDE URETILMEMELI.
      //
      // "%1.897,5 geriledi" gibi bir sayinin anlami yok: %100'u asan
      // bir azalis, degerin sifiri gectigi demektir. Sitede ayni
      // kusur 220 sayfada 597 kez uretilmisti.
      for (const ol of det.olcumler ?? []) {
        const ters = ol.once !== null && ol.once !== undefined
          && ((ol.once > 0 && ol.deger < 0) || ol.once <= 0);
        if (ters && ol.degisim !== null) {
          dusen.push(
            `bilanco ${o.kod}: ${ol.alan} isaret degisiminde yuzde uretilmis`,
          );
        }
      }
    }
    if (yanlisDonem.length) {
      dusen.push(
        `bilanco: ${yanlisDonem.length} sirkette sayfa bagi BASKA DONEMIN `
        + `(${yanlisDonem.slice(0, 3).join(", ")})`,
      );
    } else gecti += 1;
    if (detayBakilan > 0) {
      gecti += 1;
      console.log(`    ${detayBakilan} bilanco detayi tarandi`);
    }

    // DERINLIK "defter" ISE SEVIYE TABLOSU DOLU OLMALI.
    //
    // Tersi de kusur: "ozet" derinliginde seviye tablosu gelmemeli,
    // cunku o derinlik tam olarak "tablo henuz yok" demek.
    const celiski = [];
    for (const o of ilk.ogeler.slice(0, 40)) {
      const det = oku(path.join("bilanco", `${o.kod.toLowerCase()}.json`));
      if (!det) continue;
      if (det.derinlik === "defter" && (det.olcumler ?? []).length === 0) {
        celiski.push(`${o.kod}: defter ama seviye yok`);
      }
      if (det.derinlik === "ozet" && (det.olcumler ?? []).length > 0) {
        celiski.push(`${o.kod}: ozet ama seviye var`);
      }
    }
    if (celiski.length) {
      dusen.push(`bilanco: derinlik celiskisi -- ${celiski.slice(0, 3).join(", ")}`);
    } else gecti += 1;
  }
}

console.log("9c. seride secilebilen kalemler -- TUM KULLIYAT");

// OLCULDU (2026-12-16): uygulama seride yalnizca hasilati
// gosteriyordu. Besleme donem basina bes kalem tasiyor:
//
//     toplam deger          8.586
//     gosterilen (hasilat)  1.933  (%23)
//     CEKILIP GOSTERILMEYEN 6.653  (%77)
//
// Veri 486 sirketin yukunde zaten iniyordu ve %77'si hicbir yerde
// gorunmuyordu -- "veri var, bag yok"; olcut, uretilen ciktida
// SAYMAK.
//
// BU IDDIA 40 DOSYAYA DEGIL HEPSINE BAKIYOR. Sebebi olculdu: kusurun
// tek kaniti olan iki sirket (ATLAS, SANEL) listenin ilk sayfasinda
// DEGIL. Onlarda FAVÖK son ceyrekte bos, onceki ceyreklerde dolu --
// yani secenekleri `olcumler`den (en son donemden) turetmek o iki
// sirkette FAVÖK'u DUSURURDU. Ornekleme bu kusuru gormezdi.
{
  const bdz = oku("bilanco.json");
  let bakilan = 0;
  let eksik = 0;
  let fazla = 0;
  let sirasiz = 0;
  let adsiz = 0;
  let gecmisten = 0;          // yalnizca ESKI donemde dolu olan kalem
  const ornek = [];
  for (let n = 1; n <= (bdz?.sayfa_sayisi ?? 0); n += 1) {
    const sf = oku(path.join("bilanco", `sayfa-${n}.json`));
    for (const o of sf?.ogeler ?? []) {
      const det = oku(path.join("bilanco", `${o.kod.toLowerCase()}.json`));
      if (!det || !(det.seri ?? []).length) continue;
      bakilan += 1;
      const sunulan = (det.seri_alanlari ?? []).map((x) => x.alan);
      const metinli = new Set();
      for (const nokta of det.seri) {
        for (const [k, m] of Object.entries(nokta.metin ?? {})) {
          if (m) metinli.add(k);
        }
      }
      for (const a of metinli) {
        if (!sunulan.includes(a)) {
          eksik += 1;
          if (ornek.length < 5) ornek.push(`${o.kod}/${a} sunulmuyor`);
        }
      }
      for (const a of sunulan) {
        if (!metinli.has(a)) {
          fazla += 1;
          if (ornek.length < 5) ornek.push(`${o.kod}/${a} bos sunuluyor`);
        }
      }
      // ETIKET: her sunulan kalemin adi DOLU olmali.
      if ((det.seri_alanlari ?? []).some((x) => !x.ad)) adsiz += 1;
      // SIRA: besleme gelir tablosu akisini korumali.
      const beklenen = sunulan.slice().sort(
        (a, b) => AKIS.indexOf(a) - AKIS.indexOf(b),
      );
      if (sunulan.join(",") !== beklenen.join(",")) sirasiz += 1;
      // KUSURUN KANITI: EN SON donemde bos, onceki donemde DOLU olan
      // bir kalem var mi. Varsa `olcumler`den turetme onu kacirirdi.
      const sonNokta = det.seri[0];           // en yeni basta
      for (const a of metinli) {
        if (!(sonNokta?.metin ?? {})[a]) gecmisten += 1;
      }
    }
  }
  console.log(`    ${bakilan} sirketin serisi tarandi`);
  if (eksik || fazla) {
    dusen.push(
      `bilanco seri_alanlari: ${eksik} kalem sunulmuyor, ${fazla} kalem `
      + `bos sunuluyor (${ornek.join(", ")})`,
    );
  } else gecti += 1;
  if (adsiz) {
    dusen.push(`bilanco seri_alanlari: ${adsiz} sirkette ADSIZ kalem`);
  } else gecti += 1;
  if (sirasiz) {
    dusen.push(`bilanco seri_alanlari: ${sirasiz} sirkette sira gelir `
               + "tablosu akisinda DEGIL");
  } else gecti += 1;
  // Bu sayi SIFIR OLMAMALI: sifir olsaydi "turetmek de calisirdi"
  // demek olurdu ve bu alanin varlik sebebi kalmazdi. Kusurun
  // kulliyatta hala temsil edildigini tutuyor.
  if (gecmisten < 1) {
    dusen.push(
      "bilanco seri_alanlari: en son donemde BOS olup seride dolu hicbir "
      + "kalem yok -- bu alanin gerekcesi artik kulliyatta temsil "
      + "edilmiyor, gerekceyi YENIDEN OLC",
    );
  } else {
    gecti += 1;
    console.log(`    ${gecmisten} kalem yalnizca ESKI donemlerde dolu `
                + "-- turetme bunlari kacirirdi");
  }
}

console.log("10. tema.json");
const tema = oku("tema.json");
dogrula("tema", tema, {
  surum: "number",
  kaynak: "string",
  zorunlu: "array",
  acik: "object",
  koyu: "object",
});
if (tema) {
  for (const jeton of tema.zorunlu) {
    if (!tema.acik[jeton]) dusen.push(`tema: acik temada --${jeton} YOK`);
    else gecti += 1;
    if (!tema.koyu[jeton]) dusen.push(`tema: koyu temada --${jeton} YOK`);
    else gecti += 1;
  }
}

console.log("");
if (dusen.length) {
  console.error(`DUSTU (${dusen.length} sorun):`);
  for (const d of dusen) console.error(`  - ${d}`);
  process.exit(1);
}
console.log(`TUM SOZLESME SINAMALARI GECTI (${gecti} alan)`);
