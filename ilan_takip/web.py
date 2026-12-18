"""Bilgisayarda çalışan web arayüzü.

Varsayılan: yalnız bu bilgisayardan erişilir (127.0.0.1); 30 dakika istek gelmezse kendini kapatır.
Telefon erişimi açılırsa: ev ağından da erişilir ama yalnız gizli anahtarlı bağlantıyla (QR kod);
sunucu sürekli açık kalır ve Windows oturumu açılınca arka planda başlar.
Günlük tarama ve bildirim Windows Görev Zamanlayıcı ile ekran kapalıyken de çalışır.
"""
from __future__ import annotations

import hmac
import json
import logging
import re
import secrets
import socket
import threading
import time
import urllib.request
import webbrowser
from dataclasses import asdict
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import kisayol, notify, scheduler
from .bulut_kisiler import BEN, Kisiler
from .profile import (EGITIM_DUZEYLERI, EGITIM_ETIKET, ILAN_TURLERI, Profil, baslangic_profili,
                      bolum_kelimeleri, kpss_coz)
from .text import ILLER, il_bul, norm

PORT = 8765
ADRES = f"http://127.0.0.1:{PORT}/"
BOSTA_KAPAT = 30 * 60
SIMGELER = {"/simge.svg": "image/svg+xml", "/apple-touch-icon.png": "image/png",
            "/simge-192.png": "image/png", "/simge-512.png": "image/png"}

log = logging.getLogger("ilan_takip")


class _Durum:
    def __init__(self, proje: Path, profil_yolu: Path, veri: Path):
        self.proje, self.profil_yolu, self.veri = proje, profil_yolu, veri
        self.kilit = threading.Lock()
        self.calisiyor = False
        self.mesaj = ""
        self.hata = ""
        self.son_istek = time.time()
        self.gorev_saati: str | None = None
        self.telefon = _telefon_yukle(veri)
        self.sunucu: ThreadingHTTPServer | None = None
        self.yeniden = False

    def profil(self) -> Profil:
        if not self.profil_yolu.exists():
            p = baslangic_profili()
            p.kaydet(self.profil_yolu)
            return p
        return Profil.yukle(self.profil_yolu)


class _Kaydedici(logging.Handler):
    """Tarama sırasındaki günlük satırlarını ekrandaki ilerleme yazısına aktarır."""

    def __init__(self, d: _Durum):
        super().__init__(logging.INFO)
        self.d = d

    def emit(self, kayit: logging.LogRecord) -> None:
        mesaj = kayit.getMessage()
        if "HATA" in mesaj or "Traceback" in mesaj:
            return
        self.d.mesaj = re.sub(r"\s+", " ", mesaj)[:140]


def _telefon_yukle(veri: Path) -> dict:
    yol = veri / "telefon.json"
    try:
        t = json.loads(yol.read_text(encoding="utf-8"))
        if len(t.get("anahtar", "")) >= 16:
            return {"acik": bool(t.get("acik")), "anahtar": t["anahtar"]}
    except (OSError, ValueError):
        pass
    t = {"acik": False, "anahtar": secrets.token_urlsafe(18)}
    _telefon_kaydet(veri, t)
    return t


def _telefon_kaydet(veri: Path, t: dict) -> None:
    veri.mkdir(parents=True, exist_ok=True)
    (veri / "telefon.json").write_text(json.dumps(t), encoding="utf-8")


