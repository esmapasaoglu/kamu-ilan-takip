"""Masaüstü kısayolunun çalıştırdığı dosya: web arayüzünü açar (konsol penceresi açılmaz).

"--acma" ile tarayıcı açmadan arka planda başlar (Windows açılışında telefon erişimi için).
"""
import sys
from pathlib import Path

kok = Path(__file__).resolve().parent
sys.path.insert(0, str(kok))
sys.argv = [str(kok / "main.py"), "web", *sys.argv[1:]]
import main  # noqa: E402

main.main()
