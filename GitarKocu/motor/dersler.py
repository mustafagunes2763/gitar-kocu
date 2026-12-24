"""3 haftada elektro gitar: 21 gunluk ders programi.

Metinlerdeki {ekran|yazi} uygulamanin o ekranina goturen baglantidir.
Alistirmalar motor/alistirma.py ile calinabilir hale gelir (kimlikleri "ders_" ile baslar).
"""
YT = "https://www.youtube.com/watch?v="

VIDEO = {   # anahtar: (ad, kanal, sure, youtube kimligi)
    "d1": ("5 Adımda Elektro Gitar Çal #1", "Deniz Sayman", "49 dk", "SljcdDZs5wI"),
    "d2": ("5 Adımda Elektro Gitar Çal #2: İlk riffler", "Deniz Sayman", "30 dk", "EOb3bgEUdHs"),
    "d3": ("5 Adımda Elektro Gitar Çal #3: İlk melodiler", "Deniz Sayman", "21 dk", "1XYwZ6ux4VA"),
    "dh": ("Yeni başlayanların yaptığı hatalar", "Deniz Sayman", "16 dk", "pWjSO7CWwNc"),
    "dk": ("Keşke gitara başlarken bilseydim dediğim 10 bilgi", "Deniz Sayman", "14 dk", "jr9ZN3RCKoA"),
    "dp": ("Minör pentatonik gam nedir, nasıl çalınır?", "Deniz Sayman", "8 dk", "kPRAGDf5qDw"),
    "f1": ("Elektro Gitar Dersi #1: Tutuş, pena, alternate picking", "Faik Şen", "11 dk", "y5GAia7WFFc"),
    "f2": ("Elektro Gitar Dersi #2: Sol el pozisyonu", "Faik Şen", "11 dk", "-nXYRkLZ7z8"),
    "f3": ("Elektro Gitar Dersi #3: Palm mute ve power akor", "Faik Şen", "16 dk", "JP0bPdHvLgU"),
    "f4": ("Elektro Gitar Dersi #4: Duman, Senden Daha Güzel", "Faik Şen", "19 dk", "hPCkHgWeWiU"),
    "f6": ("Elektro Gitar Dersi #6: Hammer-on ve pull-off", "Faik Şen", "11 dk", "lDoWc0-C5HY"),
    "r1": ("Riff Öğren 1: Seven Nation Army", "Brett Productions", "", "vt3rbLLLXj8"),
    "r2": ("Riff Öğren 2: Smoke On The Water", "Brett Productions", "", "_wy4kq1yj-I"),
    "o8": ("Yeni başlayanların öğrenmesi gereken 8 akor", "Onur Art", "14 dk", "3rhilvoDDA0"),
    "ag": ("Yeni başlayanların kabusu: Akor geçişleri", "Anıl Yazar", "6 dk", "2c404WZpBYY"),
    "k1": ("Elektro gitar ses kartı ile PC'ye nasıl bağlanır?", "Adomera", "12 dk", "-5ZVyvqZmVo"),
}

# Akor semalari: perdeler kalin telden inceye (None = calma), parmaklar, semanin basladigi perde
AKORLAR = {
    "E5": ("Mi power", [0, 2, 2, None, None, None], [0, 1, 2, 0, 0, 0], 1),
    "G5": ("Sol power", [3, 5, 5, None, None, None], [1, 3, 4, 0, 0, 0], 3),
    "A5": ("La power", [5, 7, 7, None, None, None], [1, 3, 4, 0, 0, 0], 5),
    "Em": ("Mi minör", [0, 2, 2, 0, 0, 0], [0, 2, 3, 0, 0, 0], 1),
    "G": ("Sol majör", [3, 2, 0, 0, 0, 3], [2, 1, 0, 0, 0, 3], 1),
    "D": ("Re majör", [None, None, 0, 2, 3, 2], [0, 0, 0, 1, 3, 2], 1),
    "C": ("Do majör", [None, 3, 2, 0, 1, 0], [0, 3, 2, 0, 1, 0], 1),
}


