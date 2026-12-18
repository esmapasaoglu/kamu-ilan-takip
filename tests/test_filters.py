"""Çalıştır:  python -m pytest tests   (ya da)  python tests/test_filters.py"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ilan_takip.filters import (degerlendir, egitim_duzeyleri, ilan_turleri, kpss_sartlari,  # noqa: E402
                                tekrarlari_birlestir, yas_siniri, yds_esigi)
from ilan_takip.models import Ilan  # noqa: E402
from ilan_takip.profile import Profil, kpss_coz  # noqa: E402
from ilan_takip.text import aralik_son_tarih, norm, tarih_coz  # noqa: E402

BUGUN = date(2026, 12, 17)
HSK = ("ÖSYM tarafından 2026 yılında yapılan Kamu Personel Seçme Sınavı (B) Grubundan; lisans mezunları "
       "KPSSP(3), ön lisans mezunları KPSSP(93) ve lise mezunları KPSSP(94) puan türünden en az 70 puan almış olmak. "
       "36 yaşından gün almamış olmak. Fakültelerin bilgisayar mühendisliği bölümünden mezun olmak.")


def profil(**kw):
    p = Profil(egitim="lisans", bolumler=["bilgisayar muhendisligi"], kpss={"P3": 82.0}, kpss_yili=2026,
               dogum_yili=1998, iller=["Ankara"], ilan_turleri=["memur", "sozlesmeli", "kariyer", "diger"],
               min_puan=0)
    for k, v in kw.items():
        setattr(p, k, v)
    return p


def test_kpss():
    s = kpss_sartlari(norm(HSK))
    assert s == {"P3": 70.0, "P93": 70.0, "P94": 70.0}
    assert kpss_sartlari(norm("KPSS P48 puan türünden 80 ve üzeri puan")) == {"P48": 80.0}
    assert kpss_coz("P3=82,5 kpssp94: 75") == {"P3": 82.5, "P94": 75.0}


def test_diger_ayristiricilar():
    assert yas_siniri(norm(HSK)) == 36
    assert yds_esigi(norm("YDS'den en az (C) düzeyi veya en az 70 puan almış olmak")) == 70
    assert yds_esigi(norm("YDS puanı tercih sebebidir, en az 60")) is None
    assert egitim_duzeyleri(norm("ön lisans mezunu")) == {"onlisans"}
    assert "lisans" not in egitim_duzeyleri(norm("yüksek lisans mezunu"))
    assert tarih_coz("17.12.2026 23:55") == date(2026, 12, 17)
    assert aralik_son_tarih("( 17 Aralık - 4 Ocak)").month == 1


def test_turler():
    assert "engelli" in ilan_turleri(Ilan("x", "TCDD - 47 ENGELLİ - 20 ESKİ HÜKÜMLÜ ALIMI"))
    assert "duyuru" in ilan_turleri(Ilan("x", "İÇİŞLERİ BAKANLIĞI SÜRE UZATIM İLANI"))
    assert "kariyer" in ilan_turleri(Ilan("x", "10 DİYANET İŞLERİ UZMAN YARDIMCISI ALACAK"))


def test_degerlendir():
    ilan = Ilan("Kariyer Kapısı", "HSK - 8 PERSONEL ALIMI", detay=HSK, son_tarih=date(2026, 12, 18))
    s = degerlendir(ilan, profil(), BUGUN)
    assert s.uygun, s.red
    assert any("KPSSP3" in g for g in s.gerekceler)
    assert not degerlendir(ilan, profil(kpss={"P3": 65.0}), BUGUN).uygun          # puan düşük
    assert not degerlendir(ilan, profil(kpss={"P10": 90.0}), BUGUN).uygun         # tür uymuyor
    assert not degerlendir(ilan, profil(dogum_yili=1980), BUGUN).uygun            # yaş
    eski = Ilan("x", "eski ilan", son_tarih=date(2026, 12, 1))
    assert "geçmiş" in degerlendir(eski, profil(), BUGUN).red
    bursa = Ilan("x", "BURSA BÜYÜKŞEHİR BELEDİYESİ 5 MEMUR ALACAK")
    assert degerlendir(bursa, profil(), BUGUN).red == "il: Bursa"
    ege = Ilan("x", "EGE ÜNİVERSİTESİ 273 SÖZLEŞMELİ PERSONEL ALACAK")
    assert degerlendir(ege, profil(), BUGUN).red == "il: İzmir"


def test_birlestir():
    t = date(2027, 1, 4)
    a = degerlendir(Ilan("SBB", "SAĞLIK BAKANLIĞI 9 SÖZLEŞMELİ BİLİŞİM PERSONELİ ALACAK", son_tarih=t), profil(), BUGUN)
    b = degerlendir(Ilan("İŞKUR", "Sağlık Bakanlığı Sözleşmeli Bilişim Personeli Alım İlanı 04.01.2027",
                         son_tarih=t), profil(), BUGUN)
    assert len(tekrarlari_birlestir([a, b])) == 1


if __name__ == "__main__":
    for ad, f in list(globals().items()):
        if ad.startswith("test_"):
            f()
            print("✓", ad)
