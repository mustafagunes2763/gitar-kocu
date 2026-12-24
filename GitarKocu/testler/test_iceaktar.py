"""Hazir tab ice aktarma testleri.  python testler/test_iceaktar.py"""
import os
import sys
import tempfile
import zipfile

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from motor import iceaktar as I  # noqa: E402

BASARISIZ = []
GECICI = tempfile.mkdtemp()
STD = [40, 45, 50, 55, 59, 64]
AD = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def kontrol(kosul, mesaj):
    print(("  OK   " if kosul else "  HATA ") + mesaj)
    if not kosul:
        BASARISIZ.append(mesaj)


def yaz(ad, icerik, ikili=False):
    yol = os.path.join(GECICI, ad)
    with open(yol, "wb" if ikili else "w", **({} if ikili else {"encoding": "utf-8"})) as f:
        f.write(icerik)
    return yol


# ---------------------------------------------------------------- MusicXML uretici
def xml_nota(tel, perde, sure, akor=False, bag_bas=False, bag_son=False, tabli=True):
    midi = STD[6 - tel] + perde
    ad = AD[midi % 12]
    s = "<note>" + ("<chord/>" if akor else "")
    s += f"<pitch><step>{ad[0]}</step>" + ("<alter>1</alter>" if "#" in ad else "") + f"<octave>{midi // 12 - 1}</octave></pitch>"
    s += f"<duration>{sure}</duration>"
    s += ('<tie type="stop"/>' if bag_son else "") + ('<tie type="start"/>' if bag_bas else "")
    if tabli:
        s += f"<notations><technical><string>{tel}</string><fret>{perde}</fret></technical></notations>"
    return s + "</note>"


def xml_belge(olculer, tabli=True, ek_part=""):
    akort = "".join(f'<staff-tuning line="{i + 1}"><tuning-step>{AD[m % 12][0]}</tuning-step><tuning-octave>{m // 12 - 1}</tuning-octave></staff-tuning>'
                    for i, m in enumerate(STD))
    oz = ('<attributes><divisions>2</divisions><time><beats>4</beats><beat-type>4</beat-type></time>'
          + (f"<staff-details><staff-lines>6</staff-lines>{akort}</staff-details>" if tabli else "") + "</attributes>"
          '<direction><sound tempo="120"/></direction>')
    govde = "".join(f'<measure number="{i + 1}">{oz if i == 0 else ""}{m}</measure>' for i, m in enumerate(olculer))
    return ('<?xml version="1.0" encoding="UTF-8"?><score-partwise version="3.1"><work><work-title>Deneme</work-title></work>'
            '<part-list><score-part id="P1"><part-name>Gitar</part-name></score-part>'
            + ('<score-part id="P2"><part-name>Davul</part-name></score-part>' if ek_part else "") + "</part-list>"
            f'<part id="P1">{govde}</part>{ek_part}</score-partwise>')


def test_tekrar():
    print("Tekrar isaretleri:")
    def m(bas=False, son=0, volta=None):
        return {"bas": bas, "son": son, "volta": volta}
    kontrol(I.tekrarlari_ac([m(), m(True), m(son=1), m()]) == [0, 1, 2, 1, 2, 3], "basit tekrar")
    kontrol(I.tekrarlari_ac([m(), m(son=2), m()]) == [0, 1, 0, 1, 0, 1, 2], "acilis isareti olmadan, 3 kez")
    kontrol(I.tekrarlari_ac([m(True), m(son=1, volta={1}), m(volta={2}), m(), m(True), m(son=1)]) == [0, 1, 0, 2, 3, 4, 5, 4, 5],
            "1. ve 2. donus (volta), ardindan ikinci tekrar")


