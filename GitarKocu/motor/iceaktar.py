"""Hazir tab ice aktarma: Guitar Pro (.gp3 .gp4 .gp5 .gp) ve MusicXML (.musicxml .xml .mxl).

Her bicim once ortak bir ara bicime cevrilir:
  {"ad", "bpm", "parcalar": [{"ad", "teller" (kalin->ince, MIDI), "davul", "olcu" (olcu basina
    dortluk vurus), "olaylar": [{"v", "vs", "midi", "tel", "perde"}]}]}
  v / vs: tabin basindan itibaren konum ve sure, DORTLUK NOTA cinsinden (tekrarlar acilmis).
  Olayda istege bagli "tk" (teknikler): h cekic, p cekme, b bend (yarim ses), s sonrakine kaydir,
  v vibrato, m palm mute, r armonik.

Sonra tab, sarkinin vurus izgarasina (vuruslar) hizalanir:
  zaman = izgara(ilk + v * oran)      ilk: tabin 0. vurusunun izgaradaki sirasi (kesirli olabilir)
                                       oran: bir tab vurusu kac izgara vurusu ediyor (0.5 / 1 / 2)
"""
import os
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from .notalar import AKORTLAR

STANDART = [40, 45, 50, 55, 59, 64]
UZANTILAR = (".gp3", ".gp4", ".gp5", ".gtp", ".gp", ".gpx", ".musicxml", ".xml", ".mxl")
AZAMI_BOYUT = 40 * 1024 * 1024
_ADIM = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


class TabHatasi(Exception):
    """Kullaniciya gosterilecek, anlasilir ice aktarma hatasi."""


# =====================================================================
#  Ortak: tekrarlari acma ve olaylari duzlestirme
# =====================================================================
def tekrarlari_ac(olculer):
    """olculer: [{"bas": bool, "son": ek tekrar sayisi, "volta": {1,2..} | None}].
    Donus: calinma sirasiyla olcu indeksleri."""
    n = len(olculer)
    sira, sayac = [], {}
    i, basla, gecis, kapandi = 0, 0, 1, False
    while i < n and len(sira) < 30 * max(1, n):
        m = olculer[i]
        volta = m.get("volta")
        if m.get("bas") and basla != i:
            basla, gecis, kapandi = i, 1, False
        elif kapandi and not volta:              # tekrar bitti, voltalar gecildi: yeni bolum
            basla, gecis, kapandi = i, 1, False
        son = int(m.get("son") or 0)
        if volta and gecis not in volta:
            if son > 0 and sayac.get(i, 0) >= son:
                kapandi = True
            i += 1
            continue
        sira.append(i)
        if son > 0:
            if sayac.get(i, 0) < son:
                sayac[i] = sayac.get(i, 0) + 1
                gecis += 1
                i = basla
                continue
            kapandi = True
        i += 1
    return sira


def _duzlestir(olculer):
    """olculer: [{"uzunluk", "notalar": [(ofset, sure, tel, perde, midi, bag)], bas/son/volta}]
    Donus: zamana gore sirali olay listesi (bagli notalar birlestirilmis)."""
    olaylar, son_olay = [], {}
    konum = 0.0
    for i in tekrarlari_ac(olculer):
        m = olculer[i]
        for ofset, sure, tel, perde, midi, bag, tk in sorted(m["notalar"], key=lambda q: q[0]):
            anahtar = ("t", tel) if tel else ("m", midi)
            v = konum + ofset
            if bag:
                onceki = son_olay.get(anahtar)
                if onceki is not None and v - (onceki["v"] + onceki["vs"]) < 0.26:
                    onceki["vs"] = v + sure - onceki["v"]
                continue
            if sure <= 0:
                continue
            o = {"v": v, "vs": sure, "midi": midi, "tel": tel, "perde": perde}
            if tk:
                o["tk"] = dict(tk)
            olaylar.append(o)
            son_olay[anahtar] = o
        konum += m["uzunluk"]
    # Ayni anda ayni nota iki kez yazildiysa (notasyon + tab dizegi) tekini tut; tab bilgisi olani sec
    tek = {}
    for o in olaylar:
        k = (round(o["v"] * 96), o["midi"])
        if k not in tek or (o["tel"] and not tek[k]["tel"]):
            if k in tek and tek[k].get("tk"):
                o["tk"] = {**tek[k]["tk"], **o.get("tk", {})}
            tek[k] = o
        elif o.get("tk"):
            tek[k]["tk"] = {**o["tk"], **tek[k].get("tk", {})}
    return _legato_ata(sorted(tek.values(), key=lambda o: (o["v"], o["midi"])))


