"""İlanları kullanıcı profiline göre eleme ve puanlama.

İlke: metinden kesin olarak anlaşılan bir uyumsuzluk varsa ilan elenir; emin olunamayan
durumda ilan kalır ve gerekçesine "?" ile not düşülür.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from . import bolum
from .models import Ilan
from .profile import EGITIM_DUZEYLERI, Profil
from .text import ILLER, norm


@dataclass
class Sonuc:
    ilan: Ilan
    uygun: bool = True
    puan: int = 40
    gerekceler: list[str] = field(default_factory=list)
    red: str = ""
    etiketler: set[str] = field(default_factory=set)
    kontrol: list[str] = field(default_factory=list)      # elenmedi ama kullanıcı bakmalı
    denetim: dict = field(default_factory=dict)           # denetçinin kararı ve kanıtı
    yds: dict = field(default_factory=dict)               # {"durum": yok|tercih|gerekli|okunamadi, "esik", "alinti"}

    def ele(self, neden: str) -> "Sonuc":
        self.uygun = False
        self.red = neden
        return self


# ------------------------------------------------------------ ilan türü

_TUR_KALIPLARI = [
    ("duyuru", r"iptal|sure uzatim|uzatma ilani|sonuc(?:lari|u)? |sozlu sinav duyuru|sinav duyurusu|yerlestirme duyuru"
               r"|aday listesi|basari listesi|degisiklik ilani|duzeltme ilani|zeyilname|tebligat"),
    ("engelli", r"engelli|eski hukumlu|\btmy\b|teror magduru"),
    ("yukselme", r"gorevde yukselme|unvan degisikligi"),
    ("akademik", r"ogretim uyesi|ogretim elemani|ogretim gorevlisi|arastirma gorevlisi|akademik|doktor ogretim|docent|profesor"),
    ("kariyer", r"uzman yardimcisi|mufettis yardimcisi|denetmen yardimcisi|denetci yardimcisi|kontrolor yardimcisi"
                r"|aktuer yardimcisi|kariyer meslek|a grubu|hakim|savci|kaymakam|diplomat|aday memur|mufettis"),
    ("isci", r"\bisci\b|surekli isci|gecici isci|daimi isci"),
    ("sozlesmeli", r"sozlesmeli|4/b|4-b|bilisim personeli|4 b\b"),
    ("memur", r"\bmemur|b grubu|657|kadro|personel alim|personeli alim|personel alacak|alim ilani|sinav ilani"),
]


def ilan_turleri(ilan: Ilan) -> set[str]:
    metin = norm(f"{ilan.baslik} {ilan.tur}")
    etiket = {ad for ad, kalip in _TUR_KALIPLARI if re.search(kalip, metin)}
    # "Sözleşmeli personel" / "işçi" diyen ilan genel "personel alım" kalıbına da uyar; memuru düşür
    if etiket & {"sozlesmeli", "isci", "akademik"} and "memur" in etiket and not re.search(r"\bmemur|b grubu|657", metin):
        etiket.discard("memur")
    return etiket or {"diger"}


ILAN_TURU_KISA = {"memur": "memur", "sozlesmeli": "sözleşmeli", "kariyer": "kariyer meslek", "isci": "işçi",
                  "akademik": "akademik", "engelli": "engelli/eski hükümlü", "yukselme": "görevde yükselme",
                  "duyuru": "duyuru", "diger": "diğer"}


# ------------------------------------------------------------ yardımcı çözümleyiciler

_DUZEY_KALIP = {
    "lise": r"\blise\b|ortaogretim|meslek lisesi",
    "onlisans": r"\bon ?lisans|meslek yuksekokul|\bmyo\b",
    "lisans": r"(?<!on )(?<!\bon)(?<!yuksek )(?<!yuksek)\blisans\b|fakulte",
    "yukseklisans": r"yuksek ?lisans",
    "doktora": r"\bdoktora\b",
}


def egitim_duzeyleri(metin_n: str) -> set[str]:
    return {d for d, k in _DUZEY_KALIP.items() if re.search(k, metin_n)}


_KPSS_TUR = re.compile(r"kpss\s*-?\s*p\s*\(?\s*(\d{1,3})\s*\)?|\bp\s*\(\s*(\d{1,3})\s*\)\s*puan")
_ESIK = re.compile(
    r"(?:en az|asgari|minimum|en dusuk|taban puan(?:i|lari)?)\D{0,25}?(\d{2,3}(?:[.,]\d{1,3})?)"
    r"|(\d{2,3}(?:[.,]\d{1,3})?)\s*(?:\(?[a-z ]{0,12}\)?\s*)?(?:ve|veya)\s*(?:uzeri|daha fazla)"
)


def kpss_sartlari(metin_n: str) -> dict[str, float | None]:
    """{'P3': 70.0, 'P94': None}  (None: tür var, taban puan bulunamadı)"""
    sonuc: dict[str, float | None] = {}
    for m in _KPSS_TUR.finditer(metin_n):
        tur = f"P{int(m[1] or m[2])}"
        pencere = metin_n[m.end(): m.end() + 260]
        # pencere bir sonraki KPSS türünden sonrasını da kapsayabilir; ortak eşikler için bu istenen davranış
        e = _ESIK.search(pencere)
        esik = None
        if e:
            deger = float((e[1] or e[2]).replace(",", "."))
            if 40 <= deger <= 100:
                esik = deger
        if tur not in sonuc or (esik is not None and (sonuc[tur] is None or esik < sonuc[tur])):
            sonuc[tur] = esik
    return sonuc


def kpss_yillari(metin_n: str) -> set[int]:
    yillar: set[int] = set()
    for m in re.finditer(r"kamu personel(?:i)? secme|kpss", metin_n):
        onceki = metin_n[max(0, m.start() - 90): m.start()]
        if re.search(r"yil(?:i|inda|larinda)", onceki):
            yillar.update(int(y) for y in re.findall(r"\b(20[2-3]\d)\b", onceki))
    return yillar


_YDS_ANMA = re.compile(r"\b(?:e-?yds|yds|yokdil|kpds|uds)\b|yabanci\s+dil\s+(?:bilgisi|belgesi|sinav|seviye|yeterlili|sarti)"
                       r"|dil\s+yeterlili")
_YDS_SART = re.compile(r"almis\s+olmak|puan\s+almis|duzey|en\s+az|asgari|sahip\s+olmak|sarti\b|zorunlu|gerekli"
                       r"|\d{2,3}\s*(?:\([a-z]+\)\s*)?puan")
# YDS yalnız sıralama puanına katkı sağlıyorsa şart değildir ("mevcutsa YDS belgesi", "KPSS %70 + YDS %30")
_YDS_PUANLAMA = re.compile(r"mevcutsa|varsa|ibraz\s+edenler|%\s*\d{1,2}\s*(?:i|u|si|su|ini|unu)\b|puaninin|puan\s+hesab|siralama"
                           r"|basari\s+puan|degerlendirme\s+puan|gecerli\s+olmasi|gecerlilik\s+sure|olmayan|ibraz\s+etmeyen|degerlendiril|aldiklari|alinan\s+puani")
_YDS_TERCIH = re.compile(r"tercih\s+(?:sebebi|nedeni|edilir|edilecek)|ek\s+puan|avantaj")
_YDS_YOK = re.compile(r"(?:yds|yabanci\s+dil|dil)\s+(?:belgesi\s+)?(?:sarti\s+)?(?:aranmaz|aranmamaktadir|istenmez|"
                      r"istenmemektedir|gerekmez|zorunlu\s+degil|sart\s+degil)|yabanci\s+dil\s+sarti\s+yoktur")
_YDS_ISTISNA = re.compile(r"olanlardan|belgeleyenler|mezun\s+olanlar|disinda|haric")
_YDS_DUZEY = {"a": 90.0, "b": 80.0, "c": 70.0, "d": 60.0, "e": 50.0}


def _cumle(metin_n: str, bas: int, son: int) -> str:
    a = max(metin_n.rfind(". ", 0, bas), metin_n.rfind("; ", 0, bas), bas - 300)
    b = min([x for x in (metin_n.find(". ", son), metin_n.find("; ", son)) if x >= 0] + [son + 300])
    return metin_n[max(0, a): b]


def yds_durumu(metin_n: str) -> dict:
    """İlanın yabancı dil şartı: {'durum': 'yok'|'tercih'|'gerekli', 'esik': float|None, 'alinti': str}."""
    gerekli: list[tuple[float | None, str]] = []
    tercih = ""
    for m in _YDS_ANMA.finditer(metin_n):
        cumle = _cumle(metin_n, m.start(), m.end())
        yakin = metin_n[max(0, m.start() - 90): m.end() + 140]     # şart ifadesi anılan yerin hemen yanında olmalı
        if "tazminat" in yakin:
            continue
        if _YDS_YOK.search(yakin) and not _YDS_ISTISNA.search(yakin):
            continue
        if _YDS_TERCIH.search(yakin) and not re.search(r"zorunlu|\bsart(?:i|tir)\b", yakin):
            tercih = tercih or cumle
            continue
        if _YDS_PUANLAMA.search(metin_n[max(0, m.start() - 80): m.end() + 100]):
            tercih = tercih or cumle
            continue
        if not _YDS_SART.search(yakin):
            continue
        esik = None
        pencere = metin_n[m.start(): m.end() + 220]
        for e in _ESIK.finditer(pencere):
            deger = float((e[1] or e[2]).replace(",", "."))
            if 30 <= deger <= 100:
                esik = deger
                break
        if esik is None:
            harf = re.search(r"\(\s*([a-e])\s*\)\s*duzey|\b([a-e])\s+duzey", pencere)
            if harf:
                esik = _YDS_DUZEY[harf[1] or harf[2]]
        if esik is None:
            sayi = re.search(r"(?:\byds|yokdil)\D{0,60}?\b(\d{2,3})\s*(?:\([a-z]+\)\s*)?puan", pencere)
            if sayi and 30 <= int(sayi[1]) <= 100:
                esik = float(sayi[1])
        gerekli.append((esik, cumle))
    if gerekli:
        esikler = [e for e, _ in gerekli if e is not None]
        cumle = next((c for e, c in gerekli if e is not None and e == min(esikler)), gerekli[0][1]) if esikler else gerekli[0][1]
        return {"durum": "gerekli", "esik": min(esikler) if esikler else None, "alinti": cumle.strip(" .;")[:240]}
    if tercih:
        return {"durum": "tercih", "esik": None, "alinti": tercih.strip(" .;")[:240]}
    return {"durum": "yok", "esik": None, "alinti": ""}


def yds_esigi(metin_n: str) -> float | None:
    """Geriye uyumluluk: zorunlu YDS eşiği (yoksa None)."""
    d = yds_durumu(metin_n)
    return d["esik"] if d["durum"] == "gerekli" else None


def yas_siniri(metin_n: str) -> int | None:
    limitler = [int(m[1]) for m in re.finditer(
        r"(\d{2})\s*yas(?:ini|indan|ini fiilen)?\s*(?:doldurmamis|gun almamis|asmamis|buyuk olmamak|uzerinde olmamak)",
        metin_n)]
    limitler = [x for x in limitler if 25 <= x <= 65]
    return min(limitler) if limitler else None


# Adında il geçmeyen yaygın üniversiteler
UNIVERSITE_IL = {
    "hacettepe": "Ankara", "gazi universitesi": "Ankara", "orta dogu teknik": "Ankara", "haci bayram": "Ankara",
    "yildirim beyazit": "Ankara", "bilkent": "Ankara", "saglik bilimleri universitesi": "İstanbul",
    "marmara universitesi": "İstanbul", "bogazici": "İstanbul", "yildiz teknik": "İstanbul",
    "galatasaray universitesi": "İstanbul", "mimar sinan": "İstanbul", "ege universitesi": "İzmir",
    "dokuz eylul": "İzmir", "katip celebi": "İzmir", "ataturk universitesi": "Erzurum",
    "selcuk universitesi": "Konya", "necmettin erbakan": "Konya", "pamukkale": "Denizli",
    "munzur": "Tunceli", "alaaddin keykubat": "Antalya", "akdeniz universitesi": "Antalya",
    "inonu universitesi": "Malatya", "turgut ozal": "Malatya", "ondokuz mayis": "Samsun",
    "karadeniz teknik": "Trabzon", "uludag": "Bursa", "cukurova": "Adana", "dicle universitesi": "Diyarbakır",
    "firat universitesi": "Elazığ", "erciyes": "Kayseri", "onyedi eylul": "Balıkesir",
    "cumhuriyet universitesi": "Sivas", "harran": "Şanlıurfa", "yuzuncu yil": "Van",
    "osmangazi": "Eskişehir", "anadolu universitesi": "Eskişehir",
    "dumlupinar": "Kütahya", "suleyman demirel": "Isparta", "mehmet akif ersoy": "Burdur",
    "adnan menderes": "Aydın", "celal bayar": "Manisa", "trakya universitesi": "Edirne",
    "namik kemal": "Tekirdağ", "kocaeli universitesi": "Kocaeli", "gebze teknik": "Kocaeli",
    "sakarya universitesi": "Sakarya", "abant izzet baysal": "Bolu", "bulent ecevit": "Zonguldak",
    "mustafa kemal universitesi": "Hatay", "sutcu imam": "Kahramanmaraş", "gaziosmanpasa": "Tokat",
    "hitit universitesi": "Çorum", "recep tayyip erdogan": "Rize", "ibn haldun": "İstanbul",
}


def il_cikar(ilan: Ilan) -> str | None:
    """Kurum adından il çıkarımı: 'SAMSUN ÜNİVERSİTESİ', 'KONYA BÜYÜKŞEHİR BELEDİYESİ'..."""
    metin = norm(f"{ilan.kurum} {ilan.baslik}")
    for anahtar, il in UNIVERSITE_IL.items():
        if anahtar in metin:
            return il
    if not re.search(r"belediye|universite|valilik|valiligi|il mudurlugu|sosyal yardimlasma|il ozel idare", metin):
        return None
    for il in ILLER:
        if re.search(rf"\b{re.escape(norm(il))}\b", metin):
            return il
    # İlçe belediyesi vb.: detay metninde en sık geçen il (en az 2 kez)
    if ilan.detay:
        detay_n = norm(ilan.detay)
        sayim = {il: len(re.findall(rf"\b{re.escape(norm(il))}\b", detay_n)) for il in ILLER}
        en_cok = max(sayim, key=sayim.get)
        if sayim[en_cok] >= 2:
            return en_cok
    return None


# Şart metni okunamayan ilanda başlık bölümle ilgiliyse elenmez, "kontrol et" olur
_ALAN_BASLIK = re.compile(r"bilisim|bilgisayar|yazilim|muhendis|siber|teknoloji|uzman yardimci|mufettis yardimci"
                          r"|denetci yardimci|denetmen yardimci|kontrolor yardimci|veri|elektronik|telekom")

_HERHANGI_BOLUM = re.compile(
    r"herhangi bir (?:bolum|lisans|on ?lisans|fakulte|yuksekokul|program)|tum bolumler|bolum (?:sarti|ayrimi) "
    r"(?:aranmaz|yoktur|olmaksizin)|herhangi bir alan")


# ------------------------------------------------------------ ana fonksiyon

def degerlendir(ilan: Ilan, p: Profil, bugun: date | None = None) -> Sonuc:
    bugun = bugun or date.today()
    s = Sonuc(ilan)
    baslik_n = norm(f"{ilan.kurum} {ilan.baslik}")
    detay_n = norm(ilan.detay)
    tam_n = f"{baslik_n} {norm(ilan.tur)} {detay_n}"

    # 1) Son tarih
    if ilan.son_tarih and ilan.son_tarih < bugun:
        return s.ele(f"son başvuru geçmiş ({ilan.son_tarih:%d.%m.%Y})")

    # 2) Hariç kelimeler (başlıkta)
    for k in p.haric_kelimeler:
        if k and k in baslik_n:
            return s.ele(f"hariç kelime: {k}")

    # 3) İlan türü: özel türler (duyuru/engelli/görevde yükselme) varsa onlar belirler,
    #    yoksa ilanın türlerinden en görünür olanı.
    s.etiketler = ilan_turleri(ilan)
    sira = {"gizle": 0, "kontrol": 1, "goster": 2}
    ozel = [t for t in ("duyuru", "engelli", "yukselme") if t in s.etiketler]
    if ozel:
        tur = min(ozel, key=lambda t: sira.get(p.gorunum(t), 1))
    else:
        tur = max(sorted(s.etiketler), key=lambda t: sira.get(p.gorunum(t), 1))
    karar = p.gorunum(tur)
    if karar == "gizle":
        return s.ele(f"ilan türü: {tur}")
    if karar == "kontrol":
        s.kontrol.append(f"Tür: {ILAN_TURU_KISA.get(tur, tur)}")

    # 4) İl
    il = ilan.il or il_cikar(ilan)
    if p.iller:
        if il:
            if il not in p.iller:
                return s.ele(f"il: {il}")
            s.gerekceler.append(f"✓ il: {il}")
            s.puan += 15
        else:
            gecen = [x for x in p.iller if re.search(rf"\b{re.escape(norm(x))}\b", detay_n)]
            if gecen:
                s.gerekceler.append(f"✓ metinde geçiyor: {', '.join(gecen)}")
                s.puan += 8
            elif p.il_belirsiz == "gizle":
                return s.ele("il belirtilmemiş")
            elif p.il_belirsiz == "kontrol":
                s.kontrol.append("İl belirtilmemiş / merkezi ilan")
            else:
                s.gerekceler.append("? il belirtilmemiş / birden çok il")
    elif il:
        s.gerekceler.append(f"il: {il}")

    # 5) Eğitim düzeyi (metin yalnız kullanıcının üstündeki düzeyleri istiyorsa ele)
    duzeyler = egitim_duzeyleri(tam_n)
    if duzeyler:
        sira = EGITIM_DUZEYLERI.index(p.egitim)
        uyan = {d for d in duzeyler if EGITIM_DUZEYLERI.index(d) <= sira}
        if not uyan:
            return s.ele(f"eğitim düzeyi: {', '.join(sorted(duzeyler))}")
        if p.egitim in duzeyler or (p.egitim in ("yukseklisans", "doktora") and "lisans" in duzeyler):
            s.gerekceler.append("✓ eğitim düzeyi")

    # 6) KPSS
    if re.search(r"kpss (?:puani )?(?:sarti )?aranmaz|kpss sarti yoktur|sinavsiz", tam_n):
        s.gerekceler.append("✓ KPSS şartı yok")
    else:
        sartlar = kpss_sartlari(tam_n)
        if sartlar:
            if not p.kpss:
                return s.ele(f"KPSS gerekli ({', '.join(sartlar)})")
            ortak = [t for t in sartlar if t in p.kpss]
            if not ortak:
                return s.ele(f"KPSS türü uymuyor (istenen: {', '.join(sartlar)})")
            yeterli = [t for t in ortak if sartlar[t] is None or p.kpss[t] >= sartlar[t]]
            if not yeterli:
                t = ortak[0]
                return s.ele(f"KPSS {t} yetersiz (en az {sartlar[t]:g}, senin {p.kpss[t]:g})")
            t = yeterli[0]
            if sartlar[t] is not None:
                s.gerekceler.append(f"✓ KPSS{t} ≥ {sartlar[t]:g} (senin {p.kpss[t]:g})")
            else:
                s.gerekceler.append(f"✓ KPSS{t} isteniyor (senin {p.kpss[t]:g}; taban puan bulunamadı)")
            s.puan += 10
            yillar = kpss_yillari(tam_n)
            if p.kpss_yili and yillar and p.kpss_yili not in yillar:
                metin = f"KPSS yılı {'/'.join(map(str, sorted(yillar)))} isteniyor, seninki {p.kpss_yili}"
                if p.mod == "siki":
                    return s.ele(metin)
                s.gerekceler.append(f"? {metin}")
                s.puan -= 15

    # 7) Yabancı dil: şart koşuluyorsa ve puanın yetmiyorsa uygun listesine alınmaz
    if ilan.detay:
        s.yds = yds_durumu(tam_n)
        esik = s.yds["esik"]
        if s.yds["durum"] == "gerekli":
            if esik is not None and p.yds >= esik:
                s.gerekceler.append(f"✓ YDS ≥ {esik:g} (senin {p.yds:g})")
            elif esik is None and p.yds > 0:
                s.kontrol.append("YDS istiyor, gereken puan okunamadı")
            else:
                return s.ele(f"YDS/yabancı dil şartı var" + (f": en az {esik:g}" if esik else "")
                             + f" (senin {p.yds:g})")
        elif s.yds["durum"] == "tercih":
            s.gerekceler.append("✓ YDS şart değil (yalnız tercih sebebi / puana katkı)")
        else:
            s.gerekceler.append("✓ YDS şartı yok")
    else:
        s.yds = {"durum": "okunamadi", "esik": None, "alinti": ""}

    # 8) Yaş
    limit = yas_siniri(tam_n)
    if limit and p.dogum_yili:
        yas = bugun.year - p.dogum_yili
        if yas > limit:
            return s.ele(f"yaş sınırı {limit} (yaklaşık yaşın {yas})")
        s.gerekceler.append(f"✓ yaş sınırı {limit}")

    # 9) Bölüm (seçici): bölümün tam adı / kadro unvanı / genel şart aranır; tek kelime yetmez
    if bolum.bolum_adlari(p):
        _, sade = bolum.hazirla(f"{ilan.kurum}\n{ilan.baslik}\n{ilan.detay}")
        kanit = bolum.kanitlar(sade, p)
        turler = {k.tur for k in kanit}
        if "bolum" in turler:
            s.gerekceler.insert(0, f"✓ bölüm: {next(k.aciklama for k in kanit if k.tur == 'bolum')}")
            s.puan += 25
        elif "genel" in turler:
            s.gerekceler.insert(0, f"✓ {next(k.aciklama for k in kanit if k.tur == 'genel')}")
            s.puan += 15
        elif "zayif" in turler:
            s.gerekceler.insert(0, "? bölüm adı tam geçmiyor, yalnız genel bölüm ifadesi var")
        elif ilan.detay:
            return s.ele("bölüm: şartlarda bölümün geçmiyor")
        elif _ALAN_BASLIK.search(baslik_n):
            s.kontrol.append("Şart metni okunamadı: bölüm şartını ilandan kontrol et")
            s.puan -= 10
        else:
            return s.ele("bölüm doğrulanamadı (şart metni okunamadı)")

    # 10) Anahtar kelimeler
    bulunan = [k for k in p.anahtar_kelimeler if k and k in tam_n]
    if bulunan:
        s.puan += min(20, 10 * len(bulunan))
        s.gerekceler.append(f"✓ anahtar: {', '.join(bulunan[:3])}")

    if ilan.son_tarih:
        kalan = (ilan.son_tarih - bugun).days
        if kalan <= 2:
            s.gerekceler.append(f"⏰ son {kalan} gün" if kalan else "⏰ bugün son gün")

    s.puan = max(0, min(100, s.puan))
    if s.puan < p.min_puan:
        return s.ele(f"düşük uyum (%{s.puan} < %{p.min_puan})")
    return s


# ------------------------------------------------------------ kaynaklar arası tekrarları birleştir

_DURAK = set(norm(x) for x in """alim alimi ilani ilan ilanı personel personeli sozlesmeli alacak alinacaktir
    genel mudurlugu baskanligi baskanlik rektorlugu universitesi universite bakanligi kurumu yili ve ile icin
    kisilik adet giris sinavi sinav duyurusu mezunu""".split())


def _kok(metin: str) -> set[str]:
    metin = re.sub(r"\d{1,2}[./]\d{1,2}[./]\d{4}|\b20\d\d\b", " ", norm(metin))  # tarih/yıl gürültüsü
    return {w[:5] for w in re.findall(r"[a-z]+", metin) if len(w) > 2 and w not in _DURAK}


def _sayilar(metin: str) -> set[str]:
    """Kadro sayıları (tarih ve yıllar hariç)."""
    metin = re.sub(r"\d{1,2}[./]\d{1,2}[./]\d{4}|\b20\d\d\b|\d+/[a-z]", " ", norm(metin))
    return set(re.findall(r"\b\d{1,4}\b", metin))


def _benzer(s: Ilan, t: Ilan, k: set[str], n: set[str], tk: set[str], tn: set[str]) -> bool:
    if t.kaynak == s.kaynak:
        return False
    a, b = s.son_tarih, t.son_tarih
    if a and b and a != b:
        return False
    if n and tn and not (n & tn):  # ikisi de kadro sayısı veriyor ve farklı → başka ilan
        return False
    ortak = len(k & tk) + (1 if n & tn else 0)
    oran = len(k & tk) / max(1, min(len(k), len(tk)))
    return bool((a and b and ortak >= 2 and oran >= 0.7) or (ortak >= 3 and oran >= 0.85))


def benzerlik(s: Ilan, t: Ilan) -> float:
    """Farklı sitelerdeki iki kaydın aynı ilan olma derecesi (0 = değil). Tarihi olmayan
    kayıtlar (ör. ilan.gov.tr) için, kısa başlığın bütün kelimeleri diğerinde geçiyorsa da eşleşir."""
    m1, m2 = f"{s.kurum} {s.baslik}", f"{t.kurum} {t.baslik}"
    k, n, tk, tn = _kok(m1), _sayilar(m1), _kok(m2), _sayilar(m2)
    oran = len(k & tk) / max(1, min(len(k), len(tk)))
    if _benzer(s, t, k, n, tk, tn):
        return oran
    tarihsiz = not (s.son_tarih and t.son_tarih)
    if (t.kaynak != s.kaynak and tarihsiz and len(k & tk) >= 2 and oran == 1.0
            and not (n and tn and not (n & tn))):
        return oran - 0.01
    return 0.0


def tekrarlari_birlestir(sonuclar: list[Sonuc]) -> list[Sonuc]:
    """Aynı ilanın farklı sitelerdeki kopyalarını birleştirir (en yüksek puanlıyı tutar)."""
    tutulan: list[tuple[Sonuc, set[str], set[str]]] = []
    for s in sorted(sonuclar, key=lambda s: (-s.puan, -len(s.ilan.detay))):
        metin = f"{s.ilan.kurum} {s.ilan.baslik}"
        k, n = _kok(metin), _sayilar(metin)
        eslesti = False
        for t, tk, tn in tutulan:
            if _benzer(s.ilan, t.ilan, k, n, tk, tn):
                not_ = f"ayrıca: {s.ilan.kaynak}"
                if not_ not in t.gerekceler:
                    t.gerekceler.append(not_)
                eslesti = True
                break
        if not eslesti:
            tutulan.append((s, k, n))
    return [t for t, _, _ in tutulan]
