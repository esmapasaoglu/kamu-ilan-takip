"""Kullanıcı profili: kurulum sihirbazı ve profil.json okuma/yazma."""
from __future__ import annotations

import json
import re
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .text import ILLER, il_bul, norm

EGITIM_DUZEYLERI = ["lise", "onlisans", "lisans", "yukseklisans", "doktora"]
EGITIM_ETIKET = {
    "lise": "Lise / ortaöğretim", "onlisans": "Ön lisans", "lisans": "Lisans",
    "yukseklisans": "Yüksek lisans", "doktora": "Doktora",
}

ILAN_TURLERI = {
    "memur": "Memur (B grubu, 657/4-A kadro)",
    "sozlesmeli": "Sözleşmeli personel (4/B, bilişim vb.)",
    "kariyer": "Kariyer meslek: uzman yardımcısı, müfettiş/denetmen yardımcısı (A grubu)",
    "isci": "İşçi (sürekli/geçici)",
    "akademik": "Akademik: öğretim üyesi/elemanı, araştırma görevlisi",
    "engelli": "Engelli / eski hükümlü kontenjanı",
    "yukselme": "Görevde yükselme / unvan değişikliği (kurum içi)",
    "duyuru": "Duyurular: süre uzatımı, iptal, sonuç, sözlü sınav, yerleştirme",
    "diger": "Türü anlaşılamayan ilanlar",
}

# Sık bölümler için eş anlamlı/yakın anahtar kelimeler. Kullanıcı kendi ekleyebilir.
BOLUM_ES_ANLAMLI = {
    "bilgisayar muhendisligi": ["bilgisayar muhendisligi", "bilgisayar bilimleri", "yazilim muhendisligi",
                                "bilgisayar ve yazilim", "bilgisayar ve bilisim"],
    "yazilim muhendisligi": ["yazilim muhendisligi", "bilgisayar muhendisligi"],
    "elektrik elektronik muhendisligi": ["elektrik-elektronik", "elektrik elektronik", "elektronik ve haberlesme",
                                         "elektronik muhendisligi", "elektrik muhendisligi"],
    "endustri muhendisligi": ["endustri muhendisligi", "endustri sistemleri"],
    "insaat muhendisligi": ["insaat muhendisligi"],
    "makine muhendisligi": ["makine muhendisligi", "makina muhendisligi"],
    "isletme": ["isletme", "iktisadi ve idari bilimler", "iibf"],
    "iktisat": ["iktisat", "ekonomi", "iktisadi ve idari bilimler", "iibf"],
    "kamu yonetimi": ["kamu yonetimi", "siyaset bilimi", "siyasal bilgiler", "iktisadi ve idari bilimler", "iibf"],
    "hukuk": ["hukuk"],
    "muhasebe": ["muhasebe", "muhasebe ve vergi", "isletme", "maliye"],
    "maliye": ["maliye", "iktisadi ve idari bilimler", "iibf"],
    "istatistik": ["istatistik"],
    "matematik": ["matematik"],
    "hemsirelik": ["hemsirelik", "hemsire"],
    "psikoloji": ["psikoloji", "psikolog"],
    "sosyal hizmet": ["sosyal hizmet"],
    "ogretmenlik": ["ogretmenlik", "egitim fakultesi"],
}


