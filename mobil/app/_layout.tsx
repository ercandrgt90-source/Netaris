// KOK YERLESIM
//
// Tema saglayici en ustte: alt butun ekranlar paleti buradan aliyor.
// Guvenli ekran bolgeleri (centik, ev dugmesi serid) burada
// yonetiliyor -- her ekranda ayri ayri yonetmek, bir ekranda
// unutmak demekti.

import { Stack, useRouter } from "expo-router";
import { StatusBar } from "expo-status-bar";
import React, { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";

import * as bildirim from "../src/bildirim";
import { OturumSaglayici, useOturum } from "../src/oturum";
import { TemaSaglayici, useTema } from "../src/tema";

/** Bildirim: dokunulan bildirim dogru ekrani acar; kayit varsa
 *  acilista ve oturum degisince sunucuda tazelenir (gerekce
 *  `bildirim.ts` basinda: 90 gun gorulmeyen cihaza gonderilmiyor). */
function BildirimBagi() {
  const router = useRouter();
  const { jeton, hazirlaniyor } = useOturum();
  useEffect(() => {
    bildirim.isleyiciKur();
    return bildirim.dokunmaDinle((r) => router.push(r as never));
  }, [router]);
  useEffect(() => {
    if (!hazirlaniyor) void bildirim.tazele(jeton);
  }, [jeton, hazirlaniyor]);
  return null;
}

function Yiginlar() {
  const t = useTema();
  return (
    <>
      {/* Durum cubugu yazisi temaya gore: koyu zeminde acik yazi.
          Sabit birakilsa koyu temada okunmaz oluyordu. */}
      <StatusBar style={t.ad === "koyu" ? "light" : "dark"} />
      <BildirimBagi />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: t.renk.ustZemin },
          headerTintColor: t.renk.ustYazi,
          headerTitleStyle: { fontWeight: "700" },
          contentStyle: { backgroundColor: t.renk.zemin },
        }}
      >
        <Stack.Screen name="(sekmeler)" options={{ headerShown: false }} />
        <Stack.Screen
          name="haber/[slug]"
          options={{ title: "Haber", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="analiz/[slug]"
          options={{ title: "Araştırma", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="takvim"
          options={{ title: "Ekonomik takvim", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="varliklar"
          options={{ title: "Varlıklar", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="varlik/[kod]"
          options={{ title: "Varlık", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="senaryo-yaz"
          options={{ title: "Senaryo yaz", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="ara"
          options={{ title: "Ara", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="hesap-sil"
          options={{ title: "Hesabı sil", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="bildirimler"
          options={{ title: "Bildirimler", headerBackTitle: "Geri" }}
        />
        <Stack.Screen
          name="haberler"
          options={{ title: "Haberler", headerBackTitle: "Geri" }}
        />
      </Stack>
    </>
  );
}

export default function KokYerlesim() {
  return (
    <SafeAreaProvider>
      <TemaSaglayici>
        {/* Oturum TEMANIN ICINDE: oturum ekranlari da paleti
            kullaniyor ve tema once kurulmali. */}
        <OturumSaglayici>
          <Yiginlar />
        </OturumSaglayici>
      </TemaSaglayici>
    </SafeAreaProvider>
  );
}
