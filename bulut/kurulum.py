"""Bulut sürümünü bilgisayardan kurar ve yönetir (GitHub komut satırı aracı 'gh' gerekir).

  python bulut/kurulum.py kur <depo-adı>        depo oluştur, kodu yükle, gizli ayarları gir, Pages'i aç
  python bulut/kurulum.py kisiler               kişileri listele
  python bulut/kurulum.py adres [kişi]          kişinin telefonda açacağı bağlantı
  python bulut/kurulum.py abone-ekle [kişi]     telefondaki bildirim kodunu ekle (yapıştır, Enter, Ctrl+Z/Ctrl+D)
  python bulut/kurulum.py esitle                kişileri ve profilleri GitHub'a gönder
  python bulut/kurulum.py tara | deneme         buluttaki taramayı / deneme bildirimini hemen başlat

Kişi eklemek, düzenlemek ve QR kodlarını görmek için bilgisayardaki uygulamada 📱 Telefonlar sekmesini kullan.
Anahtarlar ve bildirim abonelikleri yalnız bu bilgisayarda bulut_ayar.json içinde saklanır (depoya yüklenmez).
"""
from __future__ import annotations

import secrets
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from ilan_takip import bulut  # noqa: E402
from ilan_takip.bulut_kisiler import BEN, Kisiler  # noqa: E402

K = Kisiler(KOK)


def _git(*arg: str) -> None:
    subprocess.run(["git", *arg], cwd=KOK, check=True)


def kur(depo_adi: str) -> None:
    a = K.oku()
    if not a.get("vapid_ozel"):
        u = bulut.anahtarlar_uret()
        a.update(vapid_ozel=u["vapid_ozel"], vapid_acik=u["vapid_acik"])
    if BEN not in a["kisiler"]:
        a["kisiler"][BEN] = {"ad": "Ben", "anahtar": bulut.b64u(secrets.token_bytes(32)), "aboneler": []}
    kullanici = K.gh("api", "user", "--jq", ".login")
    depo = f"{kullanici}/{depo_adi}"
    a["depo"] = depo
    a["site_url"] = f"https://{kullanici}.github.io/{depo_adi}/"
    K.yaz(a)

    # 1) Depo ve kod (yükleme gh'nin oturumuyla; iş akışı dosyası için 'workflow' izni gerekir:
    #    gerekirse önce  gh auth refresh -h github.com -s workflow)
    if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=KOK, capture_output=True).returncode != 0:
        _git("init", "-b", "main")
    if K.gh("repo", "view", depo, kontrol=False) == "":
        K.gh("repo", "create", depo, "--public", "--description", "Kamu personel alım ilanlarını takip eder")
    if subprocess.run(["git", "remote", "get-url", "origin"], cwd=KOK, capture_output=True).returncode != 0:
        _git("remote", "add", "origin", f"https://github.com/{depo}.git")
    _git("config", "core.longpaths", "true")
    _git("config", "--replace-all", "credential.https://github.com.helper", "")
    _git("config", "--add", "credential.https://github.com.helper", "!gh auth git-credential")
    _git("add", "-A")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=KOK).returncode != 0:
        _git("commit", "-m", "Kamu İlan Takip bulut sürümü")
    _git("push", "-u", "origin", "main")

    # 2) Gizli ayarlar
    for ad, deger in (("VAPID_OZEL", a["vapid_ozel"]), ("VAPID_ACIK", a["vapid_acik"]), ("SITE_URL", a["site_url"])):
        K.gh("secret", "set", ad, "--repo", depo, girdi=deger)
    K.esitle()

    # 3) GitHub Pages (Actions ile yayın) ve ilk tarama
    K.gh("api", "-X", "POST", f"repos/{depo}/pages", "-f", "build_type=workflow", kontrol=False)
    K.tara("tara")
    print("Kurulum tamam. Telefonda Safari ile şu bağlantıyı aç (kimseyle paylaşma):")
    print(K.adres(BEN))


def _kisi_sec(arg: list[str]) -> str:
    kisiler = K.liste()
    if arg:
        for k in kisiler:
            if arg[0] in (k["kimlik"], k["ad"]):
                return k["kimlik"]
        raise SystemExit(f"'{arg[0]}' adlı kişi yok.")
    if len(kisiler) == 1:
        return kisiler[0]["kimlik"]
    for n, k in enumerate(kisiler, 1):
        print(f"  {n}) {k['ad']}")
    secim = input("Kimin telefonu? Numara yaz: ").strip()
    return kisiler[int(secim) - 1]["kimlik"]


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    islem, arg = sys.argv[1], sys.argv[2:]
    if islem == "kur":
        kur(arg[0] if arg else "kamu-ilan-takip")
    elif islem == "kisiler":
        for k in K.liste():
            p = k["profil"]
            print(f"{k['ad']:<20} {p.get('bolum', '')} · {', '.join(p.get('iller') or []) or 'tüm iller'} · "
                  f"saat {p.get('saat')} · {k['cihaz']} telefon")
    elif islem in ("esitle", "profil"):
        K.esitle()
        print("Kişiler ve profiller buluta gönderildi.")
    elif islem == "abone-ekle":
        kimlik = _kisi_sec(arg)
        print("Telefondaki bildirim kodunu yapıştır, sonra Enter ve Ctrl+Z (Windows) / Ctrl+D ile bitir:")
        n = K.abone_ekle(kimlik, sys.stdin.read().strip())
        K.esitle()
        print(f"Eklendi. Bu kişinin kayıtlı telefon sayısı: {n}")
    elif islem in ("tara", "deneme"):
        K.tara(islem)
        print("Başlatıldı; birkaç dakika içinde tamamlanır.")
    elif islem == "adres":
        print(K.adres(_kisi_sec(arg)))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
