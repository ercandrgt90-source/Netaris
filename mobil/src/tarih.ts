/**
 * ISO gun ("2026-12-16") -> "16 Aralık 2026". Tanimadigi bicimi oldugu
 * gibi dondurur.
 *
 * Ayri modulde cunku hem `bilesen.tsx` hem `analiz-satir.ts` kullaniyor;
 * `bilesen`de dursa iki modul birbirini ice aktarirdi (dongu).
 * `bilesen` bunu disa aktarmaya devam ediyor -- mevcut cagiranlar
 * degismedi.
 */
export function tarihTR(iso: string): string {
  if (!iso) return "";
  const ay = [
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
  ];
  const p = iso.split("-");
  if (p.length !== 3) return iso;
  const a = parseInt(p[1], 10);
  if (!a || a > 12) return iso;
  return `${parseInt(p[2], 10)} ${ay[a - 1]} ${p[0]}`;
}
