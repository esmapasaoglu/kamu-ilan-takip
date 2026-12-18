"""Günlük HTML raporu: uygun ilanlar (gerekçeleriyle) ve elenenlerin nedenleri."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path

from .filters import Sonuc
from .profile import Profil

_CSS = """
body{font-family:system-ui,Segoe UI,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#1d2433;background:#f6f7f9}
h1{font-size:22px;margin-bottom:4px}.alt{color:#667085;font-size:13px;margin-bottom:20px}
.kart{background:#fff;border:1px solid #e4e7ec;border-radius:10px;padding:14px 16px;margin:10px 0}
.kart a{font-weight:600;color:#1d2433;text-decoration:none}.kart a:hover{text-decoration:underline}
.meta{color:#667085;font-size:13px;margin:4px 0 8px}.puan{float:right;font-weight:700;border-radius:20px;padding:2px 10px;font-size:13px}
.y{background:#dcfae6;color:#067647}.o{background:#fef0c7;color:#93370d}.d{background:#f2f4f7;color:#475467}
ul{margin:0;padding-left:18px;font-size:14px}li{margin:2px 0}
details{margin-top:24px}summary{cursor:pointer;font-weight:600}
table{border-collapse:collapse;width:100%;font-size:13px;background:#fff}td{border-top:1px solid #eee;padding:5px 8px;vertical-align:top}
.uyari{background:#fef3f2;border:1px solid #fecdca;color:#b42318;padding:8px 12px;border-radius:8px}
"""


def _kart(s: Sonuc) -> str:
    i = s.ilan
    sinif = "y" if s.puan >= 75 else "o" if s.puan >= 50 else "d"
    tarih = f"{i.son_tarih:%d.%m.%Y}" if i.son_tarih else "belirtilmemiş"
    kurum = f"{escape(i.kurum)} · " if i.kurum and i.kurum not in i.baslik else ""
    madde = "".join(f"<li>{escape(g)}</li>" for g in s.gerekceler)
    return (f'<div class="kart"><span class="puan {sinif}">%{s.puan}</span>'
            f'<a href="{escape(i.url)}" target="_blank">{escape(i.baslik)}</a>'
            f'<div class="meta">{kurum}Son başvuru: {tarih} · {escape(i.kaynak)}</div><ul>{madde}</ul></div>')


def yaz(dizin: Path, p: Profil, uygun: list[Sonuc], red: list[Sonuc], hatalar: list[str]) -> Path:
    dizin.mkdir(parents=True, exist_ok=True)
    simdi = datetime.now()
    nedenler = Counter(s.red.split(" (")[0].split(":")[0] for s in red)
    red_satir = "".join(
        f"<tr><td>{escape(s.ilan.baslik)}</td><td>{escape(s.ilan.kaynak)}</td><td>{escape(s.red)}</td></tr>"
        for s in sorted(red, key=lambda s: s.red))
    html = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Kamu İlan Raporu {simdi:%d.%m.%Y}</title>
<style>{_CSS}</style></head><body>
<h1>Kamu ilan raporu — {simdi:%d.%m.%Y %H:%M}</h1>
<div class="alt">{len(uygun)} uygun ilan · {len(red)} elendi ·
{escape(', '.join(p.iller) or 'Tüm Türkiye')} · {escape(', '.join(f'{k}={v:g}' for k, v in p.kpss.items()) or 'KPSS yok')}</div>
{''.join(f'<p class="uyari">Okunamadı: {escape(h)}</p>' for h in hatalar)}
{''.join(_kart(s) for s in uygun) or '<p>Bugün profiline uyan yeni ilan yok.</p>'}
<details><summary>Elenen ilanlar ({len(red)}) — {escape(', '.join(f'{k}: {v}' for k, v in nedenler.most_common(6)))}</summary>
<table>{red_satir}</table></details>
<p class="alt">Şart metinleri otomatik okunur; başvurmadan önce ilanın aslını mutlaka kontrol edin.</p>
</body></html>"""
    yol = dizin / f"rapor-{simdi:%Y-%m-%d}.html"
    yol.write_text(html, encoding="utf-8")
    (dizin / "son.html").write_text(html, encoding="utf-8")
    return yol
