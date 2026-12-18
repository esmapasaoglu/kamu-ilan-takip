"""Windows kısayolları: masaüstü simgesi ve (telefon erişimi açıkken) oturum açılışında başlatma."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_PS = r"""
param($lnk, $hedef, $arg, $klasor, $simge, $aciklama)
$k = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$k.TargetPath = $hedef
$k.Arguments = $arg
$k.WorkingDirectory = $klasor
$k.IconLocation = $simge
$k.Description = $aciklama
$k.WindowStyle = 7
$k.Save()
"""
_PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BASLANGIC_ADI = "Kamu İlan Takip (telefon erişimi).lnk"


def _pythonw() -> Path:
    p = Path(sys.executable).with_name("pythonw.exe")
    return p if p.exists() else Path(sys.executable)


def _klasor(ad: str) -> Path:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", f"[Environment]::GetFolderPath('{ad}')"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=_PENCERESIZ)
    yol = r.stdout.strip()
    if not yol:
        raise RuntimeError(f"{ad} klasörü bulunamadı")
    return Path(yol)


def olustur(lnk: Path, proje: Path, ek_arg: str = "", aciklama: str = "") -> None:
    betik = proje / "veri" / "kisayol.ps1"
    betik.parent.mkdir(exist_ok=True)
    betik.write_text(_PS, encoding="utf-8-sig")
    try:
        arg = f'"{proje / "baslat.pyw"}"' + (f" {ek_arg}" if ek_arg else "")
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(betik),
                            str(lnk), str(_pythonw()), arg, str(proje), str(proje / "web" / "simge.ico"),
                            aciklama or "Kamu personel alım ilanlarını takip eder"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=_PENCERESIZ)
    finally:
        betik.unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "bilinmeyen hata").strip()[:300])


def masaustu(proje: Path) -> Path:
    lnk = _klasor("Desktop") / "Kamu İlan Takip.lnk"
    olustur(lnk, proje)
    return lnk


def baslangic_ayarla(proje: Path, acik: bool) -> None:
    """Açıkken Windows oturumu açılınca sunucu arka planda (tarayıcı açmadan) başlar."""
    lnk = _klasor("Startup") / BASLANGIC_ADI
    if acik:
        olustur(lnk, proje, "--acma", "Kamu İlan Takip: telefondan erişim için arka planda çalışır")
    elif lnk.exists():
        os.remove(lnk)