def _legato_ata(olaylar):
    """Dosyalarda cekic/cekme genelde BASLADIGI notada yazar ("_ho"). Biz GELDIGI notada tutariz:
    ayni teldeki sonraki nota tizse cekic (h), pesse cekme (p). Hedefi olmayan kaydirmayi da atar."""
    sonraki = {}
    for o in reversed(olaylar):
        tk, hedef = o.get("tk"), sonraki.get(o["tel"]) if o["tel"] else None
        if tk:
            yakin = hedef is not None and hedef["v"] - (o["v"] + o["vs"]) < 0.26 and hedef["perde"] != o["perde"]
            if tk.pop("_ho", None) and yakin:
                hedef.setdefault("tk", {})["h" if hedef["perde"] > o["perde"] else "p"] = 1
            if tk.get("s") and not yakin:
                tk.pop("s")
            if not tk:
                o.pop("tk")
        if o["tel"]:
            sonraki[o["tel"]] = o
    return olaylar


# =====================================================================
#  MusicXML
# =====================================================================
def _yalin(etiket):
    return etiket.rsplit("}", 1)[-1]


def _metin(el, yol, varsayilan=None):
    e = el.find(yol) if el is not None else None
    return e.text.strip() if e is not None and e.text and e.text.strip() else varsayilan


def _sayi(el, yol, varsayilan=0.0):
    try:
        return float(_metin(el, yol))
    except (TypeError, ValueError):
        return varsayilan


def _xml_kok(veri: bytes):
    kok = ET.fromstring(veri)
    for el in kok.iter():                       # ad alanlarini at
        el.tag = _yalin(el.tag)
    return kok


def _musicxml_teknik(nota):
    tk = {}
    for no in nota.findall("notations"):
        for e in no.iter():
            if e.tag in ("hammer-on", "pull-off") and e.get("type") == "start":
                tk["_ho"] = 1
            elif e.tag == "bend":
                b = _sayi(e, "bend-alter", 0)
                if b > 0:
                    tk["b"] = max(tk.get("b", 0), b)
            elif e.tag in ("slide", "glissando") and e.get("type") == "start":
                tk["s"] = 1
            elif e.tag in ("wavy-line", "vibrato"):
                tk["v"] = 1
            elif e.tag == "harmonic":
                tk["r"] = 1
    if any((e.text or "").strip() == "palm" for e in nota.findall("play/mute")):
        tk["m"] = 1
    return tk