def test_musicxml():
    print("MusicXML (tabli):")
    o1 = xml_nota(6, 0, 1) + xml_nota(6, 3, 1) + xml_nota(5, 2, 2) + xml_nota(4, 2, 2, akor=True) + '<note><rest/><duration>2</duration></note>' \
        + xml_nota(5, 0, 2, bag_bas=True)
    o2 = '<barline location="left"><repeat direction="forward"/></barline>' + xml_nota(5, 0, 2, bag_son=True) + xml_nota(3, 2, 2) \
        + "<backup><duration>4</duration></backup>" + xml_nota(6, 5, 4) + xml_nota(1, 12, 4) \
        + '<barline location="right"><repeat direction="backward"/></barline>'
    davul = '<part id="P2"><measure number="1"><attributes><divisions>1</divisions></attributes><note><unpitched/><duration>4</duration></note></measure></part>'
    ara = I.oku(yaz("deneme.musicxml", xml_belge([o1, o2], ek_part=davul)))
    p = ara["parcalar"][0]
    ol = [(o["v"], o["vs"], o["tel"], o["perde"], o["midi"]) for o in p["olaylar"]]
    kontrol(ara["bpm"] == 120 and ara["ad"] == "Deneme" and p["teller"] == STD and p["ad"] == "Gitar", "baslik, tempo, akort, parca adi")
    beklenen = [(0, .5, 6, 0, 40), (.5, .5, 6, 3, 43), (1, 1, 5, 2, 47), (1, 1, 4, 2, 52), (3, 2, 5, 0, 45),      # bagli nota uzadi
                (4, 2, 6, 5, 45), (5, 1, 3, 2, 57), (6, 2, 1, 12, 76),
                (8, 2, 6, 5, 45), (9, 1, 3, 2, 57), (10, 2, 1, 12, 76)]
    kontrol(sorted(ol) == sorted(beklenen), f"akor, sus, bag, geri sarma, tekrar dogru ({len(ol)} olay)")
    if sorted(ol) != sorted(beklenen):
        print("     bulunan:", sorted(ol))
    oz = I.parca_ozeti(ara)
    kontrol(oz[0]["uygun"] and oz[0]["tabli"] and not oz[1]["uygun"] and oz[1]["neden"] == "davul", "parca ozeti: gitar uygun, davul degil")

    print("MusicXML (tabsiz notasyon) ve sikistirilmis .mxl:")
    xml = xml_belge([xml_nota(6, 0, 2, tabli=False) + xml_nota(5, 2, 2, tabli=False) + xml_nota(1, 3, 4, tabli=False)], tabli=False)
    yol = os.path.join(GECICI, "deneme.mxl")
    with zipfile.ZipFile(yol, "w") as z:
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="nota.xml"/></rootfiles></container>')
        z.writestr("nota.xml", xml)
    ara = I.oku(yol)
    p = ara["parcalar"][0]
    kontrol([o["midi"] for o in p["olaylar"]] == [40, 47, 67] and not any(o["tel"] for o in p["olaylar"]), "mxl acildi, notalar okundu")
    belge = I.belge_olustur({"vuruslar": [i * 0.5 for i in range(40)], "bpm": 120}, p, "deneme.mxl", {"ilk": 0, "oran": 1})
    kontrol(all(n["tel"] and STD[6 - n["tel"]] + n["perde"] == n["midi"] for n in belge["notalar"]) and belge["uyarilar"],
            f"tel/perde otomatik atandi: {[(n['tel'], n['perde']) for n in belge['notalar']]}")


