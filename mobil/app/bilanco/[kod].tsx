// BILANCO DETAYI
//
// RAKAM AI YORUMUNU BEKLEMIYOR. Site tarafinda bilanco sayfasi
// yorum uretilemezse HIC yazilmiyor; olculdu (2026-11-22): ozette
// 384 sirketin olcumu var, 2026 3. ceyrek sayfasi olan 341. Bu
// ekran rakami yorumdan ayirarak gosteriyor ve yorum yayimlanmissa
// sayfaya bag veriyor.
//
// UC KURAL EKRANDA GORUNUR:
//
// 1. DERINLIK GIZLENMIYOR. "ozet" derinliginde TL seviyeleri henuz
//    cekilmemis; tabloyu sessizce bos birakmak okura ariza
//    izlenimi verirdi. Sebebi yazili.
//
// 2. ISARET DEGISIMINDE YUZDE YOK. Kardan zarara gecen kalemde
//    "yuzde kac azaldi" sorusunun cevabi yoktur; besleme `degisim`i
//    null gonderiyor ve ekran iki donemin SEVIYESINI yan yana
//    basiyor. Sitede de ayni kural geciyor (olculdu: 220 sayfada
//    597 yaniltici yuzde uretilmisti).
//
// 3. DONEM VE CEKIM ZAMANI SAYIDAN AYRILMIYOR. Bir bilanco rakami
//    tek basina "guncel" izlenimi veriyor; hangi donem oldugu ve
//    verinin ne zaman alindigi birlikte duruyor.
//
// BICIMLENDIRME YOK: butun metinler beslemeden hazir geliyor
// (`deger_metin`, `degisim_metin`). Burada yeniden bicimlendirmek,
// "474,39 milyar TL" karari Python'da ve TypeScript'te ayri ayri
// verilmesi olurdu ve iki yer zamanla ayrisir.

import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import React from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import * as api from "../../src/api";
import { Durum, Etiket, tarihTR } from "../../src/bilesen";
import { useTema, yonRengi } from "../../src/tema";
import { useVeri } from "../../src/veri";

/**
 * Eğilim serisinde AÇILIŞTA hangi kalem çizilsin.
 *
 * Okur bunu değiştirebiliyor; varsayılan DEĞİŞMEDİ çünkü hasılat
 * her şirkette dolu (ölçüldü: 486/486) ve ilk bakışta sorulan soru.
 */
const SERI_ALANI = "hasilat";

/*
 * KALEM SEÇİCİ NEDEN VAR -- ÖLÇÜLDÜ (2026-12-16).
 *
 * Besleme dönem başına BEŞ kalem taşıyor, ekran yalnızca hasılatı
 * gösteriyordu:
 *
 *     toplam değer          8.586
 *     gösterilen (hasılat)  1.933  (%23)
 *     ÇEKİLİP GÖSTERİLMEYEN 6.653  (%77)
 *
 * Yani veri 486 şirketin yükünde zaten İNİYORDU ve %77'si hiçbir
 * yerde görünmüyordu. Bu depoda yazılı kusur sınıfı: "veri var, bağ
 * yok" -- ölçüt, üretilen çıktıda SAYMAK. Göstermek ek ağ isteği
 * değil; veri aynı dosyada, aynı istekte.
 *
 * SEÇENEKLER TÜRETİLMİYOR, `seri_alanlari` ile BESLEMEDEN geliyor.
 * `olcumler`den türetmek mümkün görünüyordu ve YANLIŞTI: o dizi EN
 * SON DÖNEMDEN kuruluyor, seri önceki dönemleri de taşıyor. Ölçüldü:
 * ATLAS ve SANEL'de FAVÖK son çeyrekte boş, seride dolu -- türetme o
 * iki şirkette FAVÖK'ü sunmazdı. Etiket de orada uydurulmuyor:
 * `uret_bilanco_sayfa.KALEMLER`den, sayfayı kuran aynı sabitten.
 */

