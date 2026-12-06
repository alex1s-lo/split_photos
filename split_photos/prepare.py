"""Sélection par période, découpage en lots, copie/déplacement et manifeste."""
from __future__ import annotations

import json
import os
import shutil
import zipfile
from datetime import date
from pathlib import Path
from typing import Optional

from .takeout import MediaItem, in_range, scan

MANIFEST = "manifest.json"


def extract_zips(sources: list[Path], workdir: Path) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    for z in sources:
        with zipfile.ZipFile(z) as zf:
            for member in zf.infolist():  # protection zip-slip
                target = (workdir / member.filename).resolve()
                if not str(target).startswith(str(workdir.resolve())):
                    raise ValueError(f"Chemin suspect dans {z}: {member.filename}")
            zf.extractall(workdir)
    return workdir


def human(n: float) -> str:
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or unit == "To":
            return f"{n:.1f} {unit}" if unit != "o" else f"{int(n)} o"
        n /= 1024
    return ""


def select(root: Path, start: Optional[date], end: Optional[date]) -> list[MediaItem]:
    return sorted((i for i in scan(root) if in_range(i, start, end)), key=lambda i: i.taken)


def make_batches(items: list[MediaItem], max_bytes: int, max_files: int) -> list[list[MediaItem]]:
    batches: list[list[MediaItem]] = [[]]
    size = 0
    for it in items:
        if batches[-1] and (size + it.size > max_bytes or len(batches[-1]) >= max_files):
            batches.append([])
            size = 0
        batches[-1].append(it)
        size += it.size
    return [b for b in batches if b]


def prepare(root: Path, out: Path, start, end, max_gb: float, max_files: int, move: bool) -> dict:
    items = select(root, start, end)
    out.mkdir(parents=True, exist_ok=True)
    batches = make_batches(items, int(max_gb * 1024**3), max_files)
    manifest = {"start": str(start) if start else None, "end": str(end) if end else None, "files": []}
    for n, batch in enumerate(batches, 1):
        bdir = out / f"lot_{n:03d}"
        bdir.mkdir(exist_ok=True)
        for it in batch:
            dest = bdir / it.path.name
            k = 1
            while dest.exists():
                dest = bdir / f"{it.path.stem}_{k}{it.path.suffix}"
                k += 1
            (shutil.move if move else shutil.copy2)(it.path, dest)
            ts = it.taken.timestamp()
            os.utime(dest, (ts, ts))  # la date de prise de vue devient la date du fichier
            manifest["files"].append({
                "path": str(dest.relative_to(out)), "taken": it.taken.isoformat(),
                "size": it.size, "uploaded": False,
            })
    (out / MANIFEST).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest
