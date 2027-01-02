// BILDIRIM AYARLARI
//
// Okur her turu ayri acip kapatiyor. Hepsi kapaninca cihaz kaydi
// sunucudan SILINIYOR (`bildirim.kapat`) -- "istemiyorum" diyen
// okurun jetonu bizde durmuyor.
//
// Destek olmayan ortamda (web, Expo Go, emulator, EAS'a baglanmamis
// derleme) anahtarlar devre disi ve SEBEP yaziyor. Calisiyormus gibi
// gorunen ama hicbir sey getirmeyen bir anahtar, olmayan bir
// anahtardan kotudur.

import { Stack } from "expo-router";
import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import type { BildirimTercihleri, BildirimTuru } from "../src/api";
import * as bildirim from "../src/bildirim";
import { useOturum } from "../src/oturum";
import { useTema } from "../src/tema";

export default function Bildirimler() {
  const t = useTema();
  const alt = useSafeAreaInsets().bottom;
  const { jeton } = useOturum();
  const destek = bildirim.destek();
  const [tercihler, setTercihler] = useState<BildirimTercihleri | null>(null);
  const [calisiyor, setCalisiyor] = useState(false);
  const [hata, setHata] = useState<string | null>(null);

  useEffect(() => {
    let birakildi = false;
    void bildirim.kayitOku().then((k) => {
      if (!birakildi) setTercihler(k ? k.tercihler : bildirim.bosTercihler());
    });
    return () => {
      birakildi = true;
    };
  }, []);

  const degistir = async (tur: BildirimTuru, acik: boolean) => {
    if (!tercihler || calisiyor) return;
    const yeni = { ...tercihler, [tur]: acik };
    setCalisiyor(true);
    setHata(null);
    const s = await bildirim.kaydet(yeni, jeton);
    setCalisiyor(false);
    if (s.tamam) {
      setTercihler(s.kayit ? s.kayit.tercihler : bildirim.bosTercihler());
    } else {
      // Basarisizsa anahtar ESKI konumunda kaliyor: ekran sunucunun
      // bildigi durumu gostermeli, okurun istedigini degil.
      setHata(s.hata);
    }
  };

  return (
    <>
      <Stack.Screen options={{ title: "Bildirimler" }} />
      <ScrollView
        style={{ flex: 1, backgroundColor: t.renk.zemin }}
        contentContainerStyle={{ padding: 16, paddingBottom: alt + 28, gap: 12 }}
      >
        <Text style={[d.giris, { color: t.renk.yazi2 }]}>
          Yalnızca gerçek bir olay olduğunda, her olay için bir kez
          bildirim gönderilir. Reklam ya da pazarlama bildirimi yoktur.
        </Text>

        {!destek.var ? (
          <View
            accessibilityRole="alert"
            style={[
              d.kutu,
              {
                backgroundColor: t.renk.panel2,
                borderColor: t.renk.cizgi,
                borderRadius: t.r.orta,
              },
            ]}
          >
            <Text style={[d.kutuBaslik, { color: t.renk.yazi }]}>
              Bu ortamda bildirim açılamıyor
            </Text>
            <Text style={[d.ufak, { color: t.renk.yazi2 }]}>
              {destek.sebep}
            </Text>
          </View>
        ) : null}

        <View
          style={[
            d.liste,
            {
              backgroundColor: t.renk.panel,
              borderColor: t.renk.cizgi,
              borderRadius: t.r.orta,
            },
          ]}
        >
          {bildirim.SUNULAN.map((x, i) => (
            <View
              key={x.tur}
              style={[
                d.satir,
                i > 0
                  ? {
                      borderTopWidth: StyleSheet.hairlineWidth,
                      borderTopColor: t.renk.cizgi,
                    }
                  : null,
              ]}
            >
              <View style={{ flex: 1, gap: 4 }}>
                <Text style={[d.ad, { color: t.renk.yazi }]}>{x.ad}</Text>
                <Text style={[d.ufak, { color: t.renk.yazi3 }]}>
                  {x.aciklama}
                </Text>
              </View>
              <Switch
                accessibilityLabel={x.ad}
                value={!!tercihler?.[x.tur]}
                disabled={!destek.var || !tercihler || calisiyor}
                onValueChange={(v) => void degistir(x.tur, v)}
                trackColor={{ true: t.renk.vurgu, false: t.renk.cizgiParlak }}
              />
            </View>
          ))}
        </View>

        {calisiyor ? (
          <ActivityIndicator color={t.renk.vurgu} />
        ) : null}
        {hata ? (
          <Text
            accessibilityRole="alert"
            style={[d.ufak, { color: t.renk.azalis }]}
          >
            {hata}
          </Text>
        ) : null}

        <Text style={[d.ufak, { color: t.renk.notr }]}>
          Tüm bildirimleri kapattığınızda bu cihazın kaydı sunucudan
          silinir. Giriş yaptıysanız kayıt hesabınıza bağlanır; hesabı
          sildiğinizde o da silinir.
        </Text>
      </ScrollView>
    </>
  );
}

const d = StyleSheet.create({
  giris: { fontSize: 14, lineHeight: 20 },
  kutu: {
    padding: 14,
    gap: 6,
    borderWidth: StyleSheet.hairlineWidth,
  },
  kutuBaslik: { fontSize: 15, fontWeight: "700" },
  liste: { borderWidth: StyleSheet.hairlineWidth, overflow: "hidden" },
  satir: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: 14,
    minHeight: 64,
  },
  ad: { fontSize: 15, fontWeight: "600" },
  ufak: { fontSize: 13, lineHeight: 18 },
});