def test_gpif():
    print("Guitar Pro 7/8 (.gp):")
    def nota(i, tel, perde, bag=False):
        return (f'<Note id="{i}">' + ('<Tie origin="false" destination="true"/>' if bag else "") + '<Properties>'
                f'<Property name="String"><String>{tel}</String></Property><Property name="Fret"><Fret>{perde}</Fret></Property></Properties></Note>')
    gpif = ('<?xml version="1.0" encoding="utf-8"?><GPIF><Score><Title><![CDATA[GP Deneme]]></Title></Score>'
            '<MasterTrack><Tracks>0 1</Tracks><Automations><Automation><Type>Tempo</Type><Value>140 2</Value></Automation></Automations></MasterTrack>'
            '<Tracks><Track id="0"><Name><![CDATA[Lead]]></Name><Staves><Staff><Properties><Property name="Tuning"><Pitches>38 45 50 55 59 64</Pitches></Property></Properties></Staff></Staves></Track>'
            '<Track id="1"><Name><![CDATA[Drums]]></Name></Track></Tracks>'
            '<MasterBars><MasterBar><Time>4/4</Time><Bars>0 2</Bars><Repeat start="true" end="true" count="2"/></MasterBar>'
            '<MasterBar><Time>3/4</Time><Bars>1 2</Bars></MasterBar></MasterBars>'
            '<Bars><Bar id="0"><Voices>0 -1 -1 -1</Voices></Bar><Bar id="1"><Voices>1 -1 -1 -1</Voices></Bar><Bar id="2"><Voices>-1 -1 -1 -1</Voices></Bar></Bars>'
            '<Voices><Voice id="0"><Beats>0 1 2 3</Beats></Voice><Voice id="1"><Beats>4 5</Beats></Voice></Voices>'
            '<Beats><Beat id="0"><Rhythm ref="0"/><Notes>0 1</Notes></Beat><Beat id="1"><Rhythm ref="1"/><Notes>2</Notes></Beat>'
            '<Beat id="2"><Rhythm ref="2"/><Notes>3</Notes></Beat><Beat id="3"><Rhythm ref="3"/></Beat>'
            '<Beat id="4"><Rhythm ref="0"/><Notes>4</Notes></Beat><Beat id="5"><Rhythm ref="4"/><Notes>5</Notes></Beat></Beats>'
            '<Notes>' + nota(0, 0, 0) + nota(1, 1, 0) + nota(2, 0, 5) + nota(3, 5, 12) + nota(4, 2, 7) + nota(5, 2, 7, bag=True) + '</Notes>'
            '<Rhythms><Rhythm id="0"><NoteValue>Quarter</NoteValue></Rhythm><Rhythm id="1"><NoteValue>Eighth</NoteValue><AugmentationDot count="1"/></Rhythm>'
            '<Rhythm id="2"><NoteValue>Eighth</NoteValue><PrimaryTuplet num="3" den="2"/></Rhythm><Rhythm id="3"><NoteValue>Half</NoteValue></Rhythm>'
            '<Rhythm id="4"><NoteValue>Half</NoteValue></Rhythm></Rhythms></GPIF>')
    yol = os.path.join(GECICI, "deneme.gp")
    with zipfile.ZipFile(yol, "w") as z:
        z.writestr("Content/score.gpif", gpif)
    ara = I.oku(yol)
    p = ara["parcalar"][0]
    ol = [(round(o["v"], 3), round(o["vs"], 3), o["tel"], o["perde"], o["midi"]) for o in p["olaylar"]]
    bir = [(0, 1, 6, 0, 38), (0, 1, 5, 0, 45), (1, .75, 6, 5, 43), (1.75, .333, 1, 12, 76)]
    beklenen = bir + [(v + 4, s, t, pr, m) for v, s, t, pr, m in bir] + [(8, 3, 4, 7, 57)]
    kontrol(ara["bpm"] == 140 and ara["ad"] == "GP Deneme" and p["teller"] == [38, 45, 50, 55, 59, 64] and I.akort_bul(p["teller"]) == "drop_d",
            "baslik, tempo, Drop D akort")
    kontrol(sorted(ol) == sorted(beklenen), f"noktali, uclemeli, bagli, tekrarli olaylar dogru ({len(ol)} olay)")
    if sorted(ol) != sorted(beklenen):
        print("     bulunan:", sorted(ol))
    kontrol(ara["parcalar"][1]["davul"], "akortsuz parca davul sayildi")


