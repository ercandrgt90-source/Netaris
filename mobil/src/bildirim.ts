// BILDIRIMLER -- UYGULAMA TARAFI
//
// Arka uc 2026-10-19'dan beri hazir: `POST/DELETE /api/cihaz`
// (worker.js) ve `haber_botu/bildirim_gonder.py` (Expo Push). Bu
// modul eksik kalan yarisi: izin, jeton, kayit, tercih ve dokunulan
// bildirimin dogru ekrani acmasi.
//
// YALNIZCA GONDERILEN TURLER SUNULUYOR
// -----------------------------------
// Worker dort tur taniyor (onemli, bilanco, takvim, senaryo) ama
// gonderim hatti bugun yalnizca `bilanco` ve `takvim` uretiyor.
// "Onemli gelismeler" anahtarini acan okur hicbir sey almaz ve
// ozelligin bozuk oldugunu sanar. Sunulan secenek calismali; liste
// `SUNULAN` ve `test_mobil_bildirim.py` her sunulan turun gonderim
// hattinda bir ureticisi oldugunu siniyor.
//
// DESTEK YOKSA SEBEBI YAZILIYOR
// ----------------------------
// Dort durumda uzak bildirim ALINAMAZ ve okura "acilamadi" yerine
// nedeni soyleniyor: web, Expo Go (SDK 53'ten beri uzak bildirim
// yok), emulator ve EAS projesi baglanmamis derleme. Sahte bir
// "acildi" durumu gostermek en kotusu olurdu.
//
// KAYIT HER ACILISTA TAZELENIYOR
// ------------------------------
// Gonderim hatti yalnizca son 90 gunde gorulen cihazlara gonderiyor
// (`son_gorulme`). Kayit bir kez yapilip birakilsa, uygulamayi her
// gun acan okur 91. gunde sessizce listeden duserdi.

import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants from "expo-constants";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import * as api from "./api";

const ANAHTAR = "netaris.bildirim.v1";

/** Okura sunulan turler ve aciklamalari. Siralama ekrandaki sira. */
export const SUNULAN: {
  tur: api.BildirimTuru;
  ad: string;
  aciklama: string;
}[] = [
  {
    tur: "bilanco",
    ad: "Bilanço analizleri",
    aciklama: "Yeni bir şirket bilançosunun analizi yayımlandığında",
  },
  {
    tur: "takvim",
    ad: "Ekonomik takvim",
    aciklama:
      "Yüksek etkili bir veri açıklanmadan en çok 2 saat önce; " +
      "saati kesinleşmemiş açıklamalar için bildirim gönderilmez",
  },
];

export type Kayit = {
  jeton: string;
  tercihler: api.BildirimTercihleri;
};

export function bosTercihler(): api.BildirimTercihleri {
  const t = {} as api.BildirimTercihleri;
  for (const x of api.BILDIRIM_TURLERI) t[x] = false;
  return t;
}

/** EAS proje kimligi. Push jetonu bunsuz alinamiyor. */
export function projeKimligi(): string | null {
  const eas = (Constants.expoConfig?.extra as { eas?: { projectId?: string } })
    ?.eas;
  const k = eas?.projectId || Constants.easConfig?.projectId;
  return typeof k === "string" && k ? k : null;
}

/** Bu ortamda uzak bildirim alinabilir mi; alinamiyorsa NEDEN. */
export function destek(): { var: true } | { var: false; sebep: string } {
  if (Platform.OS === "web") {
    return {
      var: false,
      sebep: "Tarayıcıda bildirim yok. Telefondaki uygulamada açılıyor.",
    };
  }
  if (Constants.executionEnvironment === "storeClient") {
    return {
      var: false,
      sebep:
        "Expo Go uzak bildirim desteklemiyor. Mağazadan kurulan " +
        "uygulamada açılıyor.",
    };
  }
  if (!Device.isDevice) {
    return {
      var: false,
      sebep: "Emülatörde bildirim jetonu alınamıyor; gerçek cihaz gerekli.",
    };
  }
  if (!projeKimligi()) {
    return {
      var: false,
      sebep:
        "Bu derleme bir EAS projesine bağlanmamış; bildirim jetonu " +
        "alınamıyor.",
    };
  }
  return { var: true };
}

export async function kayitOku(): Promise<Kayit | null> {
  try {
    const s = await AsyncStorage.getItem(ANAHTAR);
    if (!s) return null;
    const d = JSON.parse(s) as Kayit;
    if (!d || typeof d.jeton !== "string" || !d.jeton) return null;
    return { jeton: d.jeton, tercihler: { ...bosTercihler(), ...d.tercihler } };
  } catch {
    return null;
  }
}

async function kayitYaz(k: Kayit | null): Promise<void> {
  try {
    if (k) await AsyncStorage.setItem(ANAHTAR, JSON.stringify(k));
    else await AsyncStorage.removeItem(ANAHTAR);
  } catch {
    // Depo yazilamazsa sunucudaki kayit yine gecerli; bir sonraki
    // acilista ekran "kapali" gorunur ve okur yeniden acabilir.
  }
}

export type Sonuc =
  | { tamam: true; kayit: Kayit | null }
  | { tamam: false; hata: string };

/** Izin ister, jetonu alir ve tercihlerle birlikte sunucuya yazar.
 *  Hicbir tur secili degilse kaydi SILER (`kapat`). */
