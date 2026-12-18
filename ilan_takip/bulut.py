"""Bulut sürümü yardımcıları: şifreleme, Web Push gönderimi, anahtar üretimi.

Bulut sürümünde tarama GitHub Actions'ta çalışır, sonuçlar şifrelenip GitHub Pages'te yayınlanır ve
telefonun ana ekranına eklenen uygulamaya doğrudan (Web Push ile) bildirim gönderilir.
"""
from __future__ import annotations

import base64
import json
import os
import secrets


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def b64u_coz(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ------------------------------------------------------------ anahtarlar

def anahtarlar_uret() -> dict:
    """VAPID anahtar çifti (bildirim gönderen kimliği) ve site şifreleme anahtarı."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    ozel = ec.generate_private_key(ec.SECP256R1())
    acik = ozel.public_key().public_bytes(serialization.Encoding.X962,
                                          serialization.PublicFormat.UncompressedPoint)
    return {
        "vapid_ozel": b64u(ozel.private_numbers().private_value.to_bytes(32, "big")),
        "vapid_acik": b64u(acik),
        "site_anahtar": b64u(secrets.token_bytes(32)),
    }


# ------------------------------------------------------------ şifreleme (AES-256-GCM, tarayıcıda WebCrypto ile çözülür)

def sifrele(veri: dict, anahtar: str) -> dict:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    iv = os.urandom(12)
    sifreli = AESGCM(b64u_coz(anahtar)).encrypt(iv, json.dumps(veri, ensure_ascii=False).encode(), None)
    return {"v": 1, "iv": b64u(iv), "veri": b64u(sifreli)}


def coz(paket: dict, anahtar: str) -> dict:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    duz = AESGCM(b64u_coz(anahtar)).decrypt(b64u_coz(paket["iv"]), b64u_coz(paket["veri"]), None)
    return json.loads(duz)


# ------------------------------------------------------------ Web Push

def push_gonder(aboneler: list[dict], baslik: str, govde: str, vapid_ozel: str, iletisim: str,
                url: str = "./") -> tuple[int, list[str]]:
    """Her aboneye bildirim gönderir. (gönderilen sayı, hata mesajları) döner.
    iletisim: VAPID 'sub' alanı (https:// adresi; e-posta gerekmez)."""
    from urllib.parse import urlsplit

    from pywebpush import WebPushException, webpush

    # VAPID 'sub' yalnız kök adres kabul eder: https://kullanici.github.io (yol olmadan)
    u = urlsplit(iletisim)
    iletisim = f"{u.scheme}://{u.netloc}" if u.scheme == "https" and u.netloc else "https://github.com"
    yuk = json.dumps({"baslik": baslik, "govde": govde, "url": url}, ensure_ascii=False)
    gonderilen, hatalar = 0, []
    for i, abone in enumerate(aboneler, 1):
        try:
            webpush(subscription_info=abone, data=yuk, vapid_private_key=vapid_ozel,
                    vapid_claims={"sub": iletisim}, ttl=24 * 3600, timeout=30,
                    headers={"Urgency": "normal"})
            gonderilen += 1
        except WebPushException as e:
            kod = getattr(e.response, "status_code", None)
            if kod in (404, 410):
                hatalar.append(f"{i}. cihazın bildirim izni geçersiz (uygulamada bildirimleri yeniden aç)")
            else:
                hatalar.append(f"{i}. cihaza bildirim gönderilemedi ({kod or type(e).__name__})")
        except Exception as e:  # ağ hatası vb.
            hatalar.append(f"{i}. cihaza bildirim gönderilemedi ({type(e).__name__})")
    return gonderilen, hatalar
