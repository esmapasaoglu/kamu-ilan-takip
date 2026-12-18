"""Masaüstüne 'Kamu İlan Takip' kısayolu ekler. Klasörü taşırsan yeniden çalıştır."""
import json
from pathlib import Path

from ilan_takip import kisayol

kok = Path(__file__).resolve().parent
try:
    kisayol.masaustu(kok)
    print("Masaüstüne 'Kamu İlan Takip' kısayolu eklendi.")
    ayar = kok / "veri" / "telefon.json"
    if ayar.exists() and json.loads(ayar.read_text(encoding="utf-8")).get("acik"):
        kisayol.baslangic_ayarla(kok, True)
        print("Telefon erişimi için açılışta başlatma kısayolu da yenilendi.")
except Exception as e:
    print("Kısayol eklenemedi:", e)
