"""Denetçi: seçicinin uygun bulduğu her ilanı ikinci kez, kadro/pozisyon düzeyinde kontrol eder.

Seçici "bölümün adı metinde var mı?" diye bakar. Denetçi ise bölümün geçtiği kadro satırını
(pozisyon bloğunu) ayırıp şunları sorar:
  * Bölüm burada gerçekten başvuru şartı olarak mı geçiyor (sınav konusu, belge listesi değil)?
  * Bu kadro yüksek lisans / doktora istiyor mu (kullanıcının düzeyi yetmiyor mu)?
  * Bu kadro yalnız lise / önlisans düzeyinde mi?
  * Mesleki deneyim şartı var mı, kullanıcının deneyimi yetiyor mu?
En az bir kadro bütün kontrollerden geçerse ilan ONAY alır ve kanıt cümlesi saklanır.
Hiçbiri geçmezse ilan elenir (gerekçesiyle). Kesin karar verilemezse "Kontrol et" olur.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import bolum
from .filters import Sonuc
from .profile import EGITIM_DUZEYLERI, Profil

PENCERE = 320

# Yeni kadro/pozisyon satırı başlangıcı: "\n 3 ", "23) teknisyen", "3- mühendis", "pozisyonu için"
_SINIR = re.compile(r"\n\s*\d{1,3}\s*[).-]?\s+(?=[a-z(])|(?<![a-z])\d{1,3}\)\s+(?=[a-z])|\bpozisyonu?\s+icin\b")

_YUKSEK = re.compile(
    r"tezli\s+yuksek\s+lisans|yuksek\s+lisans\s+(?:yapmis|mezunu|derecesi|diplomasi|ogrenimini|egitimini|programini)"
    r"|doktora(?:sini|\s+yapmis|\s+mezunu|\s+derecesi|\s+ogrenimini)|doktor\s+unvani")
_YUKSEK_SECENEK = re.compile(
    r"lisans\s+(?:veya|ya\s+da)\s+(?:tezli\s+)?yuksek\s+lisans|yuksek\s+lisans\s+(?:yapmis\s+olmak\s+)?tercih"
    r"|yuksek\s+lisans\s+(?:veya|ya\s+da)\s+doktora\s+(?:yapmis\s+olanlar|mezunlari)\s+(?:icin|tercih)")
_ALT_DUZEY = re.compile(r"\bon\s*lisans|\bortaogretim|\blise\b|meslek\s+lisesi|meslek\s+yuksekokul")
_LISANS = re.compile(r"(?<!on )(?<!yuksek )\blisans\b|fakulte|dort\s+yillik|muhendisligi")
_SINAV_KONUSU = re.compile(r"sinav\s+konu|konulari|konular\s*:|ders(?:ler|in)?\s+(?:adi|kodu)|mufredat")
_BELGE = re.compile(r"cikti|sertifika|kurs|destekli|ortaminda|kullanim|kullanma|getiril|tablet|okuryazar"
                    r"|isletmen|programlari\s+bilgisi")
# Yabancı dil şartının YDS adı geçmeden yazıldığı biçimler ("İngilizce B2", "TOEFL", "eğitim dili İngilizce")
_DIL = re.compile(r"\b(?:ingilizce|almanca|fransizca|arapca|rusca|cince)\b|\btoefl\b|\bielts\b|\bcefr\b"
                  r"|\b(?:b1|b2|c1|c2)\s+(?:seviye|duzey)|yabanci\s+dil")
_DIL_SART = re.compile(r"en\s+az|asgari|\d{2,3}\s*(?:\([a-z]+\)\s*)?puan|duzey|belgesine\s+sahip|sahip\s+olmak|almis\s+olmak|bilmek|egitim\s+dili")
_DIL_DEGIL = re.compile(r"tercih|tazminat|ek\s+puan|aranmaz|istenmez|gerekmez|sinav\s+konu|ceviri\s+yapilacak|yabanci\s+uyruk"
                        r"|mevcutsa|varsa|%\s*\d{1,2}\s*(?:i|u|si|su|ini|unu)\b|puaninin|puan\s+hesab|siralama|gecerli\s+olmasi|gecerlilik\s+sure|olmayan|ibraz\s+etmeyen|degerlendiril|aldiklari|alinan\s+puani")

_DENEYIM = re.compile(
    r"(?:en\s+az|asgari|minimum)\s+(\d{1,2})\s*(?:\(\s*[a-z]+\s*\)\s*)?(?:tam\s+)?(?:yil|sene)\w*"
    r"(?:\s+[a-z]+){0,6}?\s+(?:tecrube|deneyim|calismis|is\s+deneyimi|mesleki|hizmet)"
    r"|(\d{1,2})\s*(?:\(\s*[a-z]+\s*\)\s*)?(?:yil|sene)\w*\s+(?:mesleki\s+)?(?:tecrube|deneyim)")


@dataclass
class Denetim:
    karar: str = "onay"                       # onay | kontrol | red
    kanit: str = ""                           # ilan metninden alıntı
    neden: str = ""                           # red/kontrol gerekçesi
    notlar: list[str] = field(default_factory=list)

    def dict(self) -> dict:
        return {"karar": self.karar, "kanit": self.kanit, "neden": self.neden, "notlar": self.notlar}


def _blok(sade: str, bas: int, son: int) -> tuple[int, int]:
    a, b = max(0, bas - PENCERE), min(len(sade), son + PENCERE)
    onceki = list(_SINIR.finditer(sade, a, bas))
    if onceki:
        a = onceki[-1].start()
    sonraki = _SINIR.search(sade, son + 20, b)
    if sonraki:
        b = sonraki.start()
    return a, b


def _deneyimler(metin: str) -> list[int]:
    return [int(m[1] or m[2]) for m in _DENEYIM.finditer(metin) if 0 < int(m[1] or m[2]) <= 30]


def _kanit_kontrol(sade: str, k: bolum.Kanit, p: Profil) -> tuple[str | None, list[str], int | None]:
    """(red nedeni ya da None, kontrol notları, bu kadronun istediği deneyim yılı)."""
    a, b = _blok(sade, k.bas, k.son)
    blok = sade[a:b]
    once = sade[max(a, k.bas - 70): k.bas]
    if _SINAV_KONUSU.search(once):
        return "bölüm adı yalnız sınav konuları arasında geçiyor", [], None
    if k.tur == "zayif" and _BELGE.search(sade[max(0, k.bas - 40): k.son + 40]):
        return "'bilgisayar' kelimesi başvuru şartı değil (belge/araç olarak geçiyor)", [], None
    notlar: list[str] = []
    sira = EGITIM_DUZEYLERI.index(p.egitim) if p.egitim in EGITIM_DUZEYLERI else 2
    if sira < EGITIM_DUZEYLERI.index("yukseklisans") and _YUKSEK.search(blok) and not _YUKSEK_SECENEK.search(blok):
        return "bu kadro yüksek lisans / doktora istiyor", [], None
    if k.tur == "zayif" and _ALT_DUZEY.search(blok):
        notlar.append("Kadro lise/önlisans düzeyinde; bilgisayar bölümü mezunları da başvurabiliyor")
    elif k.tur != "bolum" and _ALT_DUZEY.search(blok) and not _LISANS.search(blok):
        return "bu kadro lise/önlisans düzeyinde", [], None
    deneyim = _deneyimler(blok)
    return None, notlar, (min(deneyim) if deneyim else None)


def _dil_sarti(sade: str) -> str | None:
    """Seçiciden bağımsız ikinci yabancı dil kontrolü: şart cümlesini döner."""
    for m in _DIL.finditer(sade):
        yakin = sade[max(0, m.start() - 100): m.end() + 140]   # şart ifadesi hemen yanında olmalı
        if _DIL_SART.search(yakin) and not _DIL_DEGIL.search(yakin):
            return re.sub(r"\s+", " ", yakin).strip(" .;")
    return None


def denetle(s: Sonuc, p: Profil) -> Denetim:
    i = s.ilan
    orj, sade = bolum.hazirla(f"{i.kurum}\n{i.baslik}\n{i.detay}")
    if not bolum.bolum_adlari(p):
        return Denetim("onay", neden="bölüm belirtilmedi")
    if not i.detay:
        return Denetim("kontrol", neden="Şart metni okunamadı; denetçi doğrulayamadı")

    if p.yds <= 0:
        dil = _dil_sarti(sade)
        if dil:
            return Denetim("red", kanit=dil[:240], neden="yabancı dil şartı var (YDS puanın yok)")

    kanitlar = bolum.kanitlar(sade, p)
    if not kanitlar:
        return Denetim("red", neden="şartlarda bölümünle başvurulabilecek bir kadro bulunamadı")

    gecen: list[tuple[bolum.Kanit, list[str], int | None]] = []
    ilk_red = ""
    for k in kanitlar:
        red, notlar, deneyim = _kanit_kontrol(sade, k, p)
        if red:
            ilk_red = ilk_red or red
        else:
            gecen.append((k, notlar, deneyim))
    if not gecen:
        return Denetim("red", neden=ilk_red)

    # En güçlü kanıtı seç: bölüm adı > genel şart > zayıf; aynı türde deneyim istemeyen önce
    oncelik = {"bolum": 0, "genel": 1, "zayif": 2}
    gecen.sort(key=lambda g: (oncelik[g[0].tur], g[2] or 0))
    k, notlar, deneyim = gecen[0]
    d = Denetim("onay" if k.tur != "zayif" else "kontrol", kanit=bolum.alinti(orj, k.bas, k.son), notlar=list(notlar))
    if k.tur == "zayif":
        d.neden = "Bölüm adı tam geçmiyor; yalnız genel 'bilgisayar bölümü' ifadesi var"
    elif k.tur == "genel":
        d.notlar.append(f"Genel şart: {k.aciklama}")

    # Deneyim: kadro bloğunda varsa kesin; yoksa bilişim personeli ilanlarında ilan genelinden bak
    if deneyim is None:
        genel = _deneyimler(sade)
        if genel and re.search(r"bilisim\s+personel", sade):
            deneyim = min(genel)
    if deneyim:
        if p.deneyim_yili is None:
            d.notlar.append(f"En az {deneyim} yıl mesleki deneyim istiyor (profilde deneyim girilmedi)")
            if d.karar == "onay":
                d.karar = "kontrol"
                d.neden = d.neden or "Deneyim şartı var"
        elif p.deneyim_yili < deneyim:
            return Denetim("red", kanit=d.kanit, neden=f"en az {deneyim} yıl deneyim istiyor (senin {p.deneyim_yili})")
        else:
            d.notlar.append(f"✓ deneyim ≥ {deneyim} yıl")
    return d