def _akor(ad):
    return [(6 - i, p) for i, p in enumerate(AKORLAR[ad][1]) if p is not None]


def _tek(tel, perdeler, sure=1):
    return [([(tel, p)], sure, None) for p in perdeler]


_E5, _G5, _A5 = _akor("E5"), _akor("G5"), _akor("A5")
_PM = ([(6, 0)], 1, {"m": 1})
_CIKIS = [(6, 5), (6, 8), (5, 5), (5, 7), (4, 5), (4, 7), (3, 5), (3, 7), (2, 5), (2, 8), (1, 5), (1, 8)]
_PENTA = [([y], 1, None) for y in _CIKIS + _CIKIS[-2::-1]]
_PENTA[-1] = (_PENTA[-1][0], 2, None)

# Olculer: [[(yerler [(tel, perde)], sure (sekizlik), teknik)]]. tel 1 = ince mi, 6 = kalin Mi
ALISTIRMALAR = {
    "bos": {"ad": "Boş teller, hep aşağı", "bpm": 60, "ton": "Temiz",
            "ipucu": "Sol elini kullanma. Pena telin ortasına az değsin, bilekten vur.",
            "olculer": [_tek(t, [0] * 4, 2) for t in (6, 5, 4, 3)]},
    "alt": {"ad": "Aşağı, yukarı", "bpm": 60, "ton": "Temiz",
            "ipucu": "Aşağı vuruşta, yukarı vuruşun arasında. El hiç durmayan bir sarkaç gibi.",
            "olculer": [_tek(t, [0] * 8) for t in (6, 5, 4, 3)]},
    "oru": {"ad": "Örümcek: 5-6-7-8", "bpm": 50, "ton": "Temiz",
            "ipucu": "Her perdeye bir parmak. Parmağı perde demirinin hemen arkasına bas. Bastığın parmağı kaldırmadan sıradakini koy.",
            "olculer": [_tek(t, [5, 6, 7, 8], 2) for t in (6, 5, 4, 3)]},
    "rif": {"ad": "Isınma riffi", "bpm": 70, "ton": "Temiz",
            "ipucu": "Tek telde ilk riffin. 3. perde işaret, 5. perde yüzük parmağı.",
            "olculer": [_tek(6, [0, 0, 3, 0, 0, 5, 3, 0]), _tek(6, [0, 0, 7, 0, 5, 3]) + _tek(6, [0], 2)]},
    "pow": {"ad": "Power akor turu", "bpm": 60, "ton": "Klasik rock",
            "ipucu": "Sadece kalın üç tel. İnce tellere işaret parmağının altıyla hafifçe değ, sussunlar.",
            "olculer": [[(_E5, 2, None)] * 4, [(_G5, 2, None)] * 4, [(_A5, 2, None)] * 4, [(_G5, 2, None)] * 2 + [(_E5, 4, None)]]},
    "pm": {"ad": "Palm mute", "bpm": 70, "ton": "Klasik rock",
           "ipucu": "Sağ avucunun kenarını köprünün üstüne koy. M yazan notalar tok ve kısa, akorlar açık çıksın. Hep aşağı vur.",
           "olculer": [[_PM] * 6 + [(_G5, 2, None)], [_PM] * 6 + [(_A5, 2, None)], [_PM] * 6 + [(_G5, 2, None)], [_PM] * 4 + [(_E5, 4, None)]]},
    "ak1": {"ad": "İki akor: Em ve G", "bpm": 50, "ton": "Temiz",
            "ipucu": "Her vuruşta tellerin hepsini tara. Geçiş yetişmezse son vuruşu atla ama ritmi durdurma.",
            "olculer": [[(_akor(a), 2, None)] * 4 for a in ("Em", "G")]},
    "ak2": {"ad": "Dört akor: Em, G, D, C", "bpm": 50, "ton": "Temiz",
            "ipucu": "D akorunda kalın iki teli, C akorunda en kalın teli çalma.",
            "olculer": [[(_akor(a), 2, None)] * 4 for a in ("Em", "G", "D", "C")]},
    "pen": {"ad": "La minör pentatonik, 5. perde", "bpm": 60, "ton": "Blues",
            "ipucu": "5. perde işaret, 7. perde yüzük, 8. perde serçe. Çıkış ve iniş.",
            "olculer": [_PENTA[0:8], _PENTA[8:16], _PENTA[16:]]},
    "lik": {"ad": "İlk solo cümlen", "bpm": 60, "ton": "Solo",
            "ipucu": "H gördüğün yerde penayla vurma: 5. perde çalarken 7. perdeye çekiç gibi bas.",
            "olculer": [_tek(4, [7]) + _tek(3, [5]) + [([(3, 7)], 2, {"h": 1})] + _tek(2, [5, 8]) + _tek(2, [5], 2),
                        _tek(3, [7, 5]) + _tek(4, [7], 2) + _tek(4, [5]) + _tek(3, [5]) + _tek(4, [7], 2)]},
}

