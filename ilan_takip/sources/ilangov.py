"""ilan.gov.tr — Personel alımı ilanları. Site Angular ile çalıştığı için herkese açık
liste sayfası gerçek bir tarayıcıyla (Playwright, görünmez) açılıp ekrandaki kartlar okunur.
Playwright kurulu değilse bu kaynak atlanır."""
from __future__ import annotations

from ..models import Ilan
from ..text import il_bul

AD = "ilan.gov.tr"
LISTE = "https://www.ilan.gov.tr/ilan/tum-ilanlar/personel-alimi?ats=5"
SAYFA_SAYISI = 4  # sayfa başına 12 ilan

_JS = """
() => [...document.querySelectorAll('a[href^="/ilan/"]')]
  .filter(a => /^\\/ilan\\/\\d+\\//.test(a.getAttribute('href')))
  .map(a => {
    const cols = [...a.querySelectorAll('.search-results-row > div')].map(d => d.innerText.trim());
    return {href: a.getAttribute('href'), title: a.getAttribute('title') || '', cols};
  })
"""


class PlaywrightYok(RuntimeError):
    pass


def topla(profil, oturum) -> list[Ilan]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise PlaywrightYok("Playwright kurulu değil: pip install playwright && "
                            "python -m playwright install chromium") from e

    ilanlar, gorulen = [], set()
    with sync_playwright() as pw:
        tarayici = pw.chromium.launch(headless=True)
        try:
            sayfa = tarayici.new_page(locale="tr-TR")
            for no in range(SAYFA_SAYISI):
                url = LISTE if no == 0 else f"{LISTE}&currentPage={no + 1}"
                sayfa.goto(url, wait_until="domcontentloaded", timeout=60000)
                try:
                    sayfa.wait_for_selector(".search-results-row", timeout=30000)
                except Exception:
                    break
                yeni = 0
                for k in sayfa.evaluate(_JS):
                    if k["href"] in gorulen:
                        continue
                    gorulen.add(k["href"])
                    yeni += 1
                    cols = k["cols"] + ["", "", "", ""]
                    kurum, baslik = cols[0], cols[1] or k["title"]
                    il = il_bul(cols[3]) if cols[3] else None
                    ilanlar.append(Ilan(
                        kaynak=AD, baslik=baslik, kurum=kurum, il=il,
                        url="https://www.ilan.gov.tr" + k["href"],
                        tur="akademik" if "/akademik-personel-alimlari" in k["href"] else "",
                    ))
                if yeni == 0:  # sayfalama parametresi işlemediyse aynı sayfayı tekrar okumayalım
                    break
        finally:
            tarayici.close()
    return ilanlar
