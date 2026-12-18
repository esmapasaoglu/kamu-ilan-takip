# Kamu İlan Takip

Kariyer Kapısı, SBB Kamu İlan, İŞKUR ve ilan.gov.tr'deki kamu personel alım ilanlarını her gün tarar,
KPSS puanınıza, bölümünüze, tercih ettiğiniz illere ve diğer şartlara göre eler, uyanları telefonunuza bildirir.

## Ekran görüntüleri

<sub>Görüntüler örnek bir profil ve sahte anahtarlarla alınmıştır; gerçek kişi bilgisi içermez.</sub>

| Bilgisayar: ilan listesi | Telefon (ana ekrandaki uygulama) |
|---|---|
| <img src="docs/ekran/bilgisayar-ilanlar.png" alt="Bilgisayarda uygun ilanlar listesi" width="560"> | <img src="docs/ekran/telefon-liste.png" alt="Telefonda ilan listesi ve bildirim düğmesi" width="260"> |

| Bilgisayar: profil | Bilgisayar: telefonlar ve kişiler |
|---|---|
| <img src="docs/ekran/bilgisayar-profil.png" alt="Profil formu" width="420"> | <img src="docs/ekran/bilgisayar-telefonlar.png" alt="Kişiler, QR kodu ve bildirim kodu ekleme" width="420"> |

- **İlan listesi:** Seçici bölüm, KPSS, il ve eğitim şartlarına bakar; denetçi ilan metnindeki kadro satırını
  yeniden kontrol edip alıntılar. Kesin olmayanlar turuncu **Kontrol et** bölümüne düşer.
- **Telefon:** Ana ekrana eklenen uygulama; bildirimler doğrudan buraya gelir.
- **Telefonlar sekmesi:** Birden çok kişi eklenir; her kişinin kendi profili, QR kodu ve telefonları olur.

## Masaüstü uygulaması (önerilen)

Masaüstündeki **Kamu İlan Takip** simgesine çift tıkla. Tarayıcıda uygulama ekranı açılır
(yalnız bu bilgisayardan erişilir; internete açık değildir).

- **İlanlar:** Uygun ilanlar, turuncu **Kontrol et** bölümü (türü ya da ili seçimine tam uymayanlar)
  ve elenenler nedenleriyle. Bildirilmemiş ilanlarda **YENİ** etiketi olur. **Şimdi tara** ile hemen tarar.
- **Profil ve Bildirim:** Eğitim, bölüm, KPSS, YDS, iller, her ilan türü için *Göster / Kontrol et / Gizle*,
  **bildirim saati** ve günlük otomatik tarama. Değişiklikler **Kaydet** ile uygulanır.

**iPhone'a bildirim (bir kez):** App Store'dan ücretsiz **ntfy** uygulamasını kur, `+` ile ekranda yazan
konu adına abone ol, ekrandaki **Deneme bildirimi** ile kontrol et. Sonra her gün seçtiğin saatte
yeni uygun ilanlar **tek özet bildirim** olarak gelir. O saatte bilgisayar açık olmalı (uykudaysa açılınca
çalışır); uygulama ekranının açık olmasına gerek yoktur.

Başka bir bilgisayara kurmak ya da klasörü taşıdıktan sonra kısayolu yenilemek için
`Masaustune_Ekle.bat` dosyasına çift tıkla (gerekli paketleri kurar ve kısayolu ekler).

### iPhone ana ekranına ekleme

1. Bilgisayarda uygulamayı aç → **Profil ve Bildirim** → en üstteki **Telefon erişimini aç**.
   Windows "Python ağ erişimi" diye sorarsa **Özel ağlar**'a izin ver.
2. iPhone aynı Wi-Fi'dayken ekrandaki **QR kodu** Kamera ile okut; sayfa Safari'de açılır.
3. Safari'de **Paylaş** (kare ve yukarı ok) → **Ana Ekrana Ekle** → **Ekle**.

- Telefondaki simge, bilgisayardaki uygulamaya bağlanır: bilgisayar açık ve telefon aynı Wi-Fi'da olmalı.
  Dışarıdayken ekran açılmaz, ama ntfy özet bildirimi her yerde gelir.
