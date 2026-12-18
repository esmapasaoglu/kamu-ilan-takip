"""GitHub Actions her saat çalışır; bu betik bugünkü taramanın zamanı gelip gelmediğine karar verir.

Yalnız standart kütüphane kullanır (paket kurmadan hızlıca çıkabilsin diye).
Çıktı: GITHUB_OUTPUT biçiminde "calis=true|false".
Kural: Türkiye saatiyle bir kişinin bildirim saati geçtiyse ve o kişiye bugün henüz bildirim yapılmadıysa çalış.
GitHub zamanlanmış işleri gecikmeli başlatabildiği için "saat tam tuttu mu" diye bakılmaz.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ENFAZLA_HATALI_DENEME = 3


def karar(simdi: datetime, saat: str, son_calisma: str | None, hatali: int = 0) -> bool:
    if son_calisma == simdi.date().isoformat() or hatali >= ENFAZLA_HATALI_DENEME:
        return False
    try:
        s, d = (int(x) for x in saat.split(":"))
    except ValueError:
        s, d = 9, 0
    return (simdi.hour, simdi.minute) >= (s, d)


def sirasi_gelenler(simdi: datetime, profiller: dict, durum: dict) -> list[str]:
    bugun = simdi.date().isoformat()
    hatali = (durum.get("hatali") or {}).get(bugun, 0)
    kisiler = durum.get("kisiler") or {}
    return [k for k, v in profiller.items()
            if karar(simdi, (v.get("profil") or {}).get("bildirim_saati") or "09:00",
                     (kisiler.get(k) or {}).get("son_calisma"), hatali)]


def main() -> None:
    durum_yolu = sys.argv[1] if len(sys.argv) > 1 else "durum.json"
    try:
        with open(durum_yolu, encoding="utf-8") as f:
            durum = json.load(f)
    except (OSError, ValueError):
        durum = {}
    try:
        profiller = json.loads(os.environ.get("PROFILLER_JSON") or "{}")
    except ValueError:
        profiller = {}
    if not profiller:
        print("PROFILLER_JSON gizli ayarı yok; kurulum tamamlanmamış.", file=sys.stderr)
        print("calis=false")
        return
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    zorla = os.environ.get("ZORLA", "").lower() == "true"
    gelen = sirasi_gelenler(simdi, profiller, durum)
    print(f"Türkiye saati {simdi:%Y-%m-%d %H:%M}; {len(profiller)} kişi, sırası gelen {len(gelen)}"
          f"{' (elle başlatıldı)' if zorla else ''}", file=sys.stderr)
    print(f"calis={'true' if (zorla or gelen) else 'false'}")


if __name__ == "__main__":
    main()
