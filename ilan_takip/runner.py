"""Günlük çalışma: topla → ön eleme → detay indir → değerlendir → bildir → raporla."""
from __future__ import annotations

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

from . import notify, report
from .denetci import denetle
from .filters import Sonuc, benzerlik, degerlendir, tekrarlari_birlestir
from .models import Ilan
from .profile import Profil
from .sources import ilangov, iskur, kariyerkapisi, sbb, yeni_oturum
from .store import Depo

log = logging.getLogger("ilan_takip")

KAYNAKLAR = {
    kariyerkapisi.AD: kariyerkapisi,
    sbb.AD: sbb,
    iskur.AD: iskur,
    ilangov.AD: ilangov,
}


def topla(profil: Profil) -> tuple[list[Ilan], list[str]]:
    ilanlar: list[Ilan] = []
    hatalar: list[str] = []
    for ad, modul in KAYNAKLAR.items():
        t0 = time.time()
        try:
            bulunan = modul.topla(profil, yeni_oturum())
            log.info("%-15s %3d ilan (%.1f sn)", ad, len(bulunan), time.time() - t0)
            ilanlar.extend(bulunan)
        except ilangov.PlaywrightYok as e:
            log.warning("%-15s atlandı: %s", ad, e)
            hatalar.append(f"{ad}: Playwright kurulu değil")
        except Exception as e:  # bir kaynak çökse de diğerleri devam etsin
            log.exception("%-15s HATA: %s", ad, e)
            hatalar.append(f"{ad}: {type(e).__name__}")
    # tekilleştir
    tekil: dict[str, Ilan] = {}
    for i in ilanlar:
        tekil.setdefault(i.kimlik, i)
    return list(tekil.values()), hatalar


def _detaylari_doldur(ilanlar: list[Ilan], depo: Depo) -> None:
    eksik = []
    for i in ilanlar:
        onbellek = depo.detay_al(i.kimlik)
        if onbellek is not None:
            i.detay = onbellek
        elif hasattr(KAYNAKLAR.get(i.kaynak), "detay_getir") and i.detay_kaynagi:
            eksik.append(i)
    if not eksik:
        return
    log.info("%d ilanın detay metni indiriliyor…", len(eksik))

    oturumlar: dict[str, object] = {}

    def getir(i: Ilan) -> tuple[Ilan, str]:
        # SBB detay bağlantıları listeyi alan oturuma bağlı: kaynak başına ayrı oturum,
        # SBB için listeyi bu oturumla yeniden çekip bağlantıları tazele.
        try:
            metin = KAYNAKLAR[i.kaynak].detay_getir(i, oturumlar[i.kaynak])
        except Exception as e:
            log.debug("detay alınamadı %s: %s", i.baslik, e)
            metin = ""
        time.sleep(0.3)
        return i, metin

    for kaynak in {i.kaynak for i in eksik}:
        oturumlar[kaynak] = yeni_oturum()
        if kaynak == sbb.AD:
            taze = {x.kimlik: x for x in sbb.topla(None, oturumlar[kaynak])}
            for i in eksik:
                if i.kaynak == sbb.AD and i.kimlik in taze:
                    i.detay_kaynagi = taze[i.kimlik].detay_kaynagi

    # Kaynak başına sıralı, kaynaklar arasında paralel (siteleri yormamak için)
    gruplar: dict[str, list[Ilan]] = {}
    for i in eksik:
        gruplar.setdefault(i.kaynak, []).append(i)

    def grup_isle(liste: list[Ilan]) -> list[tuple[Ilan, str]]:
        return [getir(i) for i in liste]

    with ThreadPoolExecutor(max_workers=len(gruplar)) as havuz:
        for sonuclar in havuz.map(grup_isle, gruplar.values()):
            for i, metin in sonuclar:
                i.detay = metin
                if metin:
                    depo.detay_kaydet(i.kimlik, metin)


def _sonuc_dict(s: Sonuc, depo: Depo) -> dict:
    i = s.ilan
    return {"kimlik": i.kimlik, "baslik": i.baslik, "kurum": i.kurum, "url": i.url, "kaynak": i.kaynak,
            "il": i.il, "son_tarih": i.son_tarih.isoformat() if i.son_tarih else None, "puan": s.puan,
            "gerekceler": s.gerekceler, "red": s.red, "kontrol": s.kontrol, "denetim": s.denetim, "yds": s.yds,
            "bildirildi": depo.bildirildi_mi(i.kimlik)}


