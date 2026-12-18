"""Bulutta (GitHub Actions) günlük tarama: siteleri bir kez tara → her kişiyi kendi profiline göre değerlendir →
sırası gelen kişilerin telefonlarına Web Push özeti → her kişinin şifreli sonucunu siteye yaz.

Kullanım:  python bulut/calistir.py tara   --durum durum.json --site _site
           python bulut/calistir.py deneme                        (tüm telefonlara deneme bildirimi)

Ortam değişkenleri (GitHub gizli ayarları):
  PROFILLER_JSON    {kimlik: {ad, anahtar, aboneler, profil}}  (bilgisayardaki kurulum gönderir)
  VAPID_OZEL / VAPID_ACIK   bildirim gönderici anahtar çifti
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
sys.path.insert(0, str(KOK / "bulut"))

from ilan_takip import bulut, notify  # noqa: E402
from ilan_takip.bulut_kisiler import dosya_adi, profil_coz  # noqa: E402
from zaman import sirasi_gelenler  # noqa: E402

TR = ZoneInfo("Europe/Istanbul")
VERI = KOK / "bulut_veri"
log = logging.getLogger("ilan_takip")


def _kisiler() -> dict:
    kisiler = json.loads(os.environ.get("PROFILLER_JSON") or "{}")
    for k in kisiler.values():
        k["aboneler"] = [a for a in k.get("aboneler") or [] if isinstance(a, dict) and a.get("endpoint")]
    return kisiler


def _gonder(aboneler: list[dict], baslik: str, govde: str) -> tuple[int, list[str]]:
    if not aboneler:
        return 0, ["Bu kişinin telefonunda bildirim izni henüz kaydedilmedi"]
    site = os.environ.get("SITE_URL") or "https://github.com"
    return bulut.push_gonder(aboneler, baslik, govde, os.environ["VAPID_OZEL"], site, url=site)


HAVUZ_EN_ESKI_SAAT = 36


def havuz_oku(yol: Path) -> tuple[list, str]:
    """Bilgisayarın gönderdiği (bulutun okuyamadığı sitelerin) ilanları; 36 saatten eskiyse kullanılmaz."""
    from datetime import date
    from ilan_takip.models import Ilan
    anahtar = os.environ.get("HAVUZ_ANAHTAR")
    if not (anahtar and yol.exists()):
        return [], ""
    try:
        veri = bulut.coz(json.loads(yol.read_text(encoding="utf-8")), anahtar)
        tarih = datetime.fromisoformat(veri["tarih"])
    except Exception as e:
        log.warning("Bilgisayardan gelen ilanlar okunamadı: %s", e)
        return [], ""
    yas = (datetime.now(TR) - tarih).total_seconds() / 3600
    if yas > HAVUZ_EN_ESKI_SAAT:
        log.info("Bilgisayardan gelen ilanlar %.0f saat önceki; kullanılmıyor.", yas)
        return [], ""
    ilanlar = [Ilan(kaynak=d["kaynak"], baslik=d["baslik"], kurum=d.get("kurum", ""), url=d.get("url", ""),
                    il=d.get("il"), son_tarih=date.fromisoformat(d["son_tarih"]) if d.get("son_tarih") else None,
                    tur=d.get("tur", ""), detay=d.get("detay", "")) for d in veri["ilanlar"]]
    return ilanlar, veri["tarih"]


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


def site_kabugu(site: Path) -> None:
    site.mkdir(parents=True, exist_ok=True)
    (site / "v").mkdir(exist_ok=True)
    for f in (KOK / "bulut" / "site").iterdir():
        shutil.copy(f, site / f.name)
    (site / "index.html").write_text(sayfa_olustur(), encoding="utf-8")
    for ad in ("apple-touch-icon.png", "simge-192.png", "simge-512.png", "simge.svg"):
        shutil.copy(KOK / "web" / ad, site / ad)
    (site / "ayar.json").write_text(json.dumps({"vapid": os.environ.get("VAPID_ACIK", "")}), encoding="utf-8")
    (site / ".nojekyll").write_text("", encoding="utf-8")


def _kisi_dosyasi(site: Path, kisi: dict, sonuc: dict | None, meta: dict) -> None:
    p = kisi["profil"]
    veri = {"sonuc": sonuc, "meta": meta, "ad": kisi.get("ad", ""),
            "profil": {"egitim": p.get("egitim"), "bolum": p.get("bolum_ham"), "kpss": p.get("kpss"),
                       "yds": p.get("yds"), "deneyim": p.get("deneyim_yili"), "iller": p.get("iller"),
                       "saat": p.get("bildirim_saati")}}
    (site / "v" / f"{dosya_adi(kisi['anahtar'])}.json").write_text(
        json.dumps(bulut.sifrele(veri, kisi["anahtar"])), encoding="utf-8")


def tara(durum_yolu: Path, site: Path, havuz_yolu: Path = Path("havuz.json")) -> int:
    from ilan_takip.runner import coklu_calistir

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", stream=sys.stdout)
    kisiler = _kisiler()
    durum = _durum_oku(durum_yolu)
    simdi = datetime.now(TR)
    bugun = simdi.date().isoformat()
    sinir = (simdi - timedelta(days=120)).date().isoformat()
    kd = durum.setdefault("kisiler", {})
    for k in list(kd):          # silinen kişilerin geçmişini at
        if k not in kisiler:
            kd.pop(k)
    for k in kisiler:
        kd.setdefault(k, {})
        kd[k]["bildirilen"] = {i: t for i, t in (kd[k].get("bildirilen") or {}).items() if t >= sinir}

    sirasi_gelen = set(sirasi_gelenler(simdi, kisiler, durum))
    profiller = {k: profil_coz(v["profil"]) for k, v in kisiler.items()}
    ek, ek_tarih = havuz_oku(havuz_yolu)
    toplam, hatalar, sonuclar = coklu_calistir(
        profiller, VERI, {k: set(kd[k]["bildirilen"]) for k in kisiler}, ek, ek_tarih)

    site_kabugu(site)
    if not toplam:
        durum.setdefault("hatali", {})[bugun] = durum.get("hatali", {}).get(bugun, 0) + 1
        log.warning("Hiçbir site okunamadı; bir saat sonra yeniden denenecek.")
    eski_meta = durum.get("meta") or {}
    for kimlik, kisi in kisiler.items():
        s = sonuclar[kimlik]
        meta = dict(eski_meta.get(kimlik) or {})
        meta.update(son_deneme=simdi.isoformat(timespec="minutes"), abone=len(kisi["aboneler"]))
        if toplam and kimlik in sirasi_gelen:
            baslik, govde = notify.ozet_metni(profiller[kimlik], s["yeni"], hatalar)
            gonderilen, bh = _gonder(kisi["aboneler"], baslik, govde)
            meta.update(bildirim={"zaman": simdi.isoformat(timespec="minutes"), "baslik": baslik,
                                  "cihaz": gonderilen}, bildirim_hatalari=bh)
            if gonderilen:
                for x in s["yeni"] + s["kopyalar"]:
                    kd[kimlik]["bildirilen"][x.ilan.kimlik] = bugun
                for d in s["son"]["uygun"]:
                    d["bildirildi"] = True
            kd[kimlik]["son_calisma"] = bugun
            log.info("Kişi %s: bildirim %d cihaz %s", kimlik[:6], gonderilen, "; ".join(bh))
        durum.setdefault("meta", {})[kimlik] = meta
        _kisi_dosyasi(site, kisi, s["son"] if toplam else None, meta)

    durum["meta"] = {k: v for k, v in durum.get("meta", {}).items() if k in kisiler}
    durum["hatali"] = {g: n for g, n in (durum.get("hatali") or {}).items() if g >= sinir}
    durum_yolu.write_text(json.dumps(durum, ensure_ascii=False), encoding="utf-8")
    return 0


def deneme() -> int:
    toplam = 0
    for kimlik, kisi in _kisiler().items():
        n, hatalar = _gonder(kisi["aboneler"], "Kamu İlan Takip",
                             "Deneme bildirimi: bildirimler telefonuna doğrudan geliyor. ✅")
        print(f"{kisi.get('ad') or kimlik}: {n} cihaz", *hatalar, sep="\n  ")
        toplam += n
    return 0 if toplam else 1


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("islem", choices=["tara", "deneme"])
    a.add_argument("--durum", default="durum.json")
    a.add_argument("--site", default="_site")
    a.add_argument("--havuz", default="havuz.json")
    g = a.parse_args()
    return tara(Path(g.durum), Path(g.site), Path(g.havuz)) if g.islem == "tara" else deneme()


if __name__ == "__main__":
    raise SystemExit(main())
