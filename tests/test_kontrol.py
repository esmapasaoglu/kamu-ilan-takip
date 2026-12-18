"""Kontrol et görünümü: türü/ili seçime tam uymayan ilanlar elenmez, işaretlenir."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ilan_takip.filters import degerlendir  # noqa: E402
from ilan_takip.models import Ilan  # noqa: E402
from ornek import ornek_profil as baslangic_profili  # noqa: E402

B = date(2026, 12, 17)
DT = "Bilgisayar Mühendisliği lisans programından mezun olmak."


def test_kontrol():
    p = baslangic_profili()
    p.min_puan = 0
    isci = degerlendir(Ilan("x", "ANKARA BÜYÜKŞEHİR BELEDİYESİ SÜREKLİ İŞÇİ ALIMI", il="Ankara", detay=DT), p, B)
    assert isci.uygun and any("işçi" in k for k in isci.kontrol), isci
    memur = degerlendir(Ilan("x", "ADALET BAKANLIĞI BİLGİSAYAR MÜHENDİSİ MEMUR ALIMI", il="Ankara"), p, B)
    assert memur.uygun and not memur.kontrol, memur
    merkezi = degerlendir(Ilan("x", "TARIM VE ORMAN BAKANLIĞI SÖZLEŞMELİ BİLİŞİM PERSONELİ ALIMI", detay=DT), p, B)
    assert merkezi.uygun and merkezi.kontrol == ["İl belirtilmemiş / merkezi ilan"], merkezi
    p.tur_gorunum["isci"] = "gizle"
    assert not degerlendir(Ilan("x", "SÜREKLİ İŞÇİ ALIMI", il="Ankara", detay=DT), p, B).uygun
    assert not degerlendir(Ilan("x", "MEMUR ALIMI", il="İzmir", detay=DT), p, B).uygun


if __name__ == "__main__":
    test_kontrol()
    print("✓ test_kontrol")