def _musicxml_oku(kok):
    if kok.tag != "score-partwise":
        raise TabHatasi("Bu MusicXML türü desteklenmiyor (score-partwise olmalı). Programdan yeniden dışa aktarmayı dene.")
    adlar = {p.get("id"): _metin(p, "part-name", "") for p in kok.iter("score-part")}
    baslik = _metin(kok, "work/work-title") or _metin(kok, "movement-title") or ""
    bpm = None
    parcalar = []
    for part in kok.findall("part"):
        bolum, olcu_uzunluk = 1.0, 4.0
        akort, tel_sayisi, aktarim = {}, None, 0
        olculer, davul, aktif_volta = [], False, None
        for measure in part.findall("measure"):
            m = {"notalar": [], "bas": False, "son": 0, "volta": set(aktif_volta) if aktif_volta else None}
            konum = son_bas = en_uzak = 0.0
            volta_bitir = False
            for el in measure:
                if el.tag == "attributes":
                    if el.find("divisions") is not None:
                        bolum = max(1.0, _sayi(el, "divisions", 1.0))
                    if el.find("time/beats") is not None:
                        try:
                            pay = sum(float(x) for x in _metin(el, "time/beats", "4").split("+"))
                            olcu_uzunluk = pay * 4.0 / max(1.0, _sayi(el, "time/beat-type", 4.0))
                        except ValueError:
                            pass
                    for sd in el.findall("staff-details"):
                        if sd.find("staff-lines") is not None:
                            tel_sayisi = int(_sayi(sd, "staff-lines", 6))
                        for st in sd.findall("staff-tuning"):
                            adim = _metin(st, "tuning-step", "E").upper()
                            akort[int(st.get("line", "1"))] = int(
                                12 * (_sayi(st, "tuning-octave", 2) + 1) + _ADIM.get(adim, 4) + _sayi(st, "tuning-alter", 0))
                    if el.find("transpose") is not None:
                        aktarim = int(_sayi(el, "transpose/chromatic", 0) + 12 * _sayi(el, "transpose/octave-change", 0))
                elif el.tag in ("direction", "sound"):
                    for s in ([el] if el.tag == "sound" else el.iter("sound")):
                        if s.get("tempo") and bpm is None:
                            try:
                                bpm = float(s.get("tempo"))
                            except ValueError:
                                pass
                    if bpm is None and el.find(".//metronome/per-minute") is not None:
                        try:
                            bpm = float(_metin(el, ".//metronome/per-minute"))
                        except (TypeError, ValueError):
                            pass
                elif el.tag == "barline":
                    r = el.find("repeat")
                    if r is not None:
                        if r.get("direction") == "forward":
                            m["bas"] = True
                        else:
                            try:
                                m["son"] = max(1, int(r.get("times", "2")) - 1)
                            except ValueError:
                                m["son"] = 1
                    e = el.find("ending")
                    if e is not None:
                        if e.get("type") == "start":
                            try:
                                aktif_volta = {int(x) for x in e.get("number", "1").replace(" ", "").split(",") if x}
                            except ValueError:
                                aktif_volta = {1}
                            m["volta"] = set(aktif_volta)
                        else:
                            volta_bitir = True
                elif el.tag == "backup":
                    konum -= _sayi(el, "duration", 0) / bolum
                elif el.tag == "forward":
                    konum += _sayi(el, "duration", 0) / bolum
                elif el.tag == "note":
                    if el.find("grace") is not None:
                        continue
                    sure = _sayi(el, "duration", 0) / bolum
                    if el.find("chord") is not None:
                        bas = son_bas
                    else:
                        bas = son_bas = konum
                        konum += sure
                    en_uzak = max(en_uzak, konum)
                    if el.find("unpitched") is not None:
                        davul = True
                        continue
                    if el.find("rest") is not None or el.find("pitch") is None:
                        continue
                    if (el.find("notehead") is not None and (el.find("notehead").text or "").strip() == "x") or el.get("print-object") == "no":
                        continue
                    adim = _metin(el, "pitch/step", "C").upper()
                    midi = int(12 * (_sayi(el, "pitch/octave", 4) + 1) + _ADIM.get(adim, 0) + _sayi(el, "pitch/alter", 0))
                    tel = perde = None
                    tk = el.find("notations/technical")
                    if tk is not None and tk.find("string") is not None and tk.find("fret") is not None:
                        try:
                            tel, perde = int(tk.find("string").text), int(tk.find("fret").text)
                        except (TypeError, ValueError):
                            tel = perde = None
                    bag = any(t.get("type") == "stop" for t in el.findall("tie"))
                    m["notalar"].append((bas, sure, tel, perde, midi, bag, _musicxml_teknik(el)))
            m["uzunluk"] = olcu_uzunluk if olcu_uzunluk > 0 else en_uzak
            olculer.append(m)
            if volta_bitir:
                aktif_volta = None
        # Tel sayisi ve akort
        en_buyuk_tel = max((q[2] for m in olculer for q in m["notalar"] if q[2]), default=0)
        n_tel = tel_sayisi if tel_sayisi and tel_sayisi >= en_buyuk_tel and tel_sayisi != 5 else max(en_buyuk_tel, 6 if not akort else len(akort))
        if akort and all(k in akort for k in range(1, n_tel + 1)):
            teller = [akort[k] for k in range(1, n_tel + 1)]
        elif n_tel == 6:
            teller = list(STANDART)
        elif n_tel == 4:
            teller = [28, 33, 38, 43]
        elif n_tel == 7:
            teller = [35] + STANDART
        else:
            teller = list(STANDART)
            n_tel = 6
        for m in olculer:
            yeni = []
            for bas, sure, tel, perde, midi, bag, tk in m["notalar"]:
                if tel and 1 <= tel <= n_tel and perde is not None and 0 <= perde <= 30:
                    midi = teller[n_tel - tel] + perde
                else:
                    tel, perde, midi = None, None, midi + aktarim
                yeni.append((bas, sure, tel, perde, midi, bag, tk))
            m["notalar"] = yeni
        olaylar = _duzlestir(olculer)
        # Tab bilgisi yoksa ve notalar en kalin telden pes kaldiysa oktav duzelt
        telsiz = [o for o in olaylar if not o["tel"]]
        if telsiz and len(telsiz) == len(olaylar):
            while min(o["midi"] for o in olaylar) < teller[0]:
                for o in olaylar:
                    o["midi"] += 12
        parcalar.append({"ad": adlar.get(part.get("id")) or f"Parça {len(parcalar) + 1}", "teller": teller,
                         "davul": davul and not any(o["tel"] for o in olaylar),
                         "olcu": olculer[0]["uzunluk"] if olculer else 4.0, "olaylar": olaylar})
    return {"ad": baslik, "bpm": bpm, "parcalar": parcalar}


