# Kamu İlan Takip — Plan

## Amaç
4 resmi kaynaktaki kamu personel alım ilanlarını her gün toplamak, kullanıcının
profiline (KPSS puanları, il, bölüm, eğitim düzeyi, YDS, yaş, ilan türü…) göre
elemek ve uyanları telefona anlık bildirim olarak göndermek.

## 1. Veri kaynakları (17.12.2026'da incelendi)

| Kaynak | Liste nasıl alınıyor | Detay (şart metni) | Not |
|---|---|---|---|
| kariyerkapisi.gov.tr/isealim | Herkese açık JSON API: `POST api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimPage` | `POST /api/ilan/GetIlanPreviewPublic {ilanGuid}` → tam ilan metni | En zengin kaynak: KPSS türü, taban puan ve yaş şartı metinde var |
| kamuilan.sbb.gov.tr | Ana sayfa HTML (ASP.NET), ~190 ilan kartı | `ilanDetay.aspx?kod=…` → PDF (Referer başlığı gerekiyor), pypdf ile metin | `kod` her oturumda değişiyor → tekilleştirme kurum+başlık+tarih ile |
| iskur.gov.tr | HTML tablo, il başına sayfa (`?idId=ankara&il=Ankara`); memur + kurum dışı işçi | Satırdaki PDF dosyası → pypdf | Merkezî kurumlar Ankara altında listeleniyor → Ankara memur sayfası hep taranır |
| ilan.gov.tr | Angular uygulaması; API doğrudan çağrıya 403 veriyor | — (yalnız başlık/kurum/il) | Sayfa gerçek tarayıcıyla (Playwright, headless) açılıp DOM'dan okunuyor. Playwright yoksa bu kaynak atlanır |

## 2. Kullanıcı profili (kurulum sihirbazı ile alınır → `profil.json`)
- Eğitim düzeyi: lise / önlisans / lisans / yüksek lisans / doktora
- Mezun olunan bölüm(ler) + eş anlamlı anahtar kelimeler (ör. "bilgisayar mühendisliği" → yazılım, bilgisayar bilimleri…)
- KPSS puanları: puan türü → puan (P3, P93, P94, P1…P48, P10, P121…) ve sınav yılı
- Yabancı dil: YDS / YÖKDİL / e-YDS puanı (yoksa 0)
- Doğum yılı (yaş sınırı kontrolü: "35 yaşını doldurmamış", "36 yaşından gün almamış")
- Tercih edilen iller (boş = tüm Türkiye) ve il belirtilmeyen ilanların gösterilip gösterilmeyeceği
- İlan türleri: memur, sözleşmeli, işçi, akademik, uzman yardımcısı/müfettiş (kariyer), engelli, görevde yükselme
- Dahil anahtar kelimeler (ör. "bilişim", "mühendis") ve hariç kelimeler (ör. "güvenlik görevlisi")
- Katılık: `sıkı` (bölüm metinde bulunamazsa ele) / `esnek` (puanla sırala, sadece kesin uymayanları ele)
- Bildirim kanalı: ntfy.sh konusu (ücretsiz, hesapsız) ve/veya Telegram bot

## 3. Eleme mantığı (`ilan_takip/filters.py`)
Her ilan için başlık + detay metni Türkçe karakterleri sadeleştirilerek taranır. Kesin eleme nedenleri:
1. Son başvuru tarihi geçmiş
2. Hariç kelime geçiyor
3. İlan türü kullanıcının seçmediği bir tür (ör. engelli ilanı, işçi ilanı)
4. İl bilgisi var ve tercih edilen illerde değil
5. Metin eğitim düzeyi belirtiyor ve kullanıcının düzeyi yok
6. Metin KPSS puan türü ve taban puan veriyor; kullanıcının o türde puanı yok veya düşük
7. YDS/YÖKDİL şartı var ve kullanıcının puanı yetersiz
8. Yaş sınırı aşılıyor
9. Sıkı modda: metin bölüm sayıyor ama kullanıcının bölümü yok ("herhangi bir bölüm" ifadesi geçerlidir)

Kalan ilanlar 0–100 arası puanlanır (bölüm eşleşmesi, il eşleşmesi, anahtar kelime, KPSS eşleşmesi)
ve bildirimde gerekçeleriyle gösterilir: `✓ KPSSP3 ≥ 70 (senin 82)`, `✓ bölüm: bilgisayar`, `? il belirtilmemiş`.

## 4. Mimari
```
kamu-ilan-takip/
  main.py                 # CLI: kurulum | calistir | test-bildirim | zamanla | profil
  ilan_takip/
    models.py             # Ilan veri sınıfı
    text.py               # Türkçe normalizasyon, tarih ayrıştırma, il listesi
    profile.py            # Kurulum sihirbazı, profil.json okuma/yazma
    sources/              # kariyerkapisi.py, sbb.py, iskur.py, ilangov.py
    details.py            # Detay metni (API / PDF) indirme
    filters.py            # Eleme + puanlama
    store.py              # SQLite: görülen ilanlar, detay önbelleği
    notify.py             # ntfy.sh + Telegram
    report.py             # Günlük HTML raporu (rapor/son.html)
    scheduler.py          # Windows Görev Zamanlayıcı kaydı
```
- Her çalıştırmada yalnız **yeni** (daha önce bildirilmemiş) ve uyan ilanlar bildirilir; detaylar önbelleğe alınır.
- Bir kaynak çökerse diğerleri devam eder; hata özeti bildirime eklenir.
- Siteler nazikçe taranır: istekler arasında kısa bekleme, günde bir çalışma.

## 5. Zamanlama
`python main.py zamanla 09:00` → Windows Görev Zamanlayıcı'da her gün belirtilen saatte `calistir` görevi.
(Bilgisayar kapalıysa çalışmaz; "kaçırılan görevi ilk fırsatta çalıştır" ayarı açılır.)

## 6. Telefona bildirim
- **ntfy** (önerilen): Telefona ntfy uygulaması (Android/iOS) kurulur, sihirbazın ürettiği tahmin edilemez konu adına abone olunur. Hesap gerekmez.
- **Telegram** (isteğe bağlı): @BotFather'dan bot token + chat id.

## 7. Sınırlar
- Şart metni okuma sezgiseldir (regex); emin olunamayan durumlarda ilan elenmez, "?" ile işaretlenir.
- ilan.gov.tr detay metni alınmaz; yalnız başlık/il üzerinden eleme yapılır.
- SBB detay bağlantıları oturuma bağlı olduğu için bildirimdeki bağlantı ana sayfaya yönlenebilir.
