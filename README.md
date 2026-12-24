# Gitar Koçu

Şarkını parçalarına ayıran, tabını çıkaran, sen çalarken dinleyip puan veren elektro gitar çalışma uygulaması (Windows).

**İndir:** https://mustafagunes2763.github.io/gitar-kocu/

- `GitarKocu/`: uygulamanın kaynak kodu. Kullanım: `GitarKocu/BENIOKU.txt`
- `index.html`, `demo.html`, `gorsel/`: indirme sitesi ve tarayıcı denemesi
- `GitarKocu.zip`, `surum.json`: sitenin dağıttığı paket. Uygulama içi güncelleme de bunları kullanır

## Yeni sürüm yayınlama

1. `GitarKocu/motor/surum.py` içindeki sürümü artır.
2. `python araclar/yayinla.py "Yenilik 1" "Yenilik 2"` çalıştır.
3. Değişiklikleri `main` dalına gönder. Kurulu uygulamalar açılışta yeni sürümü haber verir.
