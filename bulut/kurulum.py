"""Bulut sürümünü bilgisayardan kurar ve yönetir (GitHub komut satırı aracı 'gh' gerekir).

  python bulut/kurulum.py kur <depo-adı>     depo oluştur, kodu yükle, gizli ayarları gir, Pages'i aç
  python bulut/kurulum.py profil             profil.json'u buluta gönder
  python bulut/kurulum.py abone-ekle         telefondaki bildirim kodunu ekle (yapıştır, Enter, Ctrl+Z/Ctrl+D)
  python bulut/kurulum.py tara               buluttaki taramayı hemen başlat
  python bulut/kurulum.py deneme             telefona deneme bildirimi gönder
  python bulut/kurulum.py adres              telefonda açılacak bağlantıyı göster

Anahtarlar ve bildirim abonelikleri yalnız bu bilgisayarda bulut_ayar.json içinde saklanır (depoya yüklenmez).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from ilan_takip import bulut  # noqa: E402

AYAR = KOK / "bulut_ayar.json"
_PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def gh(*arg: str, girdi: str | None = None, kontrol: bool = True) -> str:
    r = subprocess.run(["gh", *arg], input=girdi, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=KOK, creationflags=_PENCERESIZ)
    if kontrol and r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(arg[:3])}: {(r.stderr or r.stdout).strip()[:400]}")
    return r.stdout.strip()


def ayar_oku() -> dict:
    return json.loads(AYAR.read_text(encoding="utf-8")) if AYAR.exists() else {}


def ayar_yaz(a: dict) -> None:
    AYAR.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")


def bulut_var() -> bool:
    return bool(ayar_oku().get("depo"))


def gizli(ad: str, deger: str, depo: str) -> None:
    gh("secret", "set", ad, "--repo", depo, girdi=deger)


def adres(a: dict | None = None) -> str:
    a = a or ayar_oku()
    return f"{a['site_url']}#k={a['site_anahtar']}"


def profil_gonder(a: dict | None = None) -> None:
    a = a or ayar_oku()
    profil = json.loads((KOK / "profil.json").read_text(encoding="utf-8"))
    gizli("PROFIL_JSON", json.dumps(profil, ensure_ascii=False), a["depo"])


def abone_ekle(kod: str) -> int:
    a = ayar_oku()
    yeni = json.loads(kod)
    if not (isinstance(yeni, dict) and yeni.get("endpoint") and yeni.get("keys")):
        raise ValueError("Bu bir bildirim kodu değil (endpoint/keys yok).")
    aboneler = [x for x in a.get("aboneler", []) if x.get("endpoint") != yeni["endpoint"]] + [yeni]
    a["aboneler"] = aboneler
    ayar_yaz(a)
    gizli("PUSH_ABONELIKLER", json.dumps(aboneler), a["depo"])
    return len(aboneler)


def tetikle(islem: str = "tara") -> None:
    a = ayar_oku()
    gh("workflow", "run", "tara.yml", "--repo", a["depo"], "-f", f"islem={islem}")


def kur(depo_adi: str) -> None:
    a = ayar_oku()
    if not a.get("vapid_ozel"):
        a.update(bulut.anahtarlar_uret())
    kullanici = gh("api", "user", "--jq", ".login")
    depo = f"{kullanici}/{depo_adi}"
    a["depo"] = depo
    a["site_url"] = f"https://{kullanici}.github.io/{depo_adi}/"
    a.setdefault("aboneler", [])
    ayar_yaz(a)

    # 1) Depo ve kod
    if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=KOK, capture_output=True).returncode != 0:
        subprocess.run(["git", "init", "-b", "main"], cwd=KOK, check=True)
    if gh("repo", "view", depo, kontrol=False) == "":
        gh("repo", "create", depo, "--public", "--description", "Kamu personel alım ilanlarını takip eder")
    uzak = subprocess.run(["git", "remote", "get-url", "origin"], cwd=KOK, capture_output=True, text=True)
    if uzak.returncode != 0:
        subprocess.run(["git", "remote", "add", "origin", f"https://github.com/{depo}.git"], cwd=KOK, check=True)
    # Yükleme gh'nin oturumuyla yapılır (iş akışı dosyası için 'workflow' izni gerekir:
    # gerekirse önce  gh auth refresh -h github.com -s workflow)
    subprocess.run(["git", "config", "core.longpaths", "true"], cwd=KOK, check=True)
    subprocess.run(["git", "config", "--replace-all", "credential.https://github.com.helper", ""], cwd=KOK, check=True)
    subprocess.run(["git", "config", "--add", "credential.https://github.com.helper", "!gh auth git-credential"],
                   cwd=KOK, check=True)
    subprocess.run(["git", "add", "-A"], cwd=KOK, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=KOK).returncode != 0:
        subprocess.run(["git", "commit", "-m", "Kamu İlan Takip bulut sürümü"], cwd=KOK, check=True)
    subprocess.run(["git", "push", "-u", "origin", "main"], cwd=KOK, check=True)

    # 2) Gizli ayarlar
    gizli("SITE_ANAHTAR", a["site_anahtar"], depo)
    gizli("VAPID_OZEL", a["vapid_ozel"], depo)
    gizli("VAPID_ACIK", a["vapid_acik"], depo)
    gizli("SITE_URL", a["site_url"], depo)
    gizli("PUSH_ABONELIKLER", json.dumps(a["aboneler"]), depo)
    profil_gonder(a)

    # 3) GitHub Pages (Actions ile yayın)
    gh("api", "-X", "POST", f"repos/{depo}/pages", "-f", "build_type=workflow", kontrol=False)
    tetikle("tara")
    print("Kurulum tamam. Telefonda Safari ile şu bağlantıyı aç (kimseyle paylaşma):")
    print(adres(a))


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    islem = sys.argv[1]
    if islem == "kur":
        kur(sys.argv[2] if len(sys.argv) > 2 else "kamu-ilan-takip")
    elif islem == "profil":
        profil_gonder()
        print("Profil buluta gönderildi.")
    elif islem == "abone-ekle":
        print("Telefondaki bildirim kodunu yapıştır, sonra Enter ve Ctrl+Z (Windows) / Ctrl+D ile bitir:")
        n = abone_ekle(sys.stdin.read().strip())
        print(f"Eklendi. Kayıtlı cihaz sayısı: {n}")
    elif islem in ("tara", "deneme"):
        tetikle(islem)
        print("Başlatıldı; birkaç dakika içinde tamamlanır.")
    elif islem == "adres":
        print(adres())
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
