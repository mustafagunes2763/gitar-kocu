"""Aralik 2026 taramasinda bulunan hatalarin geri gelmedigini denetler.  python testler/test_hatalar.py"""
import os
import sys
import tempfile
import threading
import time

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "testler"))
os.environ["GITARKOCU_TEST_AYIRICI"] = "1"

import pasaj as P  # noqa: E402
from motor import ses as M  # noqa: E402
from motor.calar import Calar  # noqa: E402
from motor.dosya import json_oku, json_yaz, ses_yaz  # noqa: E402
from motor.hakem import Hakem  # noqa: E402
from motor.kutuphane import Kutuphane, temiz_ad  # noqa: E402

SR, BLOK = 48000, 256
BASARISIZ = []


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def tikli_sarki(sure=6.0):
    t = np.arange(int(0.03 * SR)) / SR
    tik = (np.sin(2 * np.pi * 1500 * t) * np.exp(-t * 150) * 0.8).astype(np.float32)
    x = np.zeros((int(sure * SR), 2), np.float32)
    yerler = [0.5 * k for k in range(1, int(sure * 2) - 1)]
    for p in yerler:
        i = int(p * SR)
        x[i:i + len(tik)] += tik[:, None]
    return x, yerler


def ac(x, sr=SR):
    yol = ses_yaz(os.path.join(tempfile.mkdtemp(), "sarki"), x, sr)
    c = Calar(SR)
    c.yukle("s", {"tamami": yol})
    while c.yukleniyor:
        time.sleep(0.01)
    return c, yol


def dinle(c, sure):
    ses, konum = [], []
    for _ in range(int(sure * SR / BLOK)):
        for _ in range(400):
            if c._kuyruk_ornek >= 4 * BLOK or not c.caliyor or c._son_uretildi:
                break
            time.sleep(0.0005)
        p0 = c.calan_konum
        ses.append(c.oku(BLOK)[:, 0].copy())
        konum.append(np.linspace(p0, c.calan_konum, BLOK))
    return np.concatenate(ses), np.concatenate(konum) / SR


def test_yavas_zamanlama():
    print("Yavaslatinca zamanlama:")
    x, yerler = tikli_sarki()
    for hiz in (0.5, 0.75, 1.25):
        c, _ = ac(x)
        c.ayarla({"hiz": hiz})
        c.oynat(True)
        ses, konum = dinle(c, 4.0 / hiz)
        sapma = []
        for y in yerler[:6]:
            m = np.abs(konum - y) < 0.12
            sapma.append((konum[m][np.argmax(np.abs(ses[m]))] - y) / hiz * 1000)
        kontrol(abs(np.mean(sapma)) < 6, f"%{hiz * 100:.0f} hizda duyulan an ile gosterilen an arasi {np.mean(sapma):.1f} ms (eskiden %50'de 57 ms)")
        c.git(0.997)
        ses, _ = dinle(c, 0.12)
        kontrol(np.abs(ses).max() > 0.2, f"%{hiz * 100:.0f} hizda sarinca ilk nota duyuluyor (tepe {np.abs(ses).max():.2f}, eskiden 0.00)")
        c.kapat()


def test_yukleme_yarislari():
    print("Sarki yuklenirken:")
    x, _ = tikli_sarki(4.0)
    c, yol = ac(x)
    c.yukle("s2", {"tamami": yol}, {"hiz": 0.7})
    c.sr_ayarla(44100)                          # yukleme surerken ses karti 44.1 kHz acildi
    c.oynat(True)
    kontrol(not c.caliyor, "yuklenen sarki hazir olmadan eskisi calinmiyor")
    son = time.time() + 10
    while c.yukleniyor and time.time() < son:
        time.sleep(0.01)
    time.sleep(0.1)
    kontrol(abs(c.uzunluk / 44100 - 4.0) < 0.02 and c.ayar["hiz"] == 0.7,
            f"ornek hizi yukleme sirasinda degisince sarki dogru hizda: {c.uzunluk / 44100:.2f} sn")
    c.kapat_sarki()
    d = c.durum()
    kontrol(d["sarki_id"] is None and not d["hazir"] and c.uzunluk == 0, "silinen sarki bellekten cikiyor")
    c.kapat()