def _yerel_ip() -> str | None:
    """Bilgisayarın ev ağındaki adresi (UDP 'connect' paket göndermez, yalnız yönlendirmeyi sorar)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
            return None if ip.startswith("127.") else ip
    except OSError:
        return None


def _telefon_adresi(d: _Durum) -> str | None:
    ip = _yerel_ip()
    return f"http://{ip}:{PORT}/?k={d.telefon['anahtar']}" if ip else None


def _qr_svg(metin: str) -> bytes | None:
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return None
    img = qrcode.make(metin, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    return img.to_string()


def _yeniden_baslat(d: _Durum) -> None:
    d.yeniden = True
    if d.sunucu:
        threading.Timer(0.4, d.sunucu.shutdown).start()


def _profil_json(p: Profil) -> dict:
    veri = asdict(p)
    veri["kpss_ham"] = ", ".join(f"{k}={v:g}" for k, v in p.kpss.items())
    veri["anahtar_ham"] = ", ".join(p.anahtar_kelimeler)
    veri["haric_ham"] = ", ".join(p.haric_kelimeler)
    veri["bolum_ham"] = p.bolum_ham or ", ".join(p.bolumler[:1])
    veri["tur_gorunum"] = {k: p.gorunum(k) for k in ILAN_TURLERI}
    return veri


def _profil_coz(eski: Profil, g: dict) -> Profil:
    p = Profil(**{k: v for k, v in asdict(eski).items()})
    p.ad = str(g.get("ad", "")).strip()[:40]
    if g.get("egitim") in EGITIM_DUZEYLERI:
        p.egitim = g["egitim"]
    p.bolum_ham = str(g.get("bolum_ham", "")).strip()
    p.bolumler = bolum_kelimeleri([x.strip() for x in re.split(r"[,;\n]", p.bolum_ham) if x.strip()])
    p.kpss = kpss_coz(str(g.get("kpss_ham", "")))
    p.kpss_yili = _tamsayi(g.get("kpss_yili"))
    try:
        p.yds = float(str(g.get("yds", 0) or 0).replace(",", "."))
    except ValueError:
        p.yds = 0.0
    p.dogum_yili = _tamsayi(g.get("dogum_yili"))
    p.deneyim_yili = _tamsayi(g.get("deneyim_yili"))
    p.iller = [il for il in (il_bul(str(x)) for x in g.get("iller", [])) if il]
    if g.get("il_belirsiz") in ("goster", "kontrol", "gizle"):
        p.il_belirsiz = g["il_belirsiz"]
    turler = g.get("tur_gorunum") or {}
    p.tur_gorunum = {k: turler.get(k) if turler.get(k) in ("goster", "kontrol", "gizle") else p.gorunum(k)
                     for k in ILAN_TURLERI}
    p.ilan_turleri = [k for k, v in p.tur_gorunum.items() if v != "gizle"]
    p.anahtar_kelimeler = [norm(x) for x in re.split(r"[,;\n]", str(g.get("anahtar_ham", ""))) if x.strip()]
    p.haric_kelimeler = [norm(x) for x in re.split(r"[,;\n]", str(g.get("haric_ham", ""))) if x.strip()]
    p.mod = "siki" if g.get("mod") == "siki" else "esnek"
    p.min_puan = max(0, min(95, _tamsayi(g.get("min_puan")) or 0))
    konu = re.sub(r"[^A-Za-z0-9_-]", "", str(g.get("ntfy_konu", "")))[:64]
    p.ntfy_konu = konu
    saat = str(g.get("bildirim_saati", "09:00"))
    if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", saat):
        p.bildirim_saati = saat
    return p


def _tamsayi(x) -> int | None:
    s = re.sub(r"\D", "", str(x or ""))
    return int(s) if s else None


def _tarama(d: _Durum) -> None:
    from .runner import calistir
    isleyici = _Kaydedici(d)
    log.addHandler(isleyici)
    log.setLevel(logging.INFO)
    try:
        d.hata = ""
        d.mesaj = "Siteler taranıyor…"
        sonuc = calistir(d.profil(), d.veri, gonder=False)
        if not sonuc["toplam"]:
            d.hata = "Hiçbir site okunamadı. İnternet bağlantını kontrol et."
    except Exception as e:  # ekranda göster
        log.exception("tarama hatası")
        d.hata = f"Tarama hatası: {type(e).__name__}: {e}"
    finally:
        log.removeHandler(isleyici)
        d.calisiyor = False
        d.mesaj = ""


def _bulut_profil(proje: Path) -> None:
    """Bulut sürümü kuruluysa profili GitHub'daki gizli ayara gönderir."""
    try:
        Kisiler(proje).esitle()
    except Exception as e:
        log.warning("Buluttaki profil güncellenemedi: %s", e)


def _bulut_durum(d: _Durum) -> dict:
    k = Kisiler(d.proje)
    if not k.var():
        return {"kurulu": False}
    return {"kurulu": True, "site": k.oku()["site_url"], "kisiler": k.liste()}


