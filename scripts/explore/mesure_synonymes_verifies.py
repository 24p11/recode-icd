"""Rapport d'effet du chantier « synonymes vérifiés » (2026-12-04).

Pourquoi ce script existe
-------------------------
La section « Formulations cliniques alternatives » change de
composition : les synonymes vérifiés du fichier SYN2026 passent en
vague 1, le pipeline historique en vague 2 de complément. Ce script
mesure l'effet AVANT de reconstruire les bibliothèques, sur le VRAI
chemin de code de l'assemblage (`cards.vivier_formulations`,
`cards._compose_vagues`) — pas une réimplémentation.

- **Avant** : la politique committée avant le chantier
  (`git show <REF_AVANT>:referentials/curation/chapter_policy.yaml`),
  qui ne déclare pas de vagues et ne connaît pas les sources SYN2026 —
  elles y sont ignorées. Même CSV maître, mêmes lexiques R3, même
  registre : seul le chantier diffère.
- **Après** : la politique courante.

Périmètre : les fiches feuilles du profil `generation`
(`outputs/cards_library/index.csv`) ; tirage R2 par `rng_pour_code`,
comme le build.

Sorties : tableaux markdown sur la sortie standard, et
`docs/analyses/<DATE>_synonymes_verifies_effet_par_chapitre.csv`.

Usage
-----
    uv run python scripts/explore/mesure_synonymes_verifies.py
"""

from __future__ import annotations

import dataclasses
import statistics
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import polars as pl

from recode_icd import cards
from recode_icd.accents import LEXIQUE_VIDE
from recode_icd.policy import load_policy
from recode_icd.utils.loaders_dev import load_exploration_context

DATE = "2026-12-04"
RACINE = Path(__file__).resolve().parents[2]
SORTIE = RACINE / "docs" / "analyses"
#: Dernier commit avant le chantier (politique sans vagues).
REF_AVANT = "70ff953"
#: Fiches à compléter du registre des formulations + témoins du chantier.
FICHES_NOMMEES = (
    "I64",
    "E00.0",
    "E00.1",
    "E00.2",
    "E00.9",
    "H65.9",
    "F44.5",
    "J31.1",
    "R51",
    "Z23.0",
)
TRANCHES = ("0", "1-4", "5-9", "10", "11-20", ">20")


def _tranche(n: int) -> str:
    if n == 0:
        return "0"
    if n <= 4:
        return "1-4"
    if n <= 9:
        return "5-9"
    if n == 10:
        return "10"
    return "11-20" if n <= 20 else ">20"


