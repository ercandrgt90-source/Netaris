/* Nobetci -- GitHub takvimi durdugunda akisi geri getiren yedek tetik.
 *
 * BU DOSYA NEDEN VAR
 * ------------------
 * 2026-08-26 aksami GitHub Actions kotasi doldu. Kota bitince is
 * KIRMIZI DONMUYOR, sadece BASLAMIYOR -- yani hicbir yerde uyari
 * gorunmuyor. Depo ertesi gun herkese acildi (dakika sinirsiz) ama
 * zamanlanmis kosular geri gelmedi: 26 Agustos 16:36'dan sonra bir
 * tane bile dusmedi, elle tetiklenenler ise sorunsuz calisti. Yani
 * hat saglamdi; calismayan sey ZAMANLAYICIYDI. Site saatlerce bayat
 * kaldi ve bunu ancak birisi bakinca fark etti.
 *
 * Nobetci bu bosluğu kapatiyor: saat basi bakiyor, yayindaki icerik
 * esikten eskiyse GitHub'i tetikliyor.
 *
 * NEDEN SINANMASI GEREKIYOR
 * -------------------------
 * Bu kodun iki yanlis davranisi da PAHALI ve ikisi de SESSIZ:
 *
 *   * Fazla tetiklerse: her saat gereksiz kosu baslatir. GitHub'in
 *     kendi takvimi zaten calisirken ikinci bir kosu bosa is demek.
 *   * Az tetiklerse: hicbir sey olmaz ve site yine saatlerce bayat
 *     kalir -- yani nobetci VARMIS GIBI gorunur ama yoktur.
 *
 * Ozellikle "okunamadi" hali onemli: BILINMIYOR ile BAYAT ayni sey
 * degil. Bilinmezlikte tetiklemek, RSS'e gecici olarak ulasilamayan
 * her saatte bir kosu baslatmak olurdu.
 *
 * Calistirma:  node site/test_nobetci.js
 */
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");

let gecti = 0;
const kaldi = [];

function esit(bulunan, beklenen, aciklama) {
  if (bulunan === beklenen) {
    gecti++;
    console.log("  gecti  " + aciklama);
  } else {
    kaldi.push(aciklama);
    console.log("  KALDI  " + aciklama);
    console.log("         beklenen: " + JSON.stringify(beklenen));
    console.log("         bulunan : " + JSON.stringify(bulunan));
  }
}

/* worker.js bir ES modulu; `export default` blogu VM'de calismaz.
   Yalnizca o blok cikariliyor, fonksiyonlarin kodu AYNEN kosuyor. */
let kaynak = fs.readFileSync(path.join(__dirname, "worker.js"), "utf8");
kaynak = kaynak.slice(0, kaynak.indexOf("export default"));

/* Tetik cagrilarini yakalayan sahte `fetch`. */
let cagrilar = [];
function sahteFetch(url, ayar) {
  cagrilar.push({ url: String(url), ayar: ayar || {} });
  return Promise.resolve({ status: 204, ok: true });
}

const ortam = {
  console: { log() {}, error() {} },   /* gunluk gurultusu bastiriliyor */
  fetch: sahteFetch,
  Date, Number, JSON, Promise, String,
  /*  bir Response uretiyor; VM baglaminda yok. */
  Response: class { constructor(g){ this._g = g; }
                    json(){ return Promise.resolve(JSON.parse(this._g)); } },
};
ortam.globalThis = ortam;
vm.createContext(ortam);
vm.runInContext(kaynak, ortam);

const nobetci = ortam.nobetci;

/* `const` bildirimleri VM baglaminda `globalThis`e BAGLANMIYOR --
   yalnizca `function` bildirimleri baglaniyor. Ilk yazimda
   `ortam.NOBET_ESIK_SAAT` okundu, `undefined` geldi ve sinir
   sinamalari sessizce `NaN` ile kostu: "esigin ustunde tetikliyor"
   sinamasi gecersiz bir tarih uretip tetiklemedigi icin KALDI verdi.
   Ayni baglamda ikinci bir betik calistirmak sozcuksel baglamayi
   goruyor. */
const ESIK = vm.runInContext("NOBET_ESIK_SAAT", ortam);

/* Verilen yasa sahip bir `istatistik.json` donduren sahte ASSETS. */
function ortamKur(saat, jeton) {
  const govde = saat === null
    ? JSON.stringify({ sayfa: 10 })              /* `uretim` alani YOK */
    : JSON.stringify({
        sayfa: 10,
        uretim: new Date(Date.now() - saat * 3600000).toISOString(),
      });
  return {
    GITHUB_TETIK_JETONU: jeton,
    ASSETS: {
      fetch: () => Promise.resolve({
        ok: true,
        text: () => Promise.resolve(govde),
        json: () => Promise.resolve(JSON.parse(govde)),
      }),
    },
  };
}

