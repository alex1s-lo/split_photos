# split_photos — « couper-coller » de photos Google Photos entre deux comptes

## Ce qui est possible (et ce qui ne l'est pas)
Google n'offre **aucune** fonction « déplacer vers un autre compte », et depuis 2025 son API ne
permet plus de lire/supprimer une bibliothèque existante. Le seul chemin fiable est :

**Takeout (export par période) → cet outil (tri + envoi) → suppression à la source.**

L'outil fait le tri par dates précises, l'envoi reprenable vers le compte destination et la
vérification avant suppression. La suppression à la source reste **manuelle** (l'API ne la permet pas).

## Procédure
1. **Export** : <https://takeout.google.com> avec le compte *source* → « Désélectionner tout » → Google Photos
   → « Tous les albums » → cochez uniquement les dossiers « Photos de 2019 »… des années voulues → export en zip 2 Go ou 10 Go.
2. **Aperçu** (ne touche à rien) :
   `python -m split_photos apercu takeout-*.zip --du 2019-01-01 --au 2019-06-30`
   (accepte aussi un dossier déjà extrait). Affiche le nombre de fichiers et l'espace libéré.
3. **Préparer** les lots : `python -m split_photos preparer takeout-*.zip --du ... --au ... [--deplacer]`
   (dates de prise de vue réelles lues dans les JSON de Takeout ; lots de 10 Go par défaut).
4. **Envoi** vers le compte destination — deux options :
   - *Simple* : glisser-déposer les dossiers `a_transferer/lot_XXX` sur <https://photos.google.com> (compte destination).
   - *Automatique* (API) : créez un projet sur <https://console.cloud.google.com>, activez « Photos Library API »,
     créez un identifiant OAuth « Application de bureau », ajoutez votre compte destination comme utilisateur test,
     téléchargez `client_secret.json`, puis :
     `python -m split_photos connexion` puis `python -m split_photos envoyer --album "Photos 2019"`.
     Relançable à volonté : les fichiers déjà envoyés sont ignorés.
5. **Vérifier** : `python -m split_photos verifier` → n'affiche « OK » que si tout est envoyé.
6. **Supprimer à la source** : dans Google Photos (compte source), sélectionnez la période (clic sur la première photo,
   Maj+clic sur la dernière) → corbeille, puis **videz la corbeille** (l'espace n'est libéré qu'à ce moment).
   Vérifiez d'abord dans le compte destination que les photos sont bien là.

## Notes
- Aucune dépendance (Python ≥ 3.9, bibliothèque standard). Tests : `python -m pytest tests`.
- Les fichiers sans JSON utilisent la date du fichier (signalé par l'aperçu).
- Les envois via API comptent en qualité originale dans le quota du compte destination : vérifiez qu'il a la place.
- Gardez `client_secret.json` et `token.json` privés (déjà dans `.gitignore`).
