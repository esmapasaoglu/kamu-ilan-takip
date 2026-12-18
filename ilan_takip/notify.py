"""Telefona bildirim: ntfy.sh (önerilen) ve Telegram."""
from __future__ import annotations

import requests

from .filters import Sonuc
from .profile import Profil


_ONCELIK = {"min": 1, "low": 2, "default": 3, "high": 4, "max": 5}


def _ntfy(p: Profil, baslik: str, mesaj: str, tikla: str = "", oncelik: str = "default", etiket: str = "") -> None:
    # JSON ile yayın: Türkçe karakterler başlıkta da sorunsuz görünür
    govde = {"topic": p.ntfy_konu, "title": baslik, "message": mesaj, "priority": _ONCELIK.get(oncelik, 3)}
    if tikla:
        govde["click"] = tikla
    if etiket:
        govde["tags"] = [etiket]
    r = requests.post(p.ntfy_sunucu.rstrip("/") + "/", json=govde, timeout=30)
    r.raise_for_status()


def _telegram(p: Profil, metin: str) -> None:
    r = requests.post(f"https://api.telegram.org/bot{p.telegram_token}/sendMessage", timeout=30,
                      json={"chat_id": p.telegram_chat_id, "text": metin[:4000],
                            "disable_web_page_preview": True})
    r.raise_for_status()


def kanal_var(p: Profil) -> bool:
    return bool(p.ntfy_konu or (p.telegram_token and p.telegram_chat_id))


def ilan_metni(s: Sonuc) -> str:
    i = s.ilan
    satirlar = []
    if i.kurum and i.kurum not in i.baslik:
        satirlar.append(i.kurum)
    satirlar.append(f"📅 Son başvuru: {i.son_tarih:%d.%m.%Y}" if i.son_tarih else "📅 Son başvuru: belirtilmemiş")
    satirlar.append(f"🔎 {i.kaynak} · uyum %{s.puan}")
    satirlar.extend(s.gerekceler[:6])
    return "\n".join(satirlar)


def ozet_metni(p: Profil, yeni: list[Sonuc], hatalar: list[str]) -> tuple[str, str]:
    """Günlük tek bildirimin başlığı ve gövdesi."""
    if not yeni:
        govde = "Bugün profiline uyan yeni ilan yok."
        if hatalar:
            govde += "\nOkunamayan: " + "; ".join(hatalar)
        return "Kamu İlan Takip", govde
    normal = [s for s in yeni if not s.kontrol]
    kontrol = [s for s in yeni if s.kontrol]
    baslik = f"{len(yeni)} yeni kamu ilanı" + (f" · {len(kontrol)} kontrol et" if kontrol else "")
    satirlar = []
    for s in (normal + kontrol)[:8]:
        b = s.ilan.baslik if len(s.ilan.baslik) <= 80 else s.ilan.baslik[:78] + "…"
        tarih = f" · son {s.ilan.son_tarih:%d.%m}" if s.ilan.son_tarih else ""
        isaret = " ⚠️" if s.kontrol else ""
        satirlar.append(f"• {b} (%{s.puan}{tarih}){isaret}")
    if len(yeni) > 8:
        satirlar.append(f"+{len(yeni) - 8} ilan daha; tamamı Kamu İlan Takip uygulamasında.")
    if hatalar:
        satirlar.append("Okunamayan: " + "; ".join(hatalar))
    return baslik, "\n".join(satirlar)


def ozet_gonder(p: Profil, yeni: list[Sonuc], hatalar: list[str]) -> None:
    """Günde tek bildirim: yeni uygun ilanların özeti."""
    baslik, govde = ozet_metni(p, yeni, hatalar)
    tikla = yeni[0].ilan.url if len(yeni) == 1 else ""
    if p.ntfy_konu:
        _ntfy(p, baslik, govde, tikla=tikla, oncelik="high" if yeni else "low",
              etiket="briefcase" if yeni else "newspaper")
    if p.telegram_token and p.telegram_chat_id:
        _telegram(p, f"{baslik}\n{govde}")


def test(p: Profil) -> None:
    if p.ntfy_konu:
        _ntfy(p, "Kamu İlan Takip ✅", "Bildirimler çalışıyor. Uygun ilanlar her gün buraya gelecek.",
              etiket="white_check_mark")
    if p.telegram_token and p.telegram_chat_id:
        _telegram(p, "Kamu İlan Takip ✅ Bildirimler çalışıyor.")
