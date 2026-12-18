"""GitHub Actions her saat çalışır; bu betik bugünkü taramanın zamanı gelip gelmediğine karar verir.

Yalnız standart kütüphane kullanır (paket kurmadan hızlıca çıkabilsin diye).
Çıktı: GITHUB_OUTPUT biçiminde "calis=true|false".
Kural: Türkiye saatiyle profildeki bildirim saati geçtiyse ve bugün henüz başarılı tarama yapılmadıysa çalış.
GitHub zamanlanmış işleri gecikmeli başlatabildiği için "saat tam tuttu mu" diye bakılmaz.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ENFAZLA_HATALI_DENEME = 3


def karar(simdi: datetime, saat: str, durum: dict, zorla: bool) -> bool:
    if zorla:
        return True
    bugun = simdi.date().isoformat()
    if durum.get("son_calisma") == bugun:
        return False
    if durum.get("hatali", {}).get(bugun, 0) >= ENFAZLA_HATALI_DENEME:
        return False
    try:
        s, d = (int(x) for x in saat.split(":"))
    except ValueError:
        s, d = 9, 0
    return (simdi.hour, simdi.minute) >= (s, d)


def main() -> None:
    durum_yolu = sys.argv[1] if len(sys.argv) > 1 else "durum.json"
    try:
        with open(durum_yolu, encoding="utf-8") as f:
            durum = json.load(f)
    except (OSError, ValueError):
        durum = {}
    try:
        profil = json.loads(os.environ.get("PROFIL_JSON") or "{}")
    except ValueError:
        profil = {}
    if not profil:
        print("PROFIL_JSON gizli ayarı yok; kurulum tamamlanmamış.", file=sys.stderr)
        print("calis=false")
        return
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    zorla = os.environ.get("ZORLA", "").lower() == "true"
    sonuc = karar(simdi, profil.get("bildirim_saati") or "09:00", durum, zorla)
    print(f"Türkiye saati {simdi:%Y-%m-%d %H:%M}, bildirim saati {profil.get('bildirim_saati')}, "
          f"son tarama {durum.get('son_calisma')}: {'çalış' if sonuc else 'bekle'}", file=sys.stderr)
    print(f"calis={'true' if sonuc else 'false'}")


if __name__ == "__main__":
    main()