- Telefon erişimi açıkken uygulama sürekli çalışır ve Windows açılışında arka planda kendiliğinden başlar
  (Başlangıç klasörüne kısayol eklenir; erişimi kapatınca kaldırılır).
- Ev ağındaki cihazlar yalnız QR koddaki gizli anahtarla girebilir. Bağlantı ev ağında şifresiz (http)
  gider; bu yüzden yalnız güvendiğin ağlarda aç. **Yeni bağlantı oluştur** eski bağlantıları geçersiz kılar.
- Modem bilgisayara yeni IP adresi verirse QR kod değişir; simgeyi silip yeniden ekle
  (modemde bilgisayara sabit IP ayırırsan bu olmaz).

## Komut satırı (isteğe bağlı)

```powershell
pip install -r requirements.txt
```
```powershell
python -m playwright install chromium
```

| Komut | Ne yapar |
|---|---|
| `python main.py web` | Masaüstü uygulamasını açar (kısayol bunu çalıştırır) |
| `python main.py calistir --kuru` | Bildirim göndermeden tarar, `veri/rapor/son.html` raporunu üretir |
| `python main.py calistir` | Tarar, yeni uygun ilanları tek özet bildirimle gönderir |
| `python main.py zamanla 09:00` | Her gün 09:00'da otomatik çalıştırır (Windows Görev Zamanlayıcı) |
| `python main.py zamanla-kaldir` | Otomatik çalıştırmayı kaldırır |
| `python main.py kurulum` / `profil` | Profili komut satırından düzenler / gösterir |
| `python main.py test-bildirim` | Telefona deneme bildirimi |
| `python main.py sifirla` | "Bildirildi" geçmişini siler (her şey yeniden gelir) |

Her ilan bir kez bildirilir. Ekranda her ilanın uyum puanı ve gerekçeleri yer alır:
`✓ KPSSP3 ≥ 70 (senin 75)`, `✓ bölüm: bilgisayar mühendisliği`, `⚠ Kontrol et: İl belirtilmemiş`.

## Nasıl eler?

Ayrıntı için [PLAN.md](PLAN.md) dosyasına bakın. Kısaca: son tarihi geçenler, hariç kelimeler, seçilmeyen ilan
türleri, başka ildeki ilanlar, üst eğitim düzeyi isteyenler, KPSS türü uymayan ya da taban puanı yüksek olanlar,
YDS şartını karşılamadıklarınız ve yaş sınırını aştıklarınız elenir. Kalanlar 0–100 arası puanlanır.
`min_puan` altındakiler bildirilmez. Aynı ilan birden çok sitedeyse tek bildirim gelir.

### İki aşama: seçici ve denetçi

1. **Seçici** (`ilan_takip/filters.py`, `ilan_takip/bolum.py`): Yalnız bir kelimenin geçmesi yetmez
   ("sınava bilgisayar getirilmez", "bilgisayar çıktısı", "bilgisayar destekli muhasebe" kanıt sayılmaz).
   Şu ifadelerden biri aranır:
   - bölümün tam adı ("bilgisayar mühendisliği");
   - kadro unvanı ("bilgisayar mühendisi", "mühendis (bilgisayar)");
   - genel şart ("herhangi bir lisans bölümü", "mühendislik fakültelerinin bölümleri").

   Bunlardan hiçbiri bulunmazsa ilan elenir. Şart metni okunamayan ilan, başlığı alanınla ilgiliyse
   "Kontrol et" olur, değilse elenir.
2. **Denetçi** (`ilan_takip/denetci.py`): Seçicinin bulduğu her ilanda bölümün geçtiği kadro satırını ayırıp
   yeniden kontrol eder:
   - Bölüm sınav konuları arasında mı geçiyor?
   - Kadro yüksek lisans ya da doktora istiyor mu?
   - Kadro lise ya da önlisans düzeyinde mi?
   - Deneyim şartı var mı?

   Sonuç üç türlüdür:
   - geçen ilan **onay** alır ve kanıt cümlesi kartta gösterilir;
   - şüpheli olan **Kontrol et** olur;
   - uymayan "Denetçi: …" gerekçesiyle elenir.

   Profilde **mesleki deneyim** boşsa, deneyim isteyen ilanlar (sözleşmeli bilişim personeli gibi) elenmez,
   "Kontrol et" olur.