/* Sahte D1. `prepare().bind().run()` ve `.all()` zincirini tasiyor;
   calistirilan her ifade `sorgular`a yaziliyor. */
function sahteDB(patlat) {
  const sorgular = [];
  const db = {
    sorgular,
    prepare(sql) {
      const kayit = { sql, par: null };
      return {
        bind(...p) { kayit.par = p; return this; },
        run() {
          if (patlat) return Promise.reject(new Error("D1 dustu"));
          sorgular.push(kayit);
          return Promise.resolve({});
        },
        all() {
          if (patlat) return Promise.reject(new Error("D1 dustu"));
          sorgular.push(kayit);
          return Promise.resolve({ results: [
            { an: "2026-09-15T11:00:00Z", yas: 0.7,
              karar: "tetiklendi", yanit: 204 },
          ] });
        },
      };
    },
  };
  return db;
}

/* Yazilan iz satirlarinin `karar` alanlari. */
function kararlar(db) {
  return db.sorgular
    .filter((x) => x.sql.startsWith("INSERT INTO nobet_izi"))
    .map((x) => x.par[2]);
}


async function kos() {
  console.log("\nNobetci -- alan yuklendi mi\n");
  esit(typeof nobetci, "function", "nobetci bulundu");
  esit(typeof ESIK, "number", "esik sayi olarak tanimli");

  console.log("\nJETON YOKSA HICBIR SEY YAPMAZ\n");
  /* Bu kodun dagitilmasi risksiz olmali: jeton eklenene kadar
     davranis degismemeli. */
  cagrilar = [];
  await nobetci(ortamKur(99, undefined));
  esit(cagrilar.length, 0, "jeton tanimsizken tetiklemiyor");
  cagrilar = [];
  await nobetci(ortamKur(99, ""));
  esit(cagrilar.length, 0, "jeton bos dizgiyken tetiklemiyor");

  console.log("\nTAZEYKEN KARISMIYOR\n");
  /* GitHub'in kendi takvimi calisirken nobetci sessiz durmali;
     aksi halde her sey iki kez kosar. */
  cagrilar = [];
  await nobetci(ortamKur(0.1, "jtn"));
  esit(cagrilar.length, 0, "6 dakikalik icerikte tetiklemiyor");
  cagrilar = [];
  await nobetci(ortamKur(ESIK - 0.2, "jtn"));
  esit(cagrilar.length, 0, "esigin hemen altinda tetiklemiyor");

  /* CIFT KOSU OLMAMALI -- ama "olmamali" olcusu OLCULDU.
     Bu blok once soyle diyordu: "GitHub'in takvimi hafta ici yarim
     saatte bir kosuyor, nobetci o araliga karismamali; esik asagi
     cekilirse once bu sinama kirilir -- amaci tam olarak bu."

     Tuzak teli isini yapti: 2026-09-14'te esik dusurulmek istendi ve
     once bu sinama kirildi. Sonra VARSAYIM olculdu ve tutmadigi
     gorildu -- son 100 zamanlanmis kosu:

         ardisik aralik  ortanca 173 dk, %90 295 dk, en buyuk 369 dk
         99 araligin 93'u 45 dakikayi asiyor

     GitHub yarim saatlik cron yaziyor ama cagrilarin buyuk kismini DUSURUYOR.
     Sapma degil atlama: sapma ayrica olculdu, 15 dakikayi hic
     gecmiyor. Yani carpisilacak duzenli bir takvim YOK ve nobetci
     akisin tek duzenleyicisi.

     KORUNAN SEY DEGISMEDI: nobetci, hattin NORMAL turunun ortasina
     karismamali. Degisen, o turun ne kadar surdugu. */
  cagrilar = [];
  await nobetci(ortamKur(0.5, "jtn"));
  esit(cagrilar.length, 0, "normal tur icinde (30 dk) susuyor");
  /* 45 dakika ARTIK tetikliyor: takvim seyrek dustugu icin bu yas
     "biraz gecikmis saglikli tur" degil, "tur hic gelmedi" demek. */
  cagrilar = [];
  await nobetci(ortamKur(0.75, "jtn"));
  esit(cagrilar.length, 1, "45 dakikada tetikliyor (takvim seyrek)");

  console.log("\nBAYATLAYINCA TETIKLIYOR\n");
  cagrilar = [];
  await nobetci(ortamKur(ESIK + 0.2, "jtn"));
  esit(cagrilar.length, 1, "esigin hemen ustunde tetikliyor");
  cagrilar = [];
  await nobetci(ortamKur(9, "jtn"));
  esit(cagrilar.length, 1, "9 saatlik icerikte tetikliyor");

  console.log("\nISTEK DOGRU KURULUYOR\n");
  /* BOS OLABILIR. Ilk yazimda dogrudan `cagrilar[0].ayar` okunuyordu
     ve onceki bir sinama tetiklemedigi anda betik TypeError ile
     coküyordu -- geriye kalan sinamalar hic kosmuyordu. Cikis kodu 1
     donuyordu, yani "yakaladi" gibi gorunuyordu ama asil kural
     sinanmamis oluyordu. Bir cokme, bir sinamanin yerini tutmaz. */
  if (!cagrilar.length) {
    kaldi.push("istek kurulumu sinanamadi -- onceki adim tetiklemedi");
    console.log("  KALDI  istek kurulumu sinanamadi (cagri yok)");
  }
  const c = cagrilar[0] || { url: "", ayar: { headers: {}, body: "{}" } };
  esit(c.url.endsWith("/dispatches"), true, "dispatches ucuna gidiyor");
  esit(c.ayar.method, "POST", "POST kullaniyor");
  /* GitHub API User-Agent'i ZORUNLU kiliyor; yoksa 403 doner ve
     tetik sessizce calismaz. */
  esit(typeof c.ayar.headers["User-Agent"], "string",
       "User-Agent gonderiliyor (GitHub zorunlu kiliyor)");
  esit(c.ayar.headers["Authorization"], "Bearer jtn",
       "jeton Authorization basliginda");
  esit(JSON.parse(c.ayar.body).event_type, "tazele",
       "olay turu is akisindakiyle ayni");

  /* TANILAMA UCU -- JETONU HICBIR KOSULDA SIZDIRMAMALI.
     Nobetci yapilandirilmamisken de dogru calisirken de sessiz;
     ikisi disaridan ayni gorunuyordu. Uc bu ayrimi yapiyor ama
     bunu yaparken sirri acmamali. */
  const durum = ortam.nobetciDurum;
  esit(typeof durum, "function", "nobetciDurum bulundu");

  {
    const y = await durum(ortamKur(9, "cok-gizli-jeton-degeri"));
    const g = await y.json();
    esit(g.jeton_kurulu, true, "jeton kuruluyken bildiriyor");
    esit(g.tetikler, true, "bayat icerikte tetiklerim diyor");
    const ham = JSON.stringify(g);
    esit(ham.includes("cok-gizli-jeton-degeri"), false,
         "jeton DEGERI yanitta gecmiyor");
    esit(ham.includes("gizli"), false, "jetonun parcasi bile gecmiyor");
  }
  {
    const y = await durum(ortamKur(9, undefined));
    const g = await y.json();
    esit(g.jeton_kurulu, false, "jeton yokken bildiriyor");
    esit(g.tetikler, false, "jeton yokken tetiklemem diyor");
  }
  {
    const y = await durum(ortamKur(0.2, "jtn"));
    const g = await y.json();
    esit(g.tetikler, false, "taze icerikte tetiklemem diyor");
    esit(g.icerik_yasi_saat < 1, true, "yasi saat cinsinden veriyor");
  }

  /* GERILEME SINAMASI: OLCU RSS'TEN OKUNMAMALI.

     Once `/rss.xml` icindeki en yeni `pubDate` okunuyordu. O alan GUN
     bazinda uretiliyor ("Fri, 28 Aug 2026 00:00:00 +0000") -- saat
     tasimiyor. Yani site az once kurulmus olsa bile en yeni haber
     GECE YARISI gorunuyordu.

     Olculdu (2026-08-28 08:24): kosu 08:05'te bitti, uc "icerik 8,41
     saatlik" dedi. Jeton kurulu olsaydi sonuc bir DONGU olurdu: her
     gun 01:30'dan sonra tetikle, kur, `pubDate` yine gece yarisi
     kalsin, yarim saat sonra tekrar tetikle.

     Asagidaki ortam tam o tuzagi kuruyor: `uretim` TAZE ama RSS gun
     bazinda ve bayat gorunuyor. Nobetci tetiklememeli. */
  cagrilar = [];
  await nobetci({
    GITHUB_TETIK_JETONU: "jtn",
    ASSETS: {
      fetch: () => Promise.resolve({
        ok: true,
        json: () => Promise.resolve({
          uretim: new Date(Date.now() - 0.2 * 3600000).toISOString(),
        }),
        text: () => Promise.resolve(
          "<rss><item><pubDate>" + new Date(Date.now() - 9 * 3600000)
            .toUTCString() + "</pubDate></item></rss>"),
      }),
    },
  });
  esit(cagrilar.length, 0,
       "gun bazli RSS bayat gorunse de kurulum taze ise tetiklemiyor");

  console.log("\nBILINMIYOR, BAYAT DEMEK DEGIL\n");
  /* RSS okunamazsa tetiklememeli: gecici bir okuma hatasi her saat
     kosu baslatmamali. */
  cagrilar = [];
  await nobetci(ortamKur(null, "jtn"));
  esit(cagrilar.length, 0, "pubDate yoksa tetiklemiyor");

  cagrilar = [];
  await nobetci({
    GITHUB_TETIK_JETONU: "jtn",
    ASSETS: { fetch: () => Promise.resolve({ ok: false }) },
  });
  esit(cagrilar.length, 0, "RSS 404 verirse tetiklemiyor");

  cagrilar = [];
  await nobetci({
    GITHUB_TETIK_JETONU: "jtn",
    ASSETS: { fetch: () => Promise.reject(new Error("ag yok")) },
  });
  esit(cagrilar.length, 0, "RSS istegi patlarsa tetiklemiyor");

  cagrilar = [];
  await nobetci({
    GITHUB_TETIK_JETONU: "jtn",
    ASSETS: {
      fetch: () => Promise.resolve({
        ok: true,
        text: () => Promise.resolve(
          "<rss><item><pubDate>tarih degil</pubDate></item></rss>"),
      }),
    },
  });
  esit(cagrilar.length, 0, "tarih cozulemezse tetiklemiyor");

  /* ------------------------------------------------------------
     KARAR IZI
     ---------
     Nobetcinin tek kaydi `console.log`du -- Cloudflare gunlugu,
     Logpush olmadan saklanmiyor ve depodan okunamiyor.

     Olculdu (2026-09-15): otomasyon kosularinda 155 dakikalik bir
     bosluk vardi ve o araliga ait HIC calisma kaydi yoktu. "Nobetci
     atesledi de GitHub mi almadi, yoksa nobetci hic bakmadi mi"
     sorusu CEVAPLANAMADI -- siteyi 13 gun donduran arizanin ayni
     kor noktasi.

     DORT KARARIN DORDU DE yaziliyor: "taze oldugu icin dokunmadim"
     ile "bakamadim" ayni sey degil; ikisi de tetik uretmiyor ama
     biri saglik, digeri ariza. ------------------------------------ */
  console.log("\nKarar izi\n");

  let db = sahteDB(false);
  let env = ortamKur(ESIK + 0.5, "jeton");
  env.DB = db;
  await nobetci(env);
  esit(kararlar(db).join(","), "tetiklendi", "tetikleme iz birakiyor");

  db = sahteDB(false);
  env = ortamKur(ESIK - 0.3, "jeton");
  env.DB = db;
  await nobetci(env);
  esit(kararlar(db).join(","), "taze", "TAZE karari da iz birakiyor");

  db = sahteDB(false);
  env = ortamKur(null, "jeton");            /* yas okunamadi */
  env.DB = db;
  await nobetci(env);
  esit(kararlar(db).join(","), "yas_bilinmiyor",
       "BILINMIYOR ile TAZE ayri kaydediliyor");

  db = sahteDB(false);
  env = ortamKur(ESIK + 0.5, undefined);    /* jeton yok */
  env.DB = db;
  await nobetci(env);
  esit(kararlar(db).join(","), "jetonsuz", "jeton yoksa sebep yaziliyor");

  /* GOZLEM YENI BIR ARIZA KAYNAGI OLMAMALI. */
  const once = cagrilar.length;
  env = ortamKur(ESIK + 0.5, "jeton");      /* env.DB YOK */
  await nobetci(env);
  esit(cagrilar.length, once + 1, "DB yokken nobetci yine tetikliyor");

  const once2 = cagrilar.length;
  env = ortamKur(ESIK + 0.5, "jeton");
  env.DB = sahteDB(true);                   /* her yazma patliyor */
  await nobetci(env);
  esit(cagrilar.length, once2 + 1, "DB patlasa da nobetci tetikliyor");

  /* Durum uc noktasi gecmisi de donuyor: "su an tetikler mi" sorusu,
     "son iki saatte ne yapti" sorusunu cevaplamiyor. */
  env = ortamKur(0.1, "jeton");
  env.DB = sahteDB(false);
  const d = await (ortam.nobetciDurum)(env);
  const g = await d.json();
  esit(Array.isArray(g.son_kararlar), true, "durum son kararlari donuyor");
  esit(g.son_kararlar.length > 0, true, "gecmis dolu");

  /* ------------------------------------------------------------
     SURESI DOLMUS KIMLIK SATIRLARI BUDANIYOR
     ----------------------------------------
     `oturum` ve `deneme` tablolari sinirsiz buyuyordu. Dolmus satir
     KULLANILAMIYOR (`uyeBul` `biter > simdi` suzuyor, dolmus sayac
     kilit uretmiyor) ama SILINMIYORDU.

     Guvenlik acigi degil; sinirsiz buyume D1 kotasini yiyor ve bir
     gun yazma hatasi olarak geri doner. Semada `oturum_biter`
     indeksi zaten vardi -- temizlik dusunulmus, yazilmamisti.

     BAKIM ISI ASIL ISI BOZMAMALI: budama dusse de nobetci calisir.
     ------------------------------------------------------------ */
  console.log();
  console.log("Suresi dolmus kimlik satirlari");
  console.log();
  const buda = ortam.kimlikBuda;
  esit(typeof buda, "function", "kimlikBuda bulundu");

  let bdb = sahteDB(false);
  await buda({ DB: bdb });
  const silmeler = bdb.sorgular
    .filter((x) => x.sql.indexOf("DELETE FROM") !== -1)
    .map((x) => x.sql.split(" ")[2]);
  esit(silmeler.join(","), "oturum,deneme",
       "iki tablo da budaniyor");

  /* DB yoksa ya da patlarsa cokmuyor. */
  await buda({});
  esit(true, true, "DB yokken cokmuyor");
  let patlak = false;
  try {
    await buda({ DB: sahteDB(true) });
  } catch (e) {
    patlak = true;
  }
  esit(patlak, false, "DB patlasa da istisna FIRLATMIYOR");

  /* ================= BILANCO KOPRUSU =================
   *
   * OLCULDU (2026-12-16): bilanco hatti 2026-12-04'ten beri HIC
   * kosmadi -- 12 gun. Ayni aralikta haber akisi gunde ~35 kez kostu.
   * Sebep sans degil mekanizmaydi: haberi Worker tetikliyor,
   * bilancoyu tetikleyen kimse yoktu. Cron'un AYLAR alaninda 12 yok,
   * sessiz aylari yalnizca YEREL nobetci kapatiyordu ve makine
   * kapaninca kapsama kapandi.
   *
   * Asagidaki iddialar koprunun GERCEKTEN kurulu oldugunu tutuyor.
   */
  console.log("");
  console.log("BILANCO KOPRUSU");

  const ESIK_ACIK = vm.runInContext("BILANCO_ESIK_ACIK_SAAT", ortam);
  const ESIK_KAPALI = vm.runInContext("BILANCO_ESIK_KAPALI_SAAT", ortam);
  const bilancoNobeti = ortam.bilancoNobeti;

  function bilancoOrtami(saat, acik, jeton) {
    const g = { sayfa: 10, uretim: new Date().toISOString() };
    if (saat !== null) {
      g.bilanco_bakis = new Date(Date.now() - saat * 3600000).toISOString();
      g.bilanco_acik = acik;
    }
    const govde = JSON.stringify(g);
    return {
      GITHUB_TETIK_JETONU: jeton,
      ASSETS: {
        fetch: () => Promise.resolve({
          ok: true,
          text: () => Promise.resolve(govde),
          json: () => Promise.resolve(JSON.parse(govde)),
        }),
      },
    };
  }

  async function bilancoKos(saat, acik, jeton) {
    cagrilar = [];
    const db = sahteDB(false);
    const env = bilancoOrtami(saat, acik, jeton === undefined ? "j" : jeton);
    env.DB = db;
    await bilancoNobeti(env);
    return { cagrilar: cagrilar.slice(), kararlar: kararlar(db) };
  }

  /* OLCULEN OLAY REDDEDILIYOR: 12 gun = 288 saat. Esik hangi
     durumda olursa olsun bu boslugu KABUL ETMEMELI -- iddia
     esigin degerine degil, OLCULEN ARIZAYA capali. */
  let r = await bilancoKos(288, false);
  esit(r.cagrilar.length, 1, "12 GUNLUK bosluk (pencere kapali) TETIKLIYOR");
  esit(r.kararlar[0], "bilanco_tetiklendi", "izde bilanco_tetiklendi yaziyor");
  r = await bilancoKos(288, true);
  esit(r.cagrilar.length, 1, "12 GUNLUK bosluk (pencere acik) TETIKLIYOR");

  /* TETIK GITHUB'A VE DOGRU OLAY ADIYLA GIDIYOR. Yanlis olay adi
     `bilanco.yml`de hicbir seye karsilik gelmez ve tetik 204 doner
     -- yani kabul SONUC DEGILDIR. */
  r = await bilancoKos(24, false);
  const ist = r.cagrilar[0];
  esit(ist.url,
       "https://api.github.com/repos/ercandrgt90-source/Netaris/dispatches",
       "tetik GitHub dispatches ucuna gidiyor");
  esit(JSON.parse(ist.ayar.body).event_type, "bilanco",
       "olay adi 'bilanco' -- haberinki 'tazele' ile KARISMIYOR");
  esit(ist.ayar.method, "POST", "tetik POST");

  /* IKI ESIK DE YUK TASIYOR. Ayni yas, farkli karar: tek esikli bir
     uygulama bu ciftin BIRINI mutlaka yanlis yapar. */
  const ara = (ESIK_ACIK + ESIK_KAPALI) / 2;
  r = await bilancoKos(ara, true);
  esit(r.cagrilar.length, 1,
       ara + " saat PENCERE ACIKKEN tetikliyor (esik " + ESIK_ACIK + ")");
  r = await bilancoKos(ara, false);
  esit(r.cagrilar.length, 0,
       ara + " saat PENCERE KAPALIYKEN tetiklemiyor (esik "
       + ESIK_KAPALI + ")");

  /* SINIRIN HER IKI YANI. Esigin KENDISI tetiklemeli (>=), bir
     tiktan oncesi tetiklememeli. */
  r = await bilancoKos(ESIK_KAPALI, false);
  esit(r.cagrilar.length, 1, "esigin TAM USTUNDE tetikliyor (kapali)");
  r = await bilancoKos(ESIK_KAPALI - 0.01, false);
  esit(r.cagrilar.length, 0, "esigin hemen ALTINDA tetiklemiyor (kapali)");
  r = await bilancoKos(ESIK_ACIK, true);
  esit(r.cagrilar.length, 1, "esigin TAM USTUNDE tetikliyor (acik)");
  r = await bilancoKos(ESIK_ACIK - 0.01, true);
  esit(r.cagrilar.length, 0, "esigin hemen ALTINDA tetiklemiyor (acik)");

  /* ESIK SIRALAMASI: acik pencere KAPALIDAN sik bakmali. Sabitler
     yer degistirse yukaridaki ciftler yine gecebilirdi. */
  esit(ESIK_ACIK < ESIK_KAPALI, true,
       "pencere acikken esik DAHA KISA (" + ESIK_ACIK + " < "
       + ESIK_KAPALI + ")");

  /* ESIK OLCULEN TEMPOYU PAYA BINIYOR: gunluk bakis 24 saatte bir
     demek; esik 24'u gecseydi tempo gunden uzun olurdu. */
  esit(ESIK_KAPALI <= 24, true,
       "kapali esik gunluk tempoyu asmiyor (" + ESIK_KAPALI + " <= 24)");
  /* KOSAN KOSUNUN USTUNE TETIK YOK.
   *
   * Eski iddia "acik esik kosu tavanindan uzun, yani devam eden
   * kosunun ustune ikincisi dogmaz" idi -- YANLISTI. Olculdu
   * (2026-12-18): 90 dakikalik kosu suresince DOKUZ tetik daha gitti;
   * yas son YAYINLANAN damgadan olculuyor ve damga kosu bitince
   * ilerliyor. Koruma artik izden: kabul edilen son tetik damgadan
   * yeniyse ve tavan dolmadiysa kosu suruyor. */
  const TAVAN = vm.runInContext("BILANCO_KOSU_TAVANI_SAAT", ortam);
  const yml = fs.readFileSync(
    path.join(__dirname, "..", ".github", "workflows", "bilanco.yml"), "utf8");
  const dk = [...yml.matchAll(/timeout-minutes:\s*(\d+)/g)]
    .map((m) => Number(m[1]));
  esit(dk.length > 0 && TAVAN === Math.max(...dk) / 60, true,
       "kosu tavani bilanco.yml timeout-minutes ile AYNI ("
       + TAVAN + " saat, yml " + dk.join(",") + " dk)");

  /* Iz okuyan sahte DB: son kabul edilen tetik `dk` dakika once. */
  function izliDB(tetikDkOnce, yanitKodu) {
    const db = sahteDB(false);
    const asil = db.prepare.bind(db);
    db.prepare = (sql) => {
      const h = asil(sql);
      if (sql.startsWith("SELECT an FROM nobet_izi")) {
        h.all = () => {
          db.sorgular.push({ sql, par: null });
          /* Suzgec SQL'in kendisinden: sorgu 2xx'i elemiyorsa
             reddedilen tetik de engel gibi doner ve sinama kizarir. */
          const suzuyor = /yanit BETWEEN 200 AND 299/.test(sql);
          const ok = !suzuyor || (yanitKodu >= 200 && yanitKodu < 300);
          return Promise.resolve({ results: tetikDkOnce === null || !ok
            ? [] : [{ an: new Date(Date.now() - tetikDkOnce * 60000)
                          .toISOString() }] });
        };
      }
      return h;
    };
    return db;
  }
  async function izliKos(bakisSaat, tetikDkOnce, yanitKodu) {
    cagrilar = [];
    const env = bilancoOrtami(bakisSaat, true, "j");
    env.DB = izliDB(tetikDkOnce, yanitKodu === undefined ? 204 : yanitKodu);
    await bilancoNobeti(env);
    return { cagrilar: cagrilar.slice(), kararlar: kararlar(env.DB) };
  }

  /* Olculen olayin aynisi: damga 16,6 saat once, tetik 10 dk once. */
  r = await izliKos(16.6, 10);
  esit(r.cagrilar.length, 0, "10 dk once tetiklenmis kosu suruyor: TETIK YOK");
  esit(r.kararlar[0], "bilanco_kosuyor", "izde bilanco_kosuyor yaziyor");
  r = await izliKos(16.6, 90);
  esit(r.cagrilar.length, 0, "90. dakikada da tetik yok (olculen kosu suresi)");
  /* Tavan doldu, damga ilerlemedi: kosu dogmadi ya da oldu -- 204
     sonuc degil, yeniden tetiklemek DOGRU. */
  r = await izliKos(16.6, TAVAN * 60 + 1);
  esit(r.cagrilar.length, 1, "tavan dolup damga ilerlemediyse YENIDEN tetikliyor");
  /* Damga tetikten SONRA ilerlediyse o tetigin kosusu bitmis demek;
     eski tetik yeni bakisi engellememeli. */
  r = await izliKos(ESIK_ACIK + 0.5, (ESIK_ACIK + 1) * 60);
  esit(r.cagrilar.length, 1, "damga tetikten yeniyse eski tetik ENGELLEMIYOR");
  /* Ayni iddia saf fonksiyonda, ESIKTEN BAGIMSIZ: bugunku sabitlerle
     (acik esik >= tavan) yukaridaki yol bu dali hic yuruyemez, yani
     esik bir gun tavanin altina inerse kural sessizce kaybolurdu.
     Tetik 60 dk once, damga 30 dk once (tetikten SONRA): bitti. */
  const simdi = Date.now();
  esit(ortam.bilancoKosuyor(simdi - 60 * 60000, 0.5, simdi), false,
       "damga tetikten sonra ilerlediyse kosu BITMIS sayiliyor");
  esit(ortam.bilancoKosuyor(simdi - 60 * 60000, 2, simdi), true,
       "damga tetikten once kaldiysa kosu SURUYOR sayiliyor");
  /* Reddedilen tetik (yanit 4xx) kosu dogurmadi -- engellememeli. */
  r = await izliKos(16.6, 10, 403);
  esit(r.cagrilar.length, 1, "REDDEDILEN tetik engel sayilmiyor");
  /* Iz hic yoksa eski davranis. */
  r = await izliKos(16.6, null);
  esit(r.cagrilar.length, 1, "iz yoksa tetikliyor");
  /* DB patlarsa: tetik (eksik tetik hatti durdurur, fazlasini grup
     sinirlar). */
  cagrilar = [];
  const penv = bilancoOrtami(16.6, true, "j");
  penv.DB = sahteDB(true);
  await bilancoNobeti(penv);
  esit(cagrilar.length, 1, "iz okunamazsa tetikliyor");

  /* HABER NOBETCISI DE KOSAN KOSUNUN USTUNE TETIKLEMIYOR.
   * Olculdu (2026-12-19): 10:10 tetiginin kosusu 10:22'de bitti, 10:20
   * bakisi eski damgayi gorup ikinci tetigi gonderdi. Ayni olcut,
   * kendi tavaniyla (`otomasyon.yml` timeout-minutes). */
  const HTAVAN = vm.runInContext("HABER_KOSU_TAVANI_SAAT", ortam);
  const oyml = fs.readFileSync(
    path.join(__dirname, "..", ".github", "workflows", "otomasyon.yml"),
    "utf8");
  const odk = [...oyml.matchAll(/timeout-minutes:\s*(\d+)/g)]
    .map((m) => Number(m[1]));
  esit(odk.length > 0 && HTAVAN === Math.max(...odk) / 60, true,
       "haber kosu tavani otomasyon.yml timeout-minutes ile AYNI ("
       + HTAVAN + " saat, yml " + odk.join(",") + " dk)");
  /* Iz: karar adina gore son kabul edilen tetik. Suzgecler SQL'den ve
     baglanan parametreden okunuyor -- karar suzulmezse bilanco tetigi
     haberi engeller ve asagidaki sinama kizarir. */
  function haberIzliDB(izler) {
    const db = sahteDB(false);
    const asil = db.prepare.bind(db);
    db.prepare = (sql) => {
      const h = asil(sql);
      if (sql.startsWith("SELECT an FROM nobet_izi")) {
        let par = [];
        h.bind = (...p) => { par = p; return h; };
        h.all = () => {
          db.sorgular.push({ sql, par });
          const kararli = /karar = \?/.test(sql);
          const yanitli = /yanit BETWEEN 200 AND 299/.test(sql);
          const uyan = izler
            .filter((z) => !kararli || z.karar === par[0])
            .filter((z) => !yanitli || (z.yanit >= 200 && z.yanit < 300))
            .sort((x, y) => y.dk - x.dk).reverse();
          return Promise.resolve({ results: uyan.slice(0, 1).map((z) => ({
            an: new Date(Date.now() - z.dk * 60000).toISOString() })) });
        };
      }
      return h;
    };
    return db;
  }
  async function haberIzliKos(yasSaat, izler) {
    cagrilar = [];
    const env = ortamKur(yasSaat, "j");
    env.DB = haberIzliDB(izler);
    await nobetci(env);
    return { cagrilar: cagrilar.slice(), kararlar: kararlar(env.DB) };
  }
  /* Olculen olayin aynisi: damga 0,78 saat once, tetik 10 dk once. */
  r = await haberIzliKos(0.78, [{ karar: "tetiklendi", yanit: 204, dk: 10 }]);
  esit(r.cagrilar.length, 0, "haber: 10 dk once tetiklenen kosu suruyor, TETIK YOK");
  esit(r.kararlar[0], "kosuyor", "haber: izde kosuyor yaziyor");
  /* Tavan doldu, damga ilerlemedi: yeniden tetik DOGRU. */
  r = await haberIzliKos(2, [{ karar: "tetiklendi", yanit: 204,
                               dk: HTAVAN * 60 + 1 }]);
  esit(r.cagrilar.length, 1, "haber: tavan dolduysa YENIDEN tetikliyor");
  /* Damga tetikten sonra ilerlediyse eski tetik engel degil. */
  r = await haberIzliKos(0.7, [{ karar: "tetiklendi", yanit: 204, dk: 43 }]);
  esit(r.cagrilar.length, 1, "haber: damga tetikten yeniyse ENGELLEMIYOR");
  /* Reddedilen tetik ve BILANCO tetigi haber kosusu dogurmaz. */
  r = await haberIzliKos(0.78, [{ karar: "tetiklendi", yanit: 403, dk: 10 }]);
  esit(r.cagrilar.length, 1, "haber: REDDEDILEN tetik engel sayilmiyor");
  r = await haberIzliKos(0.78, [{ karar: "bilanco_tetiklendi", yanit: 204,
                                  dk: 10 }]);
  esit(r.cagrilar.length, 1, "haber: BILANCO tetigi haber kosusunu engellemiyor");
  /* Saf fonksiyon, esikten bagimsiz. */
  const hs = Date.now();
  esit(ortam.kosuSuruyor(hs - 20 * 60000, 0.1, hs, HTAVAN), false,
       "kosuSuruyor: damga tetikten sonra -> bitti");
  esit(ortam.kosuSuruyor(hs - 20 * 60000, 1, hs, HTAVAN), true,
       "kosuSuruyor: damga tetikten once -> suruyor");
  esit(ortam.kosuSuruyor(hs - (HTAVAN * 60 + 1) * 60000, 5, hs, HTAVAN), false,
       "kosuSuruyor: tavan dolunca -> suruyor sayilmiyor");

  /* BILINMIYOR ILE BAYAT AYNI SEY DEGIL. Alan hic yoksa (eski
     `istatistik.json`, bozuk defter) tetik YOK -- yoksa her on
     dakikada bir bosuna kosu baslardi. */
  r = await bilancoKos(null, false);
  esit(r.cagrilar.length, 0, "bakis ani BILINMIYORSA tetiklemiyor");
  esit(r.kararlar[0], "bilanco_yas_bilinmiyor",
       "bilinmiyor hali ize AYRI yaziliyor");

  /* JETON YOKSA: sessizce degil, IZ BIRAKARAK duruyor. */
  r = await bilancoKos(288, false, "");
  esit(r.cagrilar.length, 0, "jeton yoksa tetiklemiyor");
  esit(r.kararlar[0], "bilanco_jetonsuz", "jetonsuz hali ize yaziliyor");

  /* TAZE HALI DE IZ BIRAKIYOR: "hic bakmadi mi, bakti da taze mi
     buldu" sorusu gunluge bakinca cevaplanabilmeli. */
  r = await bilancoKos(1, false);
  esit(r.kararlar[0], "bilanco_taze", "taze karari ize yaziliyor");

  /* HABER NOBETCISI ETKILENMIYOR: ayni dosyada iki karar var ve
     bilanco alani eklenmis bir `istatistik.json` haber tarafini
     bozmamali. */
  cagrilar = [];
  const karma = bilancoOrtami(1, false, "j");
  karma.DB = sahteDB(false);
  const g2 = JSON.parse(await (await karma.ASSETS.fetch()).text());
  esit(typeof g2.uretim, "string", "haberin `uretim` alani YERINDE");
  await nobetci(karma);
  esit(cagrilar.length, 0, "taze haber + taze bilanco: hic tetik yok");

  /* Zamanlayici ikisini AYRI bekletiyor: biri dusse oteki calissin. */
  const govde = fs.readFileSync(path.join(__dirname, "worker.js"), "utf8");
  const zam = govde.slice(govde.indexOf("async scheduled("),
                          govde.indexOf("async fetch("));
  esit(zam.indexOf("ctx.waitUntil(nobetci(env))") !== -1, true,
       "nobetci ayri bekletiliyor");
  esit(zam.indexOf("ctx.waitUntil(kimlikBuda(env))") !== -1, true,
       "budama ayri bekletiliyor");
  /* KOPRU GERCEKTEN BAGLI MI. Fonksiyon dogru calissa bile
     zamanlayiciya baglanmamissa HIC KOSMAZ -- bu depoda yazili
     kusur: dugum eklendi, kural yazilmadi. */
  esit(zam.indexOf("ctx.waitUntil(bilancoNobeti(env))") !== -1, true,
       "BILANCO nobetcisi ayri bekletiliyor");

  console.log("\n" + gecti + " gecti, " + kaldi.length + " kaldi");
  process.exit(kaldi.length ? 1 : 0);
}

kos();
