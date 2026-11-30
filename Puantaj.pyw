"""Çift tıklayınca konsol penceresi açmadan uygulamayı başlatır (pythonw ile)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from puantaj.__main__ import main  # noqa: E402

sys.exit(main())
