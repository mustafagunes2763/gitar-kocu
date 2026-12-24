"""Gitar Kocu: pencere ve arayuzun cagirdigi fonksiyonlar (Api).

Calistirmak icin masaustu kisayoluna ya da baslat.bat'a cift tikla.
"""
import datetime
import functools
import inspect
import logging
import logging.handlers
import os
import re
import shutil
import sys
import threading
import time
import traceback

KOK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KOK)
AYAR_DOSYASI = os.path.join(KOK, "ayarlar.json")
KAYIT_KLASORU = os.path.join(KOK, "kayitlar")
KABIN_KLASORU = os.path.join(KOK, "kabinler")
PRATIK_VARSAYILAN = {"sayim": False, "oto_hiz": False, "hedef_hiz": 1.0}
KAYIT_DOSYASI = os.path.join(KOK, "hata_kaydi.txt")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    # Masaustu kisayolu pythonw ile acar: orada konsol yoktur (sys.stderr None olur)
    handlers=[logging.handlers.RotatingFileHandler(KAYIT_DOSYASI, maxBytes=1_000_000, backupCount=1, encoding="utf-8")]
    + ([logging.StreamHandler()] if sys.stderr is not None else []),
)
log = logging.getLogger("gitarkocu")


def _yakalanmamis(tur, deger, iz):
    log.error("Beklenmeyen hata:\n%s", "".join(traceback.format_exception(tur, deger, iz)))


sys.excepthook = _yakalanmamis

from motor import alistirma, dersler, guncelle, iceaktar, plan  # noqa: E402
from motor.amfi import HAZIR_TONLAR, VARSAYILAN as AMFI_VARSAYILAN  # noqa: E402
from motor.dosya import desteklenen, json_oku, json_yaz  # noqa: E402
from motor.efekt import KABINLER, YANKILAR, kabin_yukle  # noqa: E402
from motor.istatistik import Istatistik  # noqa: E402
from motor.kutuphane import Kutuphane  # noqa: E402
from motor.notalar import AKORTLAR  # noqa: E402
from motor.parmak import tel_ata  # noqa: E402
from motor.pdf import tab_pdf  # noqa: E402
from motor.ses import SesMotoru  # noqa: E402
from motor.surum import SURUM  # noqa: E402
from motor.tabses import tab_sesi  # noqa: E402


def guvenli(fonk):
    """Arayuzden cagrilan her fonksiyonun hatasini yakalayip okunur mesaja cevirir."""
    @functools.wraps(fonk)
    def sar(*a, **k):
        try:
            return fonk(*a, **k)
        except Exception as e:
            log.exception("%s hatasi", fonk.__name__)
            # Kendi yazdigimiz hatalar zaten anlasilir; digerlerinde turu de goster
            metin = str(e) if type(e) in (ValueError, RuntimeError, TimeoutError, OSError) and str(e) else f"{type(e).__name__}: {e}"
            return {"ok": False, "hata": metin}
    return sar


