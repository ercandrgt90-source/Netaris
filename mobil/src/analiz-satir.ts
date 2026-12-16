// ANALIZ ALT SATIRI -- detay ekrani ve liste karti AYNI kurali kullaniyor.
//
// Olculdu (2026-12-16, gercek tarayici): kural once yalnizca detay
// ekranina yazildi; liste kartlari ayni alanlari kendi basina basmaya
// devam etti ("Piyasa tepkisi: ... · 2026-12-16"). Kanitlanmis bir
// duzeltmenin ikinci yuzeye yayilmamasi bu depoda yazili bir kusur
// sinifi; tek islev, iki cagiran.

import { tarihTR } from "./tarih";

/**
 * Bir VARLIGI adlandirmayan, uretecin SABIT yazdigi kodlar.
 *
 * OLCULDU (2026-12-16): olay analizlerinde alt satir "(OLAY)" yaziyordu.
 * Liste yalnizca MAKRO ve YORUM'u biliyordu; `uret_olay.py` "OLAY",
 * `uret_uye_yazi.py` "UYE" yaziyor. `site/test_mobil_kaynak.py` bu
 * listeyi ureticilerin kaynagindaki sabit `kod="..."` degerleriyle
 * karsilastiriyor -- yeni bir yer tutucu eklenip buraya yazilmazsa
 * kirmizi yanar.
 */
export const YER_TUTUCU_KODLAR = ["MAKRO", "YORUM", "OLAY", "UYE", "ORNEK"];

const ISO_GUN = /^\d{4}-\d{2}-\d{2}$/;

type AltSatirAlanlari = {
  sirket?: string;
  kod?: string;
  donem?: string;
  sektor?: string;
  tarih?: string;
};

/**
 * Donem metni: ISO gun ise Turkce; analizin kendi tarihiyle AYNIYSA bos
 * (ayni gunu iki bicimde iki kez gostermek olurdu). Bilanco donemi
 * ("2026 3. çeyrek") oldugu gibi.
 */
export function donemMetni(donem: string, tarih: string): string {
  if (!donem) return "";
  if (!ISO_GUN.test(donem)) return donem;
  return donem === (tarih || "").slice(0, 10) ? "" : tarihTR(donem);
}

/**
 * Baslik alti: sirket (kod) · donem · sektor.
 *
 * Kod yer tutucuysa ya da sirket metninde zaten geciyorsa yazilmiyor
 * ("BTC teknik görünüm (BTC)" tekrari).
 */
export function analizAltSatiri(v: AltSatirAlanlari): string {
  const kod = v.kod && !YER_TUTUCU_KODLAR.includes(v.kod)
    && !(v.sirket || "").toUpperCase().includes(v.kod.toUpperCase())
    ? ` (${v.kod})` : "";
  return [(v.sirket || "") + kod, donemMetni(v.donem || "", v.tarih || ""),
    v.sektor || ""]
    .filter((x) => x.trim())
    .join(" · ");
}

/**
 * Liste kartinda sirket satiri: baslikla AYNI icerigi tekrar ediyorsa
 * yazilmiyor. Olay analizinde `sirket` "Piyasa tepkisi: <baslik>";
 * kartta baslik zaten hemen ustte.
 */
export function kartSirketi(sirket: string, baslik: string): string {
  if (!sirket) return "";
  const s = sirket.toLocaleLowerCase("tr");
  const b = (baslik || "").toLocaleLowerCase("tr").trim();
  return b && s.includes(b) ? "" : sirket;
}

/**
 * Kartin alt satiri: sirket · donem · okuma suresi. Ayirici yalnizca
 * DOLU parcalar arasina; bos ilk parca "· 1 dk" gibi bir satir
 * uretiyordu (olculdu, 2026-12-16).
 */
export function kartMetaSatiri(a: {
  sirket?: string;
  baslik?: string;
  donem?: string;
  tarih?: string;
  okuma_dk?: number;
}): string {
  return [
    kartSirketi(a.sirket || "", a.baslik || ""),
    donemMetni(a.donem || "", a.tarih || ""),
    a.okuma_dk ? `${a.okuma_dk} dk` : "",
  ].filter((x) => x.trim()).join(" · ");
}

/**
 * Kutu aciklamasi kutu basligiyla AYNI cumleyle basliyorsa o cumle
 * atiliyor. Olculdu (2026-12-16): takvim "Saatler Türkiye saatiyle
 * (UTC+3)" basligini, piyasalar "Gecikmeli veri" basligini gövdede bir
 * kez daha yaziyordu -- metin beslemeden geliyor, baslik ekranda.
 */
export function baslikTekrarsiz(metin: string, baslik: string): string {
  const m = (metin || "").trim();
  const b = (baslik || "").trim().replace(/\.$/, "");
  if (!b || !m.startsWith(b)) return m;
  return m.slice(b.length).replace(/^[.\s]+/, "");
}
