"""Sarki kutuphanesi: ekleme, parcalara ayirma ve nota cikarma (arka planda), listeleme, silme.

Her sarki kendi klasorunde durur:
  sarkilar/<id>/bilgi.json      ad, durum, parcalar, oynatma ayarlari, nota durumu
  sarkilar/<id>/orijinal.<uzanti>
  sarkilar/<id>/parcalar/*.flac
  sarkilar/<id>/nota.json       tab (duzenlenebilir)   nota_oto.json: otomatik cikan hali
  sarkilar/<id>/ayirma_kaydi.txt, nota_kaydi.txt
"""
import json
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata

from .dosya import json_oku, json_yaz, ses_oku, ses_yaz

log = logging.getLogger("gitarkocu")


def _kisa_ad(ad):
    ad = unicodedata.normalize("NFKD", ad).encode("ascii", "ignore").decode()
    ad = re.sub(r"[^A-Za-z0-9]+", "_", ad).strip("_").lower()
    return ad[:40] or "sarki"


def temiz_ad(ad):
    """Dosya adindan ekranda gosterilecek sarki adi: indirme sitelerinin ekledigi
    video kimligini ("(1ef462l1GFS_)" gibi) ve alt cizgileri atar."""
    def kimlik_mi(m):
        ic = m.group(1)
        return "" if any(h.isdigit() for h in ic) and any(h.isalpha() for h in ic) else m.group(0)
    yeni = re.sub(r"[\s_-]*[(\[]([A-Za-z0-9_-]{11}_?)[)\]]\s*$", kimlik_mi, ad)
    if " " not in yeni:
        yeni = yeni.replace("_", " ")
    yeni = re.sub(r"\s+", " ", yeni).strip(" _-")
    return yeni or ad


