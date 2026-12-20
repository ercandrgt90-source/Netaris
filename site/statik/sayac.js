/* GORUNTULENME VE BEGENI SAYACLARI
 *
 * NEDEN VAR
 * ---------
 * Tasarim taslaginda her kartin altinda goruntulenme ve begeni sayisi
 * duruyor. Site bunlari hic olcmuyordu. Sayfaya uydurma bir sayi
 * basmak bu sitede en agir ihlal olurdu -- once olcum kuruldu, sonra
 * gosterim.
 *
 * SAYI SUNUCUDAN GELIYOR, SAYFAYA BASILMIYOR
 * ------------------------------------------
 * Sayfalar statik ve gunde birkac kez uretiliyor. Sayiyi HTML'e
 * basmak, okura saatler once dondurulmus bir sayi gostermek olurdu ve
 * "1.248 goruntulenme" yazan bir kutu, sayinin canli oldugu izlenimi
 * verir. Bu yuzden sayilar sayfa acilinca aliniyor; alinamazsa kutu
 * HIC GORUNMUYOR (bkz. `hidden`). Bos bir sayac, yanlis bir sayactan
 * iyidir.
 *
 * TEK ISTEK, KART BASINA DEGIL
 * ----------------------------
 * Liste sayfasinda 20-40 kart var. Her kart icin ayri istek acilis
 * suresini bozardi; hepsi tek `POST /api/sayaclar` cagrisinda
 * soruluyor.
 *
 * GORUNTULENME GUNDE BIR KEZ
 * --------------------------
 * Ayni okurun ayni sayfayi yenilemesi sayaci sisirmesin diye tarayici
 * tarafinda gunluk bir isaret tutuluyor. Sunucu tarafinda IP
 * TUTULMUYOR: saklansa daha saglam bir sayim olurdu ama IP kisisel
 * veri ve bir sayacin dogrulugu okurun izini tutmaya degmez.
 *
 * Bunun sonucu durustce soyleniyor: bu sayi "tekil ziyaretci" degil,
 * SAYFA ACILISI. Gizlilik beyaninda da boyle yaziyor.
 */
