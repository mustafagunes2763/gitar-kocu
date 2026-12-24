"""Tabi PDF'e yazar (A4). Ek paket gerektirmez: PDF dosyasi dogrudan uretilir."""
import bisect
import zlib

EN, BOY = 595.0, 842.0
KENAR = 36.0
TEL_ARA = 7.0
SATIR_YUK = 82.0
NOTA_EN = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_TR = {"ğ": 0x80, "Ğ": 0x81, "ş": 0x82, "Ş": 0x83, "ı": 0x84, "İ": 0x85}
_GENISLIK = {"H": 0.556, "B": 0.556}          # Helvetica rakam genisligi (em)


def _kacir(s):
    b = bytearray()
    for ch in str(s):
        if ch in _TR:
            b.append(_TR[ch])
        else:
            b += ch.encode("cp1252", "replace")
    return bytes(b).replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


class _Sayfa:
    def __init__(self):
        self.p = []

    def yaz(self, x, y, metin, boy=8, font="H", gri=0.0, hiza="sol"):
        if hiza != "sol":
            g = len(str(metin)) * boy * _GENISLIK[font[0]] * 0.98
            x -= g / 2 if hiza == "orta" else g
        self.p.append(b"%.2f g BT /%s %.1f Tf %.2f %.2f Td (" % (gri, font.encode(), boy, x, y) + _kacir(metin) + b") Tj ET")

    def cizgi(self, x1, y1, x2, y2, kalin=0.5, gri=0.0, kesik=False):
        self.p.append(b"%.2f G %.2f w %s d %.2f %.2f m %.2f %.2f l S" % (gri, kalin, b"[2 2] 0" if kesik else b"[] 0", x1, y1, x2, y2))

    def beyaz(self, x, y, en, boy):
        self.p.append(b"1 g %.2f %.2f %.2f %.2f re f" % (x, y, en, boy))

    def yay(self, x1, x2, y, h=4.0):
        self.p.append(b"0 G 0.6 w [] 0 d %.2f %.2f m %.2f %.2f %.2f %.2f %.2f %.2f c S" % (x1, y, x1 + (x2 - x1) * 0.25, y + h, x1 + (x2 - x1) * 0.75, y + h, x2, y))


def _dosya(sayfalar):
    kod = b"/Differences [128 /gbreve /Gbreve /scedilla /Scedilla /dotlessi /Idotaccent]"
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding " + kod + b" >> >>"
    nesne = [b"<< /Type /Catalog /Pages 2 0 R >>", None, font % b"Helvetica", font % b"Helvetica-Bold"]
    cocuk = []
    for s in sayfalar:
        veri = zlib.compress(b"\n".join(s.p))
        nesne.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(veri) + veri + b"\nendstream")
        nesne.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R /Resources << /Font << /H 3 0 R /B 4 0 R >> >> >>"
                     % (EN, BOY, len(nesne)))
        cocuk.append(len(nesne))
    nesne[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(cocuk), b" ".join(b"%d 0 R" % c for c in cocuk))
    cikti, yerler = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for i, n in enumerate(nesne, 1):
        yerler.append(len(cikti))
        cikti += b"%d 0 obj\n" % i + n + b"\nendobj\n"
    x = len(cikti)
    cikti += b"xref\n0 %d\n0000000000 65535 f \n" % (len(nesne) + 1) + b"".join(b"%010d 00000 n \n" % y for y in yerler)
    cikti += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(nesne) + 1, x)
    return bytes(cikti)


_KALIP = [("5", (0, 7)), ("", (0, 4, 7)), ("m", (0, 3, 7)), ("7", (0, 4, 7, 10)), ("maj7", (0, 4, 7, 11)), ("m7", (0, 3, 7, 10)),
          ("sus2", (0, 2, 7)), ("sus4", (0, 5, 7)), ("7", (0, 4, 10)), ("m7", (0, 3, 10))]


def akor_adi(midiler):
    bas, sinif = min(midiler) % 12, sorted({m % 12 for m in midiler})
    if len(sinif) < 2:
        return ""
    for kok in [bas] + ([s for s in sinif if s != bas] if len(sinif) > 2 else []):
        aralik = tuple(sorted((s - kok) % 12 for s in sinif))
        for ek, kalip in _KALIP:
            if kalip == aralik:
                return NOTA_EN[kok] + ek + ("/" + NOTA_EN[bas] if kok != bas else "")
    return ""


