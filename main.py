"""Kamu İlan Takip — komut satırı.

  python main.py kurulum            Profil sihirbazı (KPSS, il, bölüm, bildirim…)
  python main.py profil             Kayıtlı profili göster
  python main.py test-bildirim      Telefona deneme bildirimi gönder
  python main.py calistir           İlanları tara, uyanları bildir (günlük görev bunu çalıştırır)
  python main.py calistir --kuru    Bildirim göndermeden tara, sadece raporu üret
  python main.py calistir --hepsi   Daha önce bildirilenleri de dahil et
  python main.py zamanla 09:00      Her gün 09:00'da otomatik çalıştır (Windows)
  python main.py zamanla-kaldir     Otomatik çalıştırmayı kaldır
  python main.py sifirla            "Bildirildi" kayıtlarını sil
  python main.py web                Bilgisayarda web arayüzünü aç (masaüstü kısayolu bunu çalıştırır)
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

PROJE = Path(__file__).resolve().parent
VERI = PROJE / "veri"
PROFIL = PROJE / "profil.json"

sys.path.insert(0, str(PROJE))

from ilan_takip import notify, scheduler  # noqa: E402
from ilan_takip.profile import Profil, sihirbaz  # noqa: E402


def _profil() -> Profil:
    if not PROFIL.exists():
        print("Önce profil oluşturun:  python main.py kurulum")
        sys.exit(1)
    return Profil.yukle(PROFIL)


def main() -> None:
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description="Kamu personel alım ilanlarını takip eder.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    alt = ap.add_subparsers(dest="komut", required=True)
    alt.add_parser("kurulum")
    alt.add_parser("profil")
    alt.add_parser("test-bildirim")
    c = alt.add_parser("calistir")
    c.add_argument("--kuru", action="store_true", help="bildirim gönderme, yalnız rapor")
    c.add_argument("--hepsi", action="store_true", help="daha önce bildirilenleri de dahil et")
    c.add_argument("-v", "--ayrintili", action="store_true")
    z = alt.add_parser("zamanla")
    z.add_argument("saat", nargs="?", default="09:00")
    alt.add_parser("zamanla-kaldir")
    alt.add_parser("sifirla")
    w = alt.add_parser("web")
    w.add_argument("--acma", action="store_true", help="tarayıcıyı açma")
    a = ap.parse_args()

    if a.komut == "kurulum":
        mevcut = Profil.yukle(PROFIL) if PROFIL.exists() else None
        p = sihirbaz(mevcut)
        p.kaydet(PROFIL)
        print(f"\nProfil kaydedildi: {PROFIL}")
        if notify.kanal_var(p) and input("Telefona deneme bildirimi gönderilsin mi? (E/h): ").strip().lower() in ("", "e", "evet"):
            notify.test(p)
            print("Gönderildi. Telefonunuza düştüyse kurulum tamam.")
        print("Sonraki adımlar:\n  python main.py calistir --kuru   (deneme taraması)\n"
              "  python main.py zamanla 09:00     (her gün otomatik)")

    elif a.komut == "profil":
        print(_profil().ozet())

    elif a.komut == "test-bildirim":
        p = _profil()
        if not notify.kanal_var(p):
            print("Bildirim kanalı ayarlı değil. 'python main.py kurulum' ile ekleyin.")
            sys.exit(1)
        notify.test(p)
        print("Deneme bildirimi gönderildi.")

    elif a.komut == "calistir":
        VERI.mkdir(exist_ok=True)
        logging.basicConfig(
            level=logging.DEBUG if a.ayrintili else logging.INFO,
            format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S",
            handlers=[logging.StreamHandler(sys.stdout),
                      logging.FileHandler(VERI / "calisma.log", encoding="utf-8")])
        from ilan_takip.runner import calistir
        p = _profil()
        sonuc = calistir(p, VERI, gonder=not a.kuru, hepsi=a.hepsi)
        print(f"\n{sonuc['toplam']} ilan tarandı → {len(sonuc['uygun'])} uygun, "
              f"{len(sonuc['yeni'])} yeni" + (" (tek özet bildirim gönderildi)" if sonuc['gonderilen'] or
                                               (not a.kuru and sonuc['toplam']) else "") + ".")
        for s in sonuc["uygun"][:20]:
            print(f"  %{s.puan:>3}  {s.ilan.baslik[:90]}")
            print(f"        {' | '.join(s.gerekceler[:4])}")
        print(f"\nRapor: {sonuc['rapor']}")

    elif a.komut == "zamanla":
        _profil()
        print(scheduler.kur(a.saat, PROJE))

    elif a.komut == "zamanla-kaldir":
        print(scheduler.kaldir())

    elif a.komut == "web":
        from ilan_takip import web
        web.baslat(PROJE, PROFIL, VERI, tarayici_ac=not a.acma)

    elif a.komut == "sifirla":
        from ilan_takip.store import Depo
        VERI.mkdir(exist_ok=True)
        Depo(VERI / "ilanlar.db").sifirla()
        print("Bildirim geçmişi silindi.")


if __name__ == "__main__":
    main()