def _ilan_dict(i: Ilan) -> dict:
    return {"kaynak": i.kaynak, "baslik": i.baslik, "kurum": i.kurum, "url": i.url, "il": i.il,
            "son_tarih": i.son_tarih.isoformat() if i.son_tarih else None, "tur": i.tur}


def _ilan_coz(d: dict) -> Ilan:
    return Ilan(kaynak=d["kaynak"], baslik=d["baslik"], kurum=d.get("kurum", ""), url=d.get("url", ""),
                il=d.get("il"), son_tarih=date.fromisoformat(d["son_tarih"]) if d.get("son_tarih") else None,
                tur=d.get("tur", ""))


def _denetle(s: Sonuc, profil: Profil) -> None:
    """Seçicinin uygun bulduğu ilanı denetçiye gönder: onay / kontrol et / ele."""
    d = denetle(s, profil)
    s.denetim = d.dict()
    if d.karar == "red":
        s.ele(f"Denetçi: {d.neden}")
        return
    if d.karar == "kontrol" and d.neden and not any(d.neden in k for k in s.kontrol):
        s.kontrol.append(d.neden)
    for n in d.notlar:
        if n.startswith(("En az", "Kadro lise")) and n not in s.kontrol:
            s.kontrol.append(n)
    if d.karar == "onay":
        s.puan = min(100, s.puan + 5)


def _degerlendir_hepsi(ilanlar: list[Ilan], profil: Profil) -> tuple[list[Sonuc], list[Sonuc], list[Sonuc]]:
    bugun = date.today()
    uygun: list[Sonuc] = []
    red: list[Sonuc] = []
    for i in ilanlar:
        s = degerlendir(i, profil, bugun)
        if s.uygun:
            _denetle(s, profil)
        (uygun if s.uygun else red).append(s)
    # Şart metni okunamayan kopya, aynı ilanın şart metni okunmuş kopyasının kararını alır
    # (en çok benzeyen kopya elendiyse bu da elenir; uygunsa zaten tek ilan olarak birleşir)
    okunan = [r for r in uygun if r.ilan.detay] + [
        r for r in red if r.ilan.detay and r.red.startswith(("Denetçi", "bölüm", "eğitim", "KPSS", "YDS", "yaş"))]
    for s in [s for s in uygun if not s.ilan.detay]:
        puanli = [(benzerlik(s.ilan, r.ilan), r) for r in okunan]
        en_iyi = max(puanli, key=lambda x: x[0], default=(0.0, None))
        if en_iyi[0] > 0 and not en_iyi[1].uygun:
            es = en_iyi[1]
            s.ele(f"{es.red} ({es.ilan.kaynak} kopyasındaki şartlara göre)")
            uygun.remove(s)
            red.append(s)
    tekil = tekrarlari_birlestir(uygun)
    kopyalar = [s for s in uygun if all(s is not t for t in tekil)]
    tekil.sort(key=lambda s: (-s.puan, s.ilan.son_tarih or date.max))
    return tekil, red, kopyalar


def _kaydet(veri_dizini: Path, depo: Depo, tarih: str, ilanlar: list[Ilan], uygun: list[Sonuc],
            red: list[Sonuc], hatalar: list[str]) -> None:
    veri = {"tarih": tarih, "toplam": len(ilanlar), "hatalar": hatalar,
            "ilanlar": [_ilan_dict(i) for i in ilanlar],
            "uygun": [_sonuc_dict(s, depo) for s in uygun],
            "elenen": [_sonuc_dict(s, depo) for s in red]}
    yol = veri_dizini / "son.json"
    gecici = yol.with_suffix(".tmp")
    gecici.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    gecici.replace(yol)


def son_sonuc(veri_dizini: Path) -> dict | None:
    yol = veri_dizini / "son.json"
    if not yol.exists():
        return None
    return json.loads(yol.read_text(encoding="utf-8"))