## Bilinmesi gerekenler
- Şart metinleri otomatik okunur. **Başvurmadan önce ilanın aslını mutlaka okuyun.**
- Görev, bilgisayar açıkken çalışır. Bilgisayar o saatte kapalıysa açılınca çalışır.
- ilan.gov.tr'den yalnız başlık, kurum ve il alınır. Taranmış (resim) PDF'lerin metni okunamaz; bu ilanlar "detay yok" notuyla gelir.
- Siteler yapılarını değiştirirse ilgili kaynak "okunamadı" olarak özette görünür; diğerleri çalışmaya devam eder.
- Kayıtlar `veri/calisma.log` dosyasında, raporlar `veri/rapor/` klasöründe.

## Bulut sürümü: bilgisayar kapalıyken de telefona bildirim (birden çok kişi)

Tarama her gün GitHub'ın sunucularında (GitHub Actions, ücretsiz) yapılır. Siteler bir kez taranır, sonra
**her kişi kendi profiline göre** ayrı değerlendirilir; her kişinin sonucu kendi anahtarıyla şifrelenip GitHub Pages'te
yayınlanır ve o kişinin telefonuna, kendi bildirim saatinde doğrudan bildirim (Web Push) gelir. Başka uygulama gerekmez.
iPhone'da iOS 16.4 veya üstü gerekir.

**Gizlilik:** Depo herkese açıktır ama içinde yalnız kod vardır. Profiller, anahtarlar ve bildirim kodları GitHub'ın
*gizli ayarlarında* (Secrets) durur. Her kişinin sonuç dosyası ayrı anahtarla AES-256 ile şifrelidir: kimse başkasının
listesini göremez. Anahtarlar bilgisayarda `bulut_ayar.json` dosyasındadır (depoya yüklenmez).

### Kurulum (bir kez, `gh auth login` yapılmış olmalı)

```
gh auth refresh -h github.com -s workflow
python bulut/kurulum.py kur kamu-ilan-takip
```

### Engellenen siteler: hibrit çalışma

Kariyer Kapısı ve SBB Kamu İlan, GitHub'ın yurt dışındaki sunucularından gelen erişimi kabul etmiyor
(İŞKUR ve ilan.gov.tr sorunsuz). Bu yüzden **bilgisayar açıkken** her günlük taramada bu iki sitenin ilanları
(şart metinleriyle birlikte) şifrelenip depodaki `havuz` dalına gönderilir ve bulut taraması yeniden başlatılır;
bulut bunları kendi taramasına ekler. Bilgisayar 36 saatten uzun süre kapalı kalırsa bulut yalnız İŞKUR ve
ilan.gov.tr ile çalışır ve listede/bildirimde bu iki sitenin eklenemediğini yazar.

### Kişi ve telefon ekleme: bilgisayardaki uygulamada 📱 Telefonlar sekmesi

1. **+ Kişi ekle**: ad, eğitim, bölüm, KPSS, iller, bildirim saati. (Senin profilin = Profil sekmesi.)
2. Kişinin kartında **📱 Telefona kur (QR)**: kişi QR'ı iPhone kamerasıyla okutup **Safari**'de açar
   (yanında değilse QR'ın ekran görüntüsünü gönder). **Paylaş → Ana Ekrana Ekle**.
3. Ana ekrandaki **Kamu İlan** simgesinden açıp **🔔 Bildirimleri aç → İzin Ver**.
4. Çıkan **bildirim kodunu** kopyalayıp sana gönderir; kartta **🔔 Bildirim kodu ekle**'ye yapıştır.
5. **📱 Tüm telefonlara deneme bildirimi** ile kontrol et.

Aynı kişinin birden çok telefonu olabilir (her telefon için 2–4. adımlar). Yeni eklenen kişinin listesi bir sonraki
taramada gelir; hemen istersen **☁️ Şimdi bulutta tara**.

İş akışı her saat uyanır; Türkiye saatiyle bir kişinin bildirim saati geçtiyse ve o gün ona bildirim yapılmadıysa tarar
(GitHub zamanlanmış işleri birkaç dakika–yarım saat gecikmeli başlatabilir).
Komut satırı karşılıkları: `python bulut/kurulum.py kisiler | adres <kişi> | abone-ekle <kişi> | esitle | tara | deneme`.
