#!/usr/bin/env python3
"""One-shot offline setup for LinguaForge:
1. Installs Argos Translate offline neural models for English <-> Hindi (MIT).
2. Builds both the seed and full Kaikki.org Wiktionary Hindi FTS5 SQLite dictionary.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def install_argos_hi_en() -> None:
    import argostranslate.package as pkg  # type: ignore

    print("[INFO] Updating Argos Translate package index...")
    pkg.update_package_index()
    available = pkg.get_available_packages()
    installed = {(p.from_code, p.to_code) for p in pkg.get_installed_packages()}

    for src, dst in [("en", "hi"), ("hi", "en")]:
        if (src, dst) in installed:
            print(f"[OK] Argos model {src} -> {dst} already installed.")
            continue
        match = next((p for p in available if p.from_code == src and p.to_code == dst), None)
        if not match:
            print(f"[WARN] Argos model {src} -> {dst} not found in index.")
            continue
        print(f"[INFO] Downloading & installing Argos model {src} -> {dst} (MIT)...")
        download_path = match.download()
        pkg.install_from_path(download_path)
        print(f"[OK] Installed Argos model {src} -> {dst}.")


def main() -> None:
    install_argos_hi_en()
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_dictionary.py"), "--full"],
        check=True,
    )
    print("\n[DONE] LinguaForge is now 100% offline-ready!")


if __name__ == "__main__":
    main()