def _bulut_yap(d: _Durum, istek: str, g: dict) -> dict:
    k = Kisiler(d.proje)
    if not k.var():
        return {"ok": False, "mesaj": "Bulut sürümü kurulu değil (README'deki kurulum adımına bak)."}
    kimlik = str(g.get("kimlik") or "")
    if istek == "kisi-kaydet":
        if kimlik == BEN:
            return {"ok": False, "mesaj": "Kendi profilini Profil sekmesinden değiştir."}
        eski = k.profil(kimlik) if kimlik in k.oku()["kisiler"] else baslangic_profili()
        form = {**_profil_json(eski), **(g.get("profil") or {})}
        p = _profil_coz(eski, form)
        if not p.bolumler:
            return {"ok": False, "mesaj": "Bölüm yazılmalı."}
        kimlik = k.ekle_guncelle(str(g.get("ad", "")), p, kimlik or None)
        mesaj = "Kaydedildi"
    elif istek == "kisi-sil":
        k.sil(kimlik)
        mesaj = "Silindi; bağlantısı bir sonraki taramada çalışmaz olur"
    elif istek == "abone-ekle":
        try:
            n = k.abone_ekle(kimlik, str(g.get("kod", "")).strip())
        except ValueError as e:
            return {"ok": False, "mesaj": str(e)}
        mesaj = f"Bildirim kodu eklendi (bu kişinin {n} telefonu kayıtlı)"
    elif istek == "abone-temizle":
        k.abonelikleri_temizle(kimlik)
        mesaj = "Bu kişinin telefon kayıtları silindi"
    elif istek in ("bulut-tara", "bulut-deneme"):
        try:
            k.tara("tara" if istek == "bulut-tara" else "deneme")
        except Exception as e:
            return {"ok": False, "mesaj": f"Başlatılamadı: {e}"}
        return {"ok": True, "mesaj": "Bulutta başlatıldı; birkaç dakika içinde tamamlanır." if istek == "bulut-tara"
                else "Deneme bildirimi gönderiliyor; 1–2 dakika içinde telefonlara gelir."}
    else:
        raise KeyError(istek)
    try:
        k.esitle()
        mesaj += "; buluta gönderildi."
    except Exception as e:
        mesaj += f", ama buluta gönderilemedi: {e}"
    return {"ok": True, "mesaj": mesaj, "kimlik": kimlik}


def _yap(d: _Durum, istek: str, g: dict, yerel: bool = True) -> dict:
    from .runner import son_sonuc, yeniden_degerlendir
    if istek == "durum":
        telefon = {"acik": d.telefon["acik"]}
        if yerel:
            telefon["adres"] = _telefon_adresi(d) if d.telefon["acik"] else None
        return {"profil": _profil_json(d.profil()), "sonuc": son_sonuc(d.veri),
                "tarama": {"calisiyor": d.calisiyor, "mesaj": d.mesaj, "hata": d.hata},
                "gorev": d.gorev_saati, "yerel": yerel, "telefon": telefon,
                "bulut": _bulut_durum(d) if yerel else None,
                "sabitler": {"iller": ILLER, "turler": ILAN_TURLERI,
                             "egitim": [[k, EGITIM_ETIKET[k]] for k in EGITIM_DUZEYLERI]}}
    if istek == "tara":
        with d.kilit:
            if not d.calisiyor:
                d.calisiyor = True
                threading.Thread(target=_tarama, args=(d,), daemon=True).start()
        return {"ok": True}
    if istek == "profil":
        p = _profil_coz(d.profil(), g.get("profil") or {})
        p.otomatik = bool(g.get("otomatik"))
        p.kaydet(d.profil_yolu)
        yeniden_degerlendir(p, d.veri)
        mesaj = "Kaydedildi; liste yeni profile göre güncellendi."
        if (d.proje / "bulut_ayar.json").exists():
            threading.Thread(target=_bulut_profil, args=(d.proje,), daemon=True).start()
            mesaj += " Buluttaki (telefondaki) profil de güncelleniyor."
        try:
            if g.get("otomatik"):
                if d.gorev_saati != p.bildirim_saati:
                    scheduler.kur(p.bildirim_saati, d.proje)
                    d.gorev_saati = scheduler.durum()
                mesaj += f" Her gün {p.bildirim_saati}'da tarayıp telefona tek özet bildirim gönderilecek."
            elif d.gorev_saati:
                scheduler.kaldir()
                d.gorev_saati = scheduler.durum()
                mesaj += " Günlük otomatik tarama kapatıldı."
        except Exception as e:
            mesaj += f" Ancak günlük görev ayarlanamadı: {e}"
        return {"ok": True, "mesaj": mesaj}
    if istek == "test-bildirim":
        p = d.profil()
        if not notify.kanal_var(p):
            return {"ok": False, "mesaj": "Önce ntfy konu adını yazıp kaydet."}
        notify.test(p)
        return {"ok": True, "mesaj": "Deneme bildirimi gönderildi. Telefonundaki ntfy uygulamasına bak."}
    if istek == "sifirla":
        from .store import Depo
        d.veri.mkdir(exist_ok=True)
        Depo(d.veri / "ilanlar.db").sifirla()
        yeniden_degerlendir(d.profil(), d.veri)
        return {"ok": True, "mesaj": "Bildirim geçmişi silindi. Bir sonraki özette tüm uygun ilanlar yeniden gelir."}
    if istek in ("kisi-kaydet", "kisi-sil", "abone-ekle", "abone-temizle", "bulut-tara", "bulut-deneme"):
        if not yerel:
            return {"ok": False, "mesaj": "Bu ayar yalnız bilgisayardan değiştirilebilir."}
        return _bulut_yap(d, istek, g)
    if istek in ("telefon", "yeni-anahtar"):
        if not yerel:
            return {"ok": False, "mesaj": "Bu ayar yalnız bilgisayardan değiştirilebilir."}
        if istek == "yeni-anahtar":
            d.telefon["anahtar"] = secrets.token_urlsafe(18)
            _telefon_kaydet(d.veri, d.telefon)
            return {"ok": True, "mesaj": "Yeni bağlantı oluşturuldu. Telefondaki eski simgeyi silip yeni QR kodla yeniden ekle."}
        acik = bool(g.get("acik"))
        d.telefon["acik"] = acik
        _telefon_kaydet(d.veri, d.telefon)
        mesaj = ("Telefon erişimi açıldı. Windows izin sorarsa 'Özel ağlar' için izin ver." if acik
                 else "Telefon erişimi kapatıldı; uygulama artık yalnız bu bilgisayardan açılır.")
        try:
            kisayol.baslangic_ayarla(d.proje, acik)
        except Exception as e:
            mesaj += f" (Açılışta başlatma ayarlanamadı: {e})"
        _yeniden_baslat(d)
        return {"ok": True, "mesaj": mesaj}
    raise KeyError(istek)


