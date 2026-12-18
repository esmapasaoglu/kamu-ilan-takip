"""kariyerkapisi.gov.tr/isealim — sitenin kendi kullandığı herkese açık JSON API."""
from __future__ import annotations

import re

from ..models import Ilan
from ..text import tarih_coz

AD = "Kariyer Kapısı"
API = "https://api.kariyerkapisi.gov.tr/api"
SITE = "https://kariyerkapisi.gov.tr"
_HDR = {"Origin": SITE, "Referer": SITE + "/isealim"}


def topla(profil, oturum) -> list[Ilan]:
    r = oturum.post(f"{API}/ilan/GetIseAlimPage", headers=_HDR, timeout=40,
                    json={"krM_ID": 0, "searchText": "", "il": "0", "ilanTuru": "0"})
    r.raise_for_status()
    ilanlar = []
    for x in r.json().get("searchIlan") or []:
        if (x.get("sonDurumu") or "Aktif") != "Aktif":
            continue
        guid = x.get("guid")
        url = x.get("basvuruLinki") or f"{SITE}/IlanDetay?i={guid}"
        if x.get("basvuruLinki"):
            url = f"{SITE}/IlanDetay?i={guid}"  # detay sayfası her zaman mevcut
        ilanlar.append(Ilan(
            kaynak=AD,
            baslik=(x.get("ilanBaslik") or "").strip(),
            kurum=" / ".join(p for p in [x.get("kurumAdi", "").strip(), (x.get("birimAdi") or "").strip()] if p),
            url=url,
            son_tarih=tarih_coz(x.get("bitTarih") or ""),
            tur=x.get("ilanTuru") or "",
            detay_kaynagi={"guid": guid},
        ))
    return ilanlar


def _bbcode_temizle(s: str) -> str:
    s = re.sub(r"\[/?[a-zA-Z]+(=[^\]]*)?\]", " ", s or "")
    return re.sub(r"<[^>]+>", " ", s)


def detay_getir(ilan: Ilan, oturum) -> str:
    guid = ilan.detay_kaynagi.get("guid")
    if not guid:
        return ""
    r = oturum.post(f"{API}/ilan/GetIlanPreviewPublic", json={"ilanGuid": guid}, headers=_HDR, timeout=40)
    if r.status_code != 200 or not r.content:
        return ""
    d = r.json()
    parcalar = [d.get("ilanMetni") or ""]
    # Bazı ilanlarda kadro tablosu "alt ilan"larda; varsa ekle (başarısızlık önemsiz)
    try:
        r2 = oturum.post(f"{API}/altilan/GetAltIlanInfoByIlanIdPublic", json={"ilanGuid": guid},
                         headers=_HDR, timeout=40)
        if r2.status_code == 200 and r2.content:
            alt = r2.json()
            if isinstance(alt, list):
                for a in alt:
                    parcalar.append(" ".join(str(v) for v in a.values() if isinstance(v, (str, int, float))))
    except Exception:
        pass
    return _bbcode_temizle("\n".join(parcalar))