# =====================================================================
#  Guitar Pro 7 / 8 (.gp): zip icinde Content/score.gpif (XML)
# =====================================================================
_GPIF_SURE = {"Whole": 4.0, "Half": 2.0, "Quarter": 1.0, "Eighth": 0.5, "16th": 0.25, "32nd": 0.125,
              "64th": 0.0625, "128th": 0.03125}


def _idler(metin):
    return [int(x) for x in (metin or "").split() if x.lstrip("-").isdigit()]


def _gpif_oku(kok):
    if kok.tag != "GPIF":
        raise TabHatasi("Guitar Pro dosyasının içeriği tanınmadı.")
    baslik = _metin(kok, "Score/Title", "")
    bpm = None
    for oto in kok.findall("MasterTrack/Automations/Automation"):
        if _metin(oto, "Type") == "Tempo":
            try:
                bpm = float(_metin(oto, "Value", "120").split()[0])
            except ValueError:
                pass
            break
    ritim = {}
    for r in kok.findall("Rhythms/Rhythm"):
        s = _GPIF_SURE.get(_metin(r, "NoteValue", "Quarter"), 1.0)
        nokta = r.find("AugmentationDot")
        if nokta is not None:
            s *= 1.75 if nokta.get("count") == "2" else 1.5
        tp = r.find("PrimaryTuplet")
        if tp is not None:
            try:
                s *= float(tp.get("den", "1")) / float(tp.get("num", "1"))
            except (ValueError, ZeroDivisionError):
                pass
        ritim[r.get("id")] = s
    notalar = {}
    for n in kok.findall("Notes/Note"):
        d = {"tel": None, "perde": None, "midi": None, "bag": False, "olu": False, "tk": {}}
        for p in n.findall("Properties/Property"):
            ad = p.get("name")
            if ad == "String":
                d["tel"] = int(_sayi(p, "String", 0))
            elif ad == "Fret":
                d["perde"] = int(_sayi(p, "Fret", 0))
            elif ad == "Midi":
                d["midi"] = int(_sayi(p, "Number", 0))
            elif ad == "Muted" and p.find("Enable") is not None:
                d["olu"] = True
            elif ad == "HopoOrigin" and p.find("Enable") is not None:
                d["tk"]["_ho"] = 1
            elif ad == "PalmMuted" and p.find("Enable") is not None:
                d["tk"]["m"] = 1
            elif ad == "Harmonic" and p.find("Enable") is not None:
                d["tk"]["r"] = 1
            elif ad == "BendDestinationValue" and _sayi(p, "Float", 0) > 0:
                d["tk"]["b"] = max(d["tk"].get("b", 0), _sayi(p, "Float", 0) / 50.0)     # 100 = tam ses
            elif ad == "BendMiddleValue" and _sayi(p, "Float", 0) > 0:
                d["tk"]["b"] = max(d["tk"].get("b", 0), _sayi(p, "Float", 0) / 50.0)
            elif ad == "Slide" and int(_sayi(p, "Flags", 0)) & 3:                        # sonraki notaya kaydir
                d["tk"]["s"] = 1
        if n.find("Vibrato") is not None:
            d["tk"]["v"] = 1
        tie = n.find("Tie")
        d["bag"] = tie is not None and tie.get("destination") == "true"
        notalar[n.get("id")] = d
    vuruslar = {}
    for b in kok.findall("Beats/Beat"):
        r = b.find("Rhythm")
        vuruslar[b.get("id")] = (ritim.get(r.get("ref") if r is not None else None, 1.0),
                                 _idler(_metin(b, "Notes", "")), b.find("GraceNotes") is not None)
    sesler = {v.get("id"): _idler(_metin(v, "Beats", "")) for v in kok.findall("Voices/Voice")}
    barlar = {b.get("id"): _idler(_metin(b, "Voices", "")) for b in kok.findall("Bars/Bar")}
    izler = {t.get("id"): t for t in kok.findall("Tracks/Track")}
    sira = [str(i) for i in _idler(_metin(kok, "MasterTrack/Tracks", ""))] or list(izler)
    ana = kok.findall("MasterBars/MasterBar")
    parcalar, dizek_no = [], 0
    for tid in sira:
        iz = izler.get(tid)
        if iz is None:
            continue
        dizek_sayisi = max(1, len(iz.findall("Staves/Staff")))
        akort = None
        for p in iz.iter("Property"):
            if p.get("name") == "Tuning" and p.find("Pitches") is not None:
                akort = _idler(p.find("Pitches").text)
                break
        olculer, aktif = [], None
        for mb in ana:
            pay, payda = 4.0, 4.0
            try:
                pay, payda = (float(x) for x in _metin(mb, "Time", "4/4").split("/"))
            except ValueError:
                pass
            m = {"uzunluk": pay * 4.0 / payda, "notalar": [], "bas": False, "son": 0, "volta": None}
            rp = mb.find("Repeat")
            if rp is not None:
                m["bas"] = rp.get("start") == "true"
                if rp.get("end") == "true":
                    try:
                        m["son"] = max(1, int(rp.get("count", "2")) - 1)
                    except ValueError:
                        m["son"] = 1
            ae = _idler(_metin(mb, "AlternateEndings", ""))
            if ae:
                m["volta"] = set(ae)
            bar_idler = _idler(_metin(mb, "Bars", ""))
            if akort and dizek_no < len(bar_idler):
                for ses_id in barlar.get(str(bar_idler[dizek_no]), []):
                    konum = 0.0
                    for vid in sesler.get(str(ses_id), []) if ses_id >= 0 else []:
                        sure, nota_idler, susleme = vuruslar.get(str(vid), (1.0, [], False))
                        if susleme:
                            continue
                        for nid in nota_idler:
                            d = notalar.get(str(nid))
                            if d is None or d["olu"] or d["tel"] is None or d["perde"] is None:
                                continue
                            if not 0 <= d["tel"] < len(akort):
                                continue
                            m["notalar"].append((konum, sure, len(akort) - d["tel"], d["perde"],
                                                 akort[d["tel"]] + d["perde"], d["bag"], d["tk"]))
                        konum += sure
            olculer.append(m)
        dizek_no += dizek_sayisi
        olaylar = _duzlestir(olculer) if akort else []
        parcalar.append({"ad": _metin(iz, "Name", "") or f"Parça {len(parcalar) + 1}", "teller": akort or [],
                         "davul": not akort, "olcu": olculer[0]["uzunluk"] if olculer else 4.0, "olaylar": olaylar})
    return {"ad": baslik, "bpm": bpm, "parcalar": parcalar}