def calistir(profil: Profil, veri_dizini: Path, gonder: bool = True, hepsi: bool = False) -> dict:
    """gonder=True: yeni uygun ilanları tek özet bildirimle gönderir.
    hepsi=True: daha önce bildirilenleri de bildir (test için)."""
    veri_dizini.mkdir(parents=True, exist_ok=True)
    depo = Depo(veri_dizini / "ilanlar.db")
    depo.temizle()
    bugun = date.today()

    ilanlar, hatalar = topla(profil)
    log.info("Toplam %d tekil ilan", len(ilanlar))

    # Ön eleme yalnız başlık/il/tarih/tür ile; şüpheli elemeler için detay indirip tekrar bak
    adaylar = []
    for i in ilanlar:
        s = degerlendir(i, profil, bugun)
        if s.uygun or s.red.startswith(("eğitim", "KPSS", "YDS", "yaş", "bölüm", "detay", "düşük")):
            adaylar.append(i)
    _detaylari_doldur(adaylar, depo)

    uygun, red, kopyalar = _degerlendir_hepsi(ilanlar, profil)
    yeni = [s for s in uygun if hepsi or not depo.bildirildi_mi(s.ilan.kimlik)]

    rapor_yolu = report.yaz(veri_dizini / "rapor", profil, uygun, red, hatalar)
    log.info("Uygun: %d (yeni %d) · Elenen: %d · Rapor: %s", len(uygun), len(yeni), len(red), rapor_yolu)

    gonderilen = 0
    if gonder and notify.kanal_var(profil) and ilanlar:
        notify.ozet_gonder(profil, yeni, hatalar)
        gonderilen = len(yeni)
        for s in yeni + kopyalar:  # kopyası bildirilen ilan yarın tekrar gelmesin
            depo.bildirildi(s.ilan.kimlik, s.ilan.baslik)
    elif gonder and not notify.kanal_var(profil):
        log.warning("Bildirim kanalı ayarlı değil; yalnız rapor üretildi.")

    if ilanlar:  # hiçbir site okunamadıysa eski listeyi koru
        _kaydet(veri_dizini, depo, datetime.now().isoformat(timespec="seconds"), ilanlar, uygun, red, hatalar)
        _havuza_gonder(veri_dizini.parent, ilanlar)
    return {"toplam": len(ilanlar), "uygun": uygun, "yeni": yeni, "red": red, "hatalar": hatalar,
            "gonderilen": gonderilen, "rapor": rapor_yolu, "kopyalar": kopyalar}


def _havuza_gonder(proje: Path, ilanlar: list[Ilan]) -> None:
    """Bulut sürümü kuruluysa, bulutun okuyamadığı sitelerin ilanlarını buluta gönder (hibrit)."""
    if not (proje / "bulut_ayar.json").exists():
        return
    try:
        from .bulut_kisiler import Kisiler
        k = Kisiler(proje)
        if k.var():
            n = k.havuz_gonder(ilanlar)
            log.info("Buluta %d ilan gönderildi (Kariyer Kapısı / SBB)", n)
    except Exception as e:
        log.warning("Engellenen sitelerin ilanları buluta gönderilemedi: %s", e)


# ---------------------------------------------------------------- çoklu profil (bulut)

def birlesik_profil(profiller: list[Profil]) -> Profil:
    """Siteleri bir kez taramak için: tüm profillerin illerini ve ilan türlerini kapsayan profil."""
    from dataclasses import replace
    iller: list[str] = []
    for p in profiller:
        if not p.iller:
            iller = []
            break
        iller += [il for il in p.iller if il not in iller]
    turler = sorted({t for p in profiller for t in p.ilan_turleri})
    return replace(profiller[0], iller=iller, ilan_turleri=turler)


def _profile_gore(ilanlar: list[Ilan], p: Profil) -> list[Ilan]:
    """İlanların profile özel kopyası (İŞKUR'un Ankara listesindeki merkezi ilanlar: Ankara seçilmediyse il belirsiz)."""
    from dataclasses import replace
    sonuc = []
    for i in ilanlar:
        k = replace(i)
        if i.ham_il:
            k.il = i.ham_il if (i.ham_il != "Ankara" or "Ankara" in p.iller or not p.iller) else None
        sonuc.append(k)
    return sonuc