/**
 * Basit kıvılcım: seriyi dar bir alanda çubuklarla gösterir.
 *
 * Grafik kütüphanesi EKLENMEDİ -- tek bir eğri için ek paket ve ek
 * boyut demekti; `varlik/[kod].tsx` de aynı gerekçeyle böyle.
 *
 * NEGATİF DEĞER DE ÇİZİLİYOR: taban serinin en küçüğü, yani zarar
 * eden çeyrek "sıfır" gibi görünmüyor. Eksik gözlem atlanıyor,
 * sıfır sayılmıyor -- "veri yok" ile "değer sıfır" ayrı şeyler.
 *
 * EKSİK GÖZLEM YERİNİ KORUYOR -- ÖLÇÜLDÜ (2026-12-16).
 *
 * İlk yazım boş dönemi DİZİDEN ATIYORDU. Hasılat her dönemde dolu
 * olduğu için görünmedi; kalem seçici gelince açığa çıktı: ATLAS'ta
 * FAVÖK son çeyrekte boş, kalan üç çubuk sıkışıyor ve VURGU RENGİ
 * 2026 2. çeyreğe -- tablonun "—" yazdığı son dönemin yerine --
 * düşüyordu. Grafik tabloyla çelişiyordu.
 *
 * Şimdi her dönem bir yuva: boş dönem çubuksuz kalıyor, çubuklar
 * tablo satırlarıyla hizalı. Vurgu "en son DÖNEM" demek; o dönem
 * boşsa hiçbir çubuk vurgulanmıyor -- daha eski bir dönemi en son
 * gibi göstermektense.
 */
function Kivilcim({ degerler }: { degerler: (number | null)[] }) {
  const t = useTema();
  const dolu = degerler.filter((v): v is number => v !== null);
  if (dolu.length < 3) return null;
  const enAz = Math.min(...dolu);
  const enCok = Math.max(...dolu);
  const aralik = enCok - enAz || 1;
  return (
    <View style={d.kivilcim} accessibilityLabel="Son dönemlerin seyri">
      {degerler.map((v, i) =>
        v === null ? (
          <View key={i} style={{ flex: 1 }} />
        ) : (
          <View
            key={i}
            style={{
              flex: 1,
              height: Math.max(2, ((v - enAz) / aralik) * 40),
              backgroundColor:
                i === degerler.length - 1 ? t.renk.vurgu : t.renk.cizgiParlak,
              borderRadius: 1,
            }}
          />
        ),
      )}
    </View>
  );
}

