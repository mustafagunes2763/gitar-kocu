"""Alistirma uretici: gam, akor gecisi, penalama, legato... Her alistirma tablari ve esligiyle
(davul, bas, ornek gitar) kucuk bir "sarki" olarak uretilir; boylece Cal ekranindaki her sey
(puanlama, bekleme, yavaslatma, otomatik hizlanma) alistirmada da calisir."""
import numpy as np

from . import dersler
from .notalar import NOTA_EN, NOTA_TR
from .tabses import tab_sesi

TELLER = [40, 45, 50, 55, 59, 64]            # kalin -> ince
SR = 44100

GAMLAR = {
    "penta_minor": ("Minör pentatonik", [0, 3, 5, 7, 10]),
    "penta_major": ("Majör pentatonik", [0, 2, 4, 7, 9]),
    "blues": ("Blues", [0, 3, 5, 6, 7, 10]),
    "minor": ("Doğal minör", [0, 2, 3, 5, 7, 8, 10]),
    "major": ("Majör", [0, 2, 4, 5, 7, 9, 11]),
}
RITIMLER = {"8": ("Sekizlik (vuruşta 2 nota)", 0.5), "12": ("Üçleme (vuruşta 3 nota)", 1 / 3), "16": ("On altılık (vuruşta 4 nota)", 0.25)}

# (tel, perde) - tel 1 = en ince
AKORLAR = {
    "Em": [(6, 0), (5, 2), (4, 2), (3, 0), (2, 0), (1, 0)], "G": [(6, 3), (5, 2), (4, 0), (3, 0), (2, 0), (1, 3)],
    "D": [(4, 0), (3, 2), (2, 3), (1, 2)], "C": [(5, 3), (4, 2), (3, 0), (2, 1), (1, 0)],
    "Am": [(5, 0), (4, 2), (3, 2), (2, 1), (1, 0)], "A": [(5, 0), (4, 2), (3, 2), (2, 2), (1, 0)],
    "E": [(6, 0), (5, 2), (4, 2), (3, 1), (2, 0), (1, 0)], "Dm": [(4, 0), (3, 2), (2, 3), (1, 1)],
}
GECISLER = {"em_g": ["Em", "G"], "em_c_g_d": ["Em", "C", "G", "D"], "am_e_dm": ["Am", "E", "Dm", "Am"], "g_d_am_c": ["G", "D", "Am", "C"]}
GECIS_AD = {k: " – ".join(v) for k, v in GECISLER.items()}