def _politique_avant(outils: cards.PolitiqueFiches) -> cards.PolitiqueFiches:
    yaml = subprocess.run(
        [
            "git",
            "-C",
            str(RACINE),
            "show",
            f"{REF_AVANT}:referentials/curation/chapter_policy.yaml",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    with tempfile.TemporaryDirectory() as tmp:
        chemin = Path(tmp) / "chapter_policy.yaml"
        chemin.write_text(yaml, encoding="utf-8")
        policy = load_policy(chemin)
    return dataclasses.replace(outils, policy=policy, accents=LEXIQUE_VIDE)


def _section(sub: pl.DataFrame, code: str, outils: cards.PolitiqueFiches) -> list[cards._Candidate]:
    chapitre, blocs = outils.hierarchie_de(code)
    vivier = cards.vivier_formulations(sub, chapitre, blocs, outils)
    return cards._compose_vagues(
        vivier,
        outils,
        outils.policy.plafond_famille_feuilles,
        cards.rng_pour_code(cards.DEFAULT_SEED, code),
    )


def main() -> None:
    ctx = load_exploration_context()
    flat = cards._eager(ctx.flat).filter(pl.col("type") == "synonyme")
    apres = cards.charge_politique(cards._eager(ctx.merged))
    avant = _politique_avant(apres)
    vague_1 = set(apres.policy.vagues[0])

    index = pl.read_csv(RACINE / "outputs/cards_library/index.csv", infer_schema_length=0)
    codes = index["code"].to_list()
    par_code = {str(sub["code"][0]): sub for sub in flat.partition_by("code", maintain_order=True)}
    vide = flat.head(0)

    lignes: list[dict[str, object]] = []
    nommees: dict[str, tuple[list[cards._Candidate], list[cards._Candidate]]] = {}
    for code in codes:
        sub = par_code.get(code, vide)
        s_avant = _section(sub, code, avant)
        s_apres = _section(sub, code, apres)
        chapitre, _ = apres.hierarchie_de(code)
        lignes.append(
            {
                "code": code,
                "chapitre": chapitre or "?",
                "n_avant": len(s_avant),
                "n_apres": len(s_apres),
                "n_vague_1": sum(c.famille in vague_1 for c in s_apres),
            }
        )
        if code in FICHES_NOMMEES:
            nommees[code] = (s_avant, s_apres)

    df = pl.DataFrame(lignes).with_columns(
        (pl.col("n_apres") - pl.col("n_vague_1")).alias("n_vague_2")
    )

    def _resume(sous: pl.DataFrame, chapitre: str) -> dict[str, object]:
        avant_n = sous["n_avant"].to_list()
        apres_n = sous["n_apres"].to_list()
        total_apres = sum(apres_n)
        t_avant = Counter(_tranche(n) for n in avant_n)
        t_apres = Counter(_tranche(n) for n in apres_n)
        ligne: dict[str, object] = {
            "chapitre": chapitre,
            "fiches": sous.height,
            "vides_avant": t_avant["0"],
            "vides_apres": t_apres["0"],
            "moy_avant": round(statistics.fmean(avant_n), 2),
            "moy_apres": round(statistics.fmean(apres_n), 2),
            "med_avant": statistics.median(avant_n),
            "med_apres": statistics.median(apres_n),
            "fiches_avec_vague_1": sous.filter(pl.col("n_vague_1") > 0).height,
            "part_vague_1": round(sous["n_vague_1"].sum() / total_apres, 3) if total_apres else 0.0,
            "videes": sous.filter((pl.col("n_avant") > 0) & (pl.col("n_apres") == 0)).height,
            "remplies": sous.filter((pl.col("n_avant") == 0) & (pl.col("n_apres") > 0)).height,
        }
        for tranche in TRANCHES:
            ligne[f"avant_{tranche}"] = t_avant[tranche]
            ligne[f"apres_{tranche}"] = t_apres[tranche]
        return ligne

    ordre = sorted(df["chapitre"].unique().to_list(), key=cards._rang_romain)
    resume = pl.DataFrame(
        [_resume(df.filter(pl.col("chapitre") == ch), ch) for ch in ordre] + [_resume(df, "TOUS")]
    )
    SORTIE.mkdir(parents=True, exist_ok=True)
    chemin = SORTIE / f"{DATE}_synonymes_verifies_effet_par_chapitre.csv"
    resume.write_csv(chemin)

    print(f"## Effet par chapitre — {len(codes)} fiches feuilles (profil generation)\n")
    print(
        "| Chapitre | Fiches | Vides avant → après | Moyenne avant → après "
        "| Médiane avant → après | Fiches avec vague 1 | Part vague 1 |"
    )
    print("|---|---:|---:|---:|---:|---:|---:|")
    for r in resume.iter_rows(named=True):
        print(
            f"| {r['chapitre']} | {r['fiches']} | {r['vides_avant']} → {r['vides_apres']} "
            f"| {r['moy_avant']} → {r['moy_apres']} | {r['med_avant']} → {r['med_apres']} "
            f"| {r['fiches_avec_vague_1']} | {r['part_vague_1']:.1%} |"
        )

    tous = resume.filter(pl.col("chapitre") == "TOUS").row(0, named=True)
    print("\n## Distribution du nombre de formulations par fiche\n")
    print("| Formulations | Avant | Après |")
    print("|---|---:|---:|")
    for tranche in TRANCHES:
        print(f"| {tranche} | {tous[f'avant_{tranche}']} | {tous[f'apres_{tranche}']} |")
    print(
        f"\nFiches vidées (non vides avant, vides après) : {tous['videes']} — "
        f"remplies (vides avant, non vides après) : {tous['remplies']}."
    )
    total = int(df["n_apres"].sum())
    print(
        f"Formulations rendues : {int(df['n_avant'].sum())} avant, {total} après — "
        f"dont vague 1 : {int(df['n_vague_1'].sum())}, vague 2 : {int(df['n_vague_2'].sum())}."
    )

    print("\n## Fiches nommées — avant / après\n")
    for code in FICHES_NOMMEES:
        if code not in nommees:
            print(f"### {code}\n\n(absente du profil generation)\n")
            continue
        s_avant, s_apres = nommees[code]
        print(f"### {code} — {len(s_avant)} → {len(s_apres)}\n")
        print("Avant : " + (" ; ".join(sorted(c.texte for c in s_avant)) or "(vide)"))
        print(
            "\nAprès : "
            + (
                " ; ".join(
                    f"{c.texte} [{c.source}]" for c in sorted(s_apres, key=lambda c: c.texte)
                )
                or "(vide)"
            )
            + "\n"
        )
    print(f"\nÉcrit : {chemin.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