export default function BilancoDetayi() {
  const { kod } = useLocalSearchParams<{ kod: string }>();
  const t = useTema();
  const router = useRouter();
  const alt = useSafeAreaInsets().bottom;
  const b = useVeri(
    () => api.bilanco(String(kod)),
    [kod],
    `/v1/bilanco/${String(kod).toLowerCase()}.json`,
  );

  const v = b.veri;
  const [secilenAlan, setSecilenAlan] = React.useState(SERI_ALANI);

  // SERI EN YENI BASTA GELIYOR; cizim SOLDAN SAGA eski -> yeni
  // olmali, yoksa artan bir egilim azaliyor gibi gorunur.
  const seri = v ? [...v.seri].reverse() : [];
  // SURUM KAYMASINA DAYANIKLI.
  //
  // Uygulama `TABAN`i sabit tutuyor ve CANLI beslemeyi cekiyor; yani
  // magazadaki surum ile yayindaki besleme AYNI ANDA degismiyor.
  // `seri_alanlari` henuz yayimlanmamis bir beslemede yoksa, bu satir
  // olmadan `alanlar` bos kalir ve EGILIM KUTUSU TUMDEN KAYBOLURDU --
  // yeni bir ozellik eklerken calisan bir ozelligi kirmak.
  //
  // Geri dusus ESKI DAVRANISIN TA KENDISI: yalnizca hasilat, tek
  // kalem oldugu icin secici de gorunmuyor. Etiket yine UYDURULMUYOR,
  // `olcumler`den geliyor. Bu bir kusuru ortmuyor: beslemenin alani
  // GERCEKTEN urettigini `sozlesme-sinamasi.mjs` 499 dosyada ve
  // `test_bilanco_besleme.py` yapida ayrica tutuyor.
  const alanlar = v?.seri_alanlari?.length
    ? v.seri_alanlari
    : (v?.olcumler ?? [])
        .filter((o) => o.alan === SERI_ALANI && o.ad)
        .map((o) => ({ alan: o.alan, ad: o.ad }));

  // SECIM DUSUYOR, EFEKT YOK. Baska bir sirkete gecildiginde secili
  // kalem o sirkette olmayabilir (ornegin FAVÖK yok). `useEffect` ile
  // duzeltmek bir kare BOS tablo gosterirdi; turetmek gostermiyor.
  const secili = alanlar.some((a) => a.alan === secilenAlan)
    ? secilenAlan
    : alanlar[0]?.alan || SERI_ALANI;
  const seciliAd = alanlar.find((a) => a.alan === secili)?.ad || "";

  // Donem basina BIR yuva; bos donem `null` -- atilmiyor (bkz. Kivilcim).
  const cizim = seri
    .map((s) => s[secili])
    .map((x) => (typeof x === "number" && Number.isFinite(x) ? x : null));

  return (
    <>
      <Stack.Screen options={{ title: v?.kod || String(kod || "Bilanço") }} />
      <ScrollView
        style={{ backgroundColor: t.renk.zemin }}
        contentContainerStyle={{
          padding: 16,
          paddingBottom: alt + 32,
          gap: 14,
        }}
      >
        <Durum
          yukleniyor={b.yukleniyor}
          hata={b.engelleyenHata}
          yenile={b.yenile}
        />

        {v ? (
          <>
            <View style={{ gap: 4 }}>
              <Text style={[d.baslik, { color: t.renk.yazi }]}>{v.kod}</Text>
              <Text style={[d.unvan, { color: t.renk.yazi2 }]}>{v.unvan}</Text>
            </View>

            <View style={d.satir}>
              {v.sektor ? <Etiket metin={v.sektor} /> : null}
              {/* TURKCESI YOKSA GOSTERILMIYOR. Ham ad Ingilizceydi
                  ("Aerospace & Defense"); ceviri beslemede. */}
              {v.alt_sektor_tr ? (
                <Text style={[d.ufak, { color: t.renk.notr }]}>
                  {v.alt_sektor_tr}
                </Text>
              ) : null}
            </View>

            {/* DONEM VE CEKIM ZAMANI -- SAYIDAN AYRILMIYOR. */}
            <Text style={[d.ufak, { color: t.renk.notr }]}>
              {v.donem}
              {v.donem_bitis ? ` · dönem sonu ${tarihTR(v.donem_bitis)}` : ""}
              {v.guncellendi
                ? ` · veri ${tarihTR(v.guncellendi.slice(0, 10))}`
                : ""}
            </Text>

            {/* ORANLAR VE SEKTOR MEDYANI. Medyan kesitsel bir
                istatistik: tek sirketin verisinden uretilemez,
                beslemede sektor ozetinden geliyor. */}
            {v.oranlar.length > 0 ? (
              <View
                style={[
                  d.kutu,
                  {
                    backgroundColor: t.renk.panel,
                    borderColor: t.renk.cizgi,
                    borderRadius: t.r.orta,
                  },
                ]}
              >
                <Text style={[d.kutuBaslik, { color: t.renk.notr }]}>
                  ORANLAR
                </Text>
                {v.oranlar.map((o) => (
                  <View key={o.alan} style={d.oranSatiri}>
                    <Text style={[d.oranAd, { color: t.renk.yazi2 }]}>
                      {o.ad}
                    </Text>
                    <Text style={[d.oranDeger, { color: t.renk.yazi }]}>
                      {o.deger_metin}
                    </Text>
                    {/* MEDYAN YOKSA HICBIR SEY YAZILMIYOR.
                        Sektorde ucten az sirket varsa medyan
                        uretilmiyor ve "0" yazmak olcumsuzlugu
                        olcum gibi gostermek olurdu. */}
                    <Text style={[d.oranMedyan, { color: t.renk.notr }]}>
                      {o.medyan_metin ? `medyan ${o.medyan_metin}` : ""}
                    </Text>
                  </View>
                ))}
                {/* NOT YALNIZCA MEDYAN GERCEKTEN VARSA.
                    Ölçüldü (TUPRS, gerçek Chrome): Enerji sektöründe
                    iki şirket var, eşik üç -- yani hiçbir satırda
                    medyan basılmıyor ama not yine de "Medyan, 2
                    şirketlik sektör kümesinden" diyordu. Olmayan bir
                    kıyası varmış gibi duyurmak, boş bırakmaktan
                    kötü. */}
                {v.oranlar.some((o) => o.medyan_metin) ? (
                  <Text style={[d.ufak, { color: t.renk.notr }]}>
                    Medyan, {v.sektor_sirket_sayisi} şirketlik sektör
                    kümesinden.
                  </Text>
                ) : null}
              </View>
            ) : null}

            {/* SEVIYE TABLOSU -- yalnizca defter derinliginde. */}
            {v.olcumler.length > 0 ? (
              <View
                style={[
                  d.kutu,
                  {
                    backgroundColor: t.renk.panel,
                    borderColor: t.renk.cizgi,
                    borderRadius: t.r.orta,
                  },
                ]}
              >
                <Text style={[d.kutuBaslik, { color: t.renk.notr }]}>
                  ÖLÇÜMLER · ÖNCEKİ YILIN AYNI DÖNEMİNE GÖRE
                </Text>
                {v.olcumler.map((o) => (
                  <View key={o.alan} style={d.olcumSatiri}>
                    <Text style={[d.olcumAd, { color: t.renk.yazi2 }]}>
                      {o.ad}
                    </Text>
                    <View style={{ alignItems: "flex-end", gap: 1 }}>
                      <Text style={[d.olcumDeger, { color: t.renk.yazi }]}>
                        {o.deger_metin}
                      </Text>
                      {/* DEGISIM VARSA YUZDE, YOKSA ONCEKI SEVIYE.
                          Isaret degisiminde yuzde uretilmiyor ama
                          bilgi SILINMIYOR: okur "ne oldu" sorusunun
                          cevabini iki seviyeyi gorerek aliyor. */}
                      {o.degisim_metin ? (
                        <Text
                          style={[
                            d.olcumDegisim,
                            {
                              color: yonRengi(
                                t,
                                (o.degisim ?? 0) >= 0 ? "artis" : "azalis",
                              ),
                            },
                          ]}
                        >
                          {o.degisim_metin}
                        </Text>
                      ) : o.once_metin ? (
                        <Text style={[d.ufak, { color: t.renk.notr }]}>
                          önce {o.once_metin}
                        </Text>
                      ) : null}
                    </View>
                  </View>
                ))}
              </View>
            ) : (
              // DERINLIK "ozet": SEBEBI YAZILI.
              //
              // Bos tablo basmak ya da hic bolum gostermemek, okura
              // "uygulama bozuk" dusuncesi verirdi. Eksik olan sey
              // belirli: o sirketin mali tablosu henuz cekilmedi.
              <View
                style={[
                  d.kutu,
                  {
                    backgroundColor: t.renk.panel2,
                    borderColor: t.renk.cizgi,
                    borderRadius: t.r.kucuk,
                  },
                ]}
              >
                <Text style={[d.kutuBaslik, { color: t.renk.uyari }]}>
                  TABLO HENÜZ ÇEKİLMEDİ
                </Text>
                <Text style={[d.govde, { color: t.renk.yazi2 }]}>
                  Bu şirketin oranları ölçüldü, TL seviyeleri henüz
                  alınmadı. Mali tablolar şirket şirket ve kaynağa yük
                  bindirmeden çekiliyor; sıradaki koşularda bu bölüm
                  dolacak.
                </Text>
              </View>
            )}

            {/* EGILIM -- son donemler.
                KUTU ARTIK CIZIME DEGIL SERIYE BAGLI. Once kosul
                `cizim.length >= 3` idi: secili kalemin noktasi aza
                dusunce kutu -- ve icindeki SECICI -- kaybolurdu,
                yani okur geri donemezdi. Kivilcim hala 3 nokta
                istiyor; tablo her durumda duruyor.
                Olculdu: bu degisiklik hasilat noktasi 3'ten az olan
                2 sirkette tabloyu GORUNUR kiliyor (486'da 2). */}
            {alanlar.length > 0 && seri.length > 0 ? (
              <View
                style={[
                  d.kutu,
                  {
                    backgroundColor: t.renk.panel,
                    borderColor: t.renk.cizgi,
                    borderRadius: t.r.orta,
                  },
                ]}
              >
                <Text style={[d.kutuBaslik, { color: t.renk.notr }]}>
                  {seciliAd.toLocaleUpperCase("tr")} · SON {seri.length} DÖNEM
                </Text>

                {/* KALEM SECICI.
                    Tek kalem varsa SUNULMUYOR: secenegi olmayan bir
                    secici, dokunulabilir gorunup hicbir sey yapmaz.
                    DOKUNMA HEDEFI 44x44 (WCAG 2.5.8) -- bu deponun
                    kendi kurali ve `mobil/erisim_olcumu.mjs` olcuyor;
                    yukseklik `minHeight` ile, genislik dolgu ile
                    saglaniyor. */}
                {alanlar.length > 1 ? (
                  <ScrollView
                    horizontal
                    showsHorizontalScrollIndicator={false}
                    contentContainerStyle={d.seciciSatiri}
                    accessibilityRole="tablist"
                  >
                    {alanlar.map((a) => {
                      const acik = a.alan === secili;
                      return (
                        <Pressable
                          key={a.alan}
                          onPress={() => setSecilenAlan(a.alan)}
                          // ROL "tab", "button" DEGIL -- OLCULDU.
                          //
                          // Ilk yazimda `accessibilityRole="button"` +
                          // `accessibilityState={{ selected }}` vardi ve
                          // gercek tarayicida olctugumde `aria-selected`
                          // DOM'a HIC YAZILMAMISTI: secili kalemin tek
                          // isareti RENKTI, yani ekran okuyucu hangi
                          // kalemin acik oldugunu soyleyemiyordu.
                          //
                          // Iki sebep vardi, ikisi de olcumle bulundu:
                          //   1. react-native-web `accessibilityState`i
                          //      DEGIL duz `aria-selected` propunu
                          //      okuyor (kaynagi: createDOMProps).
                          //   2. `aria-selected` zaten `role="button"`
                          //      uzerinde GECERSIZ ARIA -- yalnizca
                          //      tab/option/row/gridcell'de anlamli.
                          //
                          // Dogru olan rolun kendisiydi: bu satir bir
                          // sekme kumesi, sarmalayici da `tablist`.
                          // Her iki prop da veriliyor: yerli taraf
                          // `accessibilityState`i, web `aria-selected`i
                          // okuyor ("platform farki kusuru gizler").
                          accessibilityRole="tab"
                          accessibilityState={{ selected: acik }}
                          aria-selected={acik}
                          accessibilityLabel={`${a.ad} serisini göster`}
                          style={[
                            d.secici,
                            {
                              borderColor: acik ? t.renk.vurgu : t.renk.cizgi,
                              backgroundColor: acik
                                ? t.renk.cizgi
                                : "transparent",
                              borderRadius: t.r.kucuk,
                            },
                          ]}
                        >
                          <Text
                            style={[
                              d.seciciYazi,
                              { color: acik ? t.renk.yazi : t.renk.yazi2 },
                            ]}
                          >
                            {a.ad}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </ScrollView>
                ) : null}

                <Kivilcim degerler={cizim} />
                {seri.map((s) => (
                  <View key={`${s.etiket}-${s.bitis}`} style={d.seriSatiri}>
                    <Text style={[d.ufak, { color: t.renk.notr }]}>
                      {s.etiket}
                    </Text>
                    <Text style={[d.seriDeger, { color: t.renk.yazi2 }]}>
                      {s.metin?.[secili] || "—"}
                    </Text>
                  </View>
                ))}
                {/* MEVSIMSELLIK NOTU: ardisik donemler bir yil
                    oncesiyle AYNI SORU DEGIL. Perakendede son ceyrek
                    her yil yuksektir ve bu buyume degil takvimdir --
                    ayni ayrim `bilanco_ag.donem_toplami` icinde de
                    yazili. */}
                <Text style={[d.ufak, { color: t.renk.notr }]}>
                  Ardışık dönemler; mevsimsellik taşır. Yukarıdaki
                  değişim oranları bir yıl öncesinin aynı dönemiyle
                  karşılaştırılıyor.
                </Text>
              </View>
            ) : null}

            {/* YORUM SAYFASI VARSA. Yoksa hicbir sey yazilmiyor:
                "yorum yok" demek, olmayan bir eksigi duyurmak
                olurdu -- rakam zaten burada. */}
            {v.sayfa_slug ? (
              <Pressable
                onPress={() => router.push(`/analiz/${v.sayfa_slug}`)}
                accessibilityRole="button"
                style={({ pressed }) => [
                  d.bag,
                  {
                    backgroundColor: t.renk.panel2,
                    borderColor: t.renk.cizgi,
                    borderRadius: t.r.kucuk,
                    opacity: pressed ? 0.7 : 1,
                  },
                ]}
              >
                <Text style={{ color: t.renk.vurgu, fontSize: 14 }}>
                  Bu dönemin analizini oku →
                </Text>
              </Pressable>
            ) : null}

            <Text style={[d.ufak, { color: t.renk.notr }]}>
              Kaynak: şirketlerin kamuya açıkladığı mali tablolar.
              Dönem rakamları kümülatif ara dönem değil, çeyrek
              bazındadır.
            </Text>
          </>
        ) : null}
      </ScrollView>
    </>
  );
}

const d = StyleSheet.create({
  baslik: { fontSize: 24, fontWeight: "800", letterSpacing: 0.5 },
  unvan: { fontSize: 14, lineHeight: 20 },
  satir: { flexDirection: "row", alignItems: "center", gap: 8, flexWrap: "wrap" },
  ufak: { fontSize: 12, lineHeight: 17 },
  govde: { fontSize: 14, lineHeight: 21 },
  kutu: {
    borderWidth: StyleSheet.hairlineWidth,
    padding: 14,
    gap: 8,
  },
  kutuBaslik: {
    fontSize: 11,
    fontWeight: "700",
    letterSpacing: 0.8,
  },
  oranSatiri: { flexDirection: "row", alignItems: "center", gap: 8 },
  oranAd: { flex: 1, fontSize: 13 },
  oranDeger: {
    fontSize: 14,
    fontWeight: "700",
    fontVariant: ["tabular-nums"],
    minWidth: 64,
    textAlign: "right",
  },
  oranMedyan: {
    fontSize: 11,
    fontVariant: ["tabular-nums"],
    minWidth: 86,
    textAlign: "right",
  },
  olcumSatiri: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    minHeight: 34,
  },
  olcumAd: { flex: 1, fontSize: 13 },
  olcumDeger: { fontSize: 14, fontWeight: "700", fontVariant: ["tabular-nums"] },
  olcumDegisim: { fontSize: 12, fontWeight: "600", fontVariant: ["tabular-nums"] },
  kivilcim: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: 3,
    height: 44,
    marginVertical: 4,
  },
  seriSatiri: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 8,
  },
  seriDeger: { fontSize: 13, fontVariant: ["tabular-nums"] },
  // KALEM SECICI. Yatay kaydirilabiliyor: bes etiket dar telefonda
  // (390 px) tek satira sigmiyor ve sarmalamak kutuyu buyutuyordu.
  seciciSatiri: { flexDirection: "row", gap: 8, paddingVertical: 2 },
  secici: {
    borderWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: 12,
    // 44x44 DOKUNMA HEDEFI (WCAG 2.5.8) -- `erisim_olcumu.mjs`
    // olcuyor. Yazi 13 px oldugundan yukseklik dolgudan DEGIL
    // `minHeight`ten geliyor; dolguya birakmak 34 px uretirdi
    // (bu depoda bir kez olculdu ve kirmizi yandi).
    minHeight: 44,
    minWidth: 44,
    justifyContent: "center",
    alignItems: "center",
  },
  seciciYazi: { fontSize: 13, fontWeight: "600" },
  bag: {
    borderWidth: StyleSheet.hairlineWidth,
    paddingHorizontal: 16,
    paddingVertical: 13,
    minHeight: 44,
    justifyContent: "center",
    alignItems: "center",
  },
});