# Hazir liste. ayar: arayuzde degistirilebilen secenekler ve varsayilanlari
KATALOG = [
    {"id": "acik_tel", "ad": "Açık telde penalama", "kategori": "Isınma", "seviye": 1, "bpm": 60, "hedef": 100, "ayar": {"ritim": "8"},
     "aciklama": "Her telde sırayla aşağı-yukarı pena. Sol el boşta: yalnızca sağ elin düzenine bak."},
    {"id": "kromatik", "ad": "Kromatik 1-2-3-4", "kategori": "Isınma", "seviye": 1, "bpm": 60, "hedef": 110, "ayar": {"poz": 1, "ritim": "8"},
     "aciklama": "Her parmak bir perde, kalın telden inceye ve geri. Parmakları telden fazla kaldırma."},
    {"id": "gam", "ad": "Gam çalışması", "kategori": "Gam", "seviye": 1, "bpm": 60, "hedef": 120,
     "ayar": {"gam": "penta_minor", "kok": 9, "kutu": 1, "ritim": "8"},
     "aciklama": "Seçtiğin gamı bir pozisyonda çıkıp inersin. Başlangıç için La minör pentatonik, 1. kutu."},
    {"id": "akor", "ad": "Akor geçişi", "kategori": "Akor", "seviye": 1, "bpm": 50, "hedef": 90, "ayar": {"gecis": "em_g"},
     "aciklama": "Her ölçüde bir akor. Son vuruş boş: elini o sırada sonraki akora taşı."},
    {"id": "power", "ad": "Power akor ve palm mute", "kategori": "Akor", "seviye": 1, "bpm": 70, "hedef": 140, "ayar": {"ritim": "8"},
     "aciklama": "İki telli power akorlar. M yazan yerde sağ elinin yanını köprüye hafifçe daya."},
    {"id": "tek_tel", "ad": "Tek telde hız", "kategori": "Teknik", "seviye": 2, "bpm": 60, "hedef": 130, "ayar": {"ritim": "16"},
     "aciklama": "Aynı telde sürekli aşağı-yukarı pena. Bilek gevşek, hareket küçük."},
    {"id": "atlama", "ad": "Tel atlama", "kategori": "Teknik", "seviye": 2, "bpm": 55, "hedef": 110, "ayar": {"ritim": "8"},
     "aciklama": "Penayı aradaki teli atlayarak taşı. Yanlış tele değmemeye bak."},
    {"id": "legato", "ad": "Çekiç ve çekme", "kategori": "Teknik", "seviye": 2, "bpm": 55, "hedef": 110, "ayar": {"kok": 9},
     "aciklama": "H: parmağını perdeye vurarak, P: parmağını çekerek ses çıkar. Pena yalnızca ilk notada."},
    {"id": "oktav", "ad": "Oktavlar", "kategori": "Riff", "seviye": 2, "bpm": 60, "hedef": 130, "ayar": {},
     "aciklama": "Aradaki teli işaret parmağınla sustur. Punk ve alternatif rock melodilerinin temeli."},
    {"id": "bend", "ad": "Bend: doğru tona it", "kategori": "Teknik", "seviye": 3, "bpm": 50, "hedef": 80, "ayar": {},
     "aciklama": "Önce hedef notayı duy, sonra teli iterek aynı sese ulaş. Üç parmakla it."},
    {"id": "punk", "ad": "Hızlı power akor riffi", "kategori": "Riff", "seviye": 3, "bpm": 90, "hedef": 180, "ayar": {},
     "aciklama": "Hep aşağı pena, sekizlik. Kol değil bilek çalışsın; yorulunca dur."},
]
_KATALOG = {k["id"]: k for k in KATALOG}
# Ders programinin alistirmalari: listede ve gunluk planda gorunmez, Ders ekranindan acilir
_KATALOG.update({"ders_" + k: {"id": "ders_" + k, "ad": x["ad"], "bpm": x["bpm"], "hedef": x["bpm"] + 40, "ayar": {}} for k, x in dersler.ALISTIRMALAR.items()})


def _acik(tel):
    return TELLER[6 - tel]


def _gam_yerlesimi(gam, kok, kutu):
    """Gamin bir pozisyondaki notalari, pesten tize: [(tel, perde)]"""
    adim = GAMLAR[gam][1]
    siniflar = [(kok + a) % 12 for a in adim]
    n = len(adim)
    kutu = (int(kutu) - 1) % n
    perde0 = (siniflar[kutu] - TELLER[0]) % 12              # kutunun 6. teldeki ilk perdesi
    if n == 5:                                              # pentatonik: tel basina 2 nota
        if perde0 > 12:
            perde0 -= 12
        sonuc, m = [], TELLER[0] + perde0
        for tel in range(6, 0, -1):
            for _ in range(2):
                sonuc.append((tel, m - _acik(tel)))
                m += 1
                while m % 12 not in siniflar:
                    m += 1
        if min(p for _, p in sonuc) < 0:                    # ince tellerde nut'un gerisine dustu: oktav yukari
            sonuc = [(t, p + 12) for t, p in sonuc]
        return sonuc
    if perde0 < 1:                                          # 7 ve 6 sesli gamlar: 5 perdelik pozisyon
        perde0 += 12
    sonuc, son = [], -1
    for tel in range(6, 0, -1):
        for p in range(perde0 - 1, perde0 + 4):
            m = _acik(tel) + p
            if m % 12 in siniflar and m > son and (tel != 6 or p >= perde0):
                sonuc.append((tel, p))
                son = m
    return sonuc


