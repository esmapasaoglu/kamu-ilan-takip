"""iskur.gov.tr — kamu memur alım ve kurum dışı kamu işçi alım ilanları (il bazlı tablolar)."""
from __future__ import annotations

import time
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from ..models import Ilan
from ..text import ILLER, il_slug, tarih_coz
from . import pdf_metni

AD = "İŞKUR"
SITE = "https://www.iskur.gov.tr"
SAYFALAR = {
    "memur": "/ilanlar/kamu-memur-alim-ilanlari/",
    "isci": "/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/",
}


def _sayfa(oturum, yol: str, il: str) -> list[Ilan]:
    url = f"{SITE}{yol}?idId={il_slug(il)}&il={quote(il)}"
    r = oturum.get(url, timeout=40)
    r.raise_for_status()
    s = BeautifulSoup(r.text, "html.parser")
    sonuc = []
    for tr in s.select("tr.clickable-row"):
        td = tr.find_all("td")
        if len(td) < 2:
            continue
        tarih_span = td[0].find("span")
        for alt in td[0].select(".sonGunStyle"):
            alt.extract()
        dosya = tr.get("data-file-url") or ""
        sonuc.append(Ilan(
            kaynak=AD,
            baslik=td[1].get_text(" ", strip=True),
            url=urljoin(SITE, dosya) if dosya else url,
            son_tarih=tarih_coz((tarih_span or td[0]).get_text(" ", strip=True)),
            tur="İşçi" if "isci" in yol else "Memur",
            detay_kaynagi={"pdf": urljoin(SITE, dosya)} if dosya else {},
        ))
    return sonuc


def topla(profil, oturum) -> list[Ilan]:
    iller = profil.iller or ILLER
    ilanlar: list[Ilan] = []
    istenen = set(profil.ilan_turleri)
    tara_isci = "isci" in istenen or "engelli" in istenen

    # Merkezi kurumlar memur ilanlarını Ankara altında yayımlar: Ankara her zaman taranır.
    memur_illeri = list(dict.fromkeys(["Ankara", *iller]))
    for il in memur_illeri:
        for ilan in _sayfa(oturum, SAYFALAR["memur"], il):
            # Kullanıcı Ankara'yı seçmediyse Ankara listesindeki ilanları "il belirsiz" say
            ilan.ham_il = il
            ilan.il = il if (il != "Ankara" or "Ankara" in profil.iller) else None
            ilanlar.append(ilan)
        time.sleep(0.5)
    if tara_isci:
        for il in iller:
            for ilan in _sayfa(oturum, SAYFALAR["isci"], il):
                ilan.il = ilan.ham_il = il
                ilanlar.append(ilan)
            time.sleep(0.5)
    return ilanlar


def detay_getir(ilan: Ilan, oturum) -> str:
    pdf = ilan.detay_kaynagi.get("pdf")
    if not pdf:
        return ""
    r = oturum.get(pdf, timeout=60)
    if r.status_code == 200 and r.content[:4] == b"%PDF":
        return pdf_metni(r.content)
    return ""
