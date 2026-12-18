from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date

from .text import norm


@dataclass
class Ilan:
    kaynak: str                 # "Kariyer Kapısı", "SBB", "İŞKUR", "ilan.gov.tr"
    baslik: str
    kurum: str = ""
    url: str = ""
    il: str | None = None       # Biliniyorsa il; None = belirtilmemiş / çok il
    son_tarih: date | None = None
    tur: str = ""               # Kaynağın verdiği ilan türü (varsa)
    detay_kaynagi: dict = field(default_factory=dict)  # detay metnini almak için gereken bilgi
    detay: str = ""             # Şart metni (API/PDF'ten)
    ham_il: str | None = None   # Kaynağın listelediği il (çoklu profilde il kararı profile göre yeniden verilir)

    @property
    def kimlik(self) -> str:
        """Kaynaklar arası tekilleştirme için kararlı kimlik (URL'ye güvenilmez, SBB'de her seferinde değişir)."""
        anahtar = f"{norm(self.kurum)}|{norm(self.baslik)}|{self.son_tarih or ''}"
        return hashlib.sha1(anahtar.encode()).hexdigest()[:16]

    @property
    def tam_metin(self) -> str:
        return f"{self.kurum}\n{self.baslik}\n{self.tur}\n{self.detay}"
