"""Gunluk calisma plani: isinma, teknik, sarkinin zorlanilan yerleri ve bastan sona calma."""
import datetime

from . import alistirma

# Teknik adimi gune gore doner; seviyeye uymayanlar atlanir
_DONUS = [("gam", {"gam": "penta_minor", "kok": 9, "kutu": 1}), ("akor", {"gecis": "em_c_g_d"}), ("power", {}), ("atlama", {}),
          ("gam", {"gam": "penta_minor", "kok": 4, "kutu": 1}), ("legato", {}), ("akor", {"gecis": "g_d_am_c"}), ("tek_tel", {}),
          ("gam", {"gam": "minor", "kok": 9, "kutu": 1}), ("oktav", {}), ("bend", {}), ("punk", {})]
_ISINMA = [("kromatik", {"poz": 1}), ("acik_tel", {}), ("kromatik", {"poz": 5})]


def olcu_no(t, vuruslar, olcu, olcu_bas):
    """Saniye -> olcu sirasi (0 tabanli)."""
    import bisect
    return (bisect.bisect_left(vuruslar, t + 0.02) - 1 - olcu_bas) // olcu


def olcu_araligi(m, adet, vuruslar, olcu, olcu_bas):
    n = len(vuruslar) - 1
    a = vuruslar[min(n, max(0, olcu_bas + m * olcu))]
    b = vuruslar[min(n, max(0, olcu_bas + (m + adet) * olcu))]
    return max(0.0, a - 0.05), b


def zor_yerler(olculer, belge, adet=2):
    """olculer: {"12": {"d": deneme, "h": hata}}. Donus: [(olcu, 2 olculuk hata orani)] en zordan kolaya."""
    aday = []
    for k in olculer:
        m = int(k)
        d = sum(olculer.get(str(m + i), {}).get("d", 0) for i in (0, 1))
        h = sum(olculer.get(str(m + i), {}).get("h", 0) for i in (0, 1))
        if d >= 3 and h / d >= 0.2:
            aday.append(((h + 0.5) / (d + 2), m, h / d))
    aday.sort(reverse=True)
    secilen = []
    for _, m, oran in aday:
        if all(abs(m - x) >= 2 for x, _ in secilen):
            secilen.append((m, oran))
        if len(secilen) >= adet:
            break
    return secilen


def _ilk_bolumler(belge, adet):
    """Puan gecmisi yoksa: notali ilk bolumler (4'er olcu)."""
    v, olcu, bas = belge["vuruslar"], belge.get("olcu", 4), belge.get("olcu_bas", 0)
    notalar = belge.get("notalar") or []
    if not notalar or len(v) < olcu * 3:
        return []
    ilk = max(0, olcu_no(notalar[0]["t"], v, olcu, bas))
    son = (len(v) - 1 - bas) // olcu
    return [m for m in (ilk, ilk + 4) if m + 4 <= son][:adet]


def olustur(gun: datetime.date, dakika, seviye, sarki, alistirma_bpm):
    """sarki: {"id", "ad", "belge", "olculer", "en_iyi_hiz"} ya da None.
    alistirma_bpm(kimlik, varsayilan) -> bu alistirmada bugun baslanacak tempo.
    Donus: {"gun", "dakika", "seviye", "adimlar": [...], "bitti": []}"""
    sira = gun.toordinal()
    toplam = int(dakika) * 60
    katalog = {k["id"]: k for k in alistirma.KATALOG}

    def adim_alistirma(id_, ayar, sn, on_ek):
        k = katalog[id_]
        a = {**k["ayar"], **ayar}
        bpm = alistirma_bpm(alistirma.kimlik(id_, a), k["bpm"])
        return {"tur": "alistirma", "baslik": on_ek, "ad": alistirma.ad_uret(id_, a), "sn": int(sn), "aciklama": k["aciklama"],
                "alistirma": {"id": id_, "ayar": a, "bpm": bpm, "hedef": max(k["hedef"], bpm)}}

    isinma = _ISINMA[sira % len(_ISINMA)]
    teknikler = [t for t in _DONUS if katalog[t[0]]["seviye"] <= seviye]
    teknik = teknikler[sira % len(teknikler)]
    adimlar = [adim_alistirma(*isinma, toplam * 0.14, "Isınma")]
    belge = (sarki or {}).get("belge")
    if not belge or not belge.get("notalar") or len(belge.get("vuruslar") or []) < 8:
        ikinci = teknikler[(sira + 1) % len(teknikler)]
        ucuncu = teknikler[(sira + 2) % len(teknikler)]
        adimlar += [adim_alistirma(*teknik, toplam * 0.30, "Teknik"), adim_alistirma(*ikinci, toplam * 0.28, "Teknik"),
                    adim_alistirma(*ucuncu, toplam * 0.28, "Teknik")]
    else:
        adimlar.append(adim_alistirma(*teknik, toplam * 0.22, "Teknik"))
        v, olcu, bas = belge["vuruslar"], belge.get("olcu", 4), belge.get("olcu_bas", 0)
        adet = 1 if dakika <= 10 else 2 if dakika <= 20 else 3
        zor = zor_yerler(sarki.get("olculer") or {}, belge, adet)
        yerler = [(m, 2, f"Son çalışmalarda buradaki hata oranın %{round(100 * oran)}.", 0.6 if oran > 0.5 else 0.7) for m, oran in zor]
        if not yerler:
            yerler = [(m, 4, "Bu şarkıda henüz puan geçmişin yok: baştan başlayıp bölüm bölüm ilerle.", 0.6) for m in _ilk_bolumler(belge, adet)]
        for m, n, neden, hiz in yerler:
            a, b = olcu_araligi(m, n, v, olcu, bas)
            adimlar.append({"tur": "dongu", "baslik": "Zor yer" if zor else "Bölüm", "sid": sarki["id"],
                            "ad": f"{sarki['ad']}: ölçü {m + 1}-{m + n}", "a": round(a, 3), "b": round(b, 3), "hiz": hiz,
                            "sn": int(toplam * 0.38 / len(yerler)), "aciklama": neden + " Bir turu %90 çalınca hız kendiliğinden artar."})
        kalan = toplam - sum(x["sn"] for x in adimlar)
        adimlar.append({"tur": "sarki", "baslik": "Şarkı", "sid": sarki["id"], "ad": sarki["ad"] + " (baştan sona)",
                        "hiz": sarki.get("en_iyi_hiz") or 0.75, "sn": int(kalan),
                        "aciklama": "Durmadan çal, hataları umursama. Şarkıdaki gitar kapalı, onun yerine sen varsın."})
    for x in adimlar:
        x["sn"] = max(60, int(round(x["sn"] / 15.0) * 15))
    return {"gun": gun.isoformat(), "dakika": int(dakika), "seviye": int(seviye), "adimlar": adimlar, "bitti": []}