def test_gp5():
    print("Guitar Pro 3-5 (PyGuitarPro):")
    try:
        import guitarpro as gp
    except ImportError:
        try:
            I.oku(yaz("x.gp5", b"FICHIER GUITAR PRO v5.00", ikili=True))
            kontrol(False, "kutuphane yokken hata vermeliydi")
        except I.TabHatasi as e:
            print(f"  --   PyGuitarPro kurulu degil, atlandi (kullaniciya mesaj: {str(e)[:50]}...)")
        return
    yol = os.path.join(GECICI, "deneme.gp5")
    try:                                          # test dosyasini kutuphanenin kendisiyle uret
        sarki = gp.Song()
        sarki.tempo = 150
        iz = sarki.tracks[0]
        ses = iz.measures[0].voices[0]
        for tel, perde, deger in ((6, 0, 4), (6, 3, 8), (5, 2, 8), (1, 12, 2)):
            vurus = gp.Beat(ses, duration=gp.Duration(value=deger), status=gp.BeatStatus.normal)
            vurus.notes.append(gp.Note(vurus, value=perde, string=tel, type=gp.NoteType.normal))
            ses.beats.append(vurus)
        gp.write(sarki, yol)
    except Exception as e:
        print(f"  --   test dosyasi uretilemedi, atlandi ({type(e).__name__}: {e})")
        return
    ara = I.oku(yol)
    p = next(q for q in ara["parcalar"] if q["olaylar"])
    ol = [(o["v"], o["vs"], o["tel"], o["perde"], o["midi"]) for o in p["olaylar"]]
    kontrol(ol == [(0, 1, 6, 0, 40), (1, .5, 6, 3, 43), (1.5, .5, 5, 2, 47), (2, 2, 1, 12, 76)] and ara["bpm"] == 150,
            f"gp5 yazilip geri okundu: {ol}")


