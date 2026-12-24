"""Tum testleri sirayla calistirir.  python testler/hepsi.py"""
import os
import subprocess
import sys

KLASOR = os.path.dirname(os.path.abspath(__file__))
TESTLER = ["test_motor.py", "test_calar.py", "test_nota.py", "test_kutuphane.py", "test_hakem.py", "test_pratik.py", "test_iceaktar.py", "test_hatalar.py", "test_yenilikler.py", "test_dersler.py"]

basarisiz = []
for t in TESTLER:
    print(f"\n===== {t} =====", flush=True)
    if subprocess.call([sys.executable, os.path.join(KLASOR, t)]) != 0:
        basarisiz.append(t)

print()
if basarisiz:
    print("BASARISIZ:", ", ".join(basarisiz))
    sys.exit(1)
print("HEPSI GECTI")
