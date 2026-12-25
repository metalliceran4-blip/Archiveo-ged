# -*- coding: utf-8 -*-
"""Affiche APP_VERSION lu dans core.py (utilise par les scripts .bat)."""
import re
from pathlib import Path

txt = (Path(__file__).resolve().parent.parent / "core.py").read_text(encoding="utf-8")
print(re.search(r'APP_VERSION\s*=\s*"([^"]+)"', txt).group(1))
