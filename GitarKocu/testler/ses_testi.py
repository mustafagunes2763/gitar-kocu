"""Ses karti tanilama: ASIO akisini farkli yollarla acmayi dener, sonucu ses_testi.txt'ye yazar."""
import os
import sys
import threading
import time
import traceback

os.environ.setdefault("SD_ENABLE_ASIO", "1")
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CIKTI = os.path.join(KOK, "ses_testi.txt")
satirlar = []


def yaz(m=""):
    print(m)
    satirlar.append(str(m))


def dene(sd, ad, giris, cikis, sr, is_parcacigi, com):
    sonuc = {}

    def ac():
        try:
            if com and sys.platform == "win32":
                import ctypes
                ctypes.windll.ole32.CoInitializeEx(None, 2)
            s = sd.Stream(device=(giris, cikis), samplerate=sr, blocksize=256, dtype="float32",
                          channels=(1, 2), latency="low", callback=lambda i, o, f, t, d: o.fill(0))
            s.start()
            time.sleep(0.4)
            gec = s.latency
            s.stop()
            s.close()
            sonuc["ok"] = f"ACILDI (gecikme {gec})"
        except Exception as e:
            sonuc["ok"] = f"HATA: {e}"

    if is_parcacigi:
        t = threading.Thread(target=ac)
        t.start()
        t.join(15)
    else:
        ac()
    yaz(f"  {ad:<38} {sr} Hz : {sonuc.get('ok', 'ZAMAN ASIMI')}")


def main():
    yaz("GITAR KOCU - SES KARTI TESTI")
    yaz("=" * 40)
    try:
        import sounddevice as sd
        yaz(f"sounddevice {getattr(sd, '__version__', '?')}")
        apis = sd.query_hostapis()
        cihazlar = sd.query_devices()
        for i, a in enumerate(apis):
            yaz(f"\n[{a['name']}]")
            for d in a["devices"]:
                c = cihazlar[d]
                yaz(f"  {d:>3}: {c['name']}  (giris {c['max_input_channels']}, cikis {c['max_output_channels']}, {int(c['default_samplerate'])} Hz)")
        asio = [i for i, a in enumerate(apis) if a["name"] == "ASIO"]
        if not asio:
            yaz("\nASIO bulunamadi.")
        else:
            for d in apis[asio[0]]["devices"]:
                c = cihazlar[d]
                if c["max_input_channels"] < 1 or c["max_output_channels"] < 1:
                    continue
                yaz(f"\nDENEME: {c['name']}")
                for sr in (48000, 44100):
                    dene(sd, "ana is parcacigi", d, d, sr, False, False)
                    dene(sd, "yan is parcacigi (eski uygulama gibi)", d, d, sr, True, False)
                    dene(sd, "yan is parcacigi + COM (yeni)", d, d, sr, True, True)
    except Exception:
        yaz(traceback.format_exc())
    with open(CIKTI, "w", encoding="utf-8") as f:
        f.write("\n".join(satirlar) + "\n")
    yaz(f"\nSonuc kaydedildi: {CIKTI}")


if __name__ == "__main__":
    main()