class Kutuphane:
    def __init__(self, kok_klasor: str, python: str = None, ayirici: str = None, notaci: str = None):
        self.kok = os.path.join(kok_klasor, "sarkilar")
        os.makedirs(self.kok, exist_ok=True)
        self.python = python or sys.executable
        kod = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.ayirici = ayirici or os.path.join(kod, "ayirici.py")
        self.notaci = notaci or os.path.join(kod, "notaci.py")
        self.test_modu = os.environ.get("GITARKOCU_TEST_AYIRICI") == "1"
        self._kilit = threading.RLock()
        self._is_kuyrugu = queue.Queue()     # (no, sid, tur, secenek)   tur: "ayir" | "nota"
        self._is_no = 0
        self._gecerli = {}                   # (sid, tur) -> kuyruktaki gecerli isin numarasi (iptal = sil)
        self._aktif = None                   # {"id", "tur", "ilerleme", "asama", "uyari", "surec", "iptal"}
        self.nota_hazir = None               # notalar cikinca cagrilir: nota_hazir(sid)
        # Uygulama is ortasinda kapandiysa yarim kalanlari isaretle
        for b in self._tum_bilgiler():
            alan = {}
            if b.get("durum") in ("ayriliyor", "bekliyor"):
                alan["durum"] = "yarim"
            if b.get("nota_durum") in ("cikariliyor", "bekliyor"):
                alan["nota_durum"] = "yarim"
            if b.get("ton_durum") == "bekliyor":
                alan["ton_durum"] = None
            if alan:
                self._bilgi_guncelle(b["id"], **alan)
        threading.Thread(target=self._isci, daemon=True).start()

    # ---------- dosya islemleri ----------
    def _klasor(self, sid):
        return os.path.join(self.kok, sid)

    def bilgi(self, sid):
        with self._kilit:                    # yazma ile ayni ana denk gelmesin (Windows'ta hata verir)
            return json_oku(os.path.join(self._klasor(sid), "bilgi.json"))

    def _bilgi_yaz(self, sid, b):
        json_yaz(os.path.join(self._klasor(sid), "bilgi.json"), b, girinti=2)

    def _bilgi_guncelle(self, sid, **alanlar):
        with self._kilit:
            b = self.bilgi(sid)
            b.update(alanlar)
            self._bilgi_yaz(sid, b)
            return b

    def _tum_bilgiler(self):
        sonuc = []
        for ad in os.listdir(self.kok):
            try:
                sonuc.append(self.bilgi(ad))
            except Exception:
                continue
        return sonuc

    # ---------- arayuz fonksiyonlari ----------
    def liste(self):
        sarkilar = sorted(self._tum_bilgiler(), key=lambda b: b.get("eklenme", 0), reverse=True)
        with self._kilit:
            aktif = dict(self._aktif) if self._aktif else None
        for b in sarkilar:
            if aktif and aktif["id"] == b["id"]:
                b["ilerleme"] = aktif.get("ilerleme", 0)
                b["asama"] = aktif.get("asama")
                b["uyari"] = aktif.get("uyari")
                b["is_turu"] = aktif.get("tur")
            b.pop("oynatma", None)
        return sarkilar

    # ---------- is kuyrugu ----------
    def _sirala(self, sid, tur, secenek=None):
        with self._kilit:
            self._is_no += 1
            self._gecerli[(sid, tur)] = self._is_no      # ayni is ikinci kez istenirse oncekinin yerine gecer
            self._is_kuyrugu.put((self._is_no, sid, tur, secenek))

    def _iptal_mi(self):
        with self._kilit:
            return bool(self._aktif and self._aktif.get("iptal"))

    def ekle(self, kaynak: str, ayir: bool = True):
        if not os.path.isfile(kaynak):
            raise FileNotFoundError(kaynak)
        ad = os.path.splitext(os.path.basename(kaynak))[0]
        temel = f"{_kisa_ad(ad)}_{time.strftime('%Y%m%d_%H%M%S')}"
        sid, n = temel, 2
        while os.path.exists(self._klasor(sid)):
            sid, n = f"{temel}_{n}", n + 1
        klasor = self._klasor(sid)
        os.makedirs(os.path.join(klasor, "parcalar"))
        uzanti = os.path.splitext(kaynak)[1].lower()
        shutil.copy2(kaynak, os.path.join(klasor, "orijinal" + uzanti))
        b = {"id": sid, "ad": temiz_ad(ad), "kaynak": os.path.basename(kaynak), "orijinal": "orijinal" + uzanti,
             "eklenme": time.time(), "durum": "bekliyor", "ayir": bool(ayir), "parcalar": {}}
        with self._kilit:
            self._bilgi_yaz(sid, b)
        self._sirala(sid, "ayir")
        log.info("Sarki eklendi: %s (ayir=%s)", sid, ayir)
        return b

    def alistirma_yaz(self, a):
        """Uretilen alistirmayi sarki olarak kaydeder (varsa yeniler; puan gecmisi durur)."""
        sid = a["id"]
        klasor = self._klasor(sid)
        os.makedirs(os.path.join(klasor, "parcalar"), exist_ok=True)

        def yaz(ad, v):
            for deneme in range(20):         # ayni alistirma o an yukleniyorsa dosya kisa sure kilitli olabilir
                try:
                    return ses_yaz(os.path.join(klasor, "parcalar", ad), v, a["sr"])
                except (PermissionError, RuntimeError):
                    if deneme == 19:
                        raise
                    time.sleep(0.1)
        parcalar = {ad: os.path.relpath(yaz(ad, v), klasor) for ad, v in a["parcalar"].items()}
        with self._kilit:
            json_yaz(os.path.join(klasor, "nota.json"), a["belge"])
            self._bilgi_yaz(sid, {"id": sid, "ad": a["ad"], "tur": "alistirma", "eklenme": time.time(), "durum": "hazir",
                                  "ayir": False, "parcalar": parcalar, "sure": round(a["sure"], 2), "nota_durum": "hazir",
                                  "nota_motor": "alistirma", "nota_sayisi": len(a["belge"]["notalar"]), "bpm": a["belge"]["bpm"],
                                  "nota_surum": time.time()})
        return sid

    def tekrar_dene(self, sid, ayir: bool = None):
        alan = {"durum": "bekliyor", "hata": None}
        if ayir is not None:
            alan["ayir"] = bool(ayir)
        self._bilgi_guncelle(sid, **alan)
        self._sirala(sid, "ayir")

    def adlandir(self, sid, ad):
        ad = re.sub(r"\s+", " ", str(ad)).strip()[:120]
        if not ad:
            raise ValueError("Şarkı adı boş olamaz.")
        self._bilgi_guncelle(sid, ad=ad)
        return ad

    def _isleri_durdur(self, sid):
        """Kuyrukta bekleyen isleri gecersiz kilar, calisani oldurur. Donus: kuyruktan dusen isler."""
        with self._kilit:
            dusen = [tur for (s, tur) in self._gecerli if s == sid]
            for tur in dusen:
                self._gecerli.pop((sid, tur))
            if self._aktif and self._aktif["id"] == sid:
                self._aktif["iptal"] = True
                self._oldur(self._aktif.get("surec"))
            return dusen

    @staticmethod
    def _oldur(surec):
        if surec is not None:
            try:
                surec.kill()
            except Exception:
                pass

    def iptal(self, sid):
        dusen = self._isleri_durdur(sid)
        if "ayir" in dusen:                  # sirasi gelmeden iptal edildi
            self._bilgi_guncelle(sid, durum="iptal")
        if "nota" in dusen:
            self._bilgi_guncelle(sid, nota_durum="iptal")
        if "ton" in dusen:
            self._bilgi_guncelle(sid, ton_durum=None)

    def kapat(self):
        """Uygulama kapanirken: arkada ayirma / nota cikarma sureci kalmasin."""
        with self._kilit:
            self._gecerli.clear()
            if self._aktif:
                self._aktif["iptal"] = True
                self._oldur(self._aktif.get("surec"))

    def sil(self, sid):
        self._isleri_durdur(sid)
        for _ in range(50):
            with self._kilit:
                if not (self._aktif and self._aktif["id"] == sid):
                    break
            time.sleep(0.1)
        for _ in range(10):                  # Windows: dosya kisa sure kilitli olabilir
            shutil.rmtree(self._klasor(sid), ignore_errors=True)
            if not os.path.isdir(self._klasor(sid)):
                return
            time.sleep(0.1)
        raise OSError("Şarkı klasörü silinemedi, dosyalardan biri başka bir programda açık olabilir.")

    def oynatma_kaydet(self, sid, oynatma: dict):
        try:
            self._bilgi_guncelle(sid, oynatma=oynatma)
        except Exception:
            log.exception("Oynatma ayari kaydedilemedi")

    def parca_yollari(self, sid):
        b = self.bilgi(sid)
        return {ad: os.path.join(self._klasor(sid), yol) for ad, yol in b.get("parcalar", {}).items()}

    # ---------- notalar (tab) ----------
    def nota_al(self, sid):
        yol = os.path.join(self._klasor(sid), "nota.json")
        if not os.path.exists(yol):
            return None
        with self._kilit:
            return json_oku(yol)

    def nota_kaydet(self, sid, belge: dict):
        with self._kilit:
            json_yaz(os.path.join(self._klasor(sid), "nota.json"), belge)

    def nota_oto_al(self, sid):
        """Otomatik cikarilmis (duzenlenmemis) notalar: hizalama icin referans."""
        yol = os.path.join(self._klasor(sid), "nota_oto.json")
        if not os.path.exists(yol):
            return None
        return json_oku(yol)

    def nota_degistir(self, sid, belge: dict):
        """Tabi tumden degistirir (ice aktarma); onceki hali nota_onceki.json'a yedeklenir."""
        asil = os.path.join(self._klasor(sid), "nota.json")
        if os.path.exists(asil):
            shutil.copy2(asil, os.path.join(self._klasor(sid), "nota_onceki.json"))
        self.nota_kaydet(sid, belge)
        self._bilgi_guncelle(sid, nota_durum="hazir", nota_hata=None, nota_motor=belge.get("motor"),
                             nota_sayisi=len(belge.get("notalar", [])))

    def nota_cikar(self, sid, secenek: dict = None):
        self._bilgi_guncelle(sid, nota_durum="bekliyor", nota_hata=None)
        self._sirala(sid, "nota", secenek or {})

    def ton_bul(self, sid):
        """Tabi degistirmeden sarkinin tonunu ve akordunu arka planda bulur."""
        self._bilgi_guncelle(sid, ton_durum="bekliyor")
        self._sirala(sid, "ton")

    def nota_sifirla(self, sid):
        oto = os.path.join(self._klasor(sid), "nota_oto.json")
        if not os.path.exists(oto):
            return None
        shutil.copy2(oto, os.path.join(self._klasor(sid), "nota.json"))
        return self.nota_al(sid)

    # ---------- arka plan isci ----------
    def _isci(self):
        while True:
            no, sid, tur, secenek = self._is_kuyrugu.get()
            with self._kilit:
                if self._gecerli.get((sid, tur)) != no:
                    continue                 # iptal edildi ya da ayni is yeniden istendi
                self._gecerli.pop((sid, tur))
                self._aktif = {"id": sid, "tur": tur, "ilerleme": 0.0, "asama": "basliyor", "iptal": False}
            try:
                if not os.path.isdir(self._klasor(sid)):
                    continue
                if tur == "nota":
                    self._nota_isi(sid, secenek)
                    continue
                if tur == "ton":
                    self._ton_isi(sid)
                    continue
                b = self._bilgi_guncelle(sid, durum="ayriliyor", hata=None)
                if b.get("ayir", True):
                    self._ayir(sid, b)
                else:
                    self._ayirmadan(sid, b)
                if self.bilgi(sid).get("durum") == "hazir":
                    self.nota_cikar(sid)          # ayirma bitti: notalari da cikar
            except Exception as e:
                log.exception("Sarki islenemedi: %s", sid)
                if os.path.isdir(self._klasor(sid)):
                    if tur == "nota":
                        self._bilgi_guncelle(sid, nota_durum="hata", nota_hata=str(e))
                    elif tur == "ton":
                        self._bilgi_guncelle(sid, ton_durum="hata")
                    else:
                        self._bilgi_guncelle(sid, durum="hata", hata=str(e))
            finally:
                with self._kilit:
                    self._aktif = None

    def _ayirmadan(self, sid, b):
        """Ayirma olmadan: tum sarki tek parca. Yavaslatma/dongu yine calisir."""
        klasor = self._klasor(sid)
        with self._kilit:
            self._aktif["asama"] = "okunuyor"
        x, sr = ses_oku(os.path.join(klasor, b["orijinal"]), 44100)
        if self._iptal_mi():
            self._bilgi_guncelle(sid, durum="iptal")
            return
        yol = ses_yaz(os.path.join(klasor, "parcalar", "tamami"), x, sr)
        self._bilgi_guncelle(sid, durum="hazir", parcalar={"tamami": os.path.relpath(yol, klasor)},
                             sure=round(len(x) / sr, 2))

    def _surec(self, sid, komut, kayit_adi):
        """Alt sureci calistirir, JSON ilerleme satirlarini izler. Donus: (son_durum, cikis_kodu, iptal)"""
        ortam = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        bayrak = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        sonuc = {}
        with open(os.path.join(self._klasor(sid), kayit_adi), "w", encoding="utf-8") as kayit:
            surec = subprocess.Popen(komut, stdout=subprocess.PIPE, stderr=kayit, text=True,
                                     encoding="utf-8", errors="replace", env=ortam,
                                     creationflags=bayrak)
            with self._kilit:
                self._aktif["surec"] = surec
                if self._aktif["iptal"]:     # tam baslarken iptal edildi
                    self._oldur(surec)
            for satir in surec.stdout:
                kayit.write(satir)
                try:
                    m = json.loads(satir)
                except ValueError:
                    continue
                with self._kilit:
                    if "ilerleme" in m:
                        self._aktif["ilerleme"] = float(m["ilerleme"])
                    if "asama" in m:
                        self._aktif["asama"] = m["asama"]
                    if "uyari" in m:
                        self._aktif["uyari"] = m["uyari"]
                sonuc.update(m)
            kod = surec.wait()
        return sonuc, kod, self._iptal_mi()

    def _ayir(self, sid, b):
        klasor = self._klasor(sid)
        komut = [self.python, "-u", self.ayirici, os.path.join(klasor, b["orijinal"]),
                 os.path.join(klasor, "parcalar")]
        if self.test_modu:
            komut.append("--test")
        sonuc, kod, iptal = self._surec(sid, komut, "ayirma_kaydi.txt")
        if iptal:
            self._bilgi_guncelle(sid, durum="iptal")
        elif sonuc.get("bitti"):
            self._bilgi_guncelle(sid, durum="hazir", parcalar=sonuc["parcalar"],
                                 sure=sonuc.get("sure"), cihaz=sonuc.get("cihaz"),
                                 ayirma_suresi=sonuc.get("gecen"))
        else:
            self._bilgi_guncelle(sid, durum="hata",
                                 hata=sonuc.get("hata") or f"Ayırıcı beklenmedik şekilde kapandı (kod {kod}). Şarkı klasöründeki ayirma_kaydi.txt'ye bak.")

    def _nota_isi(self, sid, secenek):
        self._bilgi_guncelle(sid, nota_durum="cikariliyor", nota_hata=None)
        komut = [self.python, "-u", self.notaci, self._klasor(sid), json.dumps(secenek or {})]
        sonuc, kod, iptal = self._surec(sid, komut, "nota_kaydi.txt")
        if iptal:
            self._bilgi_guncelle(sid, nota_durum="iptal")
        elif sonuc.get("bitti"):
            self._bilgi_guncelle(sid, nota_durum="hazir", nota_motor=sonuc.get("motor"),
                                 nota_sayisi=sonuc.get("nota_sayisi"), bpm=sonuc.get("bpm"),
                                 nota_surum=time.time(), ton=sonuc.get("ton"), ton_durum="hazir")
            if self.nota_hazir:              # acik sarkinin puanlamasi ve tab sesi yeni notalari kullansin
                try:
                    self.nota_hazir(sid)
                except Exception:
                    log.exception("nota_hazir geri cagrisi")
        else:
            self._bilgi_guncelle(sid, nota_durum="hata",
                                 nota_hata=sonuc.get("hata") or f"Nota çıkarıcı beklenmedik şekilde kapandı (kod {kod}). Şarkı klasöründeki nota_kaydi.txt'ye bak.")

    def _ton_isi(self, sid):
        komut = [self.python, "-u", self.notaci, self._klasor(sid), json.dumps({"yalniz_ton": True})]
        sonuc, _, iptal = self._surec(sid, komut, "ton_kaydi.txt")
        if sonuc.get("bitti") and not iptal:
            self._bilgi_guncelle(sid, ton=sonuc.get("ton"), ton_durum="hazir")
        else:
            self._bilgi_guncelle(sid, ton_durum=None if iptal else "hata")
