"""Seçici + denetçi: yalnız 'bilgisayar' kelimesi geçen ilanlar gelmemeli.

Metin parçaları gerçek ilanlardan (kısaltılarak) alınmıştır.
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ilan_takip.denetci import denetle  # noqa: E402
from ilan_takip.filters import degerlendir  # noqa: E402
from ilan_takip.models import Ilan  # noqa: E402
from ornek import ornek_profil as baslangic_profili  # noqa: E402

B = date(2026, 12, 17)


def _p(**ek):
    p = baslangic_profili()
    p.min_puan = 0
    for k, v in ek.items():
        setattr(p, k, v)
    return p


def _karar(baslik, detay, p=None):
    """(seçici uygun mu, denetçi kararı, denetim) döner."""
    p = p or _p()
    s = degerlendir(Ilan("x", baslik, il="Ankara", detay=detay), p, B)
    if not s.uygun:
        return False, None, s.red
    d = denetle(s, p)
    return True, d.karar, d


def test_tek_kelime_yetmez():
    # Sınava bilgisayar getirmek yasak / bilgisayar çıktısı: bölüm şartı değil
    ndk = "Giriş sınavına bilgisayar, tablet bilgisayar, hesap makinesi, cep telefonu getirilmeyecektir. Lisans mezunu olmak."
    assert _karar("Nükleer Düzenleme Kurumu Personel Alımı", ndk)[0] is False
    mucur = "KPSS sonuç belgesinin ÖSYM sitesinden alınan doğrulama kodlu bilgisayar çıktısı. Lisans mezunu olmak."
    assert _karar("MUCUR BELEDİYE BAŞKANLIĞI 1 MEMUR ALACAK", mucur)[0] is False


def test_onlisans_bilgisayar_programlari():
    metin = ("Muhasebe, bilgisayar destekli muhasebe, bilgisayarlı muhasebe ve vergi uygulamaları önlisans "
             "programlarının birinden mezun olmak. Bilgisayar teknolojisi, bilgisayar donanımı önlisans.")
    assert _karar("TARIM VE ORMAN BAKANLIĞI 128 SÖZLEŞMELİ PERSONEL", metin)[0] is False


def test_listelenen_programlardan_biri_genel_sart_degil():
    metin = "Hayvansal Üretim, Zootekni, Süt Teknolojisi lisans programlarının birinden mezun olmak."
    assert _karar("TARIM VE ORMAN BAKANLIĞI SÖZLEŞMELİ PERSONEL", metin)[0] is False


def test_bolum_satiri_onay():
    tpao = ("2 KPSSP3 Bilgisayar Mühendisliği Bilgisayar Mühendisi (Kod.113M) Sınav ilan tarihi itibariyle "
            "35 yaşını doldurmamış olmak, üniversitelerin Bilgisayar Mühendisliği lisans programından mezun olmak")
    uygun, karar, d = _karar("TÜRKİYE PETROLLERİ A.O. LİSANS MEZUNU PERSONEL ALACAK", tpao)
    assert uygun and karar == "onay" and "Bilgisayar Mühendisliği" in d.kanit, d


def test_yuksek_lisans_isteyen_kadro():
    metin = ("Ortak Dersler Bölümü Öğr. Gör. (Ders Verecek) 1 1 -Bilgisayar Mühendisliği lisans mezunu olmak. "
             "Tezli yüksek lisans yapmış olmak.")
    uygun, karar, d = _karar("ÜNİVERSİTESİ 1 ÖĞRETİM ELEMANI ALACAK", metin)
    assert uygun and karar == "red" and "yüksek lisans" in d.neden, d
    # Yüksek lisanslı kullanıcı için engel değil
    assert _karar("ÜNİVERSİTESİ 1 ÖĞRETİM ELEMANI ALACAK", metin, _p(egitim="yukseklisans"))[1] == "onay"


def test_baska_kadronun_yuksek_lisansi_karismaz():
    metin = ("1 Mühendis (Bilgisayar) Bilgisayar Mühendisliği lisans programından mezun olmak.\n"
             "2 Uzman (Ar-Ge) Fizik lisans ve tezli yüksek lisans mezunu olmak.")
    assert _karar("GAZİ ÜNİVERSİTESİ SÖZLEŞMELİ PERSONEL ALACAK", metin)[1] == "onay"


def test_sinav_konusu_degil_sart():
    metin = ("Sınav konuları: veri yapıları, bilgisayar mühendisliği temel konuları, ağlar.\n"
             "İktisat lisans programından mezun olmak.")
    uygun, karar, d = _karar("BAKANLIK UZMAN YARDIMCILIĞI SINAV İLANI", metin)
    assert not uygun or karar == "red", d


def test_bilesik_program_adi():
    metin = "Kontrol ve bilgisayar mühendisliği bölümünden mezun olmak."
    assert _karar("ÜNİVERSİTE SÖZLEŞMELİ PERSONEL", metin)[0] is False


def test_genel_bolum_zayif():
    hsk = ("Veri Hazırlama ve Kontrol İşletmeni kadrosuna başvuracaklar açısından fakülte/yüksekokulların "
           "bilgisayar bölümü, adalet meslek lisesi veya diğer lise ve dengi okulların bilgisayar bölümlerinden mezun olmak")
    uygun, karar, d = _karar("Hakimler ve Savcılar Kurulu Personel Alım İlanı", hsk)
    assert uygun and karar == "kontrol", d


def test_deneyim():
    metin = ("b) Fakültelerin dört yıllık bilgisayar mühendisliği, yazılım mühendisliği bölümlerinden mezun olmak, "
             "c) yazılım geliştirme konusunda en az 3 (üç) yıl mesleki tecrübeye sahip olmak.")
    baslik = "SAĞLIK BAKANLIĞI SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIMI"
    assert _karar(baslik, metin)[1] == "kontrol"                      # deneyim girilmedi
    assert _karar(baslik, metin, _p(deneyim_yili=0))[1] == "red"      # yetmiyor
    assert _karar(baslik, metin, _p(deneyim_yili=4))[1] == "onay"


def test_herhangi_bir_lisans():
    metin = "Dört yıllık herhangi bir lisans programından mezun olmak. KPSS P48 puanı en az 70."
    uygun, karar, d = _karar("BAKANLIK MÜFETTİŞ YARDIMCILIĞI", metin, _p(kpss={"P3": 85, "P48": 80}))
    assert uygun and karar == "onay", d


def _yds(metin):
    from ilan_takip.filters import yds_durumu
    from ilan_takip.text import norm
    return yds_durumu(norm(metin))


def test_yds_tespiti():
    # Harf düzeyi: (D) = 60, (C) = 70
    d = _yds("Son beş yıl içinde İngilizce dilinden YDS / e-YDS'den en az (D) düzeyinde puan almış olmak.")
    assert d["durum"] == "gerekli" and d["esik"] == 60, d
    assert _yds("YDS/e-YDS İngilizce sınavından en az (C) düzeyinde puan almış olmak.")["esik"] == 70
    # Yanındaki istisna cümlesi şartı kaldırmaz
    ssb = ("Son 2 (iki) yıl içerisinde YDS'den İngilizce alanında 70 (yetmiş) puana sahip olmak. %100 İngilizce "
           "eğitim alanlardan yabancı dil belgesi şartı aranmayacaktır.")
    assert _yds(ssb)["durum"] == "gerekli" and _yds(ssb)["esik"] == 70
    # Yalnız sıralama puanına katkı: şart değil
    assert _yds("c) Mevcutsa YDS sonuç belgesi")["durum"] != "gerekli"
    assert _yds("Yabancı dil puanı olmayan veya belge ibraz etmeyen adayın yabancı dil puanı 0 (sıfır) "
                "olarak değerlendirilecektir.")["durum"] != "gerekli"
    assert _yds("KPSS P3 puanının %70'i ve YDS'den aldıkları puanın %30'u toplanır.")["durum"] != "gerekli"
    assert _yds("YDS puanı tercih sebebidir.")["durum"] == "tercih"
    assert _yds("Yabancı dil şartı aranmaz.")["durum"] == "yok"
    assert _yds("Lisans mezunu olmak. KPSS P3 en az 70.")["durum"] == "yok"


def test_yds_isteyen_uygun_olmaz():
    metin = ("Üniversitelerin Bilgisayar Mühendisliği lisans programından mezun olmak, YDS/e-YDS İngilizce "
             "sınavından en az (C) düzeyinde puan almış olmak.")
    s = degerlendir(Ilan("x", "TPAO PERSONEL ALACAK", il="Ankara", detay=metin), _p(), B)
    assert not s.uygun and "YDS" in s.red, s.red
    # YDS'si yeten kullanıcı için uygun
    assert degerlendir(Ilan("x", "TPAO PERSONEL ALACAK", il="Ankara", detay=metin), _p(yds=75), B).uygun


def test_detay_yok():
    assert _karar("ÇAMLIDERE SOSYAL YARDIMLAŞMA VAKFI PERSONEL ALIMI", "")[0] is False
    uygun, karar, _ = _karar("ADALET BAKANLIĞI SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIMI", "")
    assert uygun and karar == "kontrol"


if __name__ == "__main__":
    for ad, f in list(globals().items()):
        if ad.startswith("test_"):
            f()
            print("✓", ad)