HAFTALAR = ["Eller ve ilk riff", "Power akor, palm mute, akorlar", "Şarkı, solo, mini konser"]


def _b(dk, h, t="", v=None, x=None, c=None, istege=False, l=None):   # noqa: E741
    """Bir calisma adimi. v: (video, baslangic sn), x: alistirma, c: akor semalari, l: (yazi, adres)"""
    b = {"dk": dk, "h": h, "t": t}
    if v:
        b["v"] = list(v) if isinstance(v, tuple) else [v, 0]
    if x:
        b["x"] = x
    if c:
        b["c"] = c
    if istege:
        b["istege"] = True
    if l:
        b["l"] = list(l)
    return b


GUNLER = [
    {"h": "Kurulum", "g": "Bir kez yapacaksın, yaklaşık 20 dakika sürer. Sırayı bozma.", "ok": "", "b": [
        _b(0, "Sesi sıfıra al", "Ses kartının kulaklık (PHONES) düğmesini sonuna kadar kıs. Kulaklık kablolu olsun: Bluetooth sesi geciktirir, çalarken elinle duyduğun birbirini tutmaz."),
        _b(0, "Ses kartını tak", "USB ile bağla ve üreticinin sürücüsünü kur (MiniFuse için Arturia'nın sitesindeki Control Center)."),
        _b(0, "Gitarı INST girişine tak", "INST düğmesi yanık olsun, yoksa ses zayıf ve boğuk gelir. 48V düğmesi kapalı kalsın, o mikrofon içindir."),
        _b(0, "Kulaklığı karta tak, laptopa değil", "Kulaklığın ucu küçükse 3,5 mm'den 6,3 mm'ye çevirici gerekir."),
        _b(0, "Sesi başlat", "{ses|Ses kartı ekranında} sürücü ASIO, giriş ve çıkış ses kartın olsun, \"Sesi Başlat\"a bas. Sol altta yeşil nokta yanar."),
        _b(0, "Gain ayarı", "Karttaki gain düğmesini en düşükten başlat, yavaşça aç. En sert vuruşunda bile sol alttaki KIRPMA yazısı kırmızı yanmasın."),
        _b(0, "MONITOR kapalı", "Açık kalırsa gitarın kuru sesiyle amfi sesi üst üste biner."),
        _b(0, "Temiz tonu seç ve aç", "{amfi|Amfi ekranında} \"Temiz\" tonuna bas, bir tele vur, karttaki kulaklık düğmesini yavaşça aç. Kulağın çınlıyorsa fazla açmışsın. İlk hafta hep temiz çal: distorsiyon hatayı saklar."),
        _b(0, "Gecikme kalibrasyonu", "{ses|Ses kartı ekranında} \"Kalibrasyonu başlat\"a bas, sekiz tıkla aynı anda tellere vur. Uygulama erken mi geç mi çaldığını buna göre söyler."),
        _b(0, "Takılırsan izle", "", "k1", istege=True)]},
    {"h": "Gitarla tanış", "g": "Akort etmeyi ve penayı tutmayı öğren.", "ok": "Dört telin sesi tek başına ve temiz çıkıyor.", "b": [
        _b(25, "Temel dersi izle", "Gitarı kucağına al, izlerken yap. 9:50 ile 22:22 arası ekipman anlatımı, onu geç.", ("d1", 100)),
        _b(5, "Akort et", "{akort|Akort ekranını} aç, telleri tek tek çal, ibre yeşile gelene kadar burguyu çevir. Bundan sonra her gün ilk işin bu."),
        _b(10, "Boş tellere vur", x="bos")]},
    {"h": "Pena: aşağı, yukarı", "g": "Sağ elin iki yöne de eşit vursun.", "ok": "60 hızda dört ölçüyü takılmadan çaldın.", "b": [
        _b(11, "Dersi izle", v="f1"), _b(5, "Isın", x="bos"), _b(15, "Aşağı, yukarı", "Önce 50 hızda. Tele bakmadan yapabilince 60.", x="alt")]},
    {"h": "Tab okumayı çöz", "g": "Bu günden sonra internetteki her tabı okuyabilirsin.", "ok": "Bir tabda sayının perde, çizginin tel olduğunu düşünmeden görüyorsun.", "b": [
        _b(14, "Tab ve parmak egzersizi", "1:25'ten 14:03'e kadar izle. En alttaki çizgi en kalın teldir.", ("d2", 85)),
        _b(15, "Örümcek", x="oru"), _b(5, "Sağ el", x="alt")]},
    {"h": "İlk rifflerin", "g": "Bugün müzik gibi bir şey çalıyorsun.", "ok": "Isınma riffini üst üste üç kez döndürdün.", "b": [
        _b(13, "Dersin devamı", "14:03'ten sona. Mutlu ve hüzünlü melodi, sonra iki riff.", ("d2", 843)),
        _b(15, "Riff", "Önce dinle, sonra birlikte çal.", x="rif"), _b(7, "Örümcek", x="oru")]},
    {"h": "Seven Nation Army", "g": "Herkesin tanıdığı ilk riffin.", "ok": "Biri duysa şarkıyı tanır.", "b": [
        _b(10, "Riffi öğren", v="r1"),
        _b(20, "Parçala ve birleştir", "Riffi ikiye böl. İlk yarıyı beş kez, ikinciyi beş kez, sonra bütünü çal. Hızını orijinalin yarısında tut."),
        _b(5, "Örümcek", x="oru")]},
    {"h": "Sol eli yerleştir", "g": "Daha az güçle, daha temiz ses.", "ok": "Riffi baştan sona iki kez durmadan çaldın.", "b": [
        _b(11, "Dersi izle", v="f2"), _b(10, "Örümcek, 60 hızda", "Tel vızlıyorsa daha sert basma, parmağı perde demirine yaklaştır.", x="oru"),
        _b(15, "Seven Nation Army", "{metro|Metronomla} 60'tan başla, 5'er artır.")]},
    {"h": "Hafif gün ve ilk kayıt", "g": "Dinlen, kendini dinle, hatanı yakala.", "ok": "İlerleme ekranında 1. hafta kaydın duruyor.", "b": [
        _b(16, "Hataları izle", v="dh"),
        _b(10, "Kendini kaydet", "Isınma riffini aç, Çal ekranının sağındaki \"Kendini kaydet\"e bas ve çal. Sonra aynı şekilde Seven Nation Army'yi kaydet. {ilerleme|Kayıtların} silinmesin, 21. günde karşılaştıracaksın.", x="rif"),
        _b(5, "Hafta testi", "Tek başına akort edebiliyor musun? Basit bir tabı okuyabiliyor musun? Bir riffi durmadan çalıyor musun? Birine \"hayır\" dersen o güne dön, bir gün ekle. Plan bozulmaz.")]},
    {"h": "Power akor", "g": "Rock ve punk şarkılarının temel taşı.", "ok": "Üç power akorun da sesi net, ince teller sessiz.", "b": [
        _b(16, "Dersi izle", "{amfi|Amfi ekranında} \"Klasik rock\" tonuna geç. Gain'i bundan fazla açma.", "f3"),
        _b(10, "Şekilleri bas", "Şemaya dokun, sesini duy. G5 ile A5 aynı şekil, sadece iki perde yukarıda.", c=["E5", "G5", "A5"]),
        _b(10, "Tur", x="pow")]},
    {"h": "Palm mute", "g": "O tok \"cun cun\" sesi.", "ok": "Susturulan notayla açık akor arasındaki fark belli oluyor.", "b": [
        _b(5, "Palm mute kısmını tekrar izle", v="f3"),
        _b(18, "Palm mute", "Avucun köprüden uzaklaşırsa ses hiç susmaz, fazla kayarsa tamamen ölür. Aradaki noktayı bul.", x="pm"), _b(10, "Power akor turu", x="pow")]},
    {"h": "Smoke on the Water", "g": "İki notalı akorlarla ikinci büyük riff.", "ok": "Baştan sona, yavaş da olsa hatasız bir tur.", "b": [
        _b(10, "Riffi öğren", v="r2"), _b(20, "Böl, tekrarla, birleştir", "Dört küçük parçaya ayır. Her parçayı üç kez temiz çalmadan sonrakine geçme."), _b(5, "Palm mute", x="pm")]},
    {"h": "Ritim ve melodi", "g": "Notaların ne kadar süreceğini öğren.", "ok": "Ayağınla vururken melodiyi çalabiliyorsun.", "b": [
        _b(21, "Dersi izle ve çal", v="d3"), _b(10, "Metronomla aynı melodi", "{metro|Metronomu} 60'a al. Ayağın metronomla birlikte vursun."), _b(5, "Aşağı, yukarı: 80 hız", x="alt")]},
    {"h": "Açık akorlar", "g": "Şarkılara eşlik etmenin anahtarı.", "ok": "Em ve G akorunda her tel duyuluyor.", "b": [
        _b(14, "Akorları izle", "Bugün sana Em, G, D ve C yeter.", "o8"),
        _b(10, "Dört akoru bas", "{amfi|Temiz tona} dön. Akoru bas, telleri tek tek çal, susan teli bul ve düzelt.", c=["Em", "G", "D", "C"]), _b(10, "İki akor", x="ak1")]},
    {"h": "Akor geçişi", "g": "Parmaklar havadayken şekli almayı öğrensin.", "ok": "Bir dakikada Em ile G arasında en az 15 geçiş yaptın.", "b": [
        _b(6, "Dersi izle", v="ag"),
        _b(12, "Bir dakika oyunu", "Süre tut, bir dakikada kaç temiz geçiş yaptığını say. Em-G, G-C, D-C için üçer tur. Sayıyı bir yere yaz.", c=["Em", "G", "D", "C"]),
        _b(15, "Dört akor", x="ak2")]},
    {"h": "Hafif gün ve ikinci kayıt", "g": "Yarı yolu geçtin.", "ok": "2. hafta kaydın ilkinden daha düzgün.", "b": [
        _b(14, "İzle", v="dk"), _b(12, "Kaydet", "\"Kendini kaydet\" ile Smoke on the Water, power akor turu ve dört akoru arka arkaya çek.", x="ak2"),
        _b(5, "Hafta testi", "Power akoru bakmadan taşıyabiliyor musun? Palm mute duyuluyor mu? Dört akoru 50 hızda döndürebiliyor musun?")]},
    {"h": "Şarkı: Senden Daha Güzel", "g": "Duman'dan ilk tam şarkın.", "ok": "Akor sırasını ezbere biliyorsun.", "b": [
        _b(19, "Dersi izle", "Bugün sadece akor kısmı. Soloyu şimdilik geç.", "f4"), _b(20, "Akorları sıraya diz", "Önce ritimsiz, her akora tek vuruş. Sonra dörder vuruş.")]},
    {"h": "Şarkıyı baştan sona çal", "g": "Hatada durma, devam et.", "ok": "Şarkıyı bir kez hiç durmadan bitirdin.", "b": [
        _b(5, "Isın", x="oru"),
        _b(25, "Şarkı", "Üç tur yavaş ve tek başına. Sonra kaydı aç, üstüne çal. Şarkının dosyası varsa {sarki|Şarkılar ekranından} ekle: gitarı kapatıp %75 hızda çalabilirsin.", "f4"),
        _b(5, "Palm mute", x="pm")]},
    {"h": "Minör pentatonik", "g": "Rock ve blues sololarının çoğunun geldiği beş nota.", "ok": "Gamı çıkıp inerken tabına bakmıyorsun.", "b": [
        _b(8, "Dersi izle", v="dp"), _b(20, "Gamı ezberle", "Bir ölçüyü oturtmadan diğerine geçme.", x="pen"), _b(7, "Şarkı tekrarı", "Senden Daha Güzel, bir tur.")]},
    {"h": "Hammer-on ve ilk solo", "g": "Solonun akıcı duyulmasını sağlayan teknik.", "ok": "H notası penasız ama net duyuluyor.", "b": [
        _b(11, "Dersi izle", v="f6"), _b(15, "İlk solo cümlen", "{amfi|Amfi ekranında} \"Solo\" tonuyla dene.", x="lik"), _b(8, "Pentatonik", x="pen")]},
    {"h": "Doğaçlama", "g": "Artık kendi notalarını seçiyorsun.", "ok": "Altyapı üstünde bir dakika durmadan çaldın.", "b": [
        _b(5, "Gamı hatırla", x="pen"),
        _b(20, "Altyapı üstüne çal", "La minör, yavaş bir altyapı aç. Sadece gamın notalarını kullan. Az çal, boşluk bırak, cümleleri La notasında bitir (4. tel, 7. perde).",
           l=("YouTube'da \"A minor slow backing track\" ara", "https://www.youtube.com/results?search_query=A+minor+slow+rock+backing+track")),
        _b(8, "Solo cümleni araya kat", x="lik")]},
    {"h": "Prova", "g": "Yarınki kayıt için üç parçayı sırala.", "ok": "Üç parçayı arka arkaya çaldın.", "b": [
        _b(10, "Bir riff seç", "Seven Nation Army ya da Smoke on the Water. Palm mute eklemeyi dene."), _b(15, "Şarkı", "Senden Daha Güzel, baştan sona."), _b(10, "Bir dakikalık solo", x="lik")]},
    {"h": "Mini konser", "g": "Üç hafta önce hiçbir şey bilmiyordun.", "ok": "Kaydı bir arkadaşına gönderdin.", "b": [
        _b(20, "Kayda al", "\"Kendini kaydet\" ile bir riff, bir şarkı, bir dakika solo. En fazla üç deneme hakkın var, sonra en iyisini seç."),
        _b(10, "7. günle karşılaştır", "{ilerleme|İlerleme ekranında} iki kaydı arka arkaya dinle. Düzelen üç şeyi ve hâlâ takıldığın bir şeyi yaz. O tek şey gelecek haftanın konusu."),
        _b(5, "Yolunu seç", "Öğrenmek istediğin şarkıyı {sarki|ekle}, bekleme modunda %50 hızla başla. {alistirma|Günlük çalışma} her gün zorlandığın yerleri önüne getirir.")]},
]