def test_hizalama():
    print("Zamanlama ve otomatik hizalama:")
    rng = np.random.default_rng(3)
    izgara = list(np.cumsum(np.r_[0.37, 0.5 + rng.normal(0, 0.004, 399)]))        # ~120 BPM, hafif oynak
    kontrol(abs(float(I.izgara_sirasi(I._izgara_zamani(37.25, izgara), izgara)) - 37.25) < 1e-6
            and abs(float(I.izgara_sirasi(I._izgara_zamani(-3.0, izgara), izgara)) + 3.0) < 1e-6, "vurus <-> saniye donusumu tersinir")
    # Tekrarsiz olmayan, kismen tekrarli bir "sarki": 8'lik notalar, akor yuruyusu
    kokler = [40, 43, 45, 47, 45, 43, 40, 48, 50, 52, 50, 47]
    olaylar, v = [], 0.0
    for olcu in range(40):
        k = kokler[(olcu * 5 + olcu // 7) % len(kokler)]
        for i in range(8):
            if (olcu + i) % 5 == 4:
                continue
            olaylar.append({"v": v + i * 0.5, "vs": 0.45, "midi": k + (7 if i % 3 == 2 else 0), "tel": 6, "perde": 0})
        v += 4.0
    def referans(ilk, oran):
        t = I._izgara_zamani(ilk + np.array([o["v"] for o in olaylar]) * oran, izgara)
        ref = [{"t": float(a + rng.normal(0, 0.015)), "midi": o["midi"]} for a, o in zip(t, olaylar) if rng.random() > 0.25]
        ref += [{"t": float(rng.uniform(0, izgara[-1])), "midi": int(rng.integers(40, 70))} for _ in range(80)]   # yanlis algilamalar
        return ref
    h = I.oto_hizala(olaylar, izgara, referans(37, 1.0), 120, 120)
    kontrol(h["ilk"] == 37 and h["oran"] == 1.0 and h["guven"] > 0.5, f"tab 37. vurusta basliyor: bulundu {h}")
    h = I.oto_hizala(olaylar, izgara, referans(12.5, 2.0), 60, 120)
    kontrol(h["ilk"] == 12.5 and h["oran"] == 2.0, f"izgara cift tempoda ve yarim vurus kayik: bulundu {h}")
    h = I.oto_hizala(olaylar, izgara, [{"t": float(rng.uniform(0, 200)), "midi": int(rng.integers(40, 70))} for _ in range(600)], 120, 120)
    kontrol(h["guven"] < 0.3, f"ilgisiz notalarla guven dusuk: {h['guven']}")

    print("Belge ve elle hizalama:")
    parca = {"ad": "Gitar", "teller": STD, "olcu": 4.0, "davul": False, "olaylar": olaylar}
    ref = referans(20, 1.0)
    b = I.belge_olustur({"vuruslar": izgara, "bpm": 120, "notalar": [{"eski": 1}]}, parca, "x.gp5",
                        I.oto_hizala(olaylar, izgara, ref, 120, 120), 120)
    kontrol(abs(b["notalar"][0]["t"] - izgara[20]) < 1e-3 and b["olcu_bas"] == 0 and b["olcu"] == 4 and b["motor"] == "ice"
            and b["akort"] == "standart" and len(b["notalar"]) == len(olaylar), f"ilk nota {b['notalar'][0]['t']:.3f} sn (izgara[20] = {izgara[20]:.3f})")
    b = I.hizala(b, {"kaydir": 1})
    kontrol(abs(b["notalar"][0]["t"] - izgara[21]) < 1e-3 and b["olcu_bas"] == 1 and b["ice"]["guven"] is None, "1 vurus saga kaydirildi")
    b = I.hizala(b, {"ilk_nota": izgara[30] + 0.04})
    kontrol(abs(b["notalar"][0]["t"] - izgara[30]) < 1e-3, "'ilk nota = su an' en yakin vurusa oturdu")
    # Editorde bir nota tasindi (v silindi) ve elle nota eklendi: yeniden hizalamada yerlerini koruyorlar
    n = b["notalar"][5]
    eski_fark = n["t"] - b["notalar"][0]["t"]
    del n["v"], n["vs"]
    b["notalar"].append({"id": 9999, "t": b["notalar"][0]["t"] + 1.0, "sure": 0.2, "midi": 64, "tel": 1, "perde": 0, "kaynak": "elle"})
    b = I.hizala(b, {"oto": True}, ref)
    ilk_t = min(q["t"] for q in b["notalar"])
    elle = next(q for q in b["notalar"] if q["id"] == 9999)
    kontrol(abs(ilk_t - izgara[20]) < 1e-3 and abs(elle["t"] - ilk_t - 1.0) < 0.03 and abs(n["t"] - ilk_t - eski_fark) < 0.03,
            "otomatik hizalama geri getirdi; duzenlenen ve eklenen notalar tabla birlikte tasindi")
    kontrol(I.hizala({"notalar": [], "vuruslar": izgara}, {"kaydir": 1}) == {"notalar": [], "vuruslar": izgara}, "ice aktarilmamis belgeye dokunmuyor")


def test_hatalar():
    print("Bozuk / desteklenmeyen dosyalar:")
    for ad, icerik in (("bozuk.musicxml", b"<score-partwise><part"), ("a.gpx", b"BCFZ\x00\x00"), ("b.txt", b"merhaba"),
                       ("c.xml", b"<html><body/></html>"), ("d.gp", b"PK\x03\x04bozuk")):
        try:
            I.oku(yaz(ad, icerik, ikili=True))
            kontrol(False, f"{ad}: hata vermeliydi")
        except I.TabHatasi as e:
            kontrol(True, f"{ad}: {str(e)[:70]}")
        except Exception as e:
            kontrol(False, f"{ad}: anlasilir olmayan hata {type(e).__name__}: {e}")


if __name__ == "__main__":
    test_tekrar()
    test_musicxml()
    test_gpif()
    test_gp5()
    test_hizalama()
    test_hatalar()
    print()
    print("TUM TESTLER GECTI" if not BASARISIZ else f"{len(BASARISIZ)} TEST BASARISIZ")
    sys.exit(1 if BASARISIZ else 0)
