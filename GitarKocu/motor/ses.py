"""Ses karti baglantisi, canli isleme ve arka plan nota analizi."""
import logging
import os
import queue
import sys
import threading
import time
from collections import deque

import numpy as np

from .algilama import YinAlgilayici
from .calar import Calar
from .hakem import Hakem, Kalibrasyon, VurusAlgilayici
from .amfi import Amfi
from .dosya import ses_oku, ses_yaz, yeniden_ornekle
from .metronom import Metronom, Sayim
from .notalar import en_yakin_tel, frekans_bilgi, midi_frekans, midi_isim

log = logging.getLogger("gitarkocu")

_sd = None


def sounddevice():
    """sounddevice'i ASIO destegi acik sekilde bir kez yukler."""
    global _sd
    if _sd is None:
        os.environ.setdefault("SD_ENABLE_ASIO", "1")
        import sounddevice as sd  # noqa: E402
        _sd = sd
    return _sd


# Arayuzde one cikarilacak surucu sirasi (dusuk gecikme once)
SURUCU_ONCELIK = ["ASIO", "Windows WASAPI", "Windows WDM-KS", "Windows DirectSound", "MME"]


KAYIT_SINIR_SN = 600        # en uzun kayit: 10 dakika
SES_KAPALI = "Önce Ses kartı ekranında sesi başlat."


class Isleyici:
    """Ses kartindan bagimsiz isleme cekirdegi (test edilebilir)."""

    def __init__(self, sr, calar=None, kabin_klasoru=None):
        self.sr = sr
        self.amfi = Amfi(sr, kabin_klasoru)
        self.metronom = Metronom(sr)
        self.calar = calar
        self.dinle = True          # gitari kulakliktan duy
        self.ana_ses = 0.8
        self.kuyruk = queue.Queue(maxsize=400)
        self.tepe = 0.0
        self.rms = 0.0
        self.kirpma_zamani = 0.0
        self.toplam_ornek = 0
        self.kalibrasyon = None
        self.sayim = None            # sarki oncesi sayim
        self.kayit = None            # kayit sirasinda: cikis bloklari listesi
        self.kayit_ornek = 0
        self.dinleti = None          # geri dinlenen kayit: [veri (N,2), konum, ad]

    def blok(self, x: np.ndarray) -> np.ndarray:
        """Mono gitar girer, stereo (n, 2) cikis doner: gitar + metronom + sarki."""
        x = np.asarray(x, dtype=np.float64)
        tepe = float(np.max(np.abs(x))) if len(x) else 0.0
        if not np.isfinite(tepe):        # surucu bozuk ornek verirse filtreler kalici olarak bozulmasin
            x, tepe = np.zeros(len(x)), 0.0
        self.tepe = max(tepe, self.tepe * 0.9)
        self.rms = float(np.sqrt(np.mean(x * x))) if len(x) else 0.0
        if tepe >= 0.98:
            self.kirpma_zamani = time.monotonic()
        # Sarkiyi once oku: bu blogun sarkinin hangi anina denk geldigini analiz bilsin
        c = self.calar
        sayim = self.sayim
        if sayim is not None and sayim.bitti:
            self.sayim = sayim = None
            if c is not None:
                c.oynat(True)
        sarki = c.oku(len(x)) if c is not None else None
        sarki_bilgi = (c.calan_konum / c.sr, c.caliyor, c.ayar["hiz"], c.beklemede) if c is not None \
            else (0.0, False, 1.0, False)
        try:
            self.kuyruk.put_nowait((self.toplam_ornek, x.astype(np.float32), sarki_bilgi))
        except queue.Full:
            pass
        gitar = self.amfi.isle_stereo(x) if self.dinle else None
        y = self.metronom.uret(len(x))
        if self.kalibrasyon is not None and self.kalibrasyon.aktif:
            y = y + self.kalibrasyon.uret(self.toplam_ornek, len(x))
        if sayim is not None:
            y = y + sayim.uret(len(x))
        self.toplam_ornek += len(x)
        y = np.repeat(y[:, None], 2, axis=1)
        if gitar is not None:
            y += gitar
        if sarki is not None:
            y += sarki
        d = self.dinleti
        if d is not None:
            parca = d[0][d[1]:d[1] + len(x)]
            y[:len(parca)] += parca
            d[1] += len(x)
            if d[1] >= len(d[0]):
                self.dinleti = None
        y *= self.ana_ses
        y = np.clip(y, -1.0, 1.0)
        k = self.kayit
        if k is not None and self.kayit_ornek < KAYIT_SINIR_SN * self.sr:
            k.append(y.astype(np.float32))
            self.kayit_ornek += len(y)
        return y


