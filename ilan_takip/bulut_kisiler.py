"""Bulut sürümünde kişiler (çoklu profil).

Her kişinin kendi profili, kendi şifreleme anahtarı ve kendi telefon abonelikleri vardır.
Bilgisayarda bulut_ayar.json'da saklanır; GitHub'a tek bir gizli ayar (PROFILLER_JSON) olarak gönderilir.
"Ben" kişisinin profili her zaman bilgisayardaki profil.json'dur.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import subprocess
from pathlib import Path

from . import bulut
from .profile import Profil

BEN = "ben"
_PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def dosya_adi(anahtar: str) -> str:
    """Kişinin şifreli sonuç dosyasının adı: anahtardan türetilir, anahtarı bilen telefon bulur."""
    return hashlib.sha256(bulut.b64u_coz(anahtar)).hexdigest()[:24]


def profil_coz(ham: dict) -> Profil:
    return Profil(**{k: v for k, v in ham.items() if k in Profil.__dataclass_fields__})


class Kisiler:
    def __init__(self, proje: Path):
        self.proje = proje
        self.yol = proje / "bulut_ayar.json"

    # ------------------------------------------------------------ ayar dosyası
    def var(self) -> bool:
        return self.yol.exists() and bool(self.oku().get("depo"))

    def oku(self) -> dict:
        a = json.loads(self.yol.read_text(encoding="utf-8")) if self.yol.exists() else {}
        if "kisiler" not in a and a.get("site_anahtar"):   # tek profilli eski kurulumdan geçiş
            a["kisiler"] = {BEN: {"ad": "Ben", "anahtar": a.pop("site_anahtar"),
                                  "aboneler": a.pop("aboneler", [])}}
        a.setdefault("kisiler", {})
        return a

    def yaz(self, a: dict) -> None:
        gecici = self.yol.with_suffix(".tmp")
        gecici.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
        gecici.replace(self.yol)

    # ------------------------------------------------------------ kişiler
    def profil(self, kimlik: str, a: dict | None = None) -> Profil:
        a = a or self.oku()
        if kimlik == BEN:
            return Profil.yukle(self.proje / "profil.json")
        return profil_coz(a["kisiler"][kimlik]["profil"])

    def adres(self, kimlik: str, a: dict | None = None) -> str:
        a = a or self.oku()
        return f"{a['site_url']}#k={a['kisiler'][kimlik]['anahtar']}"

    def liste(self) -> list[dict]:
        a = self.oku()
        sonuc = []
        for kimlik, k in a["kisiler"].items():
            try:
                p = self.profil(kimlik, a)
                ozet = {"bolum": p.bolum_ham, "egitim": p.egitim, "kpss": p.kpss, "iller": p.iller,
                        "saat": p.bildirim_saati, "yds": p.yds, "deneyim": p.deneyim_yili, "kpss_yili": p.kpss_yili}
            except Exception:
                ozet = {}
            sonuc.append({"kimlik": kimlik, "ad": k.get("ad") or kimlik, "ben": kimlik == BEN,
                          "cihaz": len(k.get("aboneler", [])), "profil": ozet})
        return sonuc

    def ekle_guncelle(self, ad: str, profil: Profil, kimlik: str | None = None) -> str:
        a = self.oku()
        if kimlik and kimlik in a["kisiler"]:
            k = a["kisiler"][kimlik]
        else:
            kimlik = secrets.token_hex(4)
            k = a["kisiler"][kimlik] = {"anahtar": bulut.b64u(secrets.token_bytes(32)), "aboneler": []}
        k["ad"] = (ad or "").strip()[:40] or "Adsız"
        if kimlik != BEN:
            from dataclasses import asdict
            d = asdict(profil)
            for gizli in ("ntfy_konu", "telegram_token", "telegram_chat_id"):
                d[gizli] = ""
            k["profil"] = d
        self.yaz(a)
        return kimlik

    def sil(self, kimlik: str) -> None:
        if kimlik == BEN:
            raise ValueError("Kendi profilin silinemez.")
        a = self.oku()
        a["kisiler"].pop(kimlik, None)
        self.yaz(a)

    def abone_ekle(self, kimlik: str, kod: str) -> int:
        try:
            yeni = json.loads(kod)
        except ValueError:
            yeni = None
        if not (isinstance(yeni, dict) and str(yeni.get("endpoint", "")).startswith("https://")
                and isinstance(yeni.get("keys"), dict)):
            raise ValueError("Bu bir bildirim kodu değil. Telefondaki 'Kodu kopyala' ile alınan metnin tamamını yapıştır.")
        a = self.oku()
        k = a["kisiler"][kimlik]
        # aynı telefon başka kişide kayıtlıysa oradan çıkar
        for diger in a["kisiler"].values():
            diger["aboneler"] = [x for x in diger.get("aboneler", []) if x.get("endpoint") != yeni["endpoint"]]
        k["aboneler"].append({"endpoint": yeni["endpoint"], "keys": yeni["keys"]})
        self.yaz(a)
        return len(k["aboneler"])

    def abonelikleri_temizle(self, kimlik: str) -> None:
        a = self.oku()
        a["kisiler"][kimlik]["aboneler"] = []
        self.yaz(a)

    # ------------------------------------------------------------ GitHub
    def gizli_icerik(self) -> str:
        from dataclasses import asdict
        a = self.oku()
        cikti = {}
        for kimlik, k in a["kisiler"].items():
            p = asdict(self.profil(kimlik, a))
            for gizli in ("ntfy_konu", "telegram_token", "telegram_chat_id"):
                p[gizli] = ""
            cikti[kimlik] = {"ad": k.get("ad", ""), "anahtar": k["anahtar"], "aboneler": k.get("aboneler", []),
                             "profil": p}
        return json.dumps(cikti, ensure_ascii=False, separators=(",", ":"))

    def gh(self, *arg: str, girdi: str | None = None, kontrol: bool = True) -> str:
        r = subprocess.run(["gh", *arg], input=girdi, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=self.proje, creationflags=_PENCERESIZ)
        if kontrol and r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip()[:400] or f"gh {arg[0]} başarısız")
        return r.stdout.strip()

    def esitle(self) -> None:
        """Tüm kişileri GitHub'daki gizli ayara gönderir."""
        a = self.oku()
        self.gh("secret", "set", "PROFILLER_JSON", "--repo", a["depo"], girdi=self.gizli_icerik())

    def tara(self, islem: str = "tara") -> None:
        a = self.oku()
        self.gh("workflow", "run", "tara.yml", "--repo", a["depo"], "-f", f"islem={islem}")
