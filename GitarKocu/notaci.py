"""Bir sarkinin notalarini ve temposunu cikarir. Uygulama bunu ayri surec olarak calistirir.

Kullanim:  python notaci.py <sarki_klasoru> [secenek_json]
  secenek: {"kaynak": "guitar", "hassasiyet": "orta", "akort": "standart", "motor": "oto"}
           {"yalniz_ton": true}: tabi degistirmeden yalnizca ton/akort bilgisini bulur
Ilerlemeyi her satira bir JSON olarak stdout'a yazar. Sonuc: nota_oto.json ve nota.json
"""
import json
import os
import shutil
import sys
import time

KOK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KOK)

SURUM = 1


def bildir(**k):
    print(json.dumps(k, ensure_ascii=False), flush=True)


def main():
    if len(sys.argv) < 2:
        bildir(hata="Kullanim: notaci.py sarki_klasoru [secenek_json]")
        return 2
    klasor = sys.argv[1]
    secenek = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    t0 = time.time()
    try:
        import numpy as np
        from motor import transkripsiyon as T
        from motor.dosya import json_oku, json_yaz, ses_oku
        from motor.notalar import AKORTLAR
        from motor.parmak import tel_ata
        from motor.tempo import vurus_bul
        from motor.ton import analiz

        bilgi = json_oku(os.path.join(klasor, "bilgi.json"))
        parcalar = bilgi.get("parcalar", {})
        akort = secenek.get("akort")                  # None: sarkidan tahmin et
        yalniz_ton = bool(secenek.get("yalniz_ton"))
        hassasiyet = secenek.get("hassasiyet") or "orta"

        # --- kaynak sec ---
        kaynak = secenek.get("kaynak")
        if kaynak not in parcalar:
            kaynak = "guitar" if "guitar" in parcalar else next(iter(parcalar), None)
        if kaynak is None:
            raise RuntimeError("Şarkının ses parçaları bulunamadı.")
        bildir(asama="okunuyor", ilerleme=0.02)
        ses, sr = ses_oku(os.path.join(klasor, parcalar[kaynak]), 44100)
        sure = len(ses) / sr
        uyarilar = []
        seviye = 20 * np.log10(np.sqrt(np.mean(ses[::8] ** 2)) + 1e-9)
        if seviye < -50:
            uyarilar.append("Seçilen parça neredeyse sessiz; bu şarkıda o enstrüman olmayabilir.")
        if kaynak == "tamami":
            uyarilar.append("Şarkı ayrılmadan eklendi: notalar tüm enstrümanların karışımından çıkarıldı, hata oranı yüksek olur.")

        def nota_bul(bas, pay):
            """En pes akorda kadar inerek notalari bulur (akort tahmini icin gerekli)."""
            return T.cikar(ses, sr, hassasiyet=hassasiyet, midi_alt=35, midi_ust=88, motor=secenek.get("motor") or "oto",
                           ilerleme=lambda p: bildir(ilerleme=round(bas + pay * p, 3)), bildir=lambda m: bildir(uyari=m))

        if yalniz_ton:
            bildir(asama="ton", ilerleme=0.05)
            notalar, _, _ = nota_bul(0.05, 0.85)
            bildir(bitti=True, ton=analiz(T.mono_22k(ses, sr), notalar), ilerleme=1.0)
            return 0

        # --- tempo: davul parcasi varsa ondan, yoksa tum parcalarin toplamindan ---
        bildir(asama="tempo", ilerleme=0.08)
        if "drums" in parcalar:
            d, _ = ses_oku(os.path.join(klasor, parcalar["drums"]), 44100)
            if np.sqrt(np.mean(d[::8] ** 2)) < 0.003:      # davulsuz sarki
                d = None
        else:
            d = None
        if d is None:
            d = ses.copy()
            for ad, yol in parcalar.items():
                if ad != kaynak:
                    v, _ = ses_oku(os.path.join(klasor, yol), 44100)
                    n = min(len(d), len(v))
                    d[:n] += v[:n]
        tempo = vurus_bul(T.mono_22k(d, 44100), sure)
        del d

        # --- notalar ---
        bildir(asama="nota", ilerleme=0.25)
        notalar, motor, uyari = nota_bul(0.25, 0.62)
        ton = analiz(T.mono_22k(ses, sr), notalar)
        if not akort:
            t = ton["akort"] if kaynak in ("guitar", "tamami") else None
            akort = t["akort"] if t and t["guven"] >= 0.55 else "standart"
        teller = AKORTLAR.get(akort, AKORTLAR["standart"])["teller"]
        notalar = [n for n in notalar if min(teller) <= n["midi"] <= min(88, max(teller) + 22)]
        if uyari:
            uyarilar.append(uyari)
        if motor == "kendi":
            uyarilar.append("Yedek algılayıcı tek ses çıkarır: riff ve sololar doğru, akorlarda yalnızca baskın nota görünür.")

        # --- tel / perde ---
        bildir(asama="parmak", ilerleme=0.92)
        notalar, atilan = tel_ata(notalar, teller)
        for i, n in enumerate(notalar):
            n["id"] = i + 1
            n["kaynak"] = "oto"

        belge = {
            "surum": SURUM, "akort": akort, "teller": teller, "bpm": tempo["bpm"],
            "vuruslar": tempo["vuruslar"], "tempo_guven": tempo.get("guven"),
            "olcu": 4, "olcu_bas": 0, "motor": motor, "kaynak": kaynak,
            "hassasiyet": hassasiyet, "uyarilar": uyarilar, "sure": round(sure, 3),
            "notalar": notalar,
        }
        oto = os.path.join(klasor, "nota_oto.json")
        asil = os.path.join(klasor, "nota.json")
        json_yaz(oto, belge)
        if os.path.exists(asil):                      # elle duzenlenmis olabilir: yedekle
            shutil.copy2(asil, os.path.join(klasor, "nota_onceki.json"))
        shutil.copy2(oto, asil)
        bildir(bitti=True, motor=motor, nota_sayisi=len(notalar), atilan=atilan,
               bpm=tempo["bpm"], uyarilar=uyarilar, ton=ton, gecen=round(time.time() - t0, 1), ilerleme=1.0)
        return 0
    except Exception as e:
        import traceback
        traceback.print_exc()
        bildir(hata=f"{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