export async function kaydet(
  tercihler: api.BildirimTercihleri,
  oturumJetonu?: string | null,
): Promise<Sonuc> {
  if (!api.BILDIRIM_TURLERI.some((t) => tercihler[t])) return kapat();
  const d = destek();
  if (!d.var) return { tamam: false, hata: d.sebep };

  let izin = await Notifications.getPermissionsAsync();
  if (!izin.granted && izin.canAskAgain) {
    izin = await Notifications.requestPermissionsAsync();
  }
  if (!izin.granted) {
    return {
      tamam: false,
      hata: izin.canAskAgain
        ? "Bildirim izni verilmedi."
        : "Bildirim izni kapalı. Telefonun Ayarlar > Netaris > " +
          "Bildirimler bölümünden açabilirsiniz.",
    };
  }

  if (Platform.OS === "android") {
    // Android 8+ kanal olmadan bildirimi GOSTERMIYOR.
    await Notifications.setNotificationChannelAsync("default", {
      name: "Netaris",
      importance: Notifications.AndroidImportance.DEFAULT,
    });
  }

  let jeton: string;
  try {
    const j = await Notifications.getExpoPushTokenAsync({
      projectId: projeKimligi() as string,
    });
    jeton = j.data;
  } catch {
    return { tamam: false, hata: "Bildirim jetonu alınamadı." };
  }

  try {
    const c = await api.cihazKaydet(
      jeton,
      Platform.OS,
      tercihler,
      oturumJetonu || undefined,
    );
    // SUNUCUNUN YAZDIGI tercih saklaniyor -- istenen degil.
    const kayit = { jeton, tercihler: { ...bosTercihler(), ...c.tercihler } };
    await kayitYaz(kayit);
    return { tamam: true, kayit };
  } catch (h) {
    return {
      tamam: false,
      hata: h instanceof Error ? h.message : "Kayıt yapılamadı.",
    };
  }
}

/** Bildirimleri tamamen kapatir: sunucudaki kayit SILINIR. */
export async function kapat(): Promise<Sonuc> {
  const k = await kayitOku();
  if (k) {
    try {
      await api.cihazSil(k.jeton);
    } catch (h) {
      // Silinemediyse yerel kayit KORUNUYOR: silmis gibi davranmak,
      // okura bildirim gelmeye devam ederken ekranda "kapali" demek
      // olurdu.
      return {
        tamam: false,
        hata: h instanceof Error ? h.message : "Kayıt silinemedi.",
      };
    }
  }
  await kayitYaz(null);
  return { tamam: true, kayit: null };
}

/** Acilista ve oturum degisince: kayit varsa sunucuda tazele
 *  (`son_gorulme` ve uye bagi). Izin ISTEMEZ -- okuru acilista
 *  izin penceresiyle karsilamak yok. */
export async function tazele(oturumJetonu?: string | null): Promise<void> {
  const k = await kayitOku();
  if (!k || !destek().var) return;
  try {
    const izin = await Notifications.getPermissionsAsync();
    if (!izin.granted) return;
    await api.cihazKaydet(
      k.jeton,
      Platform.OS,
      k.tercihler,
      oturumJetonu || undefined,
    );
  } catch {
    // Ag yoksa bir sonraki acilista tekrar denenir.
  }
}

/** Bildirimdeki web yolunu uygulama rotasina cevirir.
 *
 *  YALNIZCA BILINEN ROTALAR. Bilinmeyen bir yol bos ekrana ya da
 *  "bulunamadi"ya goturmek yerine hic acilmiyor (uygulama zaten
 *  acik kalir). Gonderim hatti bugun `/analiz/<slug>/` ve `/takvim/`
 *  uretiyor. */
export function rota(yol: unknown): string | null {
  if (typeof yol !== "string") return null;
  const y = yol.split(/[?#]/)[0].replace(/\/+$/, "");
  let m = y.match(/^\/(analiz|haber)\/([a-z0-9-]+)$/);
  if (m) return `/${m[1]}/${m[2]}`;
  m = y.match(/^\/(bilanco|varlik)\/([a-z0-9_-]+)$/i);
  if (m) return `/${m[1]}/${m[2].toLowerCase()}`;
  if (/^\/(takvim|haberler|bilancolar|varliklar)$/.test(y)) return y;
  return null;
}

let _isleyiciKuruldu = false;

/** Uygulama acikken gelen bildirim de gosterilsin. */
export function isleyiciKur(): void {
  if (_isleyiciKuruldu || Platform.OS === "web") return;
  _isleyiciKuruldu = true;
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: true,
      shouldSetBadge: false,
    }),
  });
}

/** Dokunulan bildirimin rotasini dinler. Cagiran `ac(rota)` verir. */
export function dokunmaDinle(ac: (r: string) => void): () => void {
  if (Platform.OS === "web") return () => {};
  const isle = (c: Notifications.NotificationResponse | null) => {
    const r = rota(c?.notification.request.content.data?.yol);
    if (r) ac(r);
  };
  // Uygulama KAPALIYKEN dokunulan bildirim: acilista son yanit.
  Notifications.getLastNotificationResponseAsync()
    .then((c) => {
      isle(c);
      return Notifications.clearLastNotificationResponseAsync();
    })
    .catch(() => {});
  const abone = Notifications.addNotificationResponseReceivedListener(isle);
  return () => abone.remove();
}