class Api:
    """Arayuz (index.html) bu sinifin fonksiyonlarini cagirir."""

    def __init__(self):
        self._motor = SesMotoru()
        self._kutuphane = Kutuphane(KOK)
        self._pencere = None
        self._ayar_kilit = threading.Lock()
        self._ayar_zamanlayici = None
        self._istatistik = Istatistik(KOK)
        self._pratik_kilit = threading.Lock()
        self._son_durum = time.monotonic()
        self._pratik_mesaj = None        # (metin, zaman)
        self._tempo = (None, 4)          # acik sarkinin (bpm, olcu) bilgisi: sayim icin
        self._tab_surum = 0
        self._motor.kabin_klasoru = KABIN_KLASORU
        self._alistirma_kilit = threading.Lock()
        self._motor.calar.yuklendi = self._tab_sesi_guncelle
        self._kutuphane.nota_hazir = self._notalar_cikti
        self._ayar = self._yukle()
        m = self._motor
        if self._ayar.get("amfi"):
            m.amfi_ayarla(self._ayar["amfi"])
        if self._ayar.get("metronom"):
            m.metronom_ayarla({**self._ayar["metronom"], "acik": False})
        m.dinleme(self._ayar.get("dinle", True), self._ayar.get("ana_ses", 0.8))
        m.akort_ayarla(self._ayar.get("akort", "standart"), self._ayar.get("a4", 440.0))
        puan = self._ayar.get("puan", {})
        m.hakem.ayarla(mod=puan.get("mod"), zorluk=puan.get("zorluk"), gecikme_ms=self._ayar.get("gecikme_ms"))
        m.kalibre = "gecikme_ms" in self._ayar

    # ----- ayar dosyasi -----
    def _yukle(self):
        try:
            a = json_oku(AYAR_DOSYASI)
            return a if isinstance(a, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception:
            log.exception("ayarlar.json okunamadi, varsayilanlar kullaniliyor")
            return {}

    def _kaydet(self):
        """Ayarlari kisa bir gecikmeyle yazar: kaydirici surtulurken saniyede onlarca kez yazmasin."""
        with self._ayar_kilit:
            if self._ayar_zamanlayici is None:
                self._ayar_zamanlayici = threading.Timer(0.6, self._ayar_yaz)
                self._ayar_zamanlayici.daemon = True
                self._ayar_zamanlayici.start()

    def _ayar_yaz(self):
        with self._ayar_kilit:
            if self._ayar_zamanlayici is not None:
                self._ayar_zamanlayici.cancel()
                self._ayar_zamanlayici = None
            for _ in range(5):
                try:
                    json_yaz(AYAR_DOSYASI, self._ayar, girinti=2)
                    return
                except RuntimeError:          # yazarken baska bir is parcacigi ayar ekledi
                    time.sleep(0.02)
                except Exception:
                    log.exception("ayarlar kaydedilemedi")
                    return

    # ----- arayuz fonksiyonlari -----
    @guvenli
    def baslangic(self):
        return {"ok": True, "ayar": self._ayar, "surum": SURUM,
                "akortlar": {k: v["ad"] for k, v in AKORTLAR.items()},
                "akort_teller": {k: v["teller"] for k, v in AKORTLAR.items()},
                "tonlar": HAZIR_TONLAR, "amfi_varsayilan": AMFI_VARSAYILAN, "kabinler": self._kabin_listesi(),
                "yankilar": {k: v[0] for k, v in YANKILAR.items()}, "alistirma": alistirma.secenekler(),
                "ders": dersler.icerik()}

    @guvenli
    def cihazlar(self, yenile=False):
        """yenile=True: listeyi bastan tarar (acik ses once durdurulur)."""
        if yenile:
            self._kaydi_kurtar()
        return {"ok": True, "suruculer": self._motor.cihazlar(bool(yenile))}

    @guvenli
    def baslat(self, ayar):
        self._kaydi_kurtar()
        self._motor.calar.oynat(False)
        bilgi = self._motor.baslat(ayar)
        m = self._motor.ayar
        # Cihaz numarasi her acilista degisebilir: adlariyla birlikte sakla
        self._ayar["ses"] = {**ayar, **{k: m[k] for k in ("giris", "cikis", "surucu", "giris_ad", "cikis_ad")}}
        self._kaydet()
        return {"ok": True, "durum": bilgi, "ses": self._ayar["ses"]}

    @guvenli
    def durdur(self):
        self._kaydi_kurtar()
        self._motor.calar.oynat(False)
        self._motor.durdur()
        return {"ok": True}

    def _kaydi_kurtar(self):
        """Ses kapanmadan once suren kaydi dosyaya yaz (yoksa kaybolur)."""
        if self._motor.isl and self._motor.isl.kayit is not None:
            r = self.kayit_bitir()
            log.info("Suren kayit kaydedildi: %s", r)

    def _ses_imza(self):
        """Gecikmeyi belirleyen ses karti ayarlari."""
        m = self._motor.ayar
        return f"{m['surucu']}|{m['giris_ad']}|{m['sr']}|{m['blok']}" if m else None

    @guvenli
    def durum(self):
        d = self._motor.durum_bilgisi()
        with self._pratik_kilit:
            if self._pratik_isle(d):
                d["calar"] = self._motor.calar.durum()      # hiz degismis olabilir
        pr = {**PRATIK_VARSAYILAN, **self._ayar.get("pratik", {})}
        mesaj = self._pratik_mesaj
        imza = self._ayar.get("gecikme_ses")
        d["kalibre"] = ("yok" if not self._motor.kalibre else
                        "eski" if imza and self._motor.ayar and imza != self._ses_imza() else "tamam")
        d["pratik"] = {**pr, **self._motor.pratik_durum(),
                       "mesaj": mesaj[0] if mesaj and time.monotonic() - mesaj[1] < 6 else None,
                       "en_iyi": self._istatistik.en_iyi(self._motor.calar.sarki_id),
                       "bugun_sn": round(self._istatistik.gunler.get(time.strftime("%Y-%m-%d"), 0))}
        return d

    # ----- pratik: sure, puan gecmisi, otomatik hizlanma -----
    def _pratik_isle(self, d):
        simdi = time.monotonic()
        dt = min(1.0, simdi - self._son_durum)
        self._son_durum = simdi
        c = self._motor.calar
        vurus = d.get("vurus_once_ms")
        if d.get("calisiyor") and (c.caliyor or (vurus is not None and vurus < 10000)):
            self._istatistik.sure_ekle(dt)
        bitenler = self._motor.hakem.bitenleri_al()
        for ozet in bitenler:
            self._tur_bitti(ozet)
        return bool(bitenler)

    def _tur_bitti(self, ozet):
        sid = ozet.get("etiket")
        if self._tempo[0]:
            ozet["bpm"] = round(self._tempo[0] * ozet["hiz"])
        self._istatistik.tur_kaydet(sid, ozet)
        self._olculeri_isle(sid, ozet)
        pr = {**PRATIK_VARSAYILAN, **self._ayar.get("pratik", {})}
        c = self._motor.calar
        hedef = float(pr["hedef_hiz"])
        hiz = c.ayar["hiz"]
        if (pr["oto_hiz"] and sid == c.sarki_id and ozet["mod"] == "akis" and c.ayar["dongu"]["acik"]
                and ozet["toplam"] >= 4 and ozet["yuzde"] >= 90 and hiz < hedef - 1e-3):
            yeni = min(hedef, round(hiz + 0.05, 2))
            c.ayarla({"hiz": yeni})
            self._kutuphane.oynatma_kaydet(sid, c.ayar)
            bpm = f" ({round(self._tempo[0] * yeni)} BPM)" if self._tempo[0] else ""
            self._pratik_mesaj = (f"%{ozet['yuzde']} isabet! Yeni hız: %{round(yeni * 100)}{bpm}", time.monotonic())

    def _olculeri_isle(self, sid, ozet):
        """Turun sonucunu olcu olcu biriktirir (gunluk calismadaki 'zor yerler' icin)."""
        if not sid or sid.startswith("alistirma_") or ozet.get("mod") != "akis" or not ozet.get("olcum"):
            return
        try:
            belge = self._kutuphane.nota_al(sid)
            if not belge or len(belge.get("vuruslar") or []) < 4:
                return
            yeni = {}
            for t, iyi in ozet["olcum"]:
                m = plan.olcu_no(t, belge["vuruslar"], belge.get("olcu", 4), belge.get("olcu_bas", 0))
                d, h = yeni.get(m, (0, 0))
                yeni[m] = (d + 1, h + (0 if iyi else 1))
            self._istatistik.olcu_kaydet(sid, yeni)
        except Exception:
            log.exception("Olcu sonuclari kaydedilemedi")

    @guvenli
    def pratik_ayarla(self, a):
        """a: {sayim, oto_hiz, hedef_hiz}"""
        pr = {**PRATIK_VARSAYILAN, **self._ayar.get("pratik", {})}
        if "sayim" in a:
            pr["sayim"] = bool(a["sayim"])
        if "oto_hiz" in a:
            pr["oto_hiz"] = bool(a["oto_hiz"])
        if "hedef_hiz" in a:
            pr["hedef_hiz"] = min(1.25, max(0.4, float(a["hedef_hiz"])))
        self._ayar["pratik"] = pr
        self._kaydet()
        return {"ok": True}

    @guvenli
    def istatistik(self):
        return {"ok": True, **self._istatistik.ozet(self._kutuphane.liste())}

    # ----- kendini kaydetme -----
    def _kayit_yolu(self, ad):
        yol = os.path.join(KAYIT_KLASORU, os.path.basename(str(ad)))
        if not os.path.isfile(yol):
            raise FileNotFoundError(ad)
        return yol

    @guvenli
    def kayit_baslat(self):
        self._motor.kayit_baslat()
        return {"ok": True}

    @guvenli
    def kayit_bitir(self):
        os.makedirs(KAYIT_KLASORU, exist_ok=True)
        sid = self._motor.calar.sarki_id
        on_ek = (sid.rsplit("_", 2)[0] if sid else "gitar")[:40]
        yol, sure = self._motor.kayit_bitir(os.path.join(KAYIT_KLASORU, f"{on_ek}_{time.strftime('%Y%m%d_%H%M%S')}"))
        if yol is None:
            return {"ok": True, "ad": None, "mesaj": "Kayıt çok kısa, kaydedilmedi."}
        return {"ok": True, "ad": os.path.basename(yol), "sure": round(sure, 1)}

    @guvenli
    def kayitlar(self):
        liste = []
        if os.path.isdir(KAYIT_KLASORU):
            for ad in os.listdir(KAYIT_KLASORU):
                yol = os.path.join(KAYIT_KLASORU, ad)
                if not ad.lower().endswith((".flac", ".wav")) or not os.path.isfile(yol):
                    continue
                sure = None
                try:
                    import soundfile as sf
                    sure = round(sf.info(yol).duration, 1)
                except Exception:
                    pass
                liste.append({"ad": ad, "zaman": os.path.getmtime(yol), "sure": sure,
                              "mb": round(os.path.getsize(yol) / 1e6, 1)})
        liste.sort(key=lambda k: -k["zaman"])
        return {"ok": True, "kayitlar": liste, "klasor": KAYIT_KLASORU}

    @guvenli
    def kayit_cal(self, ad):
        self._motor.dinleti_baslat(self._kayit_yolu(ad), os.path.basename(str(ad)))
        return {"ok": True}

    @guvenli
    def kayit_dur(self):
        self._motor.dinleti_dur()
        return {"ok": True}

    @guvenli
    def kayit_sil(self, ad):
        os.remove(self._kayit_yolu(ad))
        return {"ok": True}

    @guvenli
    def kayit_klasor_ac(self):
        os.makedirs(KAYIT_KLASORU, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(KAYIT_KLASORU)
        return {"ok": True, "klasor": KAYIT_KLASORU}

    @guvenli
    def amfi_ayarla(self, a):
        self._motor.amfi_ayarla(a)
        self._ayar["amfi"] = {**self._ayar.get("amfi", {}), **a}
        self._kaydet()
        return {"ok": True}

    # ----- guncelleme -----
    @guvenli
    def guncelleme_kontrol(self):
        """Sitede yeni surum var mi? Internet yoksa sessizce 'yok' der."""
        try:
            return {"ok": True, **guncelle.kontrol()}
        except Exception as e:
            log.info("Guncelleme kontrolu yapilamadi: %s", e)
            return {"ok": True, "var": False}

    @guvenli
    def guncelleme_kur(self):
        try:
            b = guncelle.kur(KOK)
        except (OSError, ValueError) as e:
            log.exception("Guncelleme kurulamadi")
            raise ValueError(str(e) if type(e) is ValueError else "Güncelleme indirilemedi ya da yazılamadı. İnternetini kontrol edip tekrar dene.") from None
        return {"ok": True, "surum": b["surum"], "kur_gerekli": bool(b.get("kur_gerekli"))}

    @guvenli
    def yeniden_baslat(self):
        import subprocess
        subprocess.Popen([sys.executable, os.path.join(KOK, "app.py"), "--yeniden"], cwd=KOK)
        threading.Timer(0.3, self._pencere.destroy).start()
        return {"ok": True}

    # ----- tonlar ve kabinler -----
    def _kabin_listesi(self):
        liste = [{"id": k, "ad": v[0]} for k, v in KABINLER.items()]
        if os.path.isdir(KABIN_KLASORU):
            liste += [{"id": "dosya:" + ad, "ad": os.path.splitext(ad)[0] + " (senin dosyan)"}
                      for ad in sorted(os.listdir(KABIN_KLASORU)) if ad.lower().endswith((".wav", ".flac", ".aif", ".aiff"))]
        return liste

    @guvenli
    def ton_kaydet(self, ad):
        """Amfinin su anki halini adiyla saklar."""
        ad = re.sub(r"\s+", " ", str(ad)).strip()[:40]
        if not ad:
            raise ValueError("Tona bir ad ver.")
        if ad in HAZIR_TONLAR:
            raise ValueError("Bu ad hazır tonlardan birinin adı, başka bir ad seç.")
        tonlar = dict(self._ayar.get("tonlar", {}))
        tonlar[ad] = {k: self._ayar.get("amfi", {}).get(k, v) for k, v in AMFI_VARSAYILAN.items() if k != "acik"}
        self._ayar["tonlar"] = tonlar
        self._kaydet()
        return {"ok": True, "tonlar": tonlar}

    @guvenli
    def ton_sil(self, ad):
        tonlar = {k: v for k, v in self._ayar.get("tonlar", {}).items() if k != ad}
        self._ayar["tonlar"] = tonlar
        self._kaydet()
        return {"ok": True, "tonlar": tonlar}

    @guvenli
    def kabin_ekle(self):
        """Internetten indirilen kabin (IR) dosyasini ekler."""
        import webview
        tur = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        secilen = self._pencere.create_file_dialog(tur, allow_multiple=False, file_types=("Kabin IR dosyası (*.wav;*.flac;*.aif;*.aiff)",))
        if not secilen:
            return {"ok": True, "id": None}
        return self.kabin_ekle_yol(secilen[0] if isinstance(secilen, (list, tuple)) else secilen)

    @guvenli
    def kabin_ekle_yol(self, yol):
        os.makedirs(KABIN_KLASORU, exist_ok=True)
        ad = os.path.basename(yol)
        hedef = os.path.join(KABIN_KLASORU, ad)
        if os.path.abspath(yol) != os.path.abspath(hedef):
            shutil.copyfile(yol, hedef)
        try:
            kabin_yukle("dosya:" + ad, 48000, KABIN_KLASORU)
        except Exception:
            log.exception("Kabin dosyasi acilamadi: %s", yol)
            os.remove(hedef)
            raise ValueError("Bu dosya kabin olarak açılamadı. Kabin IR dosyası genelde kısa bir WAV'dır.") from None
        return {"ok": True, "id": "dosya:" + ad, "kabinler": self._kabin_listesi()}

    @guvenli
    def metronom_ayarla(self, a):
        self._motor.metronom_ayarla(a)
        self._ayar["metronom"] = {**self._ayar.get("metronom", {}), **a}
        self._kaydet()
        return {"ok": True}

    @guvenli
    def dinleme(self, acik, ana_ses):
        self._motor.dinleme(acik, ana_ses)
        self._ayar["dinle"], self._ayar["ana_ses"] = bool(acik), float(ana_ses)
        self._kaydet()
        return {"ok": True}

    @guvenli
    def akort_ayarla(self, akort, a4):
        self._motor.akort_ayarla(akort, a4)
        self._ayar["akort"], self._ayar["a4"] = akort, float(a4)
        self._kaydet()
        return {"ok": True}

    @guvenli
    def intonasyon_olc(self, hedef_midi):
        if not self._motor.analizci:
            return {"ok": False, "mesaj": "Önce Ses kartı ekranında sesi başlat."}
        return self._motor.analizci.olc(float(hedef_midi))

    @guvenli
    def intonasyon_kaydet(self, sonuclar):
        self._ayar["intonasyon"] = sonuclar
        self._kaydet()
        return {"ok": True}

    @guvenli
    def kayit_dosyasi(self):
        return {"ok": True, "yol": KAYIT_DOSYASI}

    # ----- sarkilar -----
    @guvenli
    def sarkilar(self):
        return {"ok": True, "sarkilar": self._kutuphane.liste()}

    @guvenli
    def sarki_ekle(self, ayir=True):
        import webview
        tur = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        secilen = self._pencere.create_file_dialog(
            tur, allow_multiple=True,
            file_types=("Ses dosyaları (*.mp3;*.m4a;*.aac;*.wav;*.flac;*.ogg;*.opus;*.wma;*.mp4;*.webm)",
                        "Tüm dosyalar (*.*)"))
        if not secilen:
            return {"ok": True, "eklenen": []}
        return self.sarki_ekle_yol(list(secilen), ayir)

    @guvenli
    def sarki_ekle_yol(self, yollar, ayir=True):
        eklenen, atlanan = [], []
        for yol in yollar:
            if desteklenen(yol):
                eklenen.append(self._kutuphane.ekle(yol, bool(ayir))["id"])
            else:
                atlanan.append(os.path.basename(yol))
        return {"ok": True, "eklenen": eklenen, "atlanan": atlanan}

    @guvenli
    def sarki_sil(self, sid):
        if self._motor.calar.sarki_id == sid:
            self._motor.sayim_iptal()
            self._tab_surum += 1
            self._motor.calar.kapat_sarki()
            self._motor.hakem.hedef_yukle([], etiket=None)
            self._motor.hakem.bitenleri_al()
        if self._ayar.get("son_sarki") == sid:
            self._ayar.pop("son_sarki")
            self._kaydet()
        self._kutuphane.sil(sid)
        self._istatistik.unut(sid)
        return {"ok": True}

    @guvenli
    def sarki_adlandir(self, sid, ad):
        return {"ok": True, "ad": self._kutuphane.adlandir(sid, ad)}

    @guvenli
    def sarki_iptal(self, sid):
        self._kutuphane.iptal(sid)
        return {"ok": True}

    @guvenli
    def sarki_tekrar(self, sid, ayir=None):
        self._kutuphane.tekrar_dene(sid, ayir)
        return {"ok": True}

    @guvenli
    def sarki_ac(self, sid):
        b = self._kutuphane.bilgi(sid)
        if b.get("durum") != "hazir":
            return {"ok": False, "hata": "Şarkı henüz hazır değil."}
        self._yukle_sarki(b)
        return {"ok": True, "ad": b["ad"]}

    def _yukle_sarki(self, b, ustune=None, hep_yukle=True):
        """Sarkiyi acar. ustune: bu acilista gecerli oynatma ayarlari (hiz, dongu, sessiz parcalar)."""
        sid, c, ustune = b["id"], self._motor.calar, ustune or {}
        self._motor.sayim_iptal()
        c.oynat(False)
        if not hep_yukle and c.sarki_id == sid and not c.yukleniyor and c.uzunluk:
            c.ayarla(ustune)
            c.git((ustune.get("dongu") or {}).get("a", 0.0))
            return
        self._tab_surum += 1
        self._motor.hakem.hedef_yukle([], etiket=sid)      # eski sarkinin turunu kapat, notalari yuklenince gelir
        oynatma = {**(b.get("oynatma") or {}), **ustune}
        parcalar = {k: dict(v) for k, v in ((b.get("oynatma") or {}).get("parcalar") or {}).items()}
        for ad, d in (ustune.get("parcalar") or {}).items():
            parcalar[ad] = {**parcalar.get(ad, {}), **d}
        c.yukle(sid, self._kutuphane.parca_yollari(sid), {**oynatma, "parcalar": parcalar})
        if b.get("tur") != "alistirma":
            self._ayar["son_sarki"] = sid
            self._kaydet()

    # ----- alistirma ve gunluk calisma -----
    def _calisma_modu(self, oto_hiz):
        """Alistirma ve plan adimlari puanlama acik, sarki akar halde baslar."""
        self._motor.hakem.ayarla(acik=True, mod="akis")
        self._ayar.setdefault("puan", {})["mod"] = "akis"
        self._ayar["pratik"] = {**PRATIK_VARSAYILAN, **self._ayar.get("pratik", {}), "oto_hiz": bool(oto_hiz), "hedef_hiz": 1.0}
        self._kaydet()

    @guvenli
    def alistirma_baslat(self, a):
        """a: {id, ayar, bpm, hedef, merdiven}. bpm: baslangic temposu, hedef: ulasilmak istenen."""
        with self._alistirma_kilit:
            merdiven = bool(a.get("merdiven", True))
            bpm = float(min(250, max(30, float(a.get("bpm") or 60))))
            hedef = max(bpm, float(min(250, float(a.get("hedef") or bpm)))) if merdiven else bpm
            hiz = max(0.4, round(bpm / hedef, 2))
            hedef = round(bpm / hiz, 2)                      # baslangic temposu tam tutsun
            u = alistirma.olustur(a["id"], a.get("ayar"), hedef)
            c = self._motor.calar
            c.oynat(False)
            self._motor.dinleti_dur()
            if c.sarki_id == u["id"]:
                c.kapat_sarki()
            eski = {}
            try:
                eski = self._kutuphane.bilgi(u["id"]).get("oynatma") or {}
            except FileNotFoundError:
                pass
            self._kutuphane.alistirma_yaz(u)
            self._calisma_modu(merdiven)
            b = self._kutuphane.bilgi(u["id"])
            a_, b_ = u["dongu"]
            # Davul/bas/ornek gitar tercihi hatirlansin; hiz ve dongu her baslatmada sifirlanir
            self._yukle_sarki(b, {"parcalar": eski.get("parcalar") or {"guitar": {"ses": 0.7}}, "ana": eski.get("ana", 0.8),
                                  "hiz": hiz, "ton": 0, "dongu": {"acik": True, "a": a_, "b": b_}})
            return {"ok": True, "id": u["id"], "ad": u["ad"]}

    # ----- 21 gunluk ders -----
    def _ders_durum(self):
        d = self._ayar.get("ders") or {}
        en_iyi = {}
        for k in dersler.ALISTIRMALAR:
            g = [x for x in self._istatistik.gecmis("alistirma_ders_" + k) if x.get("mod") == "akis"]
            if g:
                x = max(g, key=lambda x: (x["yuzde"], x.get("bpm") or 0))
                en_iyi[k] = {"yuzde": x["yuzde"], "bpm": x.get("bpm")}
        return {"bitti": d.get("bitti", {}), "gun": d.get("gun"), "hiz": d.get("hiz", {}), "en_iyi": en_iyi}

    @guvenli
    def ders_durum(self):
        return {"ok": True, **self._ders_durum()}

    @guvenli
    def ders_isaretle(self, gun, adimlar, bitti):
        """Bir gunun adimlarini bitti / bitmedi yapar."""
        gun = int(gun)
        d = {**(self._ayar.get("ders") or {})}
        b = dict(d.get("bitti", {}))
        for i in adimlar:
            if not 0 <= int(i) < len(dersler.GUNLER[gun]["b"]):
                raise ValueError("Böyle bir ders adımı yok.")
            if bitti:
                b[f"{gun}_{int(i)}"] = int(time.time())
            else:
                b.pop(f"{gun}_{int(i)}", None)
        d["bitti"] = b
        self._ayar["ders"] = d
        self._kaydet()
        return {"ok": True, **self._ders_durum()}

    @guvenli
    def ders_hatirla(self, gun=None, hiz=None):
        """Son acilan gun ve alistirmalarda secilen hizlar."""
        d = {**(self._ayar.get("ders") or {})}
        if gun is not None:
            d["gun"] = min(len(dersler.GUNLER) - 1, max(0, int(gun)))
        if hiz:
            d["hiz"] = {**d.get("hiz", {}), **{k: min(160, max(30, int(v))) for k, v in hiz.items() if k in dersler.ALISTIRMALAR}}
        self._ayar["ders"] = d
        self._kaydet()
        return {"ok": True}

    @guvenli
    def ders_dinle(self, id_, bpm):
        """Alistirmayi bir kez, sayimla birlikte kulakliktan calar."""
        u = alistirma.olustur("ders_" + id_, {}, float(bpm))
        self._motor.calar.oynat(False)
        self._motor.dinleti_ver(u["parcalar"]["guitar"] * 0.9 + u["parcalar"]["drums"] * 0.35, u["sr"], "ders:" + id_)
        return {"ok": True, "bas": u["dongu"][0]}

    @guvenli
    def akor_cal(self, ad):
        """Akor semasina dokununca sesini duyurur."""
        perdeler = dersler.AKORLAR[ad][1]
        teller = alistirma.TELLER
        n = [{"t": 0.02 + 0.03 * i, "sure": 2.2, "midi": teller[i] + p} for i, p in enumerate(perdeler) if p is not None]
        self._motor.dinleti_ver(tab_sesi(n, alistirma.SR, int(2.6 * alistirma.SR)) * 0.8, alistirma.SR, "akor:" + ad)
        return {"ok": True}

    @guvenli
    def baglanti_ac(self, url):
        """Ders videosu gibi baglantilari Windows'un kendi tarayicisinda acar."""
        import webbrowser
        if not str(url).startswith("https://"):
            raise ValueError("Bu bağlantı açılamaz.")
        webbrowser.open(str(url))
        return {"ok": True}

    def _plan_sarkisi(self):
        adaylar = [b for b in self._kutuphane.liste() if b.get("tur") != "alistirma" and b.get("durum") == "hazir"]
        if not adaylar:
            return None
        b = next((x for x in adaylar if x["id"] == self._ayar.get("son_sarki")), adaylar[0])
        hiz, _ = self._istatistik.basarilan(b["id"], 80)
        return {"id": b["id"], "ad": b["ad"], "belge": self._kutuphane.nota_al(b["id"]),
                "olculer": self._istatistik.olculer(b["id"]), "en_iyi_hiz": min(1.0, max(0.5, hiz)) if hiz else None}

    def _alistirma_bpm(self, kimlik, varsayilan):
        _, bpm = self._istatistik.basarilan(kimlik)
        return max(varsayilan, int(round(bpm * 0.9 / 5.0) * 5)) if bpm else varsayilan

    @guvenli
    def plan_al(self, yenile=False, dakika=None, seviye=None):
        """Bugunun calisma plani. Gun degisince ya da istenince yeniden kurulur."""
        p = self._ayar.get("plan") or {}
        bugun = datetime.date.today()
        dakika, seviye = int(dakika or p.get("dakika") or 15), int(seviye or p.get("seviye") or 1)
        eksik = any(x.get("sid") and not os.path.isdir(os.path.join(self._kutuphane.kok, x["sid"])) for x in p.get("adimlar", []))
        if yenile or eksik or p.get("gun") != bugun.isoformat() or p.get("dakika") != dakika or p.get("seviye") != seviye:
            p = plan.olustur(bugun, max(5, min(60, dakika)), max(1, min(3, seviye)), self._plan_sarkisi(), self._alistirma_bpm)
            self._ayar["plan"] = p
            self._kaydet()
        return {"ok": True, "plan": p}

    @guvenli
    def plan_adim(self, i):
        """Planin i. adimini Cal ekranina hazirlar."""
        x = self._ayar["plan"]["adimlar"][int(i)]
        if x["tur"] == "alistirma":
            return self.alistirma_baslat({**x["alistirma"], "merdiven": True})
        b = self._kutuphane.bilgi(x["sid"])
        self._calisma_modu(x["tur"] == "dongu")
        ustune = {"hiz": x["hiz"], "dongu": {"acik": x["tur"] == "dongu", "a": x.get("a", 0.0), "b": x.get("b", 0.0)}}
        if x["tur"] == "sarki":
            ustune["parcalar"] = {"guitar": {"sessiz": True}} if "guitar" in b.get("parcalar", {}) else {}
        self._yukle_sarki(b, ustune, hep_yukle=False)
        return {"ok": True, "ad": x["ad"]}

    @guvenli
    def plan_bitti(self, i):
        p = self._ayar["plan"]
        if int(i) not in p["bitti"]:
            p["bitti"].append(int(i))
        self._istatistik.plan_kaydet(p["gun"], len(p["bitti"]), len(p["adimlar"]))
        self._kaydet()
        return {"ok": True, "plan": p}

    @guvenli
    def tab_pdf_kaydet(self, sid, a=None, b=None):
        """Tabi PDF olarak kaydeder. a, b verilirse yalnizca o aralik."""
        import webview
        ad = self._kutuphane.bilgi(sid)["ad"]
        temiz = re.sub(r'[\\/:*?"<>|]+', "", ad).strip() or "tab"
        tur = getattr(getattr(webview, "FileDialog", None), "SAVE", None) or webview.SAVE_DIALOG
        yol = self._pencere.create_file_dialog(tur, save_filename=temiz + ".pdf", file_types=("PDF dosyası (*.pdf)",))
        if not yol:
            return {"ok": True, "yol": None}
        return self.tab_pdf_yaz(sid, yol[0] if isinstance(yol, (list, tuple)) else yol, a, b)

    @guvenli
    def tab_pdf_yaz(self, sid, yol, a=None, b=None):
        belge = self._kutuphane.nota_al(sid)
        if not belge:
            raise ValueError("Bu şarkının henüz tabı yok.")
        ad = self._kutuphane.bilgi(sid)["ad"]
        sanatci, _, baslik = ad.partition(" - ") if " - " in ad else ("", "", ad)
        veri = tab_pdf(belge, baslik, sanatci, a, b)
        if not yol.lower().endswith(".pdf"):
            yol += ".pdf"
        with open(yol, "wb") as f:
            f.write(veri)
        if hasattr(os, "startfile"):
            os.startfile(yol)
        return {"ok": True, "yol": yol, "ad": os.path.basename(yol)}

    @guvenli
    def calar_bilgi(self):
        return {"ok": True, **self._motor.calar.bilgi()}

    @guvenli
    def calar_oynat(self, acik=None):
        m, c = self._motor, self._motor.calar
        if m.sayim_iptal():                       # sayim surerken tekrar basildi: vazgec
            return {"ok": True}
        basla = (not c.caliyor) if acik is None else bool(acik)
        if basla and not m.ses_acik():
            return {"ok": False, "hata": "Ses kapalı. Önce Ses kartı ekranında 'Sesi Başlat'a bas."}
        pr = {**PRATIK_VARSAYILAN, **self._ayar.get("pratik", {})}
        if basla and not c.caliyor and pr["sayim"] and c.uzunluk and not c.yukleniyor:
            bpm, olcu = self._tempo
            if m.sayim_baslat((bpm or 100.0) * c.ayar["hiz"], olcu or 4):
                return {"ok": True, "sayim": True}
        c.oynat(acik)
        return {"ok": True}

    @guvenli
    def calar_git(self, saniye):
        self._motor.calar.git(float(saniye))
        return {"ok": True}

    @guvenli
    def calar_ayarla(self, ayar, kaydet=True):
        c = self._motor.calar
        if c.yukleniyor:                          # eldeki ayarlar onceki sarkinin: karistirma
            return {"ok": True}
        c.ayarla(ayar)
        if kaydet and c.sarki_id:
            self._kutuphane.oynatma_kaydet(c.sarki_id, c.ayar)
        return {"ok": True}

    # ----- notalar / tab -----
    def _notalar_cikti(self, sid):
        """Arka planda nota cikarma bitti. Sarki o an aciksa puanlama ve tab sesi yeni notalari kullansin."""
        self._istatistik.olcu_unut(sid)                    # olculer yeniden numaralandi
        if self._motor.calar.sarki_id == sid:
            self._tab_sesi_guncelle(sid)

    @guvenli
    def nota_atla(self):
        """Bekleme modunda siradaki notayi calmadan gec."""
        self._motor.hakem.atla()
        return {"ok": True}

    def _tab_sesi_guncelle(self, sid):
        """Tab notalarini seslendirip oynaticiya 'tab' parcasi olarak ekler (arka planda)."""
        self._tab_surum += 1
        surum = self._tab_surum

        def calis():
            time.sleep(0.4)                          # art arda duzenlemelerde sonuncuyu bekle
            c = self._motor.calar
            for _ in range(100):
                if surum != self._tab_surum:
                    return
                if c.sarki_id == sid and not c.yukleniyor and c.uzunluk:
                    break
                time.sleep(0.2)
            else:
                return
            try:
                belge = self._kutuphane.nota_al(sid)
                self._tempo = ((belge or {}).get("bpm"), (belge or {}).get("olcu", 4))
                self._motor.hakem.hedef_yukle((belge or {}).get("notalar", []), etiket=sid)
                if not belge:
                    c.ek_parca("tab", None, sid)
                    return
                ses = tab_sesi(belge.get("notalar", []), c.sr, c.uzunluk)
                if surum == self._tab_surum:
                    c.ek_parca("tab", ses, sid)
            except Exception:
                log.exception("Tab sesi uretilemedi")
        threading.Thread(target=calis, daemon=True).start()

    @guvenli
    def puan_ayarla(self, a):
        """a: {acik, mod, zorluk, gecikme_ms} (hepsi istege bagli)"""
        self._motor.hakem.ayarla(acik=a.get("acik"), mod=a.get("mod"), zorluk=a.get("zorluk"),
                                 gecikme_ms=a.get("gecikme_ms"))
        kayit = self._ayar.setdefault("puan", {})
        for k in ("mod", "zorluk"):
            if a.get(k):
                kayit[k] = a[k]
        if a.get("gecikme_ms") is not None:
            self._ayar["gecikme_ms"] = float(a["gecikme_ms"])
            self._ayar["gecikme_ses"] = self._ses_imza()
            self._motor.kalibre = True
        self._kaydet()
        return {"ok": True}

    @guvenli
    def kalibrasyon_baslat(self):
        self._motor.kalibrasyon_baslat()
        return {"ok": True}

    @guvenli
    def nota_al(self, sid):
        b = self._kutuphane.bilgi(sid)
        return {"ok": True, "nota": self._kutuphane.nota_al(sid), "nota_durum": b.get("nota_durum"),
                "nota_hata": b.get("nota_hata"), "nota_surum": b.get("nota_surum"), "tur": b.get("tur"),
                "ton": b.get("ton"), "ton_durum": b.get("ton_durum"),
                "parcalar": list(b.get("parcalar", {}))}

    @guvenli
    def nota_kaydet(self, sid, belge):
        eski = self._kutuphane.nota_al(sid) or {}
        self._kutuphane.nota_kaydet(sid, belge)
        if any(eski.get(k) != belge.get(k) for k in ("vuruslar", "olcu", "olcu_bas")):
            self._istatistik.olcu_unut(sid)
        self._tab_sesi_guncelle(sid)
        return {"ok": True}

    @guvenli
    def nota_cikar(self, sid, secenek=None):
        self._kutuphane.nota_cikar(sid, secenek or {})
        return {"ok": True}

    @guvenli
    def ton_bul(self, sid):
        self._kutuphane.ton_bul(sid)
        return {"ok": True}

    @guvenli
    def nota_sifirla(self, sid):
        belge = self._kutuphane.nota_sifirla(sid)
        if belge is None:
            return {"ok": False, "hata": "Otomatik çıkarılmış nota yok."}
        self._tab_sesi_guncelle(sid)
        return {"ok": True, "nota": belge}

    @guvenli
    def nota_tel_ata(self, belge):
        """Tel/perde yerlesimini yeniden hesaplar (elle sabitlenen notalara dokunmaz)."""
        if belge.get("akort") in AKORTLAR:
            teller = AKORTLAR[belge["akort"]]["teller"]
        else:                                     # ice aktarilan tabin ozel akordu
            teller = belge.get("teller") or AKORTLAR["standart"]["teller"]
        belge["teller"] = teller
        notalar, atilan = tel_ata(belge.get("notalar", []), teller)
        belge["notalar"] = notalar
        return {"ok": True, "nota": belge, "atilan": atilan}

    # ----- hazir tab ice aktarma -----
    @guvenli
    def tab_dosya_sec(self):
        import webview
        tur = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        secilen = self._pencere.create_file_dialog(
            tur, allow_multiple=False,
            file_types=("Tab dosyaları (*.gp3;*.gp4;*.gp5;*.gp;*.gtp;*.musicxml;*.xml;*.mxl)", "Tüm dosyalar (*.*)"))
        if not secilen:
            return {"ok": True, "yol": None}
        return self.tab_dosya_oku(secilen[0] if isinstance(secilen, (list, tuple)) else secilen)

    @guvenli
    def tab_dosya_oku(self, yol):
        try:
            ara = iceaktar.oku(yol)
        except iceaktar.TabHatasi as e:
            return {"ok": False, "hata": str(e)}
        self._tab_onbellek = (yol, ara)
        return {"ok": True, "yol": yol, "dosya": os.path.basename(yol), "ad": ara["ad"], "bpm": ara["bpm"],
                "parcalar": iceaktar.parca_ozeti(ara)}

    def _hiza_referansi(self, sid):
        oto = self._kutuphane.nota_oto_al(sid)
        return (oto or {}).get("notalar", []) if (oto or {}).get("motor") != "ice" else []

    @guvenli
    def tab_ice_aktar(self, sid, yol, parca_no):
        onbellek = getattr(self, "_tab_onbellek", None)
        try:
            ara = onbellek[1] if onbellek and onbellek[0] == yol else iceaktar.oku(yol)
        except iceaktar.TabHatasi as e:
            return {"ok": False, "hata": str(e)}
        parca = ara["parcalar"][int(parca_no)]
        if parca["davul"] or not parca["olaylar"] or len(parca["teller"]) != 6:
            return {"ok": False, "hata": "Bu parça içe aktarılamıyor (6 telli gitar parçası olmalı)."}
        mevcut = self._kutuphane.nota_al(sid) or self._kutuphane.nota_oto_al(sid)
        if not mevcut or len(mevcut.get("vuruslar") or []) < 4:
            # Sarkinin vurus izgarasi yok: tabin kendi temposundan duz bir izgara kur
            bpm = float(ara["bpm"] or 120.0)
            sure = float(self._kutuphane.bilgi(sid).get("sure") or 300.0)
            mevcut = {"surum": 1, "bpm": bpm, "olcu_bas": 0, "sure": sure,
                      "vuruslar": [round(k * 60.0 / bpm, 4) for k in range(int(sure * bpm / 60.0) + 2)]}
        mevcut = {k: v for k, v in mevcut.items() if k != "notalar"}
        hiza = iceaktar.oto_hizala(parca["olaylar"], mevcut["vuruslar"], self._hiza_referansi(sid),
                                   ara["bpm"], mevcut.get("bpm"))
        belge = iceaktar.belge_olustur(mevcut, parca, os.path.basename(yol), hiza, ara["bpm"])
        self._kutuphane.nota_degistir(sid, belge)
        self._istatistik.olcu_unut(sid)
        self._tab_sesi_guncelle(sid)
        log.info("Tab ice aktarildi: %s <- %s (%s), hiza %s", sid, os.path.basename(yol), parca["ad"], hiza)
        return {"ok": True, "nota": belge}

    @guvenli
    def tab_hizala(self, sid, belge, secenek):
        """Ice aktarilmis tabi kaydirir / yeniden hizalar. Sonucu dondurur (kaydi arayuz yapar)."""
        referans = self._hiza_referansi(sid) if (secenek or {}).get("oto") else None
        return {"ok": True, "nota": iceaktar.hizala(belge, secenek or {}, referans)}

    def _kapat(self):
        try:
            self._motor.hakem.bitir()
            for ozet in self._motor.hakem.bitenleri_al():
                self._istatistik.tur_kaydet(ozet.get("etiket"), ozet)
            self._kaydi_kurtar()
            self._istatistik.kaydet()
            self._ayar_yaz()
        except Exception:
            log.exception("Kapanista kayit hatasi")
        self._kutuphane.kapat()
        try:
            self._motor.durdur(sure=5.0)
        except Exception:                          # surucu takildiysa kapanisi engelleme
            log.exception("Ses kapatilamadi")
        self._motor.calar.kapat()


SIMGE = os.path.join(KOK, "arayuz", "GitarKocu.ico")          # kendi logon (varsa)
if not os.path.exists(SIMGE):
    SIMGE = os.path.join(KOK, "arayuz", "varsayilan.ico")


def _gorev_cubugu_kimligi():
    """Windows gorev cubugunda Python'un degil uygulamanin simgesi gorunsun."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GitarKocu.App")
    except Exception:
        log.warning("Gorev cubugu kimligi ayarlanamadi", exc_info=True)


def _pencere_simgesi(baslik):
    """Pencerenin sol ust kosesine ve gorev cubuguna logoyu koyar (sadece Windows)."""
    if sys.platform != "win32" or not os.path.exists(SIMGE):
        return
    try:
        import ctypes
        u = ctypes.windll.user32
        u.FindWindowW.restype = ctypes.c_void_p
        u.LoadImageW.restype = ctypes.c_void_p
        u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        hwnd = u.FindWindowW(None, baslik)
        if not hwnd:
            return
        IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x0010, 0x0080
        for boy, tur in ((16, 0), (48, 1)):     # 0 = kucuk simge, 1 = buyuk simge
            h = u.LoadImageW(None, SIMGE, IMAGE_ICON, boy, boy, LR_LOADFROMFILE)
            if h:
                u.SendMessageW(hwnd, WM_SETICON, tur, h)
    except Exception:
        log.warning("Pencere simgesi ayarlanamadi", exc_info=True)


def _tek_kopya(baslik, bekle=0.0):
    """Uygulama zaten aciksa onu one getirir ve False doner. ASIO'yu ayni anda tek program
    kullanabildigi icin ikinci pencere ses acamaz ve ayarlar birbirini ezer."""
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        son = time.monotonic() + bekle             # guncellemeden sonra: eski pencerenin kapanmasini bekle
        while True:
            _tek_kopya.kilit = k.CreateMutexW(None, False, "GitarKocu.TekKopya")
            if ctypes.get_last_error() != 183:     # ERROR_ALREADY_EXISTS
                return True
            k.CloseHandle(_tek_kopya.kilit)
            if time.monotonic() > son:
                break
            time.sleep(0.3)
        u = ctypes.windll.user32
        u.FindWindowW.restype = ctypes.c_void_p
        u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.IsIconic.argtypes = u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        hwnd = u.FindWindowW(None, baslik)
        if hwnd:
            if u.IsIconic(hwnd):
                u.ShowWindow(hwnd, 9)              # simge durumundan geri getir
            u.SetForegroundWindow(hwnd)
        return False
    except Exception:
        log.warning("Tek kopya kontrolu yapilamadi", exc_info=True)
        return True


def _hata_kutusu(metin):
    """Konsolsuz acilista (masaustu kisayolu) hatayi kullaniciya goster."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, metin, "Gitar Kocu", 0x10)
    except Exception:
        pass


def main():
    baslik = "Gitar Ko\u00e7u"
    if not _tek_kopya(baslik, 20.0 if "--yeniden" in sys.argv else 0.0):
        log.info("Uygulama zaten acik, ikinci kopya kapatildi")
        return
    try:
        import webview

        _gorev_cubugu_kimligi()
        api = Api()
        # Olculer Windows olcegiyle (%125, %150) carpilir: kucuk tut ve ekrani kaplayarak ac
        secenek = {"width": 1240, "height": 720, "min_size": (900, 600), "maximized": True}
        taninan = inspect.signature(webview.create_window).parameters
        pencere = webview.create_window(
            baslik, os.path.join(KOK, "arayuz", "index.html"), js_api=api, background_color="#14110d",
            **{k: v for k, v in secenek.items() if k in taninan},
        )
        api._pencere = pencere
        pencere.events.closed += api._kapat
        pencere.events.shown += lambda *a: _pencere_simgesi(baslik)
        log.info("Uygulama aciliyor")
        ek = {"icon": SIMGE} if "icon" in inspect.signature(webview.start).parameters and os.path.exists(SIMGE) else {}
        webview.start(debug=("--debug" in sys.argv), **ek)
    except Exception:
        log.error("Uygulama acilamadi:\n%s", traceback.format_exc())
        _hata_kutusu("Uygulama açılamadı.\n\nKlasördeki hata_kaydi.txt dosyasının ekran görüntüsünü Claude'a gönder.")
        raise


if __name__ == "__main__":
    main()
