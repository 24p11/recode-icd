"""Assemble le paquet de livraison des fiches pour les data scientists.

Contenu de l'archive :

- `cards_library/` — la bibliothèque du profil `generation` complète,
  index et CONTRAT.md compris ;
- `codes.csv` — les 42 897 codes du kit ATIH, deux écritures, codable,
  statut (phase A chantier codeur) ;
- `descendants_codables.csv` — la liste de la boucle de correction
  (phase B) ;
- `formulations.csv` — le vivier de recherche (rendu, sans plafond R2) ;
- `extensions_preambule.md` — généré du kit ;
- `LIVRAISON.md` — une page générée : version, chiffres, contenu ;
- `guide_usage_fiches.md` et `resolveur_mode_emploi.md` — copiés de
  `docs/livraison/` ;
- `GENERATIONS.md` — le journal des générations, entrée de CETTE
  livraison comprise ;
- `controle_fiches_<version>.md` — le rapport qualité de la version.

Nommage : `recode-icd_fiches_generation_<hash de version>_<millésime kit>.tar.gz`
dans `outputs/livraisons/` (non committé). Le hash est celui de la
VERSION (dernier commit des intrants, `recode_icd.version`), le même que
portent les fiches.

Trois verrous (`recode_icd.livraison.verifie_livrable`) : arbre git
propre, `--description` obligatoire (la seule ligne humaine du journal),
rapport qualité VERT de la version courante — `--deroger "motif"` pour
livrer malgré un rapport rouge, tracé au journal. Le script AJOUTE son
entrée à `docs/livraison/GENERATIONS.md` (à committer ensuite) sans
jamais réécrire les précédentes.

Usage
-----
    uv run recode-icd cards tout          # build + contrôle + rapport
    uv run python scripts/preparer_livraison.py \\
        --description "intégration des synonymes vérifiés, registre étendu"
"""

from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import tarfile
from pathlib import Path

import polars as pl
import yaml

from recode_icd.cards import _eager, charge_politique
from recode_icd.couverture import charge_contexte
from recode_icd.equivalences import (
    DEFAULT_CURATED_PATH as EQUIVALENCES_CURATED,
)
from recode_icd.equivalences import (
    construit_equivalences_csv,
    load_equivalences,
)
from recode_icd.livraison import (
    LivraisonRefuseeError,
    ajoute_au_journal,
    chemin_rapport,
    construit_codes_csv,
    construit_descendants_codables,
    construit_formulations_csv,
    redige_entree,
    redige_preambule_extensions,
    sources_de_la_derniere_entree,
    sources_majeures,
    verifie_livrable,
)
from recode_icd.utils.loaders_dev import load_exploration_context
from recode_icd.version import version_du_depot

RACINE = Path(__file__).resolve().parents[1]
BIBLIOTHEQUE = RACINE / "outputs" / "cards_library"
SORTIE = RACINE / "outputs" / "livraisons"
REPORTS = RACINE / "reports"
JOURNAL = RACINE / "docs" / "livraison" / "GENERATIONS.md"
MANIFESTE = RACINE / "referentials" / "curation" / "sources_brutes.yaml"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(RACINE), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def _millesime_kit() -> str:
    kits = sorted(RACINE.glob("data/CIM_ATIH_*"))
    if not kits:
        raise SystemExit("Aucun kit ATIH sous data/ — millésime introuvable.")
    return kits[-1].name.removeprefix("CIM_").replace("_", "-").lower()  # atih-2025


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Assemble le paquet de livraison des fiches.")
    parser.add_argument(
        "--description",
        help="Ce que cette génération apporte, en quelques mots (OBLIGATOIRE — journal).",
    )
    parser.add_argument(
        "--deroger",
        metavar="MOTIF",
        help="Livrer malgré un rapport qualité rouge ; le motif est tracé au journal.",
    )
    return parser.parse_args()


def _note_de_nouveautes() -> str | None:
    """La note de nouveautés la plus récente, si aucune entrée ne la cite déjà."""
    notes = sorted((RACINE / "docs" / "livraison").glob("nouveautes_fiches_*.md"))
    if not notes or notes[-1].name in JOURNAL.read_text(encoding="utf-8"):
        return None
    return notes[-1].name


