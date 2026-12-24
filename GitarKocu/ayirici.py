"""Sarkiyi parcalara ayirir (Demucs htdemucs_6s). Uygulama bunu ayri surec olarak calistirir.

Kullanim:  python ayirici.py <giris_dosyasi> <cikis_klasoru> [--cpu] [--test]
Ilerlemeyi her satira bir JSON olarak stdout'a yazar.
"""
import json
import os
import sys
import time
import types

KOK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KOK)

MODEL_ADI = "htdemucs_6s"
MODEL_SR = 44100


def bildir(**k):
    print(json.dumps(k, ensure_ascii=False), flush=True)


def test_ayir(x, sr, cikis):
    """Test modu: model yerine basit filtrelerle 'ayirir' (boru hattini denemek icin)."""
    import numpy as np
    from scipy.signal import butter, sosfilt
    from motor.dosya import ses_yaz
    alcak = sosfilt(butter(4, 250, "low", fs=sr, output="sos"), x, axis=0)
    yuksek = x - alcak
    parcalar = {"bass": alcak, "guitar": yuksek * 0.7, "other": yuksek * 0.3,
                "drums": np.zeros_like(x), "vocals": np.zeros_like(x), "piano": np.zeros_like(x)}
    yollar = {}
    for i, (ad, v) in enumerate(parcalar.items()):
        time.sleep(0.05)
        bildir(ilerleme=(i + 1) / len(parcalar))
        yollar[ad] = os.path.relpath(ses_yaz(os.path.join(cikis, ad), v, sr), os.path.dirname(cikis))
    return yollar, "test"


def demucs_ayir(x, cikis, cpu_zorla=False):
    import numpy as np
    import torch
    import demucs.apply as da
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    from motor.dosya import ses_yaz

    bildir(asama="model", mesaj="Model yükleniyor (ilk seferde ~80 MB indirilir)...")
    model = get_model(MODEL_ADI)
    model.eval()

    # Demucs ilerlemeyi tqdm ile gosterir; onu yakalayip yuzde olarak bildiriyoruz.
    def sahte_tqdm(yineleyici, **_):
        liste = list(yineleyici)
        for i, oge in enumerate(liste):
            bildir(ilerleme=round(i / max(1, len(liste)), 3))
            yield oge
        bildir(ilerleme=1.0)
    da.tqdm = types.SimpleNamespace(tqdm=sahte_tqdm)

    wav = torch.from_numpy(np.ascontiguousarray(x.T))  # (2, N)
    ref = wav.mean(0)
    ort, std = ref.mean(), ref.std()
    if float(std) < 1e-8:
        std = torch.tensor(1.0)
    wav = (wav - ort) / std

    def calistir(cihaz):
        bildir(asama="ayriliyor", cihaz=cihaz,
               gpu=torch.cuda.get_device_name(0) if cihaz == "cuda" else None)
        with torch.no_grad():
            return apply_model(model, wav[None], device=cihaz, shifts=1, split=True,
                               overlap=0.25, progress=True)[0]

    cihaz = "cuda" if (torch.cuda.is_available() and not cpu_zorla) else "cpu"
    try:
        cikti = calistir(cihaz)
    except RuntimeError as e:
        if cihaz == "cuda" and "out of memory" in str(e).lower():
            torch.cuda.empty_cache()
            bildir(uyari="Ekran kartının belleği yetmedi, işlemciyle devam ediliyor (daha yavaş).")
            cihaz = "cpu"
            cikti = calistir(cihaz)
        else:
            raise
    cikti = (cikti * std + ort).cpu().numpy()

    bildir(asama="kaydediliyor")
    yollar = {}
    for i, ad in enumerate(model.sources):
        yol = ses_yaz(os.path.join(cikis, ad), cikti[i].T, MODEL_SR)
        yollar[ad] = os.path.relpath(yol, os.path.dirname(cikis))
    return yollar, cihaz


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    bayrak = {a for a in sys.argv[1:] if a.startswith("--")}
    if len(args) != 2:
        bildir(hata="Kullanim: ayirici.py giris cikis_klasoru")
        return 2
    giris, cikis = args
    os.makedirs(cikis, exist_ok=True)
    t0 = time.time()
    try:
        from motor.dosya import ses_oku
        bildir(asama="okunuyor")
        x, sr = ses_oku(giris, MODEL_SR)
        bildir(sure=round(len(x) / sr, 2))
        if "--test" in bayrak:
            yollar, cihaz = test_ayir(x, sr, cikis)
        else:
            yollar, cihaz = demucs_ayir(x, cikis, "--cpu" in bayrak)
        bildir(bitti=True, parcalar=yollar, cihaz=cihaz, gecen=round(time.time() - t0, 1))
        return 0
    except ImportError as e:
        bildir(hata=f"Ayırma paketleri kurulu değil ({e}). kur.bat'ı tekrar çalıştır.")
        return 1
    except Exception as e:
        import traceback
        traceback.print_exc()
        bildir(hata=f"{type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
