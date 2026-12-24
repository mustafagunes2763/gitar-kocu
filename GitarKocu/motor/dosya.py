"""Ses dosyasi okuma/yazma.

Okuma PyAV (icinde ffmpeg var) ile: mp3, m4a, aac, wav, flac, ogg... hepsi.
Yazma soundfile ile FLAC. Paketler yoksa (sadece test ortami) WAV'a duser.
"""
import json
import math
import os
import threading
import time

import numpy as np


def json_yaz(yol, veri, girinti=None):
    """JSON'u yarim kalmayacak sekilde yazar (once gecici dosya, sonra yer degistirme).

    Windows'ta hedef dosya o an baska biri (baska is parcacigi, virus tarayici) tarafindan
    okunuyorsa yer degistirme PermissionError verir; bu yuzden kisa araliklarla tekrar dener."""
    gecici = f"{yol}.{os.getpid()}_{threading.get_ident()}.tmp"
    try:
        with open(gecici, "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=girinti)
        for deneme in range(20):
            try:
                os.replace(gecici, yol)
                return
            except PermissionError:
                if deneme == 19:
                    raise
                time.sleep(0.02 * (deneme + 1))
    finally:
        if os.path.exists(gecici):
            try:
                os.remove(gecici)
            except OSError:
                pass


def json_oku(yol):
    for deneme in range(20):
        try:
            with open(yol, encoding="utf-8") as f:
                return json.load(f)
        except PermissionError:
            if deneme == 19:
                raise
            time.sleep(0.02 * (deneme + 1))


def _wav_oku(yol):
    from scipy.io import wavfile
    sr, x = wavfile.read(yol)
    if x.dtype.kind == "i":
        x = x.astype(np.float32) / float(np.iinfo(x.dtype).max)
    x = x.astype(np.float32)
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    return x[:, :2], sr


def _yeniden_ornekle(x, sr, hedef):
    if not hedef or hedef == sr:
        return x
    from scipy.signal import resample_poly
    g = math.gcd(int(sr), int(hedef))
    return resample_poly(x, int(hedef) // g, int(sr) // g, axis=0).astype(np.float32)


def ses_oku(yol: str, hedef_sr: int = None):
    """Donus: (veri (N, 2) float32, ornek_hizi)."""
    try:
        import av
    except ImportError:
        x, sr = _wav_oku(yol)
        return _yeniden_ornekle(x, sr, hedef_sr), (hedef_sr or sr)

    parcalar = []
    with av.open(yol) as kap:
        if not kap.streams.audio:
            raise ValueError("Dosyada ses bulunamadı.")
        akis = kap.streams.audio[0]
        sr = hedef_sr or akis.rate or 44100
        donusturucu = av.AudioResampler(format="flt", layout="stereo", rate=sr)
        for cerceve in kap.decode(akis):
            for c in donusturucu.resample(cerceve):
                parcalar.append(c.to_ndarray().reshape(-1, 2))
        for c in donusturucu.resample(None):
            parcalar.append(c.to_ndarray().reshape(-1, 2))
    if not parcalar:
        raise ValueError("Dosyada ses bulunamadı.")
    return np.ascontiguousarray(np.vstack(parcalar), dtype=np.float32), sr


def ses_yaz(yol_govde: str, veri: np.ndarray, sr: int) -> str:
    """Uzantisiz yol alir, yazilan dosyanin yolunu dondurur (.flac ya da .wav)."""
    veri = np.clip(np.asarray(veri, dtype=np.float32), -1.0, 1.0)
    try:
        import soundfile as sf
        yol = yol_govde + ".flac"
        sf.write(yol, veri, int(sr), subtype="PCM_16")
    except ImportError:
        from scipy.io import wavfile
        yol = yol_govde + ".wav"
        wavfile.write(yol, int(sr), (veri * 32767).astype(np.int16))
    return yol


def desteklenen(yol: str) -> bool:
    return os.path.splitext(yol)[1].lower() in {
        ".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".wma", ".mp4", ".webm"}