def main() -> None:
    args = _arguments()
    if _git("status", "--porcelain"):
        raise SystemExit(
            "Arbre git non propre : committer ou remiser avant de livrer "
            "(le nom de l'archive certifie un état exact du dépôt)."
        )
    if not (BIBLIOTHEQUE / "index.csv").exists():
        raise SystemExit(
            "Index canonique absent (index.csv) : lancer `recode-icd cards build` d'abord."
        )

    millesime = _millesime_kit()
    version = version_du_depot(millesime, RACINE)
    try:
        synthese = verifie_livrable(
            version=version,
            description=args.description,
            reports_dir=REPORTS,
            deroger=args.deroger,
        )
    except LivraisonRefuseeError as refus:
        raise SystemExit(f"LIVRAISON REFUSÉE — {refus}") from refus
    sha = version.hash
    aujourdhui = dt.date.today().isoformat()
    index = pl.read_csv(BIBLIOTHEQUE / "index.csv", infer_schema_length=0)
    versions_index = set(index["version"].to_list()) if "version" in index.columns else set()
    if versions_index != {version.longue}:
        raise SystemExit(
            f"LIVRAISON REFUSÉE — index {sorted(versions_index)} ≠ version courante "
            f"{version.longue} : bibliothèque périmée, rebâtir (`recode-icd cards tout`)."
        )
    atih = pl.read_parquet(RACINE / "referentials/processed/atih_codes.parquet")
    ctx = load_exploration_context()
    outils = charge_politique(_eager(ctx.merged))
    codes_csv = construit_codes_csv(atih, sha)
    descendants_csv = construit_descendants_codables(charge_contexte(), atih, sha)
    equivalences_csv = None
    if EQUIVALENCES_CURATED.is_file():
        equivalences_csv = construit_equivalences_csv(load_equivalences(), sha)
        if equivalences_csv.is_empty():
            equivalences_csv = None  # rien de relu : pas de fichier vide livré
    formulations_csv, n_hors_kit = construit_formulations_csv(_eager(ctx.flat), atih, outils, sha)
    preambule = redige_preambule_extensions(atih)
    n_total = index.height
    n_troncs = index.filter(pl.col("classe_generation") == "tronc_composition").height
    registre = yaml.safe_load(
        (RACINE / "referentials/curation/registre_formulations.yaml").read_text(encoding="utf-8")
    )
    n_ecartees = len(registre.get("ecartees") or [])

    livraison_md = f"""\
# Livraison — bibliothèque de fiches CIM-10, profil `generation`

**Version** : `{version.longue}` (hash `{sha}`, celui que portent les
fiches) · kit ATIH **{millesime}** · livrée le {aujourdhui} · dépôt
`recode-icd`. {args.description.strip()}

## Contenu

| Fichier | Rôle |
|---|---|
| `cards_library/` | {n_total} fiches Markdown, une par code codable en MCO ({n_total - n_troncs} émissibles + {n_troncs} troncs de composition du chapitre XX), rangées par chapitre |
| `cards_library/index.csv` | index canonique (noyau garanti : `code`, `fichier`, `statut_mco`, `format_version`) — **commencer ici** ; `_index.csv` déprécié, dernier cycle |
| `cards_library/CONTRAT.md` | le contrat de l'index : noyau garanti, sémantique `tronc_composition`, canal officiel |
| `codes.csv` | TOUS les codes du kit ATIH ({codes_csv.height}) : `code_atih` (sans point, extension collée — la clé des consommateurs), forme pointée, libellé, `codable_mco`, `statut_mco` — la seule source de la liste des codes |
| `formulations.csv` | {formulations_csv.height} formulations rendues (après R1/R3/registre archaïque, SANS plafond R2) pour la recherche par mots-clés |
| `descendants_codables.csv` | {descendants_csv.height} couples (nœud du kit, descendant codable avec fiche) pour la boucle de correction/affinage — même logique que le résolveur |
{f"| `equivalences.csv` | {equivalences_csv.height} équivalences entre mots relues (dictionnaire de recherche, règle de pliage au CONTRAT) |" if equivalences_csv is not None else ""}
| `extensions_preambule.md` | les extensions PMSI expliquées, généré du kit |
| `guide_usage_fiches.md` | structure des fiches, usage de l'index, version des fiches, les « à ne pas faire » |
| `GENERATIONS.md` | journal des générations livrées — cette livraison en tête |
| `controle_fiches_{version.longue}.md` | rapport qualité de cette version : provenance des formulations, écarts fiches ↔ données |
| `resolveur_mode_emploi.md` | `recode-icd resoudre` : toute écriture d'un code → fiche ou raison motivée |

## Garanties de cette version

- **Couverture 100 %** : tout code autorisé en MCO a sa fiche
  (invariant I1) ; le chapitre XX est couvert par composition
  (25 348 codes composés → 1 021 troncs, dont {n_troncs} portent une
  fiche de génération).
- **Aucun code non codable présenté comme émissible** (invariant I2) —
  seule exception, déclarée et marquée : les troncs du chapitre XX
  (`classe_generation=tronc_composition`).
- **Formulations filtrées du registre archaïque** : {n_ecartees}
  formulations de certificat de décès / terminologie désuète écartées
  sur verdict clinicien ligne à ligne (validation RF
  {registre["validation"]["date"]}, complément {registre["validation"].get("complement", "—")}).
- Fiches **déterministes** : même dépôt, même build, mêmes octets.

## Point d'entrée conseillé

1. Lire `CONTRAT.md`, charger `index.csv`, filtrer `classe_generation == "emissible"`.
2. Lire la fiche via `fichier`.
3. Pour tout code venant d'ailleurs (autre écriture, code composé,
   code interdit) : passer par le résolveur, jamais par une jointure
   manuelle — cf. `resolveur_mode_emploi.md`.

Retours et codes non résolus : joindre le journal du résolveur
(`--journal`) à vos remontées.
"""

    # Journal des générations : l'entrée s'ajoute AVANT l'archive, qui
    # l'embarque. Les entrées passées ne sont jamais réécrites.
    manifeste = yaml.safe_load(MANIFESTE.read_text(encoding="utf-8")) if MANIFESTE.is_file() else {}
    entree = redige_entree(
        version=version,
        date_livraison=aujourdhui,
        description=args.description,
        synthese=synthese,
        sources=sources_majeures(manifeste or {}),
        sources_precedentes=sources_de_la_derniere_entree(JOURNAL.read_text(encoding="utf-8")),
        nouveautes=_note_de_nouveautes(),
        deroger=args.deroger,
    )
    if ajoute_au_journal(JOURNAL, entree, version):
        print(
            f"journal : entrée {version.longue} ajoutée à {JOURNAL.relative_to(RACINE)} (à committer)"
        )
    else:
        print(f"journal : la version {version.longue} a déjà son entrée — journal inchangé")

    SORTIE.mkdir(parents=True, exist_ok=True)
    nom = f"recode-icd_fiches_generation_{sha}_{millesime}"
    chemin = SORTIE / f"{nom}.tar.gz"
    docs = RACINE / "docs" / "livraison"
    with tarfile.open(chemin, "w:gz") as tar:

        def _ajoute_texte(nom_fichier: str, contenu: str) -> None:
            import io

            donnees = contenu.encode("utf-8")
            info = tarfile.TarInfo(f"{nom}/{nom_fichier}")
            info.size = len(donnees)
            info.mtime = int(dt.datetime.now().timestamp())
            tar.addfile(info, io.BytesIO(donnees))

        _ajoute_texte("LIVRAISON.md", livraison_md)
        _ajoute_texte("codes.csv", codes_csv.write_csv())
        _ajoute_texte("descendants_codables.csv", descendants_csv.write_csv())
        if equivalences_csv is not None:
            _ajoute_texte("equivalences.csv", equivalences_csv.write_csv())
        _ajoute_texte("formulations.csv", formulations_csv.write_csv())
        _ajoute_texte("extensions_preambule.md", preambule)
        if n_hors_kit:
            print(f"formulations hors kit écartées (codes inconnus du kit) : {n_hors_kit}")
        tar.add(docs / "guide_usage_fiches.md", arcname=f"{nom}/guide_usage_fiches.md")
        tar.add(docs / "resolveur_mode_emploi.md", arcname=f"{nom}/resolveur_mode_emploi.md")
        tar.add(JOURNAL, arcname=f"{nom}/GENERATIONS.md")
        rapport_md = chemin_rapport(REPORTS, version, ".md")
        tar.add(rapport_md, arcname=f"{nom}/{rapport_md.name}")
        # L'archive se construit depuis L'INDEX, jamais depuis le
        # répertoire (CONTRAT.md : l'index fait foi). Le build nettoie
        # désormais ses résidus, mais la règle reste : 1 709 fiches
        # périmées mesurées le 2026-09-12 avant le contrat.
        tar.add(BIBLIOTHEQUE / "index.csv", arcname=f"{nom}/cards_library/index.csv")
        tar.add(BIBLIOTHEQUE / "_index.csv", arcname=f"{nom}/cards_library/_index.csv")
        tar.add(BIBLIOTHEQUE / "CONTRAT.md", arcname=f"{nom}/cards_library/CONTRAT.md")
        for filepath in sorted(index["fichier"].to_list()):
            fiche = BIBLIOTHEQUE / filepath
            if not fiche.exists():
                raise SystemExit(f"Fiche à l'index mais absente du disque : {filepath}")
            tar.add(fiche, arcname=f"{nom}/cards_library/{filepath}")

    taille = chemin.stat().st_size / 1_048_576
    print(
        f"{chemin} ({taille:.1f} Mo) — {n_total} fiches, version {version.longue}, kit {millesime}"
    )


if __name__ == "__main__":
    main()