class Analizci(threading.Thread):
    """Kuyruktan gelen temiz sinyali dinleyip perde bilgisi uretir."""

    def __init__(self, isleyici: Isleyici, sr: int, hakem: Hakem = None):
        super().__init__(daemon=True)
        self.isl = isleyici
        self.sr = sr
        self.hakem = hakem
        self.vurus_alg = VurusAlgilayici(sr)
        self._uzun = np.zeros(8192, dtype=np.float32)   # akor dogrulama icin uzun tampon
        self._spektrum = None
        self._pos = 0.0
        self.son_vurus = 0.0
        self.yin = YinAlgilayici(sr)
        self.atlama = max(256, self.yin.pencere // 4)
        self._tampon = np.zeros(self.yin.pencere, dtype=np.float64)
        self._yeni = 0
        self._dur = threading.Event()
        self._kilit = threading.Lock()
        self.a4 = 440.0
        self.akort = "standart"
        self.son = None                        # son perde bilgisi (dict)
        self.gecmis = deque(maxlen=2000)       # (zaman, frekans, netlik)
        self._yumusak = deque(maxlen=3)

    def durdur(self):
        self._dur.set()

    def run(self):
        while not self._dur.is_set():
            try:
                ornek_no, blok, (konum, caliyor, hiz, beklemede) = self.isl.kuyruk.get(timeout=0.1)
            except queue.Empty:
                continue
            n = len(blok)
            self._uzun = np.roll(self._uzun, -n)
            self._uzun[-min(n, 8192):] = blok[-8192:]
            try:
                self._vurus_ve_konum(ornek_no, blok, konum, caliyor, hiz, beklemede)
            except Exception:
                log.exception("Hakem hatasi")
            if n >= len(self._tampon):
                self._tampon[:] = blok[-len(self._tampon):]
            else:
                self._tampon = np.roll(self._tampon, -n)
                self._tampon[-n:] = blok
            self._yeni += n
            if self._yeni < self.atlama:
                continue
            self._yeni = 0
            try:
                self._analiz()
            except Exception:  # analiz hatasi sesi durdurmasin
                log.exception("Analiz hatasi")

    def _vurus_ve_konum(self, ornek_no, blok, konum, caliyor, hiz, beklemede):
        """Pena vuruslarini bulur; hakeme sarkinin (gecikmesi duzeltilmis) konumunu bildirir."""
        h = self.hakem
        gecikme = h.gecikme if h else 0.0
        akiyor = caliyor and not beklemede
        vuruslar = self.vurus_alg.besle(blok, ornek_no)
        kal = self.isl.kalibrasyon
        for s in vuruslar:
            self.son_vurus = time.monotonic()
            if kal is not None and kal.aktif:
                kal.vurus(s)
            if h:
                geri = (ornek_no + len(blok) - s) / self.sr * hiz if akiyor else 0.0
                h.vurus(konum - geri - gecikme * hiz)
        self._pos = konum - gecikme * hiz
        if h:
            h.konum(self._pos, caliyor, hiz, beklemede)

    def _spektrum_al(self):
        if self._spektrum is None:
            S = np.abs(np.fft.rfft(self._uzun * np.hanning(len(self._uzun))))
            self._spektrum = (S, self.sr / len(self._uzun))
        return self._spektrum

    def _analiz(self):
        f, netlik, db = self.yin.algila(self._tampon)
        if self.hakem and self.isl.calar is not None:
            self.hakem.ton = self.isl.calar.ayar.get("ton", 0)
        simdi = time.monotonic()
        self._spektrum = None
        if f is None or netlik < 0.6:
            self._yumusak.clear()
            with self._kilit:
                self.son = {"var": False, "db": db, "zaman": simdi}
            if self.hakem:
                self.hakem.kare(self._pos, None, db, self._spektrum_al)
            return
        with self._kilit:
            self.gecmis.append((simdi, f, netlik))
        self._yumusak.append(f)
        fy = float(np.median(self._yumusak))
        bilgi = frekans_bilgi(fy, self.a4)
        bilgi.update({
            "var": True, "netlik": netlik, "db": db, "zaman": simdi,
            "tel": en_yakin_tel(fy, self.akort, self.a4),
        })
        with self._kilit:
            self.son = bilgi
        if self.hakem:
            self.hakem.kare(self._pos, bilgi["midi"], db, self._spektrum_al)

    def son_bilgi(self):
        with self._kilit:
            if self.son and time.monotonic() - self.son["zaman"] > 0.4:
                return {"var": False, "db": self.son.get("db", -120)}
            return self.son

    def olc(self, hedef_midi: float, sure: float = 1.5, zaman_asimi: float = 12.0):
        """Intonasyon testi icin: hedef notaya yakin, kararli bir notayi olcer.

        Not baslar baslamaz atak kismini (ilk 0.3 sn, pena aninda nota tiz cikar)
        atlar, sonra `sure` saniye boyunca toplanan frekanslarin medyanini verir.
        """
        hedef_f = midi_frekans(hedef_midi, self.a4)
        baslangic = time.monotonic()
        ilk_gorulme = None
        olcumler = []
        uyari = None
        while time.monotonic() - baslangic < zaman_asimi:
            time.sleep(0.02)
            simdi = time.monotonic()
            with self._kilit:
                kopya = list(self.gecmis)[-20:]
            son = [(t, f) for t, f, n in kopya if simdi - t < 0.08 and n > 0.8]
            if not son:
                if ilk_gorulme and simdi - ilk_gorulme > 0.5 and len(olcumler) >= 8:
                    break  # nota sondu ama yeterli olcum var
                continue
            t, f = son[-1]
            sapma = 1200.0 * np.log2(f / hedef_f)
            if abs(sapma) > 100.0:
                uyari = f"Beklenen nota {midi_isim(int(hedef_midi))['tam']}, duyduğum {frekans_bilgi(f, self.a4)['tam']}."
                ilk_gorulme = None
                olcumler.clear()
                continue
            if ilk_gorulme is None:
                ilk_gorulme = t
            if t - ilk_gorulme >= 0.3:
                olcumler.append(f)
            if t - ilk_gorulme >= 0.3 + sure:
                break
        if len(olcumler) < 8:
            return {"ok": False, "mesaj": uyari or "Nota duyulmadı. Teli tekrar çal ve ses sürerken bekle."}
        f = float(np.median(olcumler))
        return {
            "ok": True,
            "frekans": f,
            "cent": 1200.0 * np.log2(f / hedef_f),
            "olcum_sayisi": len(olcumler),
            "dagilim": float(np.std([1200 * np.log2(x / f) for x in olcumler])),
        }


class _ComIsci(threading.Thread):
    """Ses akisini hep ayni, COM'u hazirlanmis bir is parcaciginda acip kapatir.

    ASIO suruculeri COM nesnesidir. Arayuzun cagrilari pywebview'in kendi is
    parcaciklarinda gelir; orada COM hazir olmadigi icin surucu yuklenemiyordu
    ("Failed to load ASIO driver"). Acma/kapama artik hep buradan gecer.
    """

    def __init__(self):
        super().__init__(daemon=True, name="ses-com")
        self._kuyruk = queue.Queue()
        self.start()

    def run(self):
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.ole32.CoInitializeEx(None, 2)   # COINIT_APARTMENTTHREADED
            except Exception:
                log.warning("COM hazirlanamadi", exc_info=True)
        while True:
            is_, sonuc = self._kuyruk.get()
            try:
                sonuc["deger"] = is_()
            except BaseException as e:   # hatayi cagirana tasi
                sonuc["hata"] = e
            sonuc["bitti"].set()

    def calistir(self, fn, *a, sure=25.0):
        """fn(*a) cagrisini is parcaciginda yapar. Surucu takilirsa sonsuza kadar beklemez."""
        if threading.current_thread() is self:
            return fn(*a)
        sonuc = {"bitti": threading.Event()}
        self._kuyruk.put((lambda: fn(*a), sonuc))
        if not sonuc["bitti"].wait(sure):
            raise TimeoutError("Ses kartının sürücüsü yanıt vermiyor. Uygulamayı kapat, MiniFuse'un USB kablosunu "
                               "çıkarıp tak ve yeniden aç.")
        if "hata" in sonuc:
            raise sonuc["hata"]
        return sonuc.get("deger")


class SesMotoru:
    def __init__(self):
        self._isci = _ComIsci()
        self.akis = None
        self.isl = None
        self.analizci = None
        self.ayar = None
        self.xrun = 0
        self.hata = None
        self._a4 = 440.0
        self._akort = "standart"
        self._amfi_ayar = None
        self._metronom_ayar = None
        self._dinle = True
        self._ana_ses = 0.8
        self.calar = Calar()
        self.hakem = Hakem(durak_ayarla=lambda t: setattr(self.calar, "durak", t))
        self.kalibre = False
        self.kabin_klasoru = None           # kullanicinin ekledigi kabin (IR) dosyalari
        self._son_ornek = (0, 0.0)          # (islenen ornek, zaman): ses akisi durdu mu?

    # ---------- cihazlar ----------
    def cihazlar(self, yenile=False):
        """yenile: surucu listesini bastan tara (ses acikken takilan/cikarilan kart da gorunsun)."""
        return self._isci.calistir(self._cihazlar, yenile)

    def _cihazlar(self, yenile=False):
        ilk = _sd is None
        sd = sounddevice()
        if yenile and not ilk:              # PortAudio listeyi yalnizca acilista okur
            self._durdur()
            sd._terminate()
            sd._initialize()
        apis = sd.query_hostapis()
        cihazlar = sd.query_devices()
        sonuc = []
        for i, api in enumerate(apis):
            liste = []
            for d in api["devices"]:
                c = cihazlar[d]
                liste.append({
                    "no": d, "ad": c["name"],
                    "giris": c["max_input_channels"], "cikis": c["max_output_channels"],
                    "sr": c["default_samplerate"],
                })
            sonuc.append({"no": i, "ad": api["name"], "cihazlar": liste,
                          "varsayilan_giris": api.get("default_input_device", -1),
                          "varsayilan_cikis": api.get("default_output_device", -1)})
        sonuc.sort(key=lambda a: SURUCU_ONCELIK.index(a["ad"]) if a["ad"] in SURUCU_ONCELIK else 99)
        return sonuc

    # ---------- baslat / durdur ----------
    def baslat(self, ayar: dict):
        return self._isci.calistir(self._baslat, ayar)

    def durdur(self, sure=25.0):
        return self._isci.calistir(self._durdur, sure=sure)

    @staticmethod
    def _cihaz_bul(sd, no, ad, surucu, yon):
        """Cihaz numaralari her acilista degisebilir; kayitli cihazi adindan bulur."""
        cihazlar = sd.query_devices()
        if not ad:
            return int(no)
        apis = sd.query_hostapis()
        kanal = f"max_{yon}_channels"
        uygun = [i for i, c in enumerate(cihazlar) if c[kanal] > 0
                 and (not surucu or apis[c["hostapi"]]["name"] == surucu)]
        tam = [i for i in uygun if cihazlar[i]["name"] == ad]
        if tam:
            return int(no) if no is not None and int(no) in tam else tam[0]
        # USB girisi degisince Windows adin basina "2- " gibi ekler koyabilir
        benzer = [i for i in uygun if "minifuse" in ad.lower() and "minifuse" in cihazlar[i]["name"].lower()]
        if benzer:
            return benzer[0]
        raise ValueError(f"Kayıtlı ses kartı bulunamadı: {ad}. Takılı ve açık olduğundan emin ol, "
                         "sonra 'Cihazları yenile'ye bas.")

    def _baslat(self, ayar: dict):
        """ayar: giris, cikis (cihaz no), kanal (0 tabanli), sr, blok, ozel (WASAPI exclusive),
        istege bagli surucu, giris_ad, cikis_ad (varsa cihaz adindan bulunur)"""
        try:
            return self._baslat_ic(ayar)
        except Exception as e:
            self.hata = str(e)
            raise

    def _baslat_ic(self, ayar: dict):
        self._durdur()
        sd = sounddevice()
        surucu = ayar.get("surucu")
        giris = self._cihaz_bul(sd, ayar.get("giris"), ayar.get("giris_ad"), surucu, "input")
        cikis = self._cihaz_bul(sd, ayar.get("cikis"), ayar.get("cikis_ad"), surucu, "output")
        di, do = sd.query_devices(giris), sd.query_devices(cikis)
        if di["hostapi"] != do["hostapi"]:
            raise ValueError("Giriş ve çıkış aynı sürücü türünden olmalı (örnek: ikisi de ASIO).")
        kanal = int(ayar.get("kanal", 0))
        if di["max_input_channels"] < 1:
            raise ValueError("Seçilen giriş cihazının giriş kanalı yok.")
        kanal = min(kanal, di["max_input_channels"] - 1)
        giris_kanal_sayisi = kanal + 1
        cikis_kanal_sayisi = min(2, max(1, do["max_output_channels"]))
        sr = int(ayar.get("sr") or di["default_samplerate"] or 48000)
        blok = int(ayar.get("blok", 256))
        api_adi = sd.query_hostapis(di["hostapi"])["name"]
        ekstra = None
        if api_adi == "Windows WASAPI" and ayar.get("ozel"):
            ekstra = (sd.WasapiSettings(exclusive=True), sd.WasapiSettings(exclusive=True))

        self.calar.sr_ayarla(sr)
        isl = Isleyici(sr, self.calar, self.kabin_klasoru)
        if self._amfi_ayar:
            isl.amfi.ayarla(self._amfi_ayar)
        if self._metronom_ayar:
            isl.metronom.ayarla(self._metronom_ayar)
        isl.dinle = self._dinle
        isl.ana_ses = self._ana_ses
        self.xrun = 0
        son_hata = [0.0]

        def geri_cagri(indata, outdata, frames, zaman, durum):
            if durum:
                self.xrun += 1
            try:
                y = isl.blok(indata[:, kanal])
                if cikis_kanal_sayisi == 1:
                    outdata[:, 0] = y.mean(axis=1)
                else:
                    outdata[:] = y
            except Exception:
                outdata.fill(0)
                if time.monotonic() - son_hata[0] > 5.0:      # saniyede yuzlerce kez yazmasin
                    son_hata[0] = time.monotonic()
                    log.exception("Ses isleme hatasi")

        akis = sd.Stream(
            device=(giris, cikis), samplerate=sr, blocksize=blok, dtype="float32",
            channels=(giris_kanal_sayisi, cikis_kanal_sayisi), latency="low",
            callback=geri_cagri, extra_settings=ekstra,
        )
        try:
            akis.start()
        except Exception:
            akis.close()                    # acik kalirsa surucu kilitlenir, sonraki deneme de basarisiz olur
            raise
        self.akis = akis
        self.isl = isl
        self._son_ornek = (0, time.monotonic())
        self.analizci = Analizci(isl, sr, self.hakem)
        if not self.kalibre:      # kalibrasyon yapilmadiysa surucunun bildirdigi gecikmeden tahmin et
            g = akis.latency
            self.hakem.gecikme = (g[0] + g[1] if isinstance(g, tuple) else g) + 0.012
        self.analizci.a4 = self._a4
        self.analizci.akort = self._akort
        self.analizci.start()
        self.ayar = dict(ayar, giris=giris, cikis=cikis, sr=sr, blok=blok, kanal=kanal, surucu=api_adi,
                         giris_ad=di["name"], cikis_ad=do["name"])
        self.hata = None
        log.info("Ses basladi: %s", self.ayar)
        return self.durum_bilgisi()

    def _durdur(self):
        akis, analizci = self.akis, self.analizci
        self.akis = self.analizci = None
        if akis:
            try:
                akis.stop()
            except Exception:
                log.exception("Akis durdurulamadi")
            try:
                akis.close()
            except Exception:
                log.exception("Akis kapatilamadi")
        if analizci:
            analizci.durdur()
            if analizci.is_alive():
                analizci.join(1.0)
        self.isl = None

    def _akiyor(self, akis, isl):
        """Karttan gercekten veri geliyor mu? USB cikinca surucu 'aktif' demeye devam edebilir."""
        if not akis.active:
            return False
        simdi, (ornek, zaman) = time.monotonic(), self._son_ornek
        if isl.toplam_ornek != ornek:
            self._son_ornek = (isl.toplam_ornek, simdi)
            return True
        return simdi - zaman < 2.0

    # ---------- ayarlar ----------
    def amfi_ayarla(self, a):
        self._amfi_ayar = {**(self._amfi_ayar or {}), **a}
        if self.isl:
            self.isl.amfi.ayarla(a)

    def metronom_ayarla(self, a):
        self._metronom_ayar = {**(self._metronom_ayar or {}), **a}
        if self.isl:
            self.isl.metronom.ayarla(a)

    def dinleme(self, acik: bool, ana_ses=None):
        self._dinle = bool(acik)
        if ana_ses is not None:
            self._ana_ses = float(ana_ses)
        if self.isl:
            self.isl.dinle = self._dinle
            self.isl.ana_ses = self._ana_ses

    def akort_ayarla(self, akort, a4):
        self._akort = akort
        self._a4 = float(a4)
        if self.analizci:
            self.analizci.akort = akort
            self.analizci.a4 = self._a4

    # ---------- durum ----------
    def durum_bilgisi(self):
        akis, isl, analizci, ayar = self.akis, self.isl, self.analizci, self.ayar
        kapali = {"calisiyor": False, "hata": self.hata, "calar": self.calar.durum(), "puan": self.hakem.durum()}
        if not akis or not isl or not ayar:
            return kapali
        try:
            if not self._akiyor(akis, isl):
                kapali["hata"] = "Ses kartından veri gelmiyor. USB kablosu çıkmış olabilir."
                return kapali
            gecikme, yuk = akis.latency, akis.cpu_load
        except Exception:                   # tam bu sirada kapatildi
            return kapali
        gecikme_ms = (gecikme[0] + gecikme[1]) * 1000 if isinstance(gecikme, tuple) else gecikme * 1000
        sr = ayar["sr"]
        met = isl.metronom
        return {
            "calisiyor": True,
            "surucu": ayar["surucu"],
            "giris_ad": ayar["giris_ad"],
            "sr": sr,
            "blok": ayar.get("blok"),
            "gecikme_ms": round(gecikme_ms, 1),
            "tepe_db": round(20 * np.log10(isl.tepe + 1e-9), 1),
            "rms_db": round(20 * np.log10(isl.rms + 1e-9), 1),
            "kirpma": time.monotonic() - isl.kirpma_zamani < 1.0,
            "xrun": self.xrun,
            "cpu": round(yuk * 100, 1),
            "perde": analizci.son_bilgi() if analizci else None,
            "metronom": {
                "vurus": met.son_vurus,
                "once_ms": round((isl.toplam_ornek - met.son_vurus_ornek) / sr * 1000),
                "acik": met.ayar["acik"],
            },
            "calar": kapali["calar"],
            "puan": kapali["puan"],
            "vurus_once_ms": round((time.monotonic() - analizci.son_vurus) * 1000) if analizci else None,
            "kalibrasyon": ({"aktif": isl.kalibrasyon.aktif, "vurus_no": isl.kalibrasyon.vurus_no,
                             "adet": isl.kalibrasyon.adet, "sonuc": isl.kalibrasyon.sonuc}
                            if isl.kalibrasyon is not None else None),
        }

    def ses_acik(self):
        """Ses su an gercekten calisiyor mu?"""
        akis, isl = self.akis, self.isl
        try:
            return bool(akis and isl and self._akiyor(akis, isl))
        except Exception:
            return False

    def kalibrasyon_baslat(self):
        if not self.isl:
            raise RuntimeError(SES_KAPALI)
        self.isl.kalibrasyon = Kalibrasyon(self.ayar["sr"])

    # ---------- sayim ----------
    def sayim_baslat(self, bpm, adet=4):
        if not self.isl:
            return False
        self.isl.sayim = Sayim(self.ayar["sr"], bpm, adet)
        return True

    def sayim_iptal(self):
        if self.isl and self.isl.sayim is not None:
            self.isl.sayim = None
            return True
        return False

    # ---------- kendini kaydetme ----------
    def kayit_baslat(self):
        if not self.isl:
            raise RuntimeError(SES_KAPALI)
        self.isl.kayit_ornek = 0
        self.isl.kayit = []

    def kayit_bitir(self, yol_govde):
        """Kaydi dosyaya yazar. Donus: (dosya_yolu, sure_sn) ya da (None, 0)"""
        isl = self.isl
        if not isl or isl.kayit is None:
            return None, 0.0
        bloklar, isl.kayit = isl.kayit, None
        if not bloklar:
            return None, 0.0
        veri = np.vstack(bloklar)
        if len(veri) < 0.5 * isl.sr:
            return None, 0.0
        return ses_yaz(yol_govde, veri, isl.sr), len(veri) / isl.sr

    def dinleti_baslat(self, yol, ad):
        if not self.isl:
            raise RuntimeError(SES_KAPALI)
        veri, _ = ses_oku(yol, self.ayar["sr"])
        if self.isl:
            self.isl.dinleti = [veri, 0, ad]

    def dinleti_ver(self, veri, sr, ad):
        """Hazir ses dizisini (ornek: ders alistirmasi, akor) kulakliktan calar."""
        if not self.isl:
            raise RuntimeError(SES_KAPALI)
        hedef = self.ayar["sr"]
        if sr != hedef:
            veri = yeniden_ornekle(veri, sr, hedef)
        if self.isl:
            self.isl.dinleti = [np.asarray(veri, np.float32), 0, ad]

    def dinleti_dur(self):
        if self.isl:
            self.isl.dinleti = None

    def pratik_durum(self):
        isl = self.isl
        if not isl:
            return {"sayim_kalan": None, "kayit": None, "dinleti": None}
        s, d = isl.sayim, isl.dinleti
        return {
            "sayim_kalan": s.kalan if s is not None else None,
            "kayit": {"sn": round(isl.kayit_ornek / isl.sr, 1), "doldu": isl.kayit_ornek >= KAYIT_SINIR_SN * isl.sr}
            if isl.kayit is not None else None,
            "dinleti": {"ad": d[2], "sn": round(d[1] / isl.sr, 2), "sure": round(len(d[0]) / isl.sr, 1)} if d is not None else None,
        }
