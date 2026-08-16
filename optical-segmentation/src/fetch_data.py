"""
Name: Mason Smith
Course: EE 4323 -- Digital Image Processing -- Final Project
Purpose: Download the Artificial Lunar Rocky Landscape Dataset from Kaggle into data/raw/.

A marker file `data/raw/.complete` is written on success. 
Requires Kaggle credentials at ~/.kaggle/kaggle.json (chmod 600).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

DATASET = "romainpessia/artificial-lunar-rocky-landscape-dataset"


def fetch(out_dir: Path, force: bool = False) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    marker = out_dir / ".complete"
    if marker.exists() and not force:
        print(f"[fetch_data] dataset already present at {out_dir} (marker .complete exists); skipping.")
        return

    cmd = ["kaggle", "datasets", "download", "-d", DATASET, "-p", str(out_dir), "--unzip"]
    print(f"[fetch_data] running: {' '.join(cmd)}")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        sys.exit(f"[fetch_data] kaggle download failed (exit {res.returncode})")

    marker.write_text("ok\n")
    print(f"[fetch_data] wrote marker {marker}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data/raw"))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    fetch(args.out, force=args.force)


if __name__ == "__main__":
    main()