def _olculere_bol(belge, a, b):
    v = belge["vuruslar"]
    olcu, bas = max(1, int(belge.get("olcu") or 4)), int(belge.get("olcu_bas") or 0)
    notalar = [n for n in belge["notalar"] if n.get("tel") and (a is None or a - 0.03 <= n["t"] < b - 0.03)]
    if not notalar:
        raise ValueError("Bu aralıkta tab notası yok.")
    sonuc = {}
    for n in notalar:
        i = max(0, min(len(v) - 2, bisect.bisect_right(v, n["t"] + 0.02) - 1))
        m = (i - bas) // olcu
        kesir = (n["t"] - v[i]) / max(1e-6, v[i + 1] - v[i])
        sonuc.setdefault(m, []).append((max(0.0, (i - bas) - m * olcu + kesir) / olcu, n))
    ilk, son = min(sonuc), max(sonuc)
    return [(m, sorted(sonuc.get(m, []), key=lambda q: q[0])) for m in range(ilk, son + 1)], olcu


def _yerlesim(olaylar, en, ic=9.0):
    """Olcu icindeki her baslangic anina x konumu verir: zamana orantili, ama rakamlar ust uste binmez."""
    anlar = []
    for k, _ in olaylar:
        if not anlar or k - anlar[-1] > 0.012:
            anlar.append(k)
    if not anlar:
        return {}, []
    x = [ic + k * (en - ic - 6) for k in anlar]
    for i in range(1, len(x)):
        x[i] = max(x[i], x[i - 1] + ic)
    tasma = x[-1] - (en - 7)
    if tasma > 0:                                    # saga sigmadi: geriye dogru sikistir
        x[-1] -= tasma
        for i in range(len(x) - 2, -1, -1):
            x[i] = min(x[i], x[i + 1] - ic * 0.8)
    return anlar, x


