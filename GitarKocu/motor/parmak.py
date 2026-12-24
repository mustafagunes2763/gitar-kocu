"""Tel / perde secimi: her nota gitarda birden cok yerde calinabilir.

Notalar es zamanli gruplara (akor) ayrilir, her grup icin calinabilir tum
yerlesimler cikarilir, sonra Viterbi ile el hareketini en aza indiren dizi secilir.
"""
import itertools

import numpy as np

GRUP_SN = 0.035        # bu kadar yakin baslayan notalar ayni anda calinir (akor)
MAX_ADAY = 24


def _secenekler(midi, teller, max_perde):
    """Bir notanin calinabildigi (tel_indeksi, perde) listesi. tel_indeksi 0 = en kalin tel."""
    return [(i, midi - acik) for i, acik in enumerate(teller) if 0 <= midi - acik <= max_perde]


def _yerlesim_maliyeti(yer):
    """yer: [(tel_i, perde)]. Kucuk = rahat."""
    basili = [p for _, p in yer if p > 0]
    teller = sorted(t for t, _ in yer)
    maliyet = 0.0
    if basili:
        acilim = max(basili) - min(basili)
        maliyet += 0.9 * acilim + 0.07 * (sum(basili) / len(basili))
        if min(basili) > 12:
            maliyet += 0.5
    # Akorda atlanan teller (susturmak zor)
    maliyet += 0.6 * sum(b - a - 1 for a, b in zip(teller, teller[1:]))
    return maliyet


def _grup_adaylari(notalar, teller, max_perde):
    """Bir akorun calinabilir yerlesimleri. Donus: (adaylar, atilan_notalar)
    aday = (maliyet, [(tel_i, perde) her nota icin], el_pozisyonu | None)"""
    notalar = list(notalar)
    atilan = []
    while notalar:
        secenek = []
        for n in notalar:
            sabit_tel = len(teller) - n["tel"] if n.get("sabit") and n.get("tel") else None
            if (sabit_tel is not None and n.get("perde") is not None and 0 <= sabit_tel < len(teller)
                    and teller[sabit_tel] + n["perde"] == n["midi"]):
                secenek.append([(sabit_tel, n["perde"])])
            else:
                secenek.append(_secenekler(n["midi"], teller, max_perde))
        adaylar = []
        if all(secenek):
            for yer in itertools.islice(itertools.product(*secenek), 20000):
                if len({t for t, _ in yer}) != len(yer):
                    continue
                basili = [p for _, p in yer if p > 0]
                if basili and max(basili) - min(basili) > (4 if min(basili) < 12 else 5):
                    continue
                adaylar.append((_yerlesim_maliyeti(yer), list(yer), min(basili) if basili else None))
        if adaylar:
            adaylar.sort(key=lambda a: a[0])
            return adaylar[:MAX_ADAY], notalar, atilan
        # Calinamiyor: en zayif (sabit olmayan) notayi at, tekrar dene
        zayif = min((n for n in notalar if not n.get("sabit")), key=lambda n: n.get("guven", 1.0), default=None)
        if zayif is None:
            zayif = notalar[-1]
        notalar.remove(zayif)
        atilan.append(zayif)
    return [], [], atilan


def tel_ata(notalar: list, teller: list, max_perde: int = 22):
    """notalar: [{"t","midi","guven",...}]. Her notaya "tel" (1 = en ince, 6 = en kalin)
    ve "perde" yazar. Donus: (atanan_notalar, calinamadigi_icin_atilan_sayisi)"""
    sirali = sorted(notalar, key=lambda n: (n["t"], n["midi"]))
    gruplar = []
    for n in sirali:
        if gruplar and n["t"] - gruplar[-1][0]["t"] < GRUP_SN:
            gruplar[-1].append(n)
        else:
            gruplar.append([n])
    adim = []          # (adaylar, notalar)
    atilan_sayi = 0
    for g in gruplar:
        adaylar, kalan, atilan = _grup_adaylari(g, teller, max_perde)
        atilan_sayi += len(atilan)
        if adaylar:
            adim.append((adaylar, kalan))
    if not adim:
        return [], atilan_sayi

    # Viterbi
    onceki_maliyet = np.array([a[0] for a in adim[0][0]])
    geri = []
    for k in range(1, len(adim)):
        a_ad, a_not = adim[k - 1]
        b_ad, b_not = adim[k]
        dt = max(0.0, b_not[0]["t"] - a_not[0]["t"])
        hiz_carpani = 0.25 + 1.0 / (1.0 + 3.0 * dt)       # hizli gecislerde el oynatmak pahali
        a_midi = [n["midi"] for n in a_not]
        gecis = np.zeros((len(a_ad), len(b_ad)))
        for i, (_, a_yer, a_poz) in enumerate(a_ad):
            a_harita = {m: y for m, y in zip(a_midi, a_yer)}
            for j, (_, b_yer, b_poz) in enumerate(b_ad):
                c = 0.0
                if a_poz is not None and b_poz is not None:
                    c += abs(a_poz - b_poz) * hiz_carpani
                # Ayni nota tekrar caliniyorsa ayni yerde kalsin
                for n, y in zip(b_not, b_yer):
                    if n["midi"] in a_harita and a_harita[n["midi"]] != y:
                        c += 2.5
                # Tek notadan tek notaya: komsu tele gecmek, tel atlamaktan kolay
                if len(a_yer) == 1 and len(b_yer) == 1:
                    c += 0.15 * max(0, abs(a_yer[0][0] - b_yer[0][0]) - 1)
                gecis[i, j] = c
        toplam = onceki_maliyet[:, None] + gecis
        en_iyi = toplam.argmin(axis=0)
        geri.append(en_iyi)
        onceki_maliyet = toplam[en_iyi, np.arange(len(b_ad))] + np.array([b[0] for b in b_ad])
    j = int(onceki_maliyet.argmin())
    secim = [j]
    for g in reversed(geri):
        j = int(g[j])
        secim.append(j)
    secim.reverse()

    sonuc = []
    for (adaylar, nots), j in zip(adim, secim):
        for n, (tel_i, perde) in zip(nots, adaylar[j][1]):
            n["tel"] = len(teller) - tel_i
            n["perde"] = int(perde)
            sonuc.append(n)
    return sonuc, atilan_sayi