# =====================================================================
#  Guitar Pro 3 / 4 / 5: PyGuitarPro kutuphanesi ile
# =====================================================================
def _gp_teknik(e):
    tk = {}
    if getattr(e, "hammer", False):
        tk["_ho"] = 1
    if getattr(e, "palmMute", False):
        tk["m"] = 1
    if getattr(e, "vibrato", False):
        tk["v"] = 1
    if getattr(e, "harmonic", None) is not None:
        tk["r"] = 1
    b = getattr(e, "bend", None)
    if b is not None and getattr(b, "points", None):
        deger = max(p.value for p in b.points) / 2.0          # kutuphanede birim ceyrek ses
        if deger > 0:
            tk["b"] = deger
    if any(getattr(s, "value", 0) in (1, 2) for s in (getattr(e, "slides", None) or [])):
        tk["s"] = 1
    return tk


def _gp345_oku(yol):
    try:
        import guitarpro
    except ImportError:
        raise TabHatasi("Guitar Pro 3-5 okuyucusu (PyGuitarPro) kurulu değil. kur.bat'ı yeniden çalıştır.")
    try:
        sarki = guitarpro.parse(yol)
    except Exception as e:
        raise TabHatasi(f"Guitar Pro dosyası okunamadı ({type(e).__name__}: {e}).")
    parcalar = []
    for iz in sarki.tracks:
        teller_gp = sorted(iz.strings, key=lambda s: -s.number)          # kalin -> ince
        teller = [int(s.value) for s in teller_gp]
        n_tel = len(teller)
        davul = bool(getattr(iz, "isPercussionTrack", False))
        olculer = []
        for olcu in iz.measures:
            h = olcu.header
            ts = h.timeSignature
            payda = getattr(ts.denominator, "value", 4) or 4
            alt = int(getattr(h, "repeatAlternative", 0) or 0)
            kapat = int(getattr(h, "repeatClose", -1) or 0)
            m = {"uzunluk": ts.numerator * 4.0 / payda, "notalar": [], "bas": bool(h.isRepeatOpen),
                 "son": kapat if kapat > 0 else 0,
                 "volta": {b + 1 for b in range(8) if alt >> b & 1} if alt > 0 else None}
            for ses in olcu.voices:
                konum = 0.0
                for vurus in ses.beats:
                    d = vurus.duration
                    sure = 4.0 / (d.value or 4)
                    if getattr(d, "isDotted", False):
                        sure *= 1.5
                    elif getattr(d, "isDoubleDotted", False):
                        sure *= 1.75
                    tp = d.tuplet
                    if tp.enters and tp.times:
                        sure *= tp.times / tp.enters
                    if not davul:
                        for nota in vurus.notes:
                            tur = getattr(nota.type, "name", str(nota.type))
                            if tur not in ("normal", "tie") or not 1 <= nota.string <= n_tel:
                                continue
                            perde = int(nota.value)
                            m["notalar"].append((konum, sure, nota.string, perde,
                                                 teller[n_tel - nota.string] + perde, tur == "tie",
                                                 _gp_teknik(nota.effect)))
                    konum += sure
            olculer.append(m)
        parcalar.append({"ad": iz.name or f"Parça {len(parcalar) + 1}", "teller": teller, "davul": davul,
                         "olcu": olculer[0]["uzunluk"] if olculer else 4.0,
                         "olaylar": [] if davul else _duzlestir(olculer)})
    return {"ad": getattr(sarki, "title", "") or "", "bpm": float(getattr(sarki, "tempo", 0) or 0) or None,
            "parcalar": parcalar}


