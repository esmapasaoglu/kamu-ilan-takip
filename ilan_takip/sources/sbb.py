"""kamuilan.sbb.gov.tr — ana sayfadaki ilan kartları; detay PDF olarak iner."""
from __future__ import annotations

from bs4 import BeautifulSoup

from ..models import Ilan
from ..text import aralik_son_tarih
from . import pdf_metni

AD = "SBB Kamu İlan"
SITE = "https://kamuilan.sbb.gov.tr/"


def topla(profil, oturum) -> list[Ilan]:
    r = oturum.get(SITE, timeout=40)
    r.raise_for_status()
    s = BeautifulSoup(r.text, "html.parser")
    ilanlar, gorulen = [], set()
    for a in s.select("a.xx[href^='ilanDetay']"):
        kurum_el = a.select_one(".alt_p1") or a.select_one(".black")
        baslik_el = a.select_one(".alt_p2") or a.select_one(".patrol")
        if not kurum_el or not baslik_el:
            continue
        tarih_el = baslik_el.find("em") or a.select_one(".h5date")
        tarih_txt = tarih_el.get_text(" ", strip=True) if tarih_el else ""
        if tarih_el and tarih_el.parent is baslik_el:
            tarih_el.extract()
        kurum = kurum_el.get_text(" ", strip=True)
        baslik = baslik_el.get_text(" ", strip=True)
        anahtar = (kurum, baslik, tarih_txt)
        if anahtar in gorulen:          # manşet + zaman çizelgesi aynı ilanı tekrarlar
            continue
        gorulen.add(anahtar)
        ilanlar.append(Ilan(
            kaynak=AD,
            baslik=f"{kurum} {baslik}",
            kurum=kurum,
            url=SITE + a["href"],
            son_tarih=aralik_son_tarih(tarih_txt) if tarih_txt else None,
            detay_kaynagi={"url": SITE + a["href"]},
        ))
    return ilanlar


def detay_getir(ilan: Ilan, oturum) -> str:
    url = ilan.detay_kaynagi.get("url")
    if not url:
        return ""
    # Detay bağlantısı oturuma bağlı; siteden gelen tıklama gibi Referer gönderiyoruz.
    r = oturum.get(url, headers={"Referer": SITE}, timeout=60)
    if r.status_code == 200 and r.content[:4] == b"%PDF":
        return pdf_metni(r.content)
    if "html" in r.headers.get("content-type", ""):
        s = BeautifulSoup(r.text, "html.parser")
        metin = s.get_text(" ", strip=True)
        return "" if "bulunamad" in metin else metin
    return ""
