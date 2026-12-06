"""CLI `recode-icd controle-fiches` — contrôle des fiches rendues."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from recode_icd import controle_fiches
from recode_icd.cards import _eager, charge_politique
from recode_icd.utils.loaders_dev import load_exploration_context
from recode_icd.version import kit_atih, version_du_depot


def lance_controle(racine: Path, reports_dir: Path) -> controle_fiches.Resultat:
    """Charge les données, contrôle les trois bibliothèques, écrit les rapports."""
    ctx = load_exploration_context()
    if ctx.atih is None or ctx.flat is None or ctx.merged is None:
        raise typer.BadParameter("CSV maître, merged_codes ou atih_codes introuvable.")
    atih = _eager(ctx.atih)
    merged = _eager(ctx.merged)
    version = version_du_depot(kit_atih(str(atih["millesime"][0])), racine)
    resultat = controle_fiches.execute(
        version=version,
        racine=racine,
        flat=_eager(ctx.flat),
        merged=merged,
        atih=atih,
        rec_codes=None if ctx.recommendation_codes is None else _eager(ctx.recommendation_codes),
        recs=None if ctx.recommendations is None else _eager(ctx.recommendations),
        outils=charge_politique(merged),
        reports_dir=reports_dir,
    )
    controle_fiches.ecrit(resultat, reports_dir)
    return resultat


def controle_fiches_cmd(
    reports_dir: Annotated[
        Path, typer.Option("--reports-dir", file_okay=False, help="Dossier des rapports.")
    ] = Path("reports"),
) -> None:
    """Contrôle les fiches RENDUES des trois bibliothèques contre les données.

    Volet A : provenance de chaque formulation ; volet B : consignes,
    statut MCO, exclusions héritées, index ; tampon de version. Écrit
    `controle_fiches_<version>.md|json` et les CSV de détail. Code
    retour 1 si le rapport n'est pas vert.
    """
    affiche_resultat(lance_controle(Path.cwd(), reports_dir))


def affiche_resultat(resultat: controle_fiches.Resultat) -> None:
    """Résumé console ; code retour 1 si le rapport n'est pas vert."""
    s = resultat.synthese
    typer.echo(f"Version               : {s['version']} (kit {s['kit']})")
    for nom, b in s["bibliotheques"].items():
        typer.echo(
            f"{nom:<22}: {b['fiches']} fiches, {b['formulations']} formulations, "
            f"{b['origines_inconnues']} d'origine inconnue"
        )
    for cle, v in s["ecarts"].items():
        typer.echo(f"  écarts {cle:<28}: {v['total']} ({v['arbitres']} arbitrés)")
    for nom, ok in s["invariants"].items():
        if not ok:
            typer.echo(f"  INVARIANT VIOLÉ : {nom}", err=True)
    for a in s["avertissements"]:
        typer.echo(f"  avertissement : {a}", err=True)
    typer.echo(f"Verdict               : {'VERT' if resultat.vert else 'ROUGE'}")
    typer.echo(f"Rapport               : {resultat.fichiers[-1]}")
    if not resultat.vert:
        raise typer.Exit(code=1)
