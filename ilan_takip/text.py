"""Türkçe metin normalizasyonu, tarih ayrıştırma ve il listesi."""
from __future__ import annotations

import re
from datetime import date, datetime

ILLER = [
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Aksaray", "Amasya", "Ankara", "Antalya",
    "Ardahan", "Artvin", "Aydın", "Balıkesir", "Bartın", "Batman", "Bayburt", "Bilecik",
    "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa", "Çanakkale", "Çankırı", "Çorum", "Denizli",
    "Diyarbakır", "Düzce", "Edirne", "Elazığ", "Erzincan", "Erzurum", "Eskişehir", "Gaziantep",
    "Giresun", "Gümüşhane", "Hakkari", "Hatay", "Iğdır", "Isparta", "İstanbul", "İzmir",
    "Kahramanmaraş", "Karabük", "Karaman", "Kars", "Kastamonu", "Kayseri", "Kilis", "Kırıkkale",
    "Kırklareli", "Kırşehir", "Kocaeli", "Konya", "Kütahya", "Malatya", "Manisa", "Mardin",
    "Mersin", "Muğla", "Muş", "Nevşehir", "Niğde", "Ordu", "Osmaniye", "Rize", "Sakarya",
    "Samsun", "Şanlıurfa", "Siirt", "Sinop", "Şırnak", "Sivas", "Tekirdağ", "Tokat", "Trabzon",
    "Tunceli", "Uşak", "Van", "Yalova", "Yozgat", "Zonguldak",
]

_TR_LOWER = str.maketrans({"İ": "i", "I": "ı"})
_ASCII = str.maketrans("çğıöşüâîûÇĞIÖŞÜ", "cgiosuaiuCGIOSU")


def tr_lower(s: str) -> str:
    return (s or "").translate(_TR_LOWER).lower()


def norm(s: str) -> str:
    """Küçük harf + Türkçe karakterleri sadeleştir + boşlukları tekle. Eşleştirme için."""
    s = tr_lower(s).translate(_ASCII)
    s = s.replace("̇", "")  # birleşik nokta (PDF çıktılarında görülür)
    s = re.sub(r"[^\w%()./,-]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def il_bul(il: str) -> str | None:
    n = norm(il)
    for x in ILLER:
        if norm(x) == n:
            return x
    return None


def il_slug(il: str) -> str:
    return norm(il).replace(" ", "")


AYLAR = {
    "ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6, "temmuz": 7,
    "agustos": 8, "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12,
}


def tarih_coz(s: str, referans: date | None = None) -> date | None:
    """'17.12.2026', '2026-12-17T23:59', '24 Aralık', '17 Aralık 2026' gibi biçimleri çözer."""
    if not s:
        return None
    s = s.strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:26], fmt).date()
        except ValueError:
            pass
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", s)
    if m:
        try:
            return date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})\s+([a-zA-ZçğıöşüÇĞİÖŞÜ]+)(?:\s+(\d{4}))?", s)
    if m and norm(m[2]) in AYLAR:
        ref = referans or date.today()
        ay = AYLAR[norm(m[2])]
        yil = int(m[3]) if m[3] else ref.year
        if not m[3] and ay < ref.month - 6:  # "5 Ocak" Aralık'ta okunursa → gelecek yıl
            yil += 1
        try:
            return date(yil, ay, int(m[1]))
        except ValueError:
            return None
    return None


def aralik_son_tarih(s: str) -> date | None:
    """'17 Aralık - 24 Aralık' → 24 Aralık."""
    parcalar = re.split(r"\s+-\s+|\s*–\s*", s.strip(" ()"))
    return tarih_coz(parcalar[-1]) if parcalar else None