def _isleyici(d: _Durum, sayfa: Path):
    class Isleyici(BaseHTTPRequestHandler):
        def log_message(self, *a):  # konsolu kirletme
            pass

        def _yetki(self) -> str | None:
            """'yerel' (bu bilgisayar), 'anahtar' (gizli bağlantıyla gelen telefon) ya da None."""
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if self.client_address[0] == "127.0.0.1" and host in ("127.0.0.1", "localhost"):
                return "yerel"
            if not d.telefon["acik"]:
                return None
            anahtar = d.telefon["anahtar"].encode()
            cerez = SimpleCookie(self.headers.get("Cookie") or "").get("kit")
            for aday in (self._sorgu_anahtari(), self.headers.get("X-Anahtar") or "",
                         cerez.value if cerez else ""):
                if aday and hmac.compare_digest(aday.encode(), anahtar):
                    return "anahtar"
            return None

        def _sorgu_anahtari(self) -> str:
            return parse_qs(urlsplit(self.path).query).get("k", [""])[0]

        def _gonder(self, kod: int, govde: bytes, tur: str, cerez: str = "") -> None:
            self.send_response(kod)
            self.send_header("Content-Type", tur)
            if cerez:
                self.send_header("Set-Cookie", cerez)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(govde)))
            self.end_headers()
            self.wfile.write(govde)

        def _json(self, veri: dict, kod: int = 200) -> None:
            self._gonder(kod, json.dumps(veri, ensure_ascii=False).encode("utf-8"),
                         "application/json; charset=utf-8")

        def do_GET(self):
            d.son_istek = time.time()
            yol = urlsplit(self.path).path
            yetki = self._yetki()
            if yol in SIMGELER and (yetki or d.telefon["acik"]):  # simgeler gizli bilgi içermez
                return self._gonder(200, (sayfa.parent / yol.lstrip("/")).read_bytes(), SIMGELER[yol])
            if not yetki:
                return self._gonder(403, "Bu sayfayı açmak için bilgisayardaki uygulamada gösterilen "
                                    "QR kodu telefonla okut.".encode("utf-8"), "text/plain; charset=utf-8")
            anahtar = d.telefon["anahtar"]
            if yol in ("/", "/index.html"):
                html = sayfa.read_text(encoding="utf-8")
                cerez = ""
                if yetki == "anahtar":
                    html = html.replace('href="/manifest.json"', f'href="/manifest.json?k={anahtar}"')
                    cerez = f"kit={anahtar}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Strict"
                return self._gonder(200, html.encode("utf-8"), "text/html; charset=utf-8", cerez)
            if yol == "/manifest.json":
                m = json.loads((sayfa.parent / "manifest.json").read_text(encoding="utf-8"))
                if yetki == "anahtar":
                    m["start_url"] = f"/?k={anahtar}"
                return self._gonder(200, json.dumps(m, ensure_ascii=False).encode("utf-8"),
                                    "application/manifest+json")
            if yol == "/api/durum":
                return self._json(_yap(d, "durum", {}, yetki == "yerel"))
            if yol == "/api/ping":
                return self._json({"uygulama": "kamu-ilan-takip"})
            if yol == "/api/bulut-qr.svg" and yetki == "yerel":
                kimlik = parse_qs(urlsplit(self.path).query).get("kisi", [""])[0]
                try:
                    svg = _qr_svg(Kisiler(d.proje).adres(kimlik))
                except KeyError:
                    svg = None
                return self._gonder(200, svg, "image/svg+xml") if svg else self._gonder(404, b"", "text/plain")
            if yol == "/api/qr.svg" and yetki == "yerel" and d.telefon["acik"]:
                adres = _telefon_adresi(d)
                svg = _qr_svg(adres) if adres else None
                return self._gonder(200, svg, "image/svg+xml") if svg else self._gonder(404, b"", "text/plain")
            self._gonder(404, b"", "text/plain")

        def do_POST(self):
            d.son_istek = time.time()
            # Yalnız bu sayfadan gelen JSON istekleri (başka sitelerden tetiklenemesin)
            yetki = self._yetki()
            if not yetki or "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._gonder(403, b"", "text/plain")
            uzunluk = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
            try:
                govde = json.loads(self.rfile.read(uzunluk) or b"{}")
                istek = urlsplit(self.path).path.removeprefix("/api/")
                self._json(_yap(d, istek, govde, yetki == "yerel"))
            except KeyError:
                self._gonder(404, b"", "text/plain")
            except Exception as e:
                log.exception("istek hatası")
                self._json({"ok": False, "mesaj": f"Hata: {e}"}, 500)

    return Isleyici


