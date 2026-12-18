"""Bulutta (GitHub Actions) günlük tarama: tara → telefona Web Push özeti → şifreli sonucu siteye yaz.

Kullanım:  python bulut/calistir.py tara   --durum durum.json --site _site
           python bulut/calistir.py deneme                        (yalnız deneme bildirimi)

Ortam değişkenleri (GitHub gizli ayarları):
  PROFIL_JSON       kullanıcı profili (profil.json içeriği)
  SITE_ANAHTAR      sonuçları şifreleyen anahtar (telefonda saklanır)
  VAPID_OZEL / VAPID_ACIK   bildirim gönderici anahtar çifti
  PUSH_ABONELIKLER  telefondaki uygulamanın bildirim abonelikleri (JSON liste)
  SITE_URL          https://<kullanıcı>.github.io/<depo>/
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from ilan_takip import bulut, notify  # noqa: E402
from ilan_takip.profile import Profil  # noqa: E402
from ilan_takip.store import Depo  # noqa: E402

TR = ZoneInfo("Europe/Istanbul")
VERI = KOK / "bulut_veri"
log = logging.getLogger("ilan_takip")


def _profil() -> Profil:
    ham = json.loads(os.environ["PROFIL_JSON"])
    p = Profil(**{k: v for k, v in ham.items() if k in Profil.__dataclass_fields__})
    p.ntfy_konu = ""          # bulutta bildirim doğrudan uygulamaya gider (ntfy gerekmez)
    p.telegram_token = ""
    return p


def _aboneler() -> list[dict]:
    try:
        liste = json.loads(os.environ.get("PUSH_ABONELIKLER") or "[]")
    except ValueError:
        return []
    return [a for a in (liste if isinstance(liste, list) else [liste]) if isinstance(a, dict) and a.get("endpoint")]


def _gonder(baslik: str, govde: str) -> tuple[int, list[str]]:
    aboneler = _aboneler()
    if not aboneler:
        return 0, ["Telefonda bildirim izni henüz verilmedi (abonelik yok)"]
    return bulut.push_gonder(aboneler, baslik, govde, os.environ["VAPID_OZEL"],
                             os.environ.get("SITE_URL") or "https://github.com", url=os.environ.get("SITE_URL", "./"))


def _durum_oku(yol: Path) -> dict:
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def sayfa_olustur() -> str:
    """Telefon sayfası: görünüm (CSS) ve ilan kartı kodu bilgisayardaki uygulamayla ortaktır."""
    kaynak = (KOK / "web" / "index.html").read_text(encoding="utf-8")
    stil = kaynak.split("<style>", 1)[1].split("</style>", 1)[0]
    kart = kaynak[kaynak.index("function kart("): kaynak.index("function ilanlariCiz(")]
    sablon = (KOK / "bulut" / "site" / "index.html").read_text(encoding="utf-8")
    return sablon.replace("/*STIL*/", stil).replace("/*KART*/", kart)


def _site_yaz(site: Path, p: Profil, meta: dict) -> None:
    site.mkdir(parents=True, exist_ok=True)
    for f in (KOK / "bulut" / "site").iterdir():
        shutil.copy(f, site / f.name)
    (site / "index.html").write_text(sayfa_olustur(), encoding="utf-8")
    for ad in ("apple-touch-icon.png", "simge-192.png", "simge-512.png", "simge.svg"):
        shutil.copy(KOK / "web" / ad, site / ad)
    (site / "ayar.json").write_text(json.dumps({"vapid": os.environ.get("VAPID_ACIK", "")}), encoding="utf-8")
    son = VERI / "son.json"
    sonuc = json.loads(son.read_text(encoding="utf-8")) if son.exists() else None
    if sonuc:
        sonuc.pop("ilanlar", None)   # büyük ve telefonda gereksiz
    veri = {"sonuc": sonuc, "meta": meta,
            "profil": {"egitim": p.egitim, "bolum": p.bolum_ham, "kpss": p.kpss, "yds": p.yds,
                       "deneyim": p.deneyim_yili, "iller": p.iller, "saat": p.bildirim_saati}}
    (site / "veri.json").write_text(json.dumps(bulut.sifrele(veri, os.environ["SITE_ANAHTAR"])), encoding="utf-8")


def tara(durum_yolu: Path, site: Path) -> int:
    from ilan_takip.runner import calistir

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", stream=sys.stdout)
    p = _profil()
    durum = _durum_oku(durum_yolu)
    simdi = datetime.now(TR)
    bugun = simdi.date().isoformat()

    # Bildirim geçmişi durum dosyasında saklanır (önbellek silinse de aynı ilan iki kez bildirilmesin)
    VERI.mkdir(exist_ok=True)
    depo = Depo(VERI / "ilanlar.db")
    sinir = (simdi - timedelta(days=120)).date().isoformat()
    bildirilen = {k: t for k, t in (durum.get("bildirilen") or {}).items() if t >= sinir}
    for k in bildirilen:
        depo.bildirildi(k, "")

    sonuc = calistir(p, VERI, gonder=False)
    meta = {"son_deneme": simdi.isoformat(timespec="minutes"), "abone": len(_aboneler()),
            "bildirim": None, "bildirim_hatalari": []}

    if sonuc["toplam"]:
        baslik, govde = notify.ozet_metni(p, sonuc["yeni"], sonuc["hatalar"])
        gonderilen, hatalar = _gonder(baslik, govde)
        meta.update(bildirim={"zaman": simdi.isoformat(timespec="minutes"), "baslik": baslik,
                              "cihaz": gonderilen}, bildirim_hatalari=hatalar)
        if gonderilen:
            for s in sonuc["yeni"] + sonuc.get("kopyalar", []):
                bildirilen[s.ilan.kimlik] = bugun
        durum["son_calisma"] = bugun
        log.info("Bildirim: %d cihaz; %s", gonderilen, "; ".join(hatalar) or "hata yok")
    else:
        durum.setdefault("hatali", {})[bugun] = durum.get("hatali", {}).get(bugun, 0) + 1
        log.warning("Hiçbir site okunamadı; bir saat sonra yeniden denenecek.")

    durum["bildirilen"] = bildirilen
    durum["hatali"] = {g: n for g, n in (durum.get("hatali") or {}).items() if g >= sinir}
    durum_yolu.write_text(json.dumps(durum, ensure_ascii=False, indent=0), encoding="utf-8")
    _site_yaz(site, p, meta)
    return 0


def deneme() -> int:
    gonderilen, hatalar = _gonder("Kamu İlan Takip", "Deneme bildirimi: bildirimler telefonuna doğrudan geliyor. ✅")
    print(f"Gönderilen: {gonderilen}", *hatalar, sep="\n")
    return 0 if gonderilen else 1


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("islem", choices=["tara", "deneme"])
    a.add_argument("--durum", default="durum.json")
    a.add_argument("--site", default="_site")
    g = a.parse_args()
    return tara(Path(g.durum), Path(g.site)) if g.islem == "tara" else deneme()


if __name__ == "__main__":
    raise SystemExit(main())
