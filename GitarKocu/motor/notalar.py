"""Nota isimleri, frekans <-> nota donusumleri ve akort tanimlari."""
import math

NOTA_EN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTA_TR = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"]

# Teller kalin (6.) telden ince (1.) tele dogru, MIDI numarasi olarak.
AKORTLAR = {
    "standart": {"ad": "Standart (E A D G B E)", "teller": [40, 45, 50, 55, 59, 64]},
    "yarim_asagi": {"ad": "Yarım ton aşağı (Eb)", "teller": [39, 44, 49, 54, 58, 63]},
    "drop_d": {"ad": "Drop D (D A D G B E)", "teller": [38, 45, 50, 55, 59, 64]},
    "bir_ton_asagi": {"ad": "Bir ton aşağı (D G C F A D)", "teller": [38, 43, 48, 53, 57, 62]},
    "drop_c": {"ad": "Drop C (C G C F A D)", "teller": [36, 43, 48, 53, 57, 62]},
    "drop_c_diyez": {"ad": "Drop C# (C# G# C# F# A# D#)", "teller": [37, 44, 49, 54, 58, 63]},
}


def midi_frekans(midi: float, a4: float = 440.0) -> float:
    return a4 * 2.0 ** ((midi - 69.0) / 12.0)


def frekans_midi(frekans: float, a4: float = 440.0) -> float:
    return 69.0 + 12.0 * math.log2(frekans / a4)


def midi_isim(midi: int) -> dict:
    """Ornek: 40 -> {'en': 'E', 'tr': 'Mi', 'oktav': 2, 'tam': 'E2'}"""
    sinif = midi % 12
    oktav = midi // 12 - 1
    return {
        "en": NOTA_EN[sinif],
        "tr": NOTA_TR[sinif],
        "oktav": oktav,
        "tam": f"{NOTA_EN[sinif]}{oktav}",
    }


def frekans_bilgi(frekans: float, a4: float = 440.0) -> dict:
    """Frekansin en yakin notasini ve kac cent saptigini verir."""
    m = frekans_midi(frekans, a4)
    yakin = int(round(m))
    cent = (m - yakin) * 100.0
    bilgi = midi_isim(yakin)
    bilgi.update({"midi": yakin, "cent": cent, "frekans": frekans})
    return bilgi


def en_yakin_tel(frekans: float, akort: str = "standart", a4: float = 440.0) -> dict:
    """Akort modunda: hangi bos tele en yakin, o tele gore kac cent sapma var."""
    teller = AKORTLAR.get(akort, AKORTLAR["standart"])["teller"]
    m = frekans_midi(frekans, a4)
    en_iyi = min(range(6), key=lambda i: abs(m - teller[i]))
    hedef = teller[en_iyi]
    return {
        "tel_no": 6 - en_iyi,  # gitarcilar kalin teli 6. tel diye sayar
        "hedef_midi": hedef,
        "hedef_isim": midi_isim(hedef),
        "cent": (m - hedef) * 100.0,
    }
