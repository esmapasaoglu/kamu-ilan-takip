"""SQLite: bildirilen ilanlar ve detay metni önbelleği."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path


class Depo:
    def __init__(self, yol: Path):
        self.db = sqlite3.connect(yol)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS bildirilen (kimlik TEXT PRIMARY KEY, baslik TEXT, zaman TEXT);
            CREATE TABLE IF NOT EXISTS detay (kimlik TEXT PRIMARY KEY, metin TEXT, zaman TEXT);
        """)

    def bildirildi_mi(self, kimlik: str) -> bool:
        return self.db.execute("SELECT 1 FROM bildirilen WHERE kimlik=?", (kimlik,)).fetchone() is not None

    def bildirildi(self, kimlik: str, baslik: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO bildirilen VALUES (?,?,?)",
                        (kimlik, baslik, datetime.now().isoformat(timespec="seconds")))
        self.db.commit()

    def detay_al(self, kimlik: str) -> str | None:
        r = self.db.execute("SELECT metin FROM detay WHERE kimlik=?", (kimlik,)).fetchone()
        return r[0] if r else None

    def detay_kaydet(self, kimlik: str, metin: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO detay VALUES (?,?,?)",
                        (kimlik, metin, datetime.now().isoformat(timespec="seconds")))
        self.db.commit()

    def temizle(self, gun: int = 120) -> None:
        sinir = (datetime.now() - timedelta(days=gun)).isoformat()
        self.db.execute("DELETE FROM detay WHERE zaman < ?", (sinir,))
        self.db.execute("DELETE FROM bildirilen WHERE zaman < ?", (sinir,))
        self.db.commit()

    def sifirla(self) -> None:
        self.db.execute("DELETE FROM bildirilen")
        self.db.commit()
