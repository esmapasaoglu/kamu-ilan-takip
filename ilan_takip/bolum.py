"""Bölüm kanıtı: ilan metninde kullanıcının bölümüyle başvurabileceğini gösteren ifadeleri bulur.

Yalnız tek bir kelimenin geçmesi kanıt sayılmaz ("sınava bilgisayar getirilmez", "bilgisayar çıktısı",
"bilgisayar destekli muhasebe" gibi). Kanıt; bölümün tam adı ("bilgisayar mühendisliği"), kadro unvanı
("bilgisayar mühendisi", "mühendis (bilgisayar)") ya da genel şarttır ("herhangi bir lisans bölümü",
"mühendislik fakültelerinin bölümleri").

Metin, karakter konumları korunarak sadeleştirilir; böylece kanıtın aslı ilandan aynen gösterilebilir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .profile import Profil
from .text import norm

_TR = str.maketrans({"İ": "i", "I": "ı"})
_ASCII = str.maketrans("çğıöşüâîûÇĞIÖŞÜ", "cgiosuaiuCGIOSU")


def hazirla(ham: str) -> tuple[str, str]:
    """(asıl metin, aynı uzunlukta sadeleştirilmiş metin)."""
    orj = (ham or "").replace("̇", "")
    cikti = []
    for c in orj:
        k = c.translate(_TR).lower().translate(_ASCII)
        k = k[0] if k else " "
        cikti.append(k if (k.isalnum() or k in "()/.,%-\n") else " ")
    return orj, "".join(cikti)


@dataclass
class Kanit:
    tur: str        # "bolum" (bölümün adı/unvanı) | "genel" (herhangi bir bölüm / mühendislik) | "zayif"
    bas: int
    son: int
    aciklama: str


def _kelimeler(ad: str) -> str:
    return r"\b" + r"\s+".join(re.escape(w) for w in ad.split()) + r"\b"


def bolum_adlari(p: Profil) -> list[str]:
    """Kullanıcının yazdığı bölüm adları (eş anlamlı kelimeler değil, bölümün kendisi)."""
    ham = p.bolum_ham or (p.bolumler[0] if p.bolumler else "")
    return [norm(x) for x in re.split(r"[,;\n]", ham) if norm(x)]


def _bolum_kaliplari(ad: str) -> list[tuple[str, str]]:
    kaliplar = [(_kelimeler(ad), ad)]
    w = ad.split()
    if len(w) >= 2 and w[-1] == "muhendisligi":
        kok = r"\s+".join(re.escape(x) for x in w[:-1])
        kaliplar += [
            (rf"\b{kok}\s+muhendisi\b", f"{' '.join(w[:-1])} mühendisi kadrosu"),
            (rf"\bmuhendis\s*\(\s*{kok}\s*\)", f"mühendis ({' '.join(w[:-1])}) kadrosu"),
            # "bilgisayar veya mekatronik mühendisliği", "bilgisayar, elektrik ve makine mühendisliği"
            (rf"\b{kok}(?:\s*,\s*[a-z-]+){{0,4}}\s+(?:veya|ya\s+da|ve|ile)\s+[a-z-]+(?:\s+[a-z-]+)?\s+muhendisligi\b",
             ad),
        ]
    return kaliplar


# Bölümün adı başka bir programın parçasıysa ("kontrol ve bilgisayar mühendisliği") kanıt sayma
_BILESIK_ONEK = re.compile(r"\b(?:kontrol|elektronik|elektrik|enformatik|yazilim|bilisim|ogretim)\s+ve\s+$")

_GENEL = [
    (r"herhangi\s+bir\s+(?:lisans\s+)?(?:bolum|program|fakulte|alan)", "herhangi bir bölüm"),
    (r"herhangi\s+bir\s+lisans\b", "herhangi bir lisans bölümü"),
    (r"tum\s+(?:lisans\s+)?bolumler", "tüm bölümler"),
    (r"bolum\s+(?:sarti|ayrimi)\s+(?:aranmaz|yoktur|olmaksizin|gozetilmeksizin)", "bölüm şartı yok"),
    (r"lisans\s+(?:programlarinin|bolumlerinin)\s+herhangi\s+birinden", "herhangi bir lisans bölümü"),
]
_MUHENDISLIK = [
    (r"muhendislik\s+fakulte\w*\s+(?:herhangi\s+bir|tum|bolumlerinin\s+birinden|bolumlerinden|bolumlerinin)",
     "mühendislik fakültesi bölümleri"),
    (r"herhangi\s+bir\s+muhendislik", "herhangi bir mühendislik bölümü"),
    (r"(?<!-)\bmuhendislik\s+bolumlerinin\s+(?:herhangi\s+)?birinden|\bmuhendislik\s+bolumlerinden\b",
     "mühendislik bölümleri"),
]


def kanitlar(sade: str, p: Profil) -> list[Kanit]:
    bulunan: list[Kanit] = []
    adlar = bolum_adlari(p)
    for ad in adlar:
        for kalip, aciklama in _bolum_kaliplari(ad):
            for m in re.finditer(kalip, sade):
                if _BILESIK_ONEK.search(sade[max(0, m.start() - 25): m.start()]):
                    continue
                bulunan.append(Kanit("bolum", m.start(), m.end(), aciklama))
    for kalip, aciklama in _GENEL:
        bulunan += [Kanit("genel", m.start(), m.end(), aciklama) for m in re.finditer(kalip, sade)]
    if any(ad.endswith("muhendisligi") for ad in adlar):
        for kalip, aciklama in _MUHENDISLIK:
            bulunan += [Kanit("genel", m.start(), m.end(), aciklama) for m in re.finditer(kalip, sade)]
    # Zayıf: "fakültelerin bilgisayar bölümü" gibi bölüm adını tam vermeyen ifade
    for ad in adlar:
        ilk = ad.split()[0]
        for m in re.finditer(rf"\b{re.escape(ilk)}\s+(?:bolum|programi|ogretmenligi\b)", sade):
            bulunan.append(Kanit("zayif", m.start(), m.end(), f"yalnız genel '{ilk} bölümü' ifadesi"))
    bulunan.sort(key=lambda k: k.bas)
    return bulunan


def alinti(orj: str, bas: int, son: int, pay: int = 110) -> str:
    """Kanıtın ilan metnindeki aslı (kısaltılmış)."""
    a, b = max(0, bas - pay), min(len(orj), son + pay)
    parca = re.sub(r"\s+", " ", orj[a:b]).strip()
    return ("…" if a else "") + parca + ("…" if b < len(orj) else "")
