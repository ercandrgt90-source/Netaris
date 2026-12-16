/**
 * Varlik TURU kodundan okunabilir etiket.
 *
 * TEK YERDE, IKI EKRAN OKUYOR. Olculdu (2026-12-16, gercek tarayici):
 * tablo yalnizca `app/varliklar.tsx` icindeydi ve 7 tur biliyordu.
 * Detay ekrani tabloyu hic kullanmiyor, ham kodu basiyordu ("ulke").
 * Liste de besleme 11 tur tasirken 6'sini (sektor, oran, endeks, kisi,
 * kur, politika) ham basiyordu.
 *
 * Turlerin kaynagi `haber_botu/analiz/graf_tohum.py` `VARLIKLAR`.
 * `site/test_mobil_kaynak.py` oradaki her turun burada etiketi
 * oldugunu siniyor; yeni bir tur eklenip buraya yazilmazsa kirmizi
 * yanar.
 */
export const TUR_ADI: Record<string, string> = {
  gosterge: "Gösterge",
  emtia: "Emtia",
  kurum: "Kurum",
  ulke: "Ülke",
  piyasa: "Piyasa",
  kripto: "Kripto",
  doviz: "Döviz",
  sektor: "Sektör",
  oran: "Oran",
  endeks: "Endeks",
  kisi: "Kişi",
  kur: "Kur",
  politika: "Politika",
};

/**
 * Varliklar arasi BAG turu -- depoda ASCII ("uyesi"), okura diakritikli.
 *
 * Olculdu (2026-12-16, gercek tarayici): detay ekrani "Fed → uyesi ABD",
 * "Jerome Powell → baskani Fed" yaziyordu. Site ayni eslemeyi
 * `site/sablonlar/varlik.html` `tur_ad` icinde tutuyor;
 * `site/test_mobil_kaynak.py` bu tablonun o sablonla BIREBIR ayni
 * oldugunu ve `graf_tohum.BAGLAR`daki her turu kapsadigini siniyor.
 */
export const BAG_TUR_ADI: Record<string, string> = {
  etkiler: "etkiler",
  belirler: "belirler",
  yayimlar: "yayımlar",
  bileseni: "bileşeni",
  degerlendirir: "değerlendirir",
  baskani: "başkanı",
  uyesi: "üyesi",
};

export function bagTurAdi(tur: string): string {
  return BAG_TUR_ADI[tur] || tur;
}

/**
 * Etiket; bilinmeyen turde ham kodu BUYUK HARFLE baslatarak dondurur.
 * Sinama yeni turu yakalayana kadar okur yine de kucuk harfli bir
 * anahtar gormesin -- ama bu bir ortme degil, kural kaynakta.
 */
export function turAdi(tur: string): string {
  if (!tur) return "";
  return TUR_ADI[tur] || tur.charAt(0).toLocaleUpperCase("tr") + tur.slice(1);
}
