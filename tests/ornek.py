"""Testlerde kullanılan örnek profil (gerçek kullanıcı bilgisi değildir)."""
import secrets

from ilan_takip.profile import VARSAYILAN_GORUNUM, Profil, bolum_kelimeleri


def ornek_profil() -> Profil:
    return Profil(
        egitim="lisans", bolum_ham="Bilgisayar Mühendisliği",
        bolumler=bolum_kelimeleri(["Bilgisayar Mühendisliği"]),
        kpss={"P3": 75.0}, kpss_yili=2026, yds=0.0, iller=["Ankara"],
        il_belirsiz="kontrol", tur_gorunum=dict(VARSAYILAN_GORUNUM),
        ntfy_konu=f"kamu-ilan-{secrets.token_hex(5)}", bildirim_saati="09:00")
