"""Lecture d'un export Google Takeout (Google Photos) : médias + métadonnées JSON."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

MEDIA_EXT = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".avif", ".bmp",
    ".tif", ".tiff", ".dng", ".cr2", ".nef", ".arw", ".orf", ".rw2",
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".3gp", ".mts", ".m2ts", ".wmv", ".webm", ".mpg",
}
MAX_NAME = 46  # Takeout tronque les noms de JSON à ce nombre de caractères
SUPP = "supplemental-metadata"


@dataclass
class MediaItem:
    path: Path
    taken: datetime          # UTC
    size: int
    has_json: bool
    title: str


def _json_index(directory: Path) -> list[tuple[str, str, Path]]:
    """[(nom sans .json et sans suffixe (n), numéro '(n)' ou '', chemin)]"""
    out = []
    for p in directory.iterdir():
        if p.suffix.lower() != ".json" or not p.is_file():
            continue
        stem = p.name[:-5]
        m = re.search(r"(\(\d+\))$", stem)
        num = m.group(1) if m else ""
        if m:
            stem = stem[: m.start()]
        out.append((stem, num, p))
    return out


def _candidates(name: str) -> list[tuple[str, str]]:
    """Noms de base possibles (nom, '(n)') du JSON pour un fichier média."""
    cands: list[tuple[str, str]] = []
    base, num = name, ""
    m = re.match(r"^(.*?)(\(\d+\))(\.[^.]+)$", name)  # IMG(1).jpg -> IMG.jpg + (1)
    if m:
        base, num = m.group(1) + m.group(3), m.group(2)
    cands.append((base, num))
    cands.append((name, ""))
    m2 = re.match(r"^(.*)-(?:edited|modifié|bearbeitet|editado|modificato)(\.[^.]+)$", base, re.I)
    if m2:
        cands.append((m2.group(1) + m2.group(2), num))
    return cands


def find_sidecar(media: Path, index: list[tuple[str, str, Path]]) -> Optional[Path]:
    for cand, num in _candidates(media.name):
        for c in {cand, cand[:MAX_NAME]}:
            for stem, jnum, jpath in index:
                if jnum != num:
                    continue
                if stem == c:
                    return jpath
                if stem.startswith(c + ".") and SUPP.startswith(stem[len(c) + 1:]):
                    return jpath
    return None


def _read_taken(jpath: Path) -> Optional[tuple[datetime, str]]:
    try:
        data = json.loads(jpath.read_text(encoding="utf-8"))
        ts = int(data["photoTakenTime"]["timestamp"])
        return datetime.fromtimestamp(ts, tz=timezone.utc), data.get("title", "")
    except (OSError, ValueError, KeyError, TypeError):
        return None


def scan(root: Path) -> Iterator[MediaItem]:
    """Parcourt récursivement un dossier Takeout et produit les médias datés."""
    dirs = sorted({p.parent for p in root.rglob("*") if p.is_file() and p.suffix.lower() in MEDIA_EXT})
    for d in dirs:
        index = _json_index(d)
        for p in sorted(d.iterdir()):
            if not p.is_file() or p.suffix.lower() not in MEDIA_EXT:
                continue
            sidecar = find_sidecar(p, index)
            info = _read_taken(sidecar) if sidecar else None
            if info:
                taken, title = info
                yield MediaItem(p, taken, p.stat().st_size, True, title)
            else:  # pas de JSON : on se rabat sur la date du fichier
                taken = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
                yield MediaItem(p, taken, p.stat().st_size, False, p.name)


def in_range(item: MediaItem, start: Optional[date], end: Optional[date]) -> bool:
    d = item.taken.date()
    return (start is None or d >= start) and (end is None or d <= end)