def _calisiyor_mu() -> bool:
    try:
        with urllib.request.urlopen(ADRES + "api/ping", timeout=2) as r:
            return b"kamu-ilan-takip" in r.read()
    except Exception:
        return False


def baslat(proje: Path, profil_yolu: Path, veri: Path, tarayici_ac: bool = True) -> None:
    if _calisiyor_mu():  # zaten açık: yalnız pencereyi aç
        if tarayici_ac:
            webbrowser.open(ADRES)
        return
    veri.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s",
                        handlers=[logging.FileHandler(veri / "web.log", encoding="utf-8")])
    d = _Durum(proje, profil_yolu, veri)
    d.profil()  # ilk açılışta başlangıç profilini oluştur
    try:
        d.gorev_saati = scheduler.durum()
    except Exception:
        d.gorev_saati = None
    isleyici = _isleyici(d, proje / "web" / "index.html")

    def bekci():
        while True:
            time.sleep(60)
            if (not d.telefon["acik"] and not d.calisiyor and d.sunucu
                    and time.time() - d.son_istek > BOSTA_KAPAT):
                log.info("Boşta, kapanıyor (%s)", datetime.now())
                d.yeniden = False
                d.sunucu.shutdown()
                return

    threading.Thread(target=bekci, daemon=True).start()
    if tarayici_ac:
        threading.Timer(0.8, webbrowser.open, args=(ADRES,)).start()
    while True:
        # Telefon erişimi açıksa ev ağındaki cihazlar da bağlanabilir (anahtar şartıyla)
        d.sunucu = ThreadingHTTPServer(("0.0.0.0" if d.telefon["acik"] else "127.0.0.1", PORT), isleyici)
        log.info("Sunucu başladı (telefon erişimi %s)", "açık" if d.telefon["acik"] else "kapalı")
        d.sunucu.serve_forever()
        d.sunucu.server_close()
        if not d.yeniden:
            break
        d.yeniden = False