# =====================================================================
#  Dosya okuma (bicimi sec)
# =====================================================================
def oku(yol: str) -> dict:
    if not os.path.isfile(yol):
        raise TabHatasi("Dosya bulunamadı.")
    if os.path.getsize(yol) > AZAMI_BOYUT:
        raise TabHatasi("Dosya çok büyük.")
    uzanti = os.path.splitext(yol)[1].lower()
    with open(yol, "rb") as f:
        bas = f.read(4)
    try:
        if uzanti in (".gp3", ".gp4", ".gp5", ".gtp"):
            ara = _gp345_oku(yol)
        elif bas[:2] == b"PK":                                   # zip: .gp ya da .mxl
            with zipfile.ZipFile(yol) as z:
                adlar = z.namelist()
                gpif = next((a for a in adlar if a.lower().endswith("score.gpif")), None)
                if gpif:
                    ara = _gpif_oku(_xml_kok(z.read(gpif)))
                else:
                    hedef = None
                    if "META-INF/container.xml" in adlar:
                        rf = _xml_kok(z.read("META-INF/container.xml")).find(".//rootfile")
                        hedef = rf.get("full-path") if rf is not None else None
                    if hedef not in adlar:
                        hedef = next((a for a in adlar if a.lower().endswith((".xml", ".musicxml"))
                                      and not a.startswith("META-INF")), None)
                    if not hedef:
                        raise TabHatasi("Sıkıştırılmış dosyanın içinde tab bulunamadı.")
                    ara = _musicxml_oku(_xml_kok(z.read(hedef)))
        elif uzanti == ".gpx" or bas == b"BCFZ" or bas == b"BCFS":
            raise TabHatasi("Guitar Pro 6 (.gpx) desteklenmiyor. Dosyayı Guitar Pro'da .gp5 ya da .gp olarak "
                            "kaydet ya da MusicXML olarak dışa aktar.")
        elif uzanti in (".musicxml", ".xml") or bas[:1] == b"<" or bas[:3] == b"\xef\xbb\xbf":
            with open(yol, "rb") as f:
                kok = _xml_kok(f.read())
            ara = _gpif_oku(kok) if kok.tag == "GPIF" else _musicxml_oku(kok)
        else:
            raise TabHatasi("Tanınmayan dosya türü. Desteklenenler: " + " ".join(UZANTILAR[:5] + UZANTILAR[6:]))
    except TabHatasi:
        raise
    except (ET.ParseError, zipfile.BadZipFile, KeyError, ValueError, IndexError, AttributeError) as e:
        raise TabHatasi(f"Dosya okunamadı, bozuk ya da beklenmeyen biçimde ({type(e).__name__}: {e}).")
    if not ara["parcalar"]:
        raise TabHatasi("Dosyada hiç parça bulunamadı.")
    return ara


def parca_ozeti(ara: dict) -> list:
    """Arayuzdeki parca secimi icin."""
    liste = []
    for i, p in enumerate(ara["parcalar"]):
        neden = None
        if p["davul"]:
            neden = "davul"
        elif not p["olaylar"]:
            neden = "nota yok"
        elif len(p["teller"]) != 6:
            neden = f"{len(p['teller'])} telli (yalnızca 6 telli gitar destekleniyor)"
        liste.append({"no": i, "ad": p["ad"], "tel_sayisi": len(p["teller"]), "nota_sayisi": len(p["olaylar"]),
                      "uygun": neden is None, "neden": neden,
                      "tabli": bool(p["olaylar"]) and all(o["tel"] for o in p["olaylar"])})
    return liste


def akort_bul(teller):
    for ad, a in AKORTLAR.items():
        if list(a["teller"]) == list(teller):
            return ad
    return "ozel"


