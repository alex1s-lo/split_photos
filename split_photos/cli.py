from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .prepare import MANIFEST, extract_zips, human, prepare, select


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _root(inputs: list[Path], work: Path) -> Path:
    zips = [p for p in inputs if p.suffix.lower() == ".zip"]
    if zips:
        print(f"Extraction de {len(zips)} zip dans {work} ...")
        return extract_zips(zips, work)
    return inputs[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="split_photos", description="Déplacer des photos Google Photos par période vers un autre compte.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def rng(p):
        p.add_argument("input", nargs="+", type=Path, help="dossier Takeout extrait, ou un/des .zip")
        p.add_argument("--du", type=_d, help="date de début AAAA-MM-JJ")
        p.add_argument("--au", type=_d, help="date de fin AAAA-MM-JJ (incluse)")
        p.add_argument("--work", type=Path, default=Path("takeout_extrait"), help="dossier d'extraction des zip")

    p = sub.add_parser("apercu", help="compter ce qui serait déplacé (ne touche à rien)")
    rng(p)
    p = sub.add_parser("preparer", help="créer les lots à envoyer")
    rng(p)
    p.add_argument("--sortie", type=Path, default=Path("a_transferer"))
    p.add_argument("--lot-go", type=float, default=10.0, help="taille max d'un lot en Go")
    p.add_argument("--lot-fichiers", type=int, default=2000)
    p.add_argument("--deplacer", action="store_true", help="déplacer au lieu de copier (économise le disque)")
    p = sub.add_parser("connexion", help="autoriser l'accès au compte DESTINATION")
    p.add_argument("--client", type=Path, default=Path("client_secret.json"))
    p.add_argument("--token", type=Path, default=Path("token.json"))
    p = sub.add_parser("envoyer", help="envoyer les lots vers le compte destination (reprenable)")
    p.add_argument("dossier", type=Path, nargs="?", default=Path("a_transferer"))
    p.add_argument("--token", type=Path, default=Path("token.json"))
    p.add_argument("--album", help="ranger dans un album de ce nom")
    p = sub.add_parser("verifier", help="vérifier que tout est envoyé avant de supprimer à la source")
    p.add_argument("dossier", type=Path, nargs="?", default=Path("a_transferer"))

    a = ap.parse_args(argv)
    if a.cmd in ("apercu", "preparer"):
        items = select(_root(a.input, a.work), a.du, a.au)
        total = sum(i.size for i in items)
        nojson = sum(1 for i in items if not i.has_json)
        print(f"{len(items)} fichiers, {human(total)} — c'est l'espace que vous libérerez après suppression.")
        if nojson:
            print(f"Attention : {nojson} fichiers sans JSON (date = date du fichier, moins fiable).")
        if items:
            print(f"Du {items[0].taken.date()} au {items[-1].taken.date()}")
        if a.cmd == "preparer" and items:
            m = prepare(_root(a.input, a.work), a.sortie, a.du, a.au, a.lot_go, a.lot_fichiers, a.deplacer)
            print(f"Prêt : {len(m['files'])} fichiers dans {a.sortie}/ (manifeste {MANIFEST}).")
    elif a.cmd == "connexion":
        from .uploader import login
        login(a.client, a.token)
        print("Connexion enregistrée dans", a.token)
    elif a.cmd == "envoyer":
        from .uploader import upload
        ok, ko = upload(a.dossier, a.token, a.album)
        print(f"Terminé : {ok} envoyés, {ko} échecs. Relancez la commande pour réessayer les échecs.")
        return 1 if ko else 0
    elif a.cmd == "verifier":
        files = json.loads((a.dossier / MANIFEST).read_text())["files"]
        left = [f for f in files if not f["uploaded"]]
        if left:
            print(f"NE SUPPRIMEZ RIEN : {len(left)}/{len(files)} fichiers pas encore envoyés.")
            return 1
        print(f"OK : {len(files)}/{len(files)} envoyés. Vous pouvez supprimer cette période à la source.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