@dataclass
class Profil:
    ad: str = ""
    egitim: str = "lisans"
    bolumler: list[str] = field(default_factory=list)          # normalize edilmiş anahtar kelimeler
    kpss: dict[str, float] = field(default_factory=dict)        # {"P3": 82.4, "P94": 75}
    kpss_yili: int | None = None
    yds: float = 0.0                                            # YDS/YÖKDİL/e-YDS eşdeğeri
    dogum_yili: int | None = None
    deneyim_yili: int | None = None                             # mesleki deneyim; None = belirtilmedi
    iller: list[str] = field(default_factory=list)              # boş = tüm Türkiye
    il_belirsiz_goster: bool = True                             # eski alan (il_belirsiz'e çevrilir)
    il_belirsiz: str = "kontrol"                                # il belirtmeyen ilanlar: goster|kontrol|gizle
    ilan_turleri: list[str] = field(default_factory=lambda: ["memur", "sozlesmeli", "kariyer", "diger"])
    tur_gorunum: dict[str, str] = field(default_factory=dict)   # {"isci": "kontrol", ...}; boşsa ilan_turleri
    bolum_ham: str = ""                                         # kullanıcının yazdığı bölüm(ler)
    bildirim_saati: str = "09:00"                               # günde tek özet bildirimin saati
    otomatik: bool = True                                       # her gün o saatte tara ve bildir
    anahtar_kelimeler: list[str] = field(default_factory=list)
    haric_kelimeler: list[str] = field(default_factory=list)
    mod: str = "esnek"                                          # "esnek" | "siki"
    ntfy_sunucu: str = "https://ntfy.sh"
    ntfy_konu: str = ""
    telegram_token: str = ""
    telegram_chat_id: str = ""
    max_bildirim: int = 15
    min_puan: int = 45                                          # bu uyum puanının altı bildirilmez

    @classmethod
    def yukle(cls, yol: Path) -> "Profil":
        veri = json.loads(yol.read_text(encoding="utf-8"))
        bilinen = {k: v for k, v in veri.items() if k in cls.__dataclass_fields__}
        p = cls(**bilinen)
        if "il_belirsiz" not in veri:
            p.il_belirsiz = "goster" if p.il_belirsiz_goster else "gizle"
        return p

    def gorunum(self, tur: str) -> str:
        """İlan türü için: 'goster' | 'kontrol' | 'gizle'."""
        if self.tur_gorunum:
            return self.tur_gorunum.get(tur, "kontrol")
        return "goster" if tur in self.ilan_turleri else "gizle"

    def kaydet(self, yol: Path) -> None:
        yol.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    def ozet(self) -> str:
        satir = [
            f"Eğitim düzeyi : {EGITIM_ETIKET.get(self.egitim, self.egitim)}",
            f"Bölüm kelimeleri: {', '.join(self.bolumler) or '-'}",
            f"KPSS          : {', '.join(f'{k}={v:g}' for k, v in self.kpss.items()) or '-'}"
            + (f" ({self.kpss_yili})" if self.kpss_yili else ""),
            f"YDS/YÖKDİL    : {self.yds:g}",
            f"Doğum yılı    : {self.dogum_yili or '-'}",
            f"Deneyim       : {'-' if self.deneyim_yili is None else f'{self.deneyim_yili} yıl'}",
            f"İller         : {', '.join(self.iller) or 'Tüm Türkiye'}"
            + (f" (il belirtmeyenler: {self.il_belirsiz})" if self.iller else ""),
            f"İlan türleri  : {', '.join(f'{k}={self.gorunum(k)}' for k in ILAN_TURLERI)}",
            f"Anahtar kelime: {', '.join(self.anahtar_kelimeler) or '-'}",
            f"Hariç kelime  : {', '.join(self.haric_kelimeler) or '-'}",
            f"Mod           : {self.mod} · en düşük uyum %{self.min_puan}",
            "Bildirim      : " + (" + ".join(
                x for x in [f"ntfy ({self.ntfy_sunucu}/{self.ntfy_konu})" if self.ntfy_konu else "",
                            "Telegram" if self.telegram_token else ""] if x) or "yok (yalnız rapor)"),
        ]
        return "\n".join(satir)


VARSAYILAN_GORUNUM = {"memur": "goster", "sozlesmeli": "goster", "kariyer": "goster", "diger": "goster",
                      "isci": "kontrol", "akademik": "kontrol", "engelli": "kontrol", "yukselme": "kontrol",
                      "duyuru": "kontrol"}


def baslangic_profili() -> Profil:
    """İlk açılıştaki boş profil; kullanıcı Profil sekmesinden doldurur."""
    return Profil(
        egitim="lisans", bolum_ham="", bolumler=[],
        kpss={}, kpss_yili=None, yds=0.0, iller=[],
        il_belirsiz="kontrol", tur_gorunum=dict(VARSAYILAN_GORUNUM),
        ntfy_konu=f"kamu-ilan-{secrets.token_hex(5)}", bildirim_saati="09:00")


# ---------------------------------------------------------------- sihirbaz