# =====================================================================
#  Zamanlama: tab vurusu <-> sarki saniyesi
# =====================================================================
def _izgara_zamani(konum, vuruslar):
    """Kesirli izgara sirasi -> saniye (uclarda ayni tempoyla uzatir)."""
    g = np.asarray(vuruslar, dtype=float)
    n = len(g)
    konum = np.asarray(konum, dtype=float)
    if n < 2:
        return konum * 0.5
    t = np.interp(konum, np.arange(n), g)
    ilk_p, son_p = g[1] - g[0], g[-1] - g[-2]
    t = np.where(konum < 0, g[0] + konum * ilk_p, t)
    return np.where(konum > n - 1, g[-1] + (konum - (n - 1)) * son_p, t)


def izgara_sirasi(t, vuruslar):
    """Saniye -> kesirli izgara sirasi (_izgara_zamani'nin tersi)."""
    g = np.asarray(vuruslar, dtype=float)
    n = len(g)
    t = np.asarray(t, dtype=float)
    if n < 2:
        return t / 0.5
    k = np.interp(t, g, np.arange(n))
    ilk_p, son_p = max(1e-6, g[1] - g[0]), max(1e-6, g[-1] - g[-2])
    k = np.where(t < g[0], (t - g[0]) / ilk_p, k)
    return np.where(t > g[-1], n - 1 + (t - g[-1]) / son_p, k)


def zamanla(notalar, vuruslar, ilk, oran):
    """Her notanin v / vs degerinden t / sure (saniye) hesaplar."""
    if not notalar:
        return notalar
    v = np.array([n["v"] for n in notalar])
    vs = np.array([n["vs"] for n in notalar])
    t0 = _izgara_zamani(ilk + v * oran, vuruslar)
    t1 = _izgara_zamani(ilk + (v + vs) * oran, vuruslar)
    for n, a, b in zip(notalar, t0, t1):
        n["t"] = round(float(max(0.0, a)), 4)
        n["sure"] = round(float(max(0.03, b - a - 0.01)), 4)
    return notalar


def oto_hizala(olaylar, vuruslar, referans, tab_bpm=None, izgara_bpm=None):
    """Tabi sarkiya otomatik hizalar: tab notalari, sarkidan otomatik cikarilan notalarla
    (referans: [{"t","midi"}]) en cok hangi kaymada ortusuyor?
    Donus: {"ilk", "oran", "guven" 0..1, "eslesme" 0..1}"""
    sonuc = {"ilk": 0.0, "oran": 1.0, "guven": 0.0, "eslesme": 0.0}
    n = len(vuruslar)
    if len(olaylar) < 4 or len(referans) < 8 or n < 8:
        return sonuc
    v = np.array([o["v"] for o in olaylar])
    v = v - 0.0
    pc = np.array([o["midi"] % 12 for o in olaylar])
    dt = 0.01
    L = int((max(vuruslar[-1], max(r["t"] for r in referans)) + 5.0) / dt) + 2
    perde_harita = np.zeros((12, L), dtype=bool)
    vurus_harita = np.zeros(L, dtype=bool)
    for r in referans:
        a, b = max(0, int((r["t"] - 0.07) / dt)), min(L, int((r["t"] + 0.07) / dt) + 1)
        perde_harita[int(r["midi"]) % 12, a:b] = True
        vurus_harita[a:b] = True
    oranlar = [1.0, 2.0, 0.5]
    if tab_bpm and izgara_bpm:
        beklenen = izgara_bpm / tab_bpm
        yakin = [o for o in oranlar if abs(o / beklenen - 1.0) < 0.15]
        oranlar = yakin or oranlar
    g = np.asarray(vuruslar, dtype=float)
    sira = np.arange(n)
    puanlar = []                                    # (puan, ilk, oran)
    for oran in oranlar:
        for ilk in np.arange(0.0, n - 1, 0.5):
            konum = ilk + v * oran
            gecerli = konum <= n - 1
            if gecerli.mean() < 0.6:
                break
            k = (np.interp(konum[gecerli], sira, g) / dt).astype(int)
            puan = (perde_harita[pc[gecerli], k].sum() + 0.3 * vurus_harita[k].sum()) / (1.3 * len(v))
            puanlar.append((float(puan), float(ilk), oran))
    if not puanlar:
        return sonuc
    en_iyi = max(puanlar)
    # Guven: en iyi kayma, komsu olmayan ikinci en iyiden ne kadar ayrisiyor?
    digerleri = [p for p in puanlar if not (p[2] == en_iyi[2] and abs(p[1] - en_iyi[1]) <= 0.5)]
    ikinci = max(digerleri)[0] if digerleri else 0.0
    ayrisma = (en_iyi[0] - ikinci) / max(en_iyi[0], 1e-9)
    guven = float(np.clip(ayrisma * 4.0, 0.0, 1.0)) * float(np.clip((en_iyi[0] - 0.15) / 0.25, 0.0, 1.0))
    return {"ilk": en_iyi[1], "oran": en_iyi[2], "guven": round(guven, 2), "eslesme": round(en_iyi[0], 3)}