SORUNLAR = [
    ("Hiç ses gelmiyor", "Sırayla bak: sol altta yeşil nokta yanıyor mu, gitarın üstündeki volume düğmesi açık mı, kulaklık laptopa değil karta mı takılı, kartın kulaklık düğmesi açık mı, {amfi|Amfi ekranında} \"Gitarı duy\" işaretli mi."),
    ("Vuruyorum, ses sonradan geliyor", "{ses|Ses kartı ekranında} sürücü ASIO olmalı. Öyleyse tamponu 256'dan 128'e düşür. Bluetooth kulaklık kullanıyorsan sorun odur, kabloluya geç."),
    ("Ses çatırdıyor, kopuyor", "{ses|Ses kartı ekranında} tamponu 512 yap, tarayıcı ve diğer programları kapat, laptopu prize tak."),
    ("Uğultu ve cızırtı var", "Karttaki gain'i kıs, amfide gain'i azalt, ekrandan biraz uzaklaş. Laptopun şarjını kısa süre çekip dene. {amfi|Amfi ekranındaki} gürültü kapısı da susarken gelen gürültüyü keser."),
    ("Uygulama açıkken YouTube'un sesi gelmiyor", "ASIO kartı bazen tek programa ayırır. Videoyu telefondan izle, gitarı laptoptan çal."),
    ("Parmaklarım acıyor", "Parmak ucunda acı normaldir, genelde birkaç haftada azalır. Süreyi ikiye böl, araya mola koy. Bilek, kol ya da omuz ağrısı normal değil: çalmayı bırak, tutuşunu düzelt, geçmiyorsa doktora sor."),
]

