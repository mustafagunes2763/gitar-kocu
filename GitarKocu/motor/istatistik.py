"""Calisma istatistikleri: gunluk sure ve sarki basina puan gecmisi.

  istatistik.json            {"gunler": {"2026-11-13": saniye, ...}}
  sarkilar/<id>/olculer.json {"olcu": {"d": deneme, "h": hata}}  (eskiler giderek unutulur)
  sarkilar/<id>/gecmis.json  [{"zaman", "yuzde", "toplam", "isabet", "sayac", "mod", "zorluk",
                               "hiz", "a", "b", "kapsam", "en_seri"}, ...]
"""
import datetime
import logging
import os
import threading
import time

from .dosya import json_oku, json_yaz

log = logging.getLogger("gitarkocu")
TAM_SARKI_KAPSAM = 0.8      # notalarin en az bu kadari calindiysa "tum sarki" denemesi
GECMIS_SINIR = 600


def _bugun():
    return datetime.date.today().isoformat()


class Istatistik:
    def __init__(self, kok_klasor):
        self.dosya = os.path.join(kok_klasor, "istatistik.json")
        self.sarkilar = os.path.join(kok_klasor, "sarkilar")
        self._kilit = threading.RLock()
        self._gecmis = {}          # sid -> liste (onbellek)
        self._son_yazma = time.monotonic()
        self._kirli = False
        self.planlar = {}          # gun -> [biten adim, toplam adim]
        try:
            veri = json_oku(self.dosya)
            self.gunler = dict(veri.get("gunler", {}))
            self.planlar = dict(veri.get("planlar", {}))
        except FileNotFoundError:
            self.gunler = {}
        except Exception:
            log.exception("istatistik.json okunamadi")
            self.gunler = {}

    # ---------- calisma suresi ----------
    def sure_ekle(self, saniye):
        if saniye <= 0:
            return
        with self._kilit:
            g = _bugun()
            self.gunler[g] = self.gunler.get(g, 0.0) + float(saniye)
            self._kirli = True
            if time.monotonic() - self._son_yazma > 30:
                self.kaydet()

    def kaydet(self):
        with self._kilit:
            if not self._kirli:
                return
            try:
                json_yaz(self.dosya, {"gunler": {k: round(v, 1) for k, v in self.gunler.items()},
                                       "planlar": self.planlar}, girinti=1)
                self._kirli = False
            except Exception:
                log.exception("istatistik.json yazilamadi")
            self._son_yazma = time.monotonic()

    def gun_serisi(self):
        """Bugune (ya da dune) kadar arka arkaya en az 1 dakika calisilan gun sayisi."""
        gun = datetime.date.today()
        if self.gunler.get(gun.isoformat(), 0) < 60:
            gun -= datetime.timedelta(days=1)
        n = 0
        while self.gunler.get(gun.isoformat(), 0) >= 60:
            n += 1
            gun -= datetime.timedelta(days=1)
        return n

    # ---------- puan gecmisi ----------
    def _gecmis_yolu(self, sid):
        return os.path.join(self.sarkilar, sid, "gecmis.json")

    def gecmis(self, sid):
        with self._kilit:
            if sid not in self._gecmis:
                try:
                    self._gecmis[sid] = list(json_oku(self._gecmis_yolu(sid)))
                except FileNotFoundError:
                    self._gecmis[sid] = []
                except Exception:
                    log.exception("gecmis.json okunamadi: %s", sid)
                    self._gecmis[sid] = []
            return self._gecmis[sid]

    def tur_kaydet(self, sid, ozet):
        """ozet: Hakem'in tur ozeti. Donus: kaydedilen girdi (ya da None)."""
        if not sid or not os.path.isdir(os.path.join(self.sarkilar, sid)):
            return None
        girdi = {k: ozet[k] for k in ("yuzde", "toplam", "isabet", "sayac", "mod", "zorluk", "hiz", "a", "b", "en_seri")}
        if ozet.get("bpm"):
            girdi["bpm"] = ozet["bpm"]
        girdi["zaman"] = time.time()
        girdi["kapsam"] = round(ozet["toplam"] / max(1, ozet.get("grup_sayisi", 0)), 3)
        with self._kilit:
            liste = self.gecmis(sid)
            liste.append(girdi)
            del liste[:-GECMIS_SINIR]
            try:
                json_yaz(self._gecmis_yolu(sid), liste)
            except Exception:
                log.exception("gecmis.json yazilamadi: %s", sid)
        return girdi

    def plan_kaydet(self, gun, biten, toplam):
        with self._kilit:
            self.planlar[gun] = [int(biten), int(toplam)]
            self._kirli = True
            self.kaydet()

    # ---------- olcu bazinda zorluk ----------
    def _olcu_yolu(self, sid):
        return os.path.join(self.sarkilar, sid, "olculer.json")

    def olculer(self, sid):
        try:
            with self._kilit:
                return dict(json_oku(self._olcu_yolu(sid)))
        except FileNotFoundError:
            return {}
        except Exception:
            log.exception("olculer.json okunamadi: %s", sid)
            return {}

    def olcu_kaydet(self, sid, yeni):
        """yeni: {olcu: (deneme, hata)}. Eski sonuclar her turda %40 soner: duzelen yer listeden duser."""
        if not yeni or not os.path.isdir(os.path.join(self.sarkilar, sid)):
            return
        with self._kilit:
            o = self.olculer(sid)
            for m, (d, h) in yeni.items():
                e = o.get(str(m), {"d": 0, "h": 0})
                o[str(m)] = {"d": round(e["d"] * 0.6 + d, 2), "h": round(e["h"] * 0.6 + h, 2)}
            json_yaz(self._olcu_yolu(sid), o)

    def olcu_unut(self, sid):
        """Tab degisti: olcu numaralari artik baska yerleri gosteriyor olabilir."""
        with self._kilit:
            try:
                os.remove(self._olcu_yolu(sid))
            except FileNotFoundError:
                pass

    def unut(self, sid):
        with self._kilit:
            self._gecmis.pop(sid, None)

    @staticmethod
    def _en_iyiler(liste):
        akis = [g for g in liste if g.get("mod") == "akis"]
        tam = [g["yuzde"] for g in akis if g.get("kapsam", 0) >= TAM_SARKI_KAPSAM]
        tam_hiz = [g["yuzde"] for g in akis if g.get("kapsam", 0) >= TAM_SARKI_KAPSAM and g.get("hiz", 1) >= 0.995]
        bolum = [g["yuzde"] for g in akis if g.get("kapsam", 0) < TAM_SARKI_KAPSAM]
        return {"tam": max(tam) if tam else None, "tam_gercek_hiz": max(tam_hiz) if tam_hiz else None,
                "bolum": max(bolum) if bolum else None}

    def en_iyi(self, sid):
        return self._en_iyiler(self.gecmis(sid)) if sid else None

    def basarilan(self, sid, esik=90):
        """Bu yuzdeyi gectigi en yuksek (hiz, bpm). Yoksa (None, None)."""
        iyi = [g for g in self.gecmis(sid) if g.get("mod") == "akis" and g["yuzde"] >= esik]
        return (max((g.get("hiz", 1.0) for g in iyi), default=None), max((g["bpm"] for g in iyi if g.get("bpm")), default=None))

    def ozet(self, sarki_listesi):
        """Ilerleme sekmesi icin. sarki_listesi: [{"id","ad"}]"""
        with self._kilit:
            bugun = datetime.date.today()
            gunler = []
            for i in range(13, -1, -1):
                g = bugun - datetime.timedelta(days=i)
                gunler.append({"gun": g.isoformat(), "sn": round(self.gunler.get(g.isoformat(), 0))})
            sarkilar = []
            for s in sarki_listesi:
                liste = self.gecmis(s["id"])
                if not liste:
                    continue
                sarkilar.append({
                    "id": s["id"], "ad": s["ad"], "tur": s.get("tur"), "en_iyi_bpm": self.basarilan(s["id"])[1], "deneme": len(liste), "son_zaman": liste[-1]["zaman"],
                    **self._en_iyiler(liste),
                    "son": [{"yuzde": g["yuzde"], "mod": g.get("mod"), "hiz": g.get("hiz"),
                             "tam": g.get("kapsam", 0) >= TAM_SARKI_KAPSAM, "zaman": g["zaman"]} for g in liste[-24:]]})
            sarkilar.sort(key=lambda s: -s["son_zaman"])
            return {"bugun_sn": round(self.gunler.get(bugun.isoformat(), 0)),
                    "hafta_sn": sum(g["sn"] for g in gunler[-7:]),
                    "toplam_sn": round(sum(self.gunler.values())),
                    "seri": self.gun_serisi(), "plan_gun": sum(1 for b, t in self.planlar.values() if t and b >= t), "gunler": gunler, "sarkilar": sarkilar}
