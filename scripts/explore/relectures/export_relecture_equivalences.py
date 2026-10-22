"""Export du support de relecture des équivalences — lot 1 (2026-10-22).

Verdicts RF du 2026-10-22 (chantier équivalences) : l'amorce v1 =
(1) les paires auto-extraites des formulations, triées par confiance,
(2) les variantes savantes en liste courte manuelle PROPOSÉE ci-dessous,
et (3) — hors de ce script, lot 2 — une passe LLM sur les 200
abréviations les plus fréquentes dans les CRH, déclenchée par le
fichier de fréquences de `codeur` (format au CONTRAT).

RF relit dans un tableur : colonne `verdict` à remplir (`ok` |
`ecarter` | corriger directement `terme`/`equivalent`/`type`/`sens`).
Les lignes validées seront versées dans
`referentials/curation/equivalences_termes.csv` en `statut=relu` —
seules celles-là se livrent.

Toutes les formes sont PLIÉES (`equivalences.plie_terme`, règle au
CONTRAT). Proposition de `sens` : `vers_equivalent` pour les
abréviations de ≤ 2 lettres (« fa » au milieu d'un mot ne doit jamais
déclencher), `bidirectionnel` sinon — RF tranche ligne à ligne.

Usage
-----
    uv run python scripts/explore/relectures/export_relecture_equivalences.py
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import polars as pl
from xlsxwriter import Workbook

from recode_icd.equivalences import plie_terme
from recode_icd.utils.loaders_dev import load_exploration_context

SORTIE = Path(__file__).parent
VERSION_REGLE = "v1"

RE_ABREV = re.compile(r"\b[A-Z]{2,6}\b")
_STOP = {
    "de",
    "du",
    "des",
    "la",
    "le",
    "les",
    "l",
    "d",
    "au",
    "aux",
    "et",
    "a",
    "à",
    "en",
    "sans",
    "avec",
    "par",
    "sur",
    "non",
}
#: Méta-termes de classification et faux positifs structurels (chiffres
#: romains) — jamais des abréviations cliniques.
_EXCLUS = {"SAI", "NCA", "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII"}

#: Variantes savantes PROPOSÉES (liste courte manuelle, verdict RF
#: attendu ligne à ligne — rien ici n'entre en base sans relecture).
SAVANTES: tuple[tuple[str, str, str], ...] = (
    ("rein", "renal", ""),
    ("coeur", "cardiaque", ""),
    ("foie", "hepatique", ""),
    ("poumon", "pulmonaire", ""),
    ("estomac", "gastrique", ""),
    ("intestin", "intestinal", ""),
    ("colon", "colique", "« colique » est aussi la douleur — ambiguïté à trancher"),
    ("vessie", "vesical", ""),
    ("peau", "cutane", ""),
    ("os", "osseux", "« os » 2 lettres : sens vers_equivalent proposé"),
    ("sang", "sanguin", ""),
    ("cerveau", "cerebral", ""),
    ("moelle", "medullaire", ""),
    ("nerf", "nerveux", ""),
    ("oeil", "oculaire", ""),
    ("oreille", "auriculaire", "« auriculaire » est aussi cardiaque (oreillette) — à trancher"),
    ("bouche", "buccal", ""),
    ("dent", "dentaire", ""),
    ("larynx", "larynge", ""),
    ("pharynx", "pharynge", ""),
    ("sein", "mammaire", ""),
    ("uterus", "uterin", ""),
    ("ovaire", "ovarien", ""),
    ("prostate", "prostatique", ""),
    ("testicule", "testiculaire", ""),
    ("pancreas", "pancreatique", ""),
    ("rate", "splenique", ""),
    ("thyroide", "thyroidien", ""),
    ("articulation", "articulaire", ""),
    ("muscle", "musculaire", ""),
    ("veine", "veineux", ""),
    ("artere", "arteriel", ""),
    ("bronche", "bronchique", ""),
    ("plevre", "pleural", ""),
    ("peritoine", "peritoneal", ""),
    ("meninge", "meninge", "formes pliées identiques — à reformuler (méningé)"),
    ("tumeur", "tumoral", ""),
    ("tumeur", "neoplasique", "plutôt synonyme que variante — type à trancher"),
    ("cancer", "cancereux", ""),
    ("infection", "infectieux", ""),
    ("inflammation", "inflammatoire", ""),
    ("vesicule biliaire", "biliaire", "expression → adjectif, sens vers_equivalent proposé"),
)


def _initiales(texte: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texte.lower())
    plie = "".join(c for c in nfkd if not unicodedata.combining(c))
    mots = [m for m in re.split(r"[\s\-']+", plie) if m and m not in _STOP]
    return "".join(m[0] for m in mots).upper()


def main() -> None:
    ctx = load_exploration_context()
    flat = ctx.flat.collect() if isinstance(ctx.flat, pl.LazyFrame) else ctx.flat
    formulations = flat.filter(
        (pl.col("type") == "synonyme")
        & (
            pl.col("source").is_in(["CIM-10 index", "CepiDc 2015"])
            | pl.col("source").str.starts_with("AP-HP")
        )
    ).select("code", "texte")
    libelles = flat.select("code", pl.col("libelle").alias("texte")).unique()

    # Auto-extraction (la mesure de l'analyse, promue en candidats) :
    # une abréviation et une expansion dont les initiales l'épellent,
    # co-occurrentes sur le même code. Confiance = nb de codes.
    abrev_codes: dict[str, set[str]] = defaultdict(set)
    freq: Counter[str] = Counter()
    for r in formulations.iter_rows(named=True):
        for a in set(RE_ABREV.findall(r["texte"] or "")):
            if a not in _EXCLUS:
                abrev_codes[a].add(r["code"])
                freq[a] += 1
    textes_par_code: dict[str, list[str]] = defaultdict(list)
    for frame in (formulations, libelles):
        for r in frame.iter_rows(named=True):
            if r["texte"]:
                textes_par_code[r["code"]].append(r["texte"])

    confiance: Counter[tuple[str, str]] = Counter()
    for a, codes in abrev_codes.items():
        if freq[a] < 2:
            continue  # même seuil que la mesure d'ouverture : vue au moins deux fois
        for code in codes:
            for texte in textes_par_code.get(code, []):
                if a in texte:
                    continue
                if _initiales(texte) == a and len(texte.split()) >= 2:
                    confiance[(a, texte)] += 1

    lignes: list[dict[str, object]] = []
    vues: set[tuple[str, str]] = set()
    for (abrev, expansion), n in confiance.most_common():
        terme, equivalent = plie_terme(abrev), plie_terme(expansion)
        if (terme, equivalent) in vues or terme == equivalent:
            continue
        vues.add((terme, equivalent))
        lignes.append(
            {
                "terme": terme,
                "equivalent": equivalent,
                "type": "abreviation",
                "sens": "vers_equivalent" if len(terme) <= 2 else "bidirectionnel",
                "source": "formulations",
                "confiance": n,
                "commentaire": "",
                "verdict": "",
                "version_regle": VERSION_REGLE,
            }
        )
    auto = pl.DataFrame(lignes)

    savantes = pl.DataFrame(
        [
            {
                "terme": plie_terme(t),
                "equivalent": plie_terme(e),
                "type": "variante_savante",
                "sens": "vers_equivalent" if len(plie_terme(t)) <= 2 else "bidirectionnel",
                "source": "manuel",
                "confiance": None,
                "commentaire": c,
                "verdict": "",
                "version_regle": VERSION_REGLE,
            }
            for t, e, c in SAVANTES
        ]
    )

    chemin_csv = SORTIE / f"relecture_equivalences_{VERSION_REGLE}.csv"
    pl.concat([auto, savantes]).write_csv(chemin_csv)
    chemin_xlsx = SORTIE / f"relecture_equivalences_{VERSION_REGLE}.xlsx"
    with Workbook(chemin_xlsx) as classeur:
        auto.write_excel(
            workbook=classeur, worksheet="auto_formulations", autofit=True, freeze_panes="A2"
        )
        savantes.write_excel(
            workbook=classeur, worksheet="variantes_savantes", autofit=True, freeze_panes="A2"
        )

    print(
        f"{auto.height} candidats auto + {savantes.height} savantes proposées → {chemin_csv} + {chemin_xlsx}"
    )
    print("Colonne `verdict` : ok | ecarter | (corriger les cellules directement).")
    print(
        f"confiance ≥ 3 codes : {auto.filter(pl.col('confiance') >= 3).height} ; = 1 : {auto.filter(pl.col('confiance') == 1).height}"
    )


if __name__ == "__main__":
    main()
