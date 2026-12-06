import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def mk(d: Path, name, ts, jname=None, size=10):
    (d / name).write_bytes(b"x" * size)
    (d / (jname or name + ".json")).write_text(json.dumps({"title": name, "photoTakenTime": {"timestamp": str(ts)}}))


def run(*a):
    return subprocess.run([sys.executable, "-m", "split_photos", *a], cwd=ROOT, capture_output=True, text=True)


def test_range_and_sidecars(tmp_path):
    d = tmp_path / "Takeout" / "Google Photos" / "Photos from 2019"
    d.mkdir(parents=True)
    mk(d, "a.jpg", 1546300800 + 86400 * 10)                                  # 2019-01-11
    mk(d, "b.jpg", 1560000000, "b.jpg.supplemental-metadata.json")           # 2019-06-08
    mk(d, "c.jpg", 1560000000, "c.jpg.supplemental-metad.json")              # tronqué
    (d / "a-edited.jpg").write_bytes(b"y")                                   # utilise le JSON de a.jpg
    mk(d, "d.jpg", 1560000000)
    (d / "d(1).jpg").write_bytes(b"z")
    (d / "d.jpg(1).json").write_text(json.dumps({"photoTakenTime": {"timestamp": "1700000000"}}))  # 2023
    r = run("apercu", str(tmp_path / "Takeout"), "--du", "2019-01-01", "--au", "2019-12-31")
    assert "5 fichiers" in r.stdout, r.stdout + r.stderr
    out = tmp_path / "out"
    r = run("preparer", str(tmp_path / "Takeout"), "--du", "2019-06-01", "--au", "2019-12-31", "--sortie", str(out), "--lot-fichiers", "2")
    assert "3 fichiers" in r.stdout, r.stdout + r.stderr
    mf = json.loads((out / "manifest.json").read_text())
    assert {Path(f["path"]).name for f in mf["files"]} == {"b.jpg", "c.jpg", "d.jpg"}
    assert (out / "lot_002").exists()
    assert int(os.stat(out / mf["files"][0]["path"]).st_mtime) == 1560000000
    assert run("verifier", str(out)).returncode == 1