def _sirala(yerler, adim, olcu_sayisi, tk=None):
    """Yerleri sirayla (bitince bastan) esit araliklarla diz."""
    toplam = int(round(olcu_sayisi * 4 / adim))
    return [(i * adim, adim, [yerler[i % len(yerler)]], tk(i % len(yerler)) if tk else None) for i in range(toplam)]


def _tam_tur(n, adim, en_az=4, en_cok=12):
    """n notalik kalibin olcu cizgisinde bittigi en kucuk olcu sayisi (makul sinirlarda)."""
    for olcu in range(en_az, en_cok + 1):
        if round(olcu * 4 / adim) % n == 0:
            return olcu
    return 8


def _uret(id_, a):
    """Donus: (olaylar [(vurus, sure, [(tel, perde)], tk)], olcu_sayisi, bas kokleri [olcu basina midi])"""
    adim = RITIMLER.get(str(a.get("ritim")), RITIMLER["8"])[1]
    if id_.startswith("ders_"):
        olculer = dersler.ALISTIRMALAR[id_[5:]]["olculer"]
        olculer = olculer * max(1, 8 // len(olculer))        # kisa kalip birkac kez doner
        o, bas = [], []
        for i, olcu in enumerate(olculer):
            v = i * 4.0
            for yerler, sekizlik, tk in olcu:
                o.append((v, sekizlik * 0.5, yerler, tk))
                v += sekizlik * 0.5
            bas.append(min(_acik(t) + p for t, p in olcu[0][0]))
        return o, len(olculer), bas
    if id_ == "acik_tel":
        o = []
        for i, tel in enumerate((6, 5, 4, 3, 2, 1, 2, 4)):
            o += [(i * 4 + v, d, y, t) for v, d, y, t in _sirala([(tel, 0)], adim, 1)]
        return o, 8, [40] * 8
    if id_ == "kromatik":
        p = max(1, min(9, int(a.get("poz", 1))))
        yer = [(tel, p + k) for tel in range(6, 0, -1) for k in range(4)] + [(tel, p + k) for tel in range(1, 7) for k in (3, 2, 1, 0)]
        olcu = max(4, min(12, int(np.ceil(len(yer) * adim / 4))))
        return _sirala(yer, adim, olcu), olcu, [40] * olcu
    if id_ == "gam":
        yer = _gam_yerlesimi(a.get("gam", "penta_minor") if a.get("gam") in GAMLAR else "penta_minor", int(a.get("kok", 9)) % 12, a.get("kutu", 1))
        yer = yer + yer[-2:0:-1]                            # cik, in
        olcu = _tam_tur(len(yer), adim)
        kok = 40 + (int(a.get("kok", 9)) - 40) % 12
        return _sirala(yer, adim, olcu), olcu, [kok] * olcu
    if id_ == "akor":
        akorlar = GECISLER.get(a.get("gecis"), GECISLER["em_g"])
        o, bas = [], []
        for i in range(8):
            y = AKORLAR[akorlar[i % len(akorlar)]]
            o += [(i * 4 + v, 0.9, y, None) for v in (0, 1, 2)]
            bas.append(_acik(y[0][0]) + y[0][1])
        return o, 8, bas
    if id_ == "power":
        o, bas = [], []
        for i, (tel, p) in enumerate([(6, 0), (6, 0), (6, 3), (6, 5), (6, 0), (6, 0), (5, 2), (5, 5)]):
            y = [(tel, p), (tel - 1, p + 2)]
            for k in range(int(4 / adim)):
                vurgu = abs(k * adim - round(k * adim)) < 1e-6 and int(round(k * adim)) in (0, 3)
                o.append((i * 4 + k * adim, adim, y if vurgu else y[:1], None if vurgu else {"m": 1}))
            bas.append(_acik(tel) + p)
        return o, 8, bas
    if id_ == "tek_tel":
        yer = [(5, 5)] * 8 + [(5, 7)] * 8 + [(5, 8)] * 8 + [(5, 7)] * 8
        return _sirala(yer, adim, 8), 8, [45] * 8
    if id_ == "atlama":
        yer = [(6, 5), (4, 7), (5, 5), (3, 7), (4, 5), (2, 8), (3, 5), (1, 8), (3, 7), (1, 5), (4, 7), (2, 5), (5, 7), (3, 5), (6, 8), (4, 5)]
        return _sirala(yer, adim, 8), 8, [45] * 8
    if id_ == "legato":
        kutu = _gam_yerlesimi("penta_minor", int(a.get("kok", 9)) % 12, 1)
        o, v = [], 0.0
        teller = [kutu[i:i + 2] for i in range(0, 12, 2)]
        for i, (alt, ust) in enumerate((teller + teller[-2::-1] + teller[1:6])[:16]):
            for k, (y, tk) in enumerate(((alt, None), (ust, {"h": 1}), (alt, {"p": 1}), (ust, {"h": 1}))):
                o.append((v + k * 0.5, 0.5, [y], tk))
            v += 2
        return o, 8, [40 + (int(a.get("kok", 9)) - 40) % 12] * 8
    if id_ == "oktav":
        o, bas = [], []
        for i, (tel, p) in enumerate([(5, 7), (5, 10), (5, 5), (5, 3), (5, 7), (5, 10), (5, 12), (5, 5)]):
            o += [(i * 4 + k * 0.5, 0.5, [(tel, p), (tel - 2, p + 2)], None) for k in range(8)]
            bas.append(_acik(tel) + p - 12)
        return o, 8, [max(28, b) for b in bas]
    if id_ == "bend":
        o = []
        for i in range(8):
            tel, p = ((3, 7), (2, 8), (3, 7), (2, 5))[i % 4]
            hedef = (tel, p + 2)
            o += [(i * 4, 0.9, [hedef], None), (i * 4 + 1, 1.8, [(tel, p)], {"b": 2.0}), (i * 4 + 3, 0.9, [(tel, p)], None)]
        return o, 8, [45] * 8
    if id_ == "punk":
        o, bas = [], []
        for i, (tel, p) in enumerate([(6, 5), (6, 8), (6, 3), (6, 7), (6, 5), (6, 8), (5, 5), (5, 7)]):
            y = [(tel, p), (tel - 1, p + 2), (tel - 2, p + 2)]
            o += [(i * 4 + k * 0.5, 0.5, y, None) for k in range(8)]
            bas.append(_acik(tel) + p)
        return o, 8, bas
    raise ValueError("Bilinmeyen alıştırma.")


# ------------------------------------------------------------------ eslik
def _davul(bpm, olcu_sayisi, uzunluk):
    x = np.zeros(uzunluk, np.float32)
    r = np.random.default_rng(5)
    v = 60.0 / bpm

    def ekle(t, d):
        b = int(t * SR)
        m = min(len(d), uzunluk - b)
        if m > 0:
            x[b:b + m] += d[:m]
    t = np.arange(int(0.22 * SR)) / SR
    kick = np.sin(2 * np.pi * (48 * t + 3.2 * (1 - np.exp(-t * 32)))) * np.exp(-t * 16) * 0.75
    trampet = (r.normal(0, 0.45, len(t)) * np.exp(-t * 24) + np.sin(2 * np.pi * 185 * t) * np.exp(-t * 26) * 0.35)
    h = np.diff(r.normal(0, 1, int(0.05 * SR)), prepend=0)
    zil = h * np.exp(-np.arange(len(h)) / SR * 85) * 0.10
    s = np.arange(int(0.03 * SR)) / SR
    cubuk = np.sin(2 * np.pi * 1500 * s) * np.exp(-s * 140) * 0.55
    for k in range(4):                                       # ilk olcu: 1-2-3-4 sayim
        ekle(k * v, cubuk * (1.0 if k == 0 else 0.7))
    for o in range(1, olcu_sayisi + 1):
        for k in range(8):
            ekle((o * 4 + k * 0.5) * v, zil * (1.3 if k % 2 == 0 else 0.8))
        for k in (0, 2):
            ekle((o * 4 + k) * v, kick)
        for k in (1, 3):
            ekle((o * 4 + k) * v, trampet * 0.8)
    x = np.tanh(x * 0.8)
    return np.stack([x, x], 1)


def ad_uret(id_, a):
    k = _KATALOG[id_]
    ad = k["ad"]
    if id_ == "gam":
        gam = a.get("gam") if a.get("gam") in GAMLAR else "penta_minor"
        ad = f"{NOTA_TR[int(a.get('kok', 9)) % 12]} {GAMLAR[gam][0].lower()} ({NOTA_EN[int(a.get('kok', 9)) % 12]}), {a.get('kutu', 1)}. pozisyon"
    elif id_ == "akor":
        ad = "Akor geçişi: " + GECIS_AD.get(a.get("gecis"), GECIS_AD["em_g"])
    elif id_ == "kromatik" and int(a.get("poz", 1)) != 1:
        ad += f", {a['poz']}. perde"
    elif id_ == "legato":
        ad += f" ({NOTA_EN[int(a.get('kok', 9)) % 12]})"
    return ad


def kimlik(id_, a):
    """Ayni alistirma (tempo haric) hep ayni klasore yazilir: puan gecmisi birikir."""
    k = _KATALOG[id_]
    return "alistirma_" + "_".join([id_] + [f"{str(a.get(q, v))}" for q, v in sorted(k["ayar"].items())]).replace(" ", "")


def olustur(id_, ayar, bpm):
    """Donus: {"id", "ad", "belge", "parcalar" {ad: (N,2)}, "sr", "dongu": (a, b), "sure"}"""
    if id_ not in _KATALOG:
        raise ValueError("Bilinmeyen alıştırma.")
    a = {**_KATALOG[id_]["ayar"], **{k: v for k, v in (ayar or {}).items() if k in _KATALOG[id_]["ayar"] and v is not None}}
    bpm = float(min(260, max(30, bpm)))
    olaylar, olcu, bas_kok = _uret(id_, a)
    v = 60.0 / bpm
    notalar, no = [], 1
    for vurus, sure, yerler, tk in sorted(olaylar, key=lambda o: o[0]):
        for tel, perde in yerler:
            n = {"id": no, "t": round((4 + vurus) * v, 4), "sure": round(max(0.04, sure * v - 0.015), 4), "midi": _acik(tel) + perde,
                 "tel": tel, "perde": perde, "guven": 1.0, "kaynak": "alistirma", "sabit": True}
            if tk:
                n["tk"] = dict(tk)
            notalar.append(n)
            no += 1
    son = (olcu + 1) * 4 * v
    uzunluk = int((son + 0.4) * SR)
    bas_nota = []
    for i, m in enumerate(bas_kok):
        while m > 45:
            m -= 12
        bas_nota += [{"t": ((i + 1) * 4 + k) * v, "sure": v * 0.85, "midi": m} for k in range(4)]
    parcalar = {"drums": _davul(bpm, olcu, uzunluk), "bass": tab_sesi(bas_nota, SR, uzunluk) * 1.1,
                "guitar": tab_sesi(notalar, SR, uzunluk) * 0.9}
    belge = {"surum": 1, "akort": "standart", "teller": list(TELLER), "bpm": bpm, "motor": "alistirma", "kaynak": "alistirma",
             "vuruslar": [round(k * v, 4) for k in range((olcu + 1) * 4 + 2)], "olcu": 4, "olcu_bas": 4, "uyarilar": [],
             "sure": round(uzunluk / SR, 3), "notalar": notalar}
    return {"id": kimlik(id_, a), "ad": ad_uret(id_, a), "belge": belge, "parcalar": parcalar, "sr": SR, "ayar": a,
            "dongu": (round(4 * v, 4), round(son, 4)), "sure": uzunluk / SR}


def secenekler():
    """Arayuzdeki listeler."""
    return {"katalog": KATALOG, "gamlar": {k: v[0] for k, v in GAMLAR.items()}, "ritimler": {k: v[0] for k, v in RITIMLER.items()},
            "gecisler": GECIS_AD, "kokler": [f"{NOTA_TR[i]} ({NOTA_EN[i]})" for i in range(12)],
            "kutu_sayisi": {k: len(v[1]) for k, v in GAMLAR.items()}}
