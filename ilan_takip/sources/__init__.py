"""İlan kaynakları. Her modül `topla(profil, oturum) -> list[Ilan]` ve
isteğe bağlı `detay_getir(ilan, oturum) -> str` sağlar."""
import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def yeni_oturum() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    return s


def pdf_metni(icerik: bytes, max_sayfa: int = 8) -> str:
    import io
    from pypdf import PdfReader
    try:
        okuyucu = PdfReader(io.BytesIO(icerik))
        return "\n".join((s.extract_text() or "") for s in okuyucu.pages[:max_sayfa])
    except Exception:
        return ""