def tab_pdf(belge, baslik, sanatci="", a=None, b=None):
    """Donus: PDF baytlari. a, b (sn) verilirse yalnizca o aralik."""
    olculer, olcu = _olculere_bol(belge, a, b)
    teller = belge.get("teller") or [40, 45, 50, 55, 59, 64]
    # Olculeri satirlara dagit: kalabalik olcu daha genis yer kaplar
    kullan = EN - 2 * KENAR - 14
    satirlar, satir, toplam = [], [], 0.0
    for m, ol in olculer:
        g = min(kullan, max(62.0, 16.0 + 11.0 * len(_yerlesim(ol, 1e6)[0] or [])))
        if satir and (toplam + g > kullan or len(satir) >= 6):
            satirlar.append((satir, toplam))
            satir, toplam = [], 0.0
        satir.append((m, ol, g))
        toplam += g
    satirlar.append((satir, toplam))

    sayfalar = [_Sayfa()]
    s = sayfalar[0]
    y = BOY - KENAR - 14
    s.yaz(KENAR, y, baslik, 20, "B")
    if sanatci:
        y -= 16
        s.yaz(KENAR, y, sanatci, 11, "H", 0.35)
    y -= 16
    akort = " ".join(NOTA_EN[t % 12] for t in teller)
    s.yaz(KENAR, y, f"Akort (kalından inceye): {akort}     Tempo: {round(float(belge.get('bpm') or 0))} BPM     Ölçü: {olcu}/4", 9, "H", 0.35)
    y -= 26
    teknik_var = False
    son_akor = ""
    for si, (satir, toplam) in enumerate(satirlar):
        if y - SATIR_YUK < KENAR + 12:
            s = _Sayfa()
            sayfalar.append(s)
            y = BOY - KENAR - 20
        olcek = kullan / toplam if (toplam > kullan * 0.6 or si < len(satirlar) - 1) else 1.0
        ust = y - 12
        Y = lambda tel: ust - (tel - 1) * TEL_ARA      # noqa: E731
        x = KENAR + 14
        for tel in range(1, 7):
            s.yaz(KENAR, Y(tel) - 2.5, NOTA_EN[teller[6 - tel] % 12], 7, "H", 0.4)
        son_x = x + toplam * olcek
        for tel in range(1, 7):
            s.cizgi(x, Y(tel), son_x, Y(tel), 0.35, 0.55)
        s.cizgi(x, Y(1), x, Y(6), 0.8)
        teldeki = {}                                    # tel -> (x, nota): yay ve kaydirma icin
        for m, ol, g in satir:
            g *= olcek
            s.yaz(x + 2, Y(1) + 16, str(m + 1), 6.5, "H", 0.5)
            anlar, xler = _yerlesim(ol, g)
            gruplar = [[] for _ in anlar]
            for k, n in ol:
                i = min(range(len(anlar)), key=lambda q: abs(anlar[q] - k))
                gruplar[i].append(n)
            pm_bas = pm_son = None
            for gx, grup in zip(xler, gruplar):
                nx = x + gx
                if len({n["midi"] % 12 for n in grup}) > 1:
                    ad = akor_adi([n["midi"] for n in grup])
                    if ad and ad != son_akor:
                        s.yaz(nx, Y(1) + 7, ad, 8, "B", 0, "orta")
                    son_akor = ad
                for n in grup:
                    tk = n.get("tk") or {}
                    teknik_var |= bool(tk)
                    metin = str(n["perde"]) if not tk.get("r") else f"<{n['perde']}>"
                    en = len(metin) * 7.5 * 0.56
                    s.beyaz(nx - en / 2 - 0.6, Y(n["tel"]) - 3, en + 1.2, 6)
                    s.yaz(nx, Y(n["tel"]) - 2.7, metin, 7.5, "B", 0, "orta")
                    onceki = teldeki.get(n["tel"])
                    if onceki and (tk.get("h") or tk.get("p")):
                        s.yay(onceki[0], nx, Y(n["tel"]) + 4)
                        s.yaz((onceki[0] + nx) / 2, Y(n["tel"]) + 7.6, "H" if tk.get("h") else "P", 5.5, "H", 0.2, "orta")
                    if onceki and (onceki[1].get("tk") or {}).get("s"):
                        yon = 1 if n["perde"] > onceki[1]["perde"] else -1
                        s.cizgi(onceki[0] + 4, Y(n["tel"]) - 2 * yon, nx - 4, Y(n["tel"]) + 2 * yon, 0.6)
                    if tk.get("b"):
                        t = {0.5: "1/4", 1.0: "1/2", 2.0: "tam", 3.0: "1 1/2", 4.0: "2"}.get(float(tk["b"]), f"{tk['b'] / 2:g}")
                        ty = Y(1) + 3
                        s.cizgi(nx + 5, Y(n["tel"]), nx + 7, ty, 0.6)
                        s.cizgi(nx + 7, ty, nx + 5.2, ty - 3, 0.6)
                        s.cizgi(nx + 7, ty, nx + 8.6, ty - 3, 0.6)
                        s.yaz(nx + 9, ty - 1, t, 5.5, "H", 0.2)
                    if tk.get("v"):
                        for q in range(4):
                            s.cizgi(nx + 4 + q * 2, Y(1) + 3 + (q % 2) * 1.6, nx + 6 + q * 2, Y(1) + 3 + ((q + 1) % 2) * 1.6, 0.6)
                    if tk.get("m"):
                        pm_bas = nx if pm_bas is None else pm_bas
                        pm_son = nx
                    teldeki[n["tel"]] = (nx, n)
            if pm_bas is not None:
                s.yaz(pm_bas - 3, Y(6) - 12, "P.M.", 5.5, "H", 0.2)
                if pm_son - pm_bas > 14:
                    s.cizgi(pm_bas + 12, Y(6) - 10, pm_son + 3, Y(6) - 10, 0.4, 0.4, True)
            x += g
            s.cizgi(x, Y(1), x, Y(6), 0.6)
        y -= SATIR_YUK
    if teknik_var:
        if y < KENAR + 24:
            s = _Sayfa()
            sayfalar.append(s)
            y = BOY - KENAR - 20
        s.yaz(KENAR, y, "H: çekiç   P: çekme   P.M.: palm mute   ok: bend   eğik çizgi: kaydırma   dalga: vibrato   <12>: armonik", 7.5, "H", 0.35)
    for i, sy in enumerate(sayfalar, 1):
        sy.yaz(EN - KENAR, KENAR - 14, f"{i} / {len(sayfalar)}", 7.5, "H", 0.45, "sag")
        sy.yaz(KENAR, KENAR - 14, baslik, 7.5, "H", 0.45)
    return _dosya(sayfalar)