(function () {
  "use strict";

  var API_SAYAC = "/api/sayaclar";
  var API_GORUNTULENME = "/api/goruntulenme";
  var API_BEGENI = "/api/begeni";

  /* Turkce binlik ayirici NOKTA. `toLocaleString` tarayiciya gore
     degisebiliyor ve bazi ortamlarda virgul veriyor -- sayi bicimi
     tahmine birakilmayacak kadar gorunur bir sey. */
  function bicim(n) {
    n = Number(n) || 0;
    var s = String(Math.floor(Math.abs(n)));
    var c = "";
    for (var i = 0; i < s.length; i++) {
      if (i > 0 && (s.length - i) % 3 === 0) c += ".";
      c += s.charAt(i);
    }
    return (n < 0 ? "-" : "") + c;
  }

  function gunAnahtari(yol) {
    var d = new Date();
    var g = d.getFullYear() + "-" + (d.getMonth() + 1) + "-" + d.getDate();
    return "gor:" + g + ":" + yol;
  }

  /* Yerel depo BAZI TARAYICILARDA ERISILDIGI ANDA HATA ATIYOR (gizli
     pencere, site verisi engelli). Okumasi da yazmasi da sarilmali;
     yoksa tek bir ayar butun sayaclari susturur. */
  function gorulduMu(yol) {
    try {
      return window.localStorage.getItem(gunAnahtari(yol)) === "1";
    } catch (e) { return false; }
  }
  function goruldu(yol) {
    try { window.localStorage.setItem(gunAnahtari(yol), "1"); } catch (e) {}
  }

  function gonder(adres, govde) {
    return fetch(adres, {
      method: "POST",
      headers: { "content-type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(govde)
    });
  }

  function yollariTopla() {
    var kutular = document.querySelectorAll("[data-sayac-yol]");
    var yollar = [];
    for (var i = 0; i < kutular.length; i++) {
      var y = kutular[i].getAttribute("data-sayac-yol");
      if (y && yollar.indexOf(y) === -1) yollar.push(y);
    }
    return yollar;
  }

  /* KUTUNUN ICINI BURADA KURUYORUZ -- SAYFADA BASILMIYOR.
   *
   * Eskiden makro 13 ogeyi `hidden` olarak basiyordu ve JS gelene
   * kadar hicbiri gorunmuyordu. Liste sayfasinda 40 kart = ~520 bekleyen
   * oge. Olculdu (2026-10-26): `/makro/` 3401 DOM ogesiyle esigi
   * (3400) asti ve dagitim dort saat durdu.
   *
   * Isaretleme AYNI: ayni siniflar, ayni `data-` kancalari, ayni
   * ekran okuyucu metinleri. Degisen tek sey NE ZAMAN var olduklari.
   *
   * SVG `use` ile kuruluyor cunku simgeler sayfadaki gizli
   * `<symbol>` setinden geliyor; `innerHTML` ile yazmak ad alani
   * sorunu cikarmiyor ama `createElementNS` ile kurmak daha guvenli.
   */
  function ikon(ad) {
    var AD_ALANI = "http://www.w3.org/2000/svg";
    var s = document.createElementNS(AD_ALANI, "svg");
    s.setAttribute("class", "ikon");
    s.setAttribute("aria-hidden", "true");
    s.setAttribute("width", "14");
    s.setAttribute("height", "14");
    var u = document.createElementNS(AD_ALANI, "use");
    u.setAttribute("href", "#" + ad);
    s.appendChild(u);
    return s;
  }

  /* SAYI NITELIGI DUZ METINLE KURULUYOR -- DEGISKENLE DEGIL.
   *
   * Ilk yazimda nitelik adi `oge()`ye parametre olarak geciyordu
   * (`b.setAttribute(sayiNiteligi, "")`) ve `test_secici.js` hakli
   * olarak KIRMIZI yandi: o sinama "aranan her secicinin bir
   * URETICISI var" diye bakiyor ve ureticiyi `Attribute("data-...")`
   * DUZ METNINDEN tariyor. Degiskenle kurulan nitelik, taramaya
   * gorunmez bir uretici demek -- yani kural dogru, yazim yanlisti.
   *
   * Sinamayi gevsetmek yerine uretici gorunur hale getirildi.
   */
  function oge(etiket, sinif, baslik, ikonAdi, gizliYazi) {
    var e = document.createElement(etiket);
    e.className = sinif;
    if (baslik) e.title = baslik;
    e.appendChild(ikon(ikonAdi));
    var b = document.createElement("b");
    b.textContent = "0";
    e.appendChild(b);
    var g = document.createElement("span");
    g.className = "gizli-yazi";
    g.textContent = gizliYazi;
    e.appendChild(g);
    return e;
  }

  function icKur(k) {
    /* BIR KEZ: `yaz` ayni kutu icin tekrar cagrilabilir. */
    if (k.firstElementChild) return;
    var g = oge("span", "sayac-oge", "Görüntülenme", "ik-goz",
                "görüntülenme");
    g.querySelector("b").setAttribute("data-sayac-goruntulenme", "");
    k.appendChild(g);
    if (k.hasAttribute("data-sayac-begenisiz")) return;
    /* BEGENI DUGMESI UYELIK ISTIYOR -- gerekce `_sayac.html` icinde. */
    var d = oge("button", "sayac-oge sayac-begeni", "Beğen", "ik-kalp",
                "beğeni");
    d.querySelector("b").setAttribute("data-sayac-begeni", "");
    d.type = "button";
    d.setAttribute("data-begeni-dugme", "");
    d.setAttribute("aria-pressed", "false");
    k.appendChild(d);
  }

  /* KART ESIGI (kontrol raporu 2026-12-20): kartlarin cogunda
   * "0 görüntülenme · 0 beğeni" yaziyordu ve site BOS gorunuyordu.
   * Kart sayaci ancak goruntulenme bu esige ulasinca gosteriliyor.
   * Yazinin KENDI sayfasindaki (birincil) kutu etkilenmiyor: oradaki
   * begeni dugmesi bir islev, sayi gostergesi degil. */
  var KART_ESIGI = 50;

  function yaz(yol, sayilar, benimMi) {
    var kutular = document.querySelectorAll(
      '[data-sayac-yol="' + yol.replace(/"/g, '\\"') + '"]');
    for (var i = 0; i < kutular.length; i++) {
      var k = kutular[i];
      if (!k.hasAttribute("data-sayac-birincil") &&
          (sayilar.g || 0) < KART_ESIGI) {
        k.hidden = true;
        continue;
      }
      icKur(k);
      var g = k.querySelector("[data-sayac-goruntulenme]");
      var b = k.querySelector("[data-sayac-begeni]");
      if (g) g.textContent = bicim(sayilar.g);
      if (b) b.textContent = bicim(sayilar.b);
      var d = k.querySelector("[data-begeni-dugme]");
      if (d) {
        d.setAttribute("aria-pressed", benimMi ? "true" : "false");
        d.classList.toggle("begenildi", !!benimMi);
      }
      /* Kutu ancak GERCEK bir sayi geldiginde goruluyor. */
      k.hidden = false;
    }
  }

  function sayaclariAl() {
    var yollar = yollariTopla();
    if (!yollar.length) return;
    gonder(API_SAYAC, { yollar: yollar })
      .then(function (c) { return c.ok ? c.json() : null; })
      .then(function (v) {
        if (!v || !v.sayaclar) return;
        var benim = v.benim || [];
        for (var yol in v.sayaclar) {
          if (!Object.prototype.hasOwnProperty.call(v.sayaclar, yol)) continue;
          yaz(yol, v.sayaclar[yol], benim.indexOf(yol) !== -1);
        }
      })
      .catch(function () { /* sayac yoksa sayfa yine calisiyor */ });
  }

  function goruntulenmeBildir() {
    var k = document.querySelector("[data-sayac-birincil]");
    if (!k) return;
    var yol = k.getAttribute("data-sayac-yol");
    if (!yol || gorulduMu(yol)) return;
    goruldu(yol);
    gonder(API_GORUNTULENME, { yol: yol }).catch(function () {});
  }

  document.addEventListener("click", function (o) {
    var d = o.target.closest && o.target.closest("[data-begeni-dugme]");
    if (!d) return;
    o.preventDefault();
    var kutu = d.closest("[data-sayac-yol]");
    if (!kutu) return;
    var yol = kutu.getAttribute("data-sayac-yol");
    if (!yol) return;
    d.disabled = true;
    /* BASLIK DA GIDIYOR -- panelin "Begendiklerim" listesi icin.
       Kaynagi ONCE kutunun kendi ozniteligi, sonra sayfa basligi:
       liste kartinda `document.title` sayfanin adi olurdu ve okur
       "Gundem" diye on kayit gorurdu. */
    var baslik = kutu.getAttribute("data-sayac-baslik")
      || (kutu.hasAttribute("data-sayac-birincil") ? document.title : "");
    gonder(API_BEGENI, { yol: yol, baslik: baslik })
      .then(function (c) {
        if (c.status === 401) {
          /* GIRIS SAYFASINA NIYETLE GIDIYOR.
             Okur begenmek icin basti; girisden sonra ayni sayfaya
             donmeli. `donus.js` bu adresi okuyup geri getiriyor. */
          var geri = location.pathname + location.search + location.hash;
          location.href = "/giris/?donus=" + encodeURIComponent(geri);
          return null;
        }
        return c.ok ? c.json() : null;
      })
      .then(function (v) {
        if (!v) return;
        var b = kutu.querySelector("[data-sayac-begeni]");
        if (b) b.textContent = bicim(v.begeni);
        d.setAttribute("aria-pressed", v.benim ? "true" : "false");
        d.classList.toggle("begenildi", !!v.benim);
      })
      .catch(function () {})
      .then(function () { d.disabled = false; });
  });

  function basla() {
    sayaclariAl();
    goruntulenmeBildir();
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", basla);
  } else {
    basla();
  }
})();