# =====================================================================
#  Belgeye uygulama ve yeniden hizalama
# =====================================================================
def belge_olustur(mevcut: dict, parca: dict, dosya_adi: str, hiza: dict, tab_bpm=None) -> dict:
    """Secilen parcayi tab belgesine cevirir. mevcut: vuruslar/bpm iceren belge."""
    belge = dict(mevcut)
    olaylar = parca["olaylar"]
    teller = list(parca["teller"])
    notalar = [{"id": i + 1, "v": round(o["v"], 5), "vs": round(o["vs"], 5), "midi": int(o["midi"]),
                "tel": o["tel"], "perde": o["perde"], "guven": 1.0, "kaynak": "ice", "sabit": bool(o["tel"]),
                **({"tk": o["tk"]} if o.get("tk") else {})}
               for i, o in enumerate(olaylar)]
    uyarilar = []
    if any(not n["tel"] for n in notalar):                   # dosyada tab yok: yerlesimi biz hesapla
        from .parmak import tel_ata
        for n in notalar:
            n["t"] = n["v"] * 0.5
        notalar, atilan = tel_ata(notalar, teller)
        notalar.sort(key=lambda n: (n["v"], n["midi"]))
        uyarilar.append("Dosyada tab (tel/perde) bilgisi yoktu; yerleşim otomatik hesaplandı."
                        + (f" {atilan} nota gitarda çalınamadığı için atıldı." if atilan else ""))
    belge.update({
        "notalar": notalar, "teller": teller, "akort": akort_bul(teller), "motor": "ice", "kaynak": "ice",
        "uyarilar": uyarilar,
        "ice": {"dosya": dosya_adi, "parca": parca["ad"], "ilk": hiza["ilk"], "oran": hiza["oran"],
                "guven": hiza.get("guven", 0.0), "eslesme": hiza.get("eslesme", 0.0),
                "olcu": parca.get("olcu", 4.0), "tab_bpm": tab_bpm},
    })
    return _uygula(belge)


def _uygula(belge):
    ice = belge["ice"]
    zamanla(belge["notalar"], belge["vuruslar"], ice["ilk"], ice["oran"])
    belge["notalar"].sort(key=lambda n: (n["t"], n["midi"]))
    olcu = max(1, int(round(float(ice.get("olcu") or 4.0) * ice["oran"])))
    belge["olcu"] = olcu
    belge["olcu_bas"] = int(round(ice["ilk"])) % olcu if ice["ilk"] >= 0 else 0
    return belge


def hizala(belge: dict, secenek: dict, referans=None) -> dict:
    """Ice aktarilmis tabin hizasini degistirir.
    secenek: {"ilk": x} | {"ilk_nota": saniye} | {"kaydir": +-vurus} | {"oran": x} | {"oto": True}"""
    ice = belge.get("ice")
    if not ice or not belge.get("vuruslar"):
        return belge
    vuruslar = belge["vuruslar"]
    ilk, oran = float(ice["ilk"]), float(ice["oran"])
    # Editorde zamani degistirilmis / elle eklenmis notalar: tab konumunu simdiki hizadan geri hesapla
    for n in belge["notalar"]:
        if n.get("v") is None or n.get("vs") is None:
            a = float(izgara_sirasi(n["t"], vuruslar))
            b = float(izgara_sirasi(n["t"] + n["sure"], vuruslar))
            n["v"] = round((a - ilk) / oran, 5)
            n["vs"] = round(max(0.02, (b - a) / oran), 5)
    if secenek.get("oto"):
        h = oto_hizala(belge["notalar"], vuruslar, referans or [], ice.get("tab_bpm"), belge.get("bpm"))
        if h["eslesme"] > 0:
            ilk, oran = h["ilk"], h["oran"]
        ice["guven"], ice["eslesme"] = h["guven"], h["eslesme"]
    else:
        if "oran" in secenek:
            oran = float(secenek["oran"])
        if "ilk" in secenek:
            ilk = float(secenek["ilk"])
        if "ilk_nota" in secenek and belge["notalar"]:
            v0 = min(n["v"] for n in belge["notalar"])
            ilk = round((float(izgara_sirasi(float(secenek["ilk_nota"]), vuruslar)) - v0 * oran) * 2) / 2
        if "kaydir" in secenek:
            ilk += float(secenek["kaydir"])
        ice["guven"] = None                                  # elle ayarlandi
    ice["ilk"], ice["oran"] = float(ilk), float(oran)
    return _uygula(belge)