def test_kutuphane():
    print("Kutuphane kuyrugu:")
    kok = tempfile.mkdtemp()
    k = Kutuphane(kok, ayirici=os.path.join(KOK, "ayirici.py"))
    gelen = []
    k.nota_hazir = gelen.append
    ses = P.pasaj(P.riff(), 44100)[0]
    yol = ses_yaz(os.path.join(kok, "Grup - Sarki(1ef462l1GFS_)"), np.stack([ses, ses], 1), 44100)
    a, b = k.ekle(yol)["id"], k.ekle(yol)["id"]
    k.iptal(b)
    kontrol(k.bilgi(b)["durum"] == "iptal", "siradaki sarki iptal edilince 'Sirada' yazisinda takilmiyor")
    k.tekrar_dene(b)
    hatalar = []

    def oku():                                   # arayuzun surekli yaptigi sorgu
        while not dur.is_set():
            try:
                k.liste()
            except Exception as e:
                hatalar.append(e)
    dur = threading.Event()
    isler = [threading.Thread(target=oku) for _ in range(3)]
    [t.start() for t in isler]
    son = time.time() + 120
    while time.time() < son and not (k.bilgi(a).get("nota_durum") == "hazir" and k.bilgi(b).get("nota_durum") == "hazir"):
        time.sleep(0.05)
    dur.set()
    [t.join() for t in isler]
    kontrol(k.bilgi(b)["durum"] == "hazir" and not hatalar, "iptalden sonra 'Tekrar dene' calisiyor, sorgularla cakismiyor")
    time.sleep(0.1)
    kontrol(set(gelen) == {a, b}, "notalar cikinca uygulamaya haber veriliyor (puanlama yeni notalari alir)")
    kontrol(k.bilgi(a)["ad"] == "Grup - Sarki", f"video kimligi addan atildi: {k.bilgi(a)['ad']}")
    kontrol(temiz_ad("Parca (Remastered)") == "Parca (Remastered)", "gercek parantezlere dokunulmuyor")
    k.adlandir(a, "  Yeni   Ad ")
    kontrol(k.bilgi(a)["ad"] == "Yeni Ad", "sarki yeniden adlandiriliyor")
    k.nota_cikar(a)
    time.sleep(0.5)
    t0 = time.time()
    k.kapat()
    while k._aktif and time.time() - t0 < 5:
        time.sleep(0.02)
    kontrol(k._aktif is None and time.time() - t0 < 4, "uygulama kapanirken arkadaki surec durduruluyor")


def test_dosya():
    print("Ayni dosyaya ayni anda yazma/okuma:")
    yol, hatalar = os.path.join(tempfile.mkdtemp(), "a.json"), []
    json_yaz(yol, {"i": -1, "v": []})

    def yaz(n):
        for i in range(25):
            try:
                json_yaz(yol, {"i": i, "v": [n] * 500})
                assert len(json_oku(yol)["v"]) == 500
            except Exception as e:
                hatalar.append(repr(e))
    isler = [threading.Thread(target=yaz, args=(n,)) for n in range(4)]
    [t.start() for t in isler]
    [t.join() for t in isler]
    kontrol(not hatalar and os.listdir(os.path.dirname(yol)) == ["a.json"], f"100 yazma, bozulma yok {hatalar[:1]}")


def test_emin_olunmayan():
    print("Emin olunmayan notalar:")
    N = [{"id": i, "t": 1.0 + i, "midi": 40 + i, "guven": 0.2 if i in (1, 2) else 0.8} for i in range(6)]
    h = Hakem()
    h.hedef_yukle(N, "s")
    h.ayarla(acik=True, mod="akis")
    for t in np.arange(0, 8, 0.01):              # hic calma
        h.konum(float(t), True, 1.0)
    d = h.durum()
    kontrol(d["toplam"] == 4 and d["grup_sayisi"] == 4, f"calinmayan 6 notanin 4'u puana girdi ({d['toplam']})")
    duraklar = []
    h = Hakem(durak_ayarla=duraklar.append)
    h.hedef_yukle(N, "s")
    h.ayarla(acik=True, mod="bekleme")
    h.atla()
    kontrol(duraklar[-1] == 4.0, f"bekleme modu emin olunmayanlarda durmuyor, 'gec' sonrakine atliyor ({duraklar[-1]})")
    h.hedef_yukle([{**n, "guven": 0.1 + 0.01 * i} for i, n in enumerate(N)], "s")
    kontrol(h.durum()["grup_sayisi"] >= 3, "her nota dusuk guvenliyse yine de cogu puana giriyor")