KAYNAKLAR = [
    ("Faik Şen: Elektro Gitar Dersleri", "13 video, hepsi açık. Programın teknik ve şarkı omurgası.", "https://www.youtube.com/playlist?list=PLZ7VM1B9qDw99lBX36rSqs9Mak1YggQvM"),
    ("Deniz Sayman: 5 Adımda Elektro Gitar", "İlk üç bölüm açık. Solo için 60 videoluk listesi de var.", "https://www.youtube.com/playlist?list=PLhOJzIk4279r_wpf9aGsE7HKi4dE-SufR"),
    ("JustinGuitar Grade 1", "Sekiz temel akor ve ritim, çok düzenli. İngilizce anlatım.", "https://www.justinguitar.com/classes/beginner-guitar-course-grade-one"),
    ("Songsterr", "Çoğu şarkının tabı, çalarken takip edilir. Temel kullanım ücretsiz.", "https://www.songsterr.com/"),
]


def zorunlu(gun):
    """Gunun bitmis sayilmasi icin isaretlenmesi gereken adimlar."""
    return [i for i, b in enumerate(GUNLER[gun]["b"]) if not b.get("istege")]


def icerik():
    """Arayuz icin tum program (JSON'a cevrilebilir)."""
    return {"gunler": GUNLER, "haftalar": HAFTALAR,
            "video": {k: {"ad": a, "kanal": c, "sure": s, "url": YT + u} for k, (a, c, s, u) in VIDEO.items()},
            "akorlar": {k: {"ad": a, "perde": p, "parmak": f, "bas": b} for k, (a, p, f, b) in AKORLAR.items()},
            "alistirmalar": {k: {"ad": x["ad"], "bpm": x["bpm"], "ton": x["ton"], "ipucu": x["ipucu"],
                                 "olculer": [[{"y": [list(q) for q in y], "s": s, **({"tk": t} if t else {})} for y, s, t in o] for o in x["olculer"]]}
                             for k, x in ALISTIRMALAR.items()},
            "sorunlar": SORUNLAR, "kaynaklar": KAYNAKLAR}