def _sor(soru: str, varsayilan: str = "") -> str:
    ek = f" [{varsayilan}]" if varsayilan else ""
    cevap = input(f"{soru}{ek}: ").strip()
    return cevap or varsayilan


def _evet(soru: str, varsayilan: bool = True) -> bool:
    c = _sor(soru + (" (E/h)" if varsayilan else " (e/H)")).lower()
    if not c:
        return varsayilan
    return c[0] in "ey"


def _liste(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,;\n]", s) if x.strip()]


def bolum_kelimeleri(bolumler: list[str]) -> list[str]:
    kelimeler: list[str] = []
    for b in bolumler:
        n = norm(b)
        kelimeler.append(n)
        for anahtar, esler in BOLUM_ES_ANLAMLI.items():
            if anahtar in n or n in anahtar:
                kelimeler.extend(esler)
    return list(dict.fromkeys(kelimeler))  # sırayı koruyarak tekilleştir


def kpss_coz(s: str) -> dict[str, float]:
    """'P3=82,5 P94 75; kpssp93:70' → {'P3': 82.5, 'P94': 75.0, 'P93': 70.0}"""
    sonuc = {}
    for m in re.finditer(r"(?:kpss)?\s*p\s*\(?(\d{1,3})\)?\s*[=:\s]\s*(\d{1,3}(?:[.,]\d+)?)", norm(s)):
        sonuc[f"P{int(m[1])}"] = float(m[2].replace(",", "."))
    return sonuc


