"""Copy .run files from the Steam history dir to the local data/ dir.

Mtime+size based incremental sync. Safe to call on every dashboard refresh.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from .config import DATA_DIR, STEAM_HISTORY_PATH


def sync_runs(
    src: Path = STEAM_HISTORY_PATH, dst: Path = DATA_DIR
) -> tuple[int, int]:
    """Copy new/changed .run files from src to dst. Returns (copied, skipped)."""
    dst.mkdir(parents=True, exist_ok=True)
    if not src.exists():
        return 0, 0

    copied = skipped = 0
    for src_file in src.glob("*.run"):
        dst_file = dst / src_file.name
        if dst_file.exists():
            s_stat = src_file.stat()
            d_stat = dst_file.stat()
            if s_stat.st_size == d_stat.st_size and int(s_stat.st_mtime) <= int(
                d_stat.st_mtime
            ):
                skipped += 1
                continue
        shutil.copy2(src_file, dst_file)
        copied += 1
    return copied, skipped
