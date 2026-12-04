"""Échantillon des synonymes SYN2026 bloqués par R1 aux chapitres XIX-XXI.

Verdict RF du 2026-12-04 (chantier synonymes vérifiés) : statu quo R1 —
les sources externes, famille VERIFIE comprise, n'atteignent aucune
fiche des chapitres XIX, XX et XXI. RF décidera d'un éventuel
assouplissement **pour la seule famille VERIFIE** (jamais mistral / LLM)
sur cet échantillon, hors chantier — cf.
`docs/backlog/assouplissement_r1_famille_verifiee_xix_xxi.md`.

30 lignes, 10 par chapitre, graine fixe, famille VERIFIE seule. Chaque
ligne montre la forme source, la forme restituée (accents) et l'état
actuel de la section Formulations de la fiche cible.

    uv run python scripts/explore/relectures/export_relecture_r1_xix_xxi.py --graine 4242
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

import polars as pl

from recode_icd import cards
from recode_icd.utils.loaders_dev import load_exploration_context

SORTIE = Path(__file__).parent
VERSION_REGLE = "v1"
CHAPITRES = ("XIX", "XX", "XXI")
PAR_CHAPITRE = 10
FAMILLE = "VERIFIE"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graine", type=int, default=4242)
    args = parser.parse_args()

    ctx = load_exploration_context()
    flat = cards._eager(ctx.flat)
    outils = cards.charge_politique(cards._eager(ctx.merged))
    policy = outils.policy

    synonymes = flat.filter(pl.col("source").str.starts_with("SYN2026")).sort(
        ["code", "source", "texte"]
    )
    libelles = dict(flat.select("code", "libelle").unique(subset="code").sort("code").iter_rows())
    par_code = {
        str(sub["code"][0]): sub
        for sub in flat.filter(pl.col("type") == "synonyme").partition_by(
            "code", maintain_order=True
        )
    }

    bloquees: dict[str, list[dict[str, object]]] = {c: [] for c in CHAPITRES}
    effectifs: dict[tuple[str, str], int] = {}
    for ligne in synonymes.iter_rows(named=True):
        chapitre, blocs = outils.hierarchie_de(str(ligne["code"]))
        if chapitre not in CHAPITRES:
            continue
        famille = policy.famille_de(ligne["source"])
        if famille in policy.familles_admises(chapitre, blocs):
            continue
        cle = (chapitre, str(ligne["source"]))
        effectifs[cle] = effectifs.get(cle, 0) + 1
        if famille == FAMILLE:
            bloquees[chapitre].append(ligne)

    print("Lignes SYN2026 bloquées par R1 (chapitre, source) :")
    for cle in sorted(effectifs):
        print(f"  {cle[0]:>4}  {cle[1]:<16} {effectifs[cle]:>6}")
    print(f"  total {sum(effectifs.values())}")

    rng = random.Random(args.graine)
    lignes: list[dict[str, object]] = []
    for chapitre in CHAPITRES:
        vivier = bloquees[chapitre]
        for ligne in rng.sample(vivier, min(PAR_CHAPITRE, len(vivier))):
            code = str(ligne["code"])
            _, blocs = outils.hierarchie_de(code)
            section = cards._compose_vagues(
                cards.vivier_formulations(par_code[code], chapitre, blocs, outils),
                outils,
                policy.plafond_famille_feuilles,
                cards.rng_pour_code(cards.DEFAULT_SEED, code),
            )
            lignes.append(
                {
                    "chapitre": chapitre,
                    "code": code,
                    "libelle_officiel": libelles.get(code, ""),
                    "source": ligne["source"],
                    "forme_source": ligne["texte"],
                    "forme_restituee": outils.accents.restitue(ligne["texte"])
                    if outils.accents.concerne(ligne["source"])
                    else ligne["texte"],
                    "formulations_actuelles_de_la_fiche": " ; ".join(
                        sorted(c.texte for c in section)
                    )
                    or "(section vide)",
                    "verdict": "",
                }
            )
    chemin = SORTIE / f"relecture_r1_xix_xxi_syn2026_{VERSION_REGLE}_graine{args.graine}.csv"
    pl.DataFrame(lignes).write_csv(chemin)
    print(f"Écrit : {chemin} ({len(lignes)} lignes)")


if __name__ == "__main__":
    main()