def sihirbaz(mevcut: Profil | None = None) -> Profil:
    p = mevcut or Profil()
    print("\n=== Kamu İlan Takip — Profil Kurulumu ===")
    print("Boş bırakıp Enter'a basarsanız köşeli parantezdeki değer kullanılır.\n")

    p.ad = _sor("Adınız (isteğe bağlı, sadece bildirimde selam için)", p.ad)

    print("\nEğitim düzeyi:")
    for i, d in enumerate(EGITIM_DUZEYLERI, 1):
        print(f"  {i}) {EGITIM_ETIKET[d]}")
    sec = _sor("Seçiminiz (1-5)", str(EGITIM_DUZEYLERI.index(p.egitim) + 1))
    if sec.isdigit() and 1 <= int(sec) <= 5:
        p.egitim = EGITIM_DUZEYLERI[int(sec) - 1]

    print("\nMezun olduğunuz bölüm(ler). Birden fazlaysa virgülle ayırın.")
    print("  Örn: Bilgisayar Mühendisliği, Yönetim Bilişim Sistemleri")
    ham = _sor("Bölüm(ler)", ", ".join(p.bolumler[:1]))
    p.bolumler = bolum_kelimeleri(_liste(ham))
    print(f"  → Aranacak bölüm kelimeleri: {', '.join(p.bolumler) or '-'}")
    ek = _sor("Eklemek istediğiniz başka bölüm kelimesi var mı? (virgülle, yoksa boş)")
    p.bolumler = list(dict.fromkeys(p.bolumler + [norm(x) for x in _liste(ek)]))

    print("\nKPSS puanlarınız. Puan türü ve puanı yazın.")
    print("  Örn: P3=82.5, P93=78, P94=75    (A grubu için P1..P48, öğretmenlik için P10, P121 vb.)")
    mevcut_kpss = ", ".join(f"P{k[1:]}={v:g}" for k, v in p.kpss.items())
    p.kpss = kpss_coz(_sor("KPSS puanları (yoksa boş)", mevcut_kpss))
    if p.kpss:
        yil = _sor("KPSS sınav yılı", str(p.kpss_yili or ""))
        p.kpss_yili = int(yil) if yil.isdigit() else None
    print(f"  → {p.kpss or 'KPSS puanı girilmedi (KPSS şartı olan ilanlar elenecek)'}")

    y = _sor("\nYDS / YÖKDİL / e-YDS puanınız (yoksa 0)", f"{p.yds:g}")
    try:
        p.yds = float(y.replace(",", "."))
    except ValueError:
        p.yds = 0.0

    d = _sor("Doğum yılınız (yaş sınırı kontrolü için, boş geçebilirsiniz)", str(p.dogum_yili or ""))
    p.dogum_yili = int(d) if d.isdigit() else None

    print("\nÇalışmak istediğiniz iller (virgülle). Tüm Türkiye için boş bırakın.")
    iller_ham = _liste(_sor("İller", ", ".join(p.iller)))
    p.iller = []
    for il in iller_ham:
        bulunan = il_bul(il)
        if bulunan:
            p.iller.append(bulunan)
        else:
            print(f"  ! '{il}' tanınmadı, atlandı. (Örnek iller: {', '.join(ILLER[:5])}…)")
    if p.iller:
        p.il_belirsiz_goster = _evet(
            "İl belirtmeyen / birçok ilde kadro açan (merkezi) ilanlar da gelsin mi?", p.il_belirsiz_goster)

    print("\nHangi ilan türleri gelsin? Numaraları virgülle yazın.")
    anahtarlar = list(ILAN_TURLERI)
    for i, k in enumerate(anahtarlar, 1):
        isaret = "x" if k in p.ilan_turleri else " "
        print(f"  {i}) [{isaret}] {ILAN_TURLERI[k]}")
    varsayilan = ",".join(str(anahtarlar.index(k) + 1) for k in p.ilan_turleri if k in anahtarlar)
    secim = _sor("Seçimleriniz", varsayilan)
    turler = [anahtarlar[int(x) - 1] for x in re.findall(r"\d+", secim) if 1 <= int(x) <= len(anahtarlar)]
    p.ilan_turleri = turler or p.ilan_turleri

    print("\nİlgilendiğiniz anahtar kelimeler (puanı artırır). Örn: bilişim, yazılım, mühendis")
    p.anahtar_kelimeler = [norm(x) for x in _liste(_sor("Anahtar kelimeler", ", ".join(p.anahtar_kelimeler)))]
    print("İstemediğiniz kelimeler (geçen ilan elenir). Örn: güvenlik görevlisi, temizlik, şoför")
    p.haric_kelimeler = [norm(x) for x in _liste(_sor("Hariç kelimeler", ", ".join(p.haric_kelimeler)))]

    print("\nEleme modu:")
    print("  esnek: sadece kesin uymayan ilanları ele (önerilen; bazı alakasız ilanlar gelebilir)")
    print("  siki : ilan metninde bölümünüz geçmiyorsa da ele (az ama isabetli ilan)")
    m = _sor("Mod (esnek/siki)", p.mod).lower()
    p.mod = "siki" if m.startswith("s") else "esnek"

    print("\n--- Telefona bildirim ---")
    print("ntfy: Telefonunuza 'ntfy' uygulamasını kurun (Play Store / App Store), '+' ile aşağıdaki")
    print("konu adına abone olun. Hesap gerekmez. Konu adını tahmin edilemez tutun.")
    if _evet("ntfy bildirimi kullanılsın mı?", True):
        p.ntfy_konu = _sor("Konu adı", p.ntfy_konu or f"kamu-ilan-{secrets.token_hex(5)}")
        p.ntfy_sunucu = _sor("ntfy sunucusu", p.ntfy_sunucu)
    else:
        p.ntfy_konu = ""
    if _evet("Telegram botu ile de bildirim gönderilsin mi?", bool(p.telegram_token)):
        print("  @BotFather'dan bot oluşturup token alın; bota bir mesaj atın, sonra")
        print("  https://api.telegram.org/bot<TOKEN>/getUpdates adresinden chat id'nizi bulun.")
        p.telegram_token = _sor("Bot token", p.telegram_token)
        p.telegram_chat_id = _sor("Chat id", p.telegram_chat_id)
    else:
        p.telegram_token = p.telegram_chat_id = ""

    mx = _sor("Günlük en fazla kaç ilan bildirilsin?", str(p.max_bildirim))
    p.max_bildirim = int(mx) if mx.isdigit() else p.max_bildirim
    mp = _sor("En düşük uyum puanı (0-100; düşürürseniz daha çok ama daha az isabetli ilan gelir)",
              str(p.min_puan))
    p.min_puan = int(mp) if mp.isdigit() else p.min_puan

    print("\n=== Profil özeti ===")
    print(p.ozet())
    return p