def coklu_calistir(profiller: dict[str, Profil], veri_dizini: Path, bildirilen: dict[str, set[str]],
                   ek: list[Ilan] | None = None, ek_tarih: str = "") -> tuple[int, list[str], dict[str, dict]]:
    """Siteleri bir kez tarar, her profili ayrı değerlendirir. Bildirim göndermez.
    Dönüş: (toplam ilan, hatalar, {kimlik: {uygun, red, kopyalar, yeni, son}})  son: son.json biçiminde sonuç."""
    veri_dizini.mkdir(parents=True, exist_ok=True)
    depo = Depo(veri_dizini / "ilanlar.db")
    depo.temizle()
    bugun = date.today()
    ilanlar, hatalar = topla(birlesik_profil(list(profiller.values())))
    # Hibrit: bulutun okuyamadığı siteler için bilgisayarın gönderdiği ilanlar
    bilgi: list[str] = []
    okunamayan = {h.split(":")[0] for h in hatalar}
    mevcut = {i.kimlik for i in ilanlar}
    for kaynak in sorted(okunamayan):
        gelen = [i for i in (ek or []) if i.kaynak == kaynak and i.kimlik not in mevcut]
        if gelen:
            for i in gelen:
                depo.detay_kaydet(i.kimlik, i.detay or "")
            ilanlar += gelen
            hatalar = [h for h in hatalar if not h.startswith(kaynak + ":")]
            bilgi.append(f"{kaynak}: {len(gelen)} ilan bilgisayardan ({ek_tarih[:16].replace('T', ' ')})")
        else:
            hatalar = [h if not h.startswith(kaynak + ":") else
                       f"{kaynak} (yurt dışından erişilemiyor; bilgisayar kapalı olduğu için eklenemedi)" for h in hatalar]
    log.info("Toplam %d tekil ilan · %d profil · %s", len(ilanlar), len(profiller), "; ".join(bilgi) or "havuz yok")

    adaylar: dict[str, Ilan] = {}
    for p in profiller.values():
        for i, k in zip(ilanlar, _profile_gore(ilanlar, p)):
            s = degerlendir(k, p, bugun)
            if s.uygun or s.red.startswith(("eğitim", "KPSS", "YDS", "yaş", "bölüm", "detay", "düşük")):
                adaylar[i.kimlik] = i
    _detaylari_doldur(list(adaylar.values()), depo)

    tarih = datetime.now().isoformat(timespec="seconds")
    sonuclar: dict[str, dict] = {}
    for kimlik, p in profiller.items():
        uygun, red, kopyalar = _degerlendir_hepsi(_profile_gore(ilanlar, p), p)
        gecmis = bildirilen.get(kimlik, set())
        yeni = [s for s in uygun if s.ilan.kimlik not in gecmis]

        def sd(s: Sonuc) -> dict:
            d = _sonuc_dict(s, depo)
            d["bildirildi"] = s.ilan.kimlik in gecmis
            return d
        son = {"tarih": tarih, "toplam": len(ilanlar), "hatalar": hatalar, "bilgi": bilgi,
               "uygun": [sd(s) for s in uygun], "elenen": [sd(s) for s in red]}
        log.info("Profil %s: uygun %d (yeni %d)", kimlik[:6], len(uygun), len(yeni))
        sonuclar[kimlik] = {"uygun": uygun, "red": red, "kopyalar": kopyalar, "yeni": yeni, "son": son}
    return len(ilanlar), hatalar, sonuclar


def yeniden_degerlendir(profil: Profil, veri_dizini: Path) -> dict | None:
    """Profil değişince siteleri yeniden taramadan son ilanları yeni profile göre değerlendirir."""
    eski = son_sonuc(veri_dizini)
    if not eski:
        return None
    depo = Depo(veri_dizini / "ilanlar.db")
    ilanlar = [_ilan_coz(d) for d in eski["ilanlar"]]
    for i in ilanlar:
        i.detay = depo.detay_al(i.kimlik) or ""
    uygun, red, _ = _degerlendir_hepsi(ilanlar, profil)
    _kaydet(veri_dizini, depo, eski["tarih"], ilanlar, uygun, red, eski.get("hatalar", []))
    return son_sonuc(veri_dizini)