class SahteAkis:
    acik = 0

    def __init__(self, device, callback, blocksize, channels, **_):
        self.latency, self.cpu_load, self.active, self.device = (0.004, 0.005), 0.0, False, device
        SahteAkis.acik += 1

    def start(self):
        if SahteSd.bozuk:
            raise RuntimeError("acilamadi")
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        SahteAkis.acik -= 1


class SahteSd:
    bozuk, takili, onde, tarandi = False, True, 0, 0
    Stream = SahteAkis

    @classmethod
    def query_devices(cls, i=None):
        m = {"name": "Mikrofon", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 44100}
        k = {"name": "MiniFuse ASIO Driver", "hostapi": 1, "max_input_channels": 8, "max_output_channels": 8, "default_samplerate": 48000}
        liste = [m] * (1 + cls.onde) + ([k] if cls.takili else [])
        return liste if i is None else liste[i]

    @classmethod
    def query_hostapis(cls, i=None):
        r = [{"name": n, "devices": [k for k, d in enumerate(cls.query_devices()) if d["hostapi"] == j]} for j, n in enumerate(("MME", "ASIO"))]
        return r if i is None else r[i]

    @classmethod
    def _terminate(cls):
        cls.tarandi += 1

    @classmethod
    def _initialize(cls):
        pass


def test_ses_karti():
    print("Ses karti:")
    eski, M._sd = M._sd, SahteSd
    try:
        m = M.SesMotoru()
        ayar = {"giris": 1, "cikis": 1, "surucu": "ASIO", "giris_ad": "MiniFuse ASIO Driver", "cikis_ad": "MiniFuse ASIO Driver"}
        m.baslat(ayar)
        SahteSd.onde = 2                         # baska bir cihaz takildi: numaralar kaydi
        m.cihazlar(yenile=True)
        kontrol(SahteSd.tarandi == 1 and m.akis is None, "'Cihazlari yenile' listeyi bastan tariyor")
        m.baslat(ayar)
        kontrol(m.akis.device == (3, 3), f"numara degisse de MiniFuse adindan bulunuyor {m.akis.device}")
        m._son_ornek = (0, time.monotonic() - 3)
        d = m.durum_bilgisi()
        kontrol(not d["calisiyor"] and "USB" in d["hata"], "veri gelmeyince 'USB cikmis olabilir' uyarisi")
        SahteSd.takili = False
        try:
            m.baslat(ayar)
            kontrol(False, "kart yokken hata vermeliydi")
        except ValueError as e:
            kontrol("MiniFuse" in str(e), "kart takili degilse anlasilir hata, baska cihaz acilmiyor")
        SahteSd.takili, SahteSd.bozuk = True, True
        try:
            m.baslat(ayar)
        except RuntimeError:
            pass
        kontrol(SahteAkis.acik == 0, "acilamayan akis kapatiliyor (sonraki deneme kilitlenmiyor)")
        isl = M.Isleyici(SR)
        isl.blok(np.full(BLOK, np.nan))
        y = isl.blok(np.sin(np.arange(BLOK) / 10) * 0.5)
        kontrol(np.isfinite(y).all() and np.abs(y).max() > 0, "bozuk (NaN) ornek amfiyi kalici susturmuyor")
        m.durdur()
        m.calar.kapat()
    finally:
        M._sd = eski


if __name__ == "__main__":
    test_yavas_zamanlama()
    test_yukleme_yarislari()
    test_dosya()
    test_kutuphane()
    test_emin_olunmayan()
    test_ses_karti()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
