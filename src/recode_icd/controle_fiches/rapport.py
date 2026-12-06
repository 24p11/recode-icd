"""Synthèse du contrôle : statistiques, rapport qualité, delta de version.

Deux fichiers jumeaux par version, `reports/controle_fiches_<version>.md`
(lu par des humains) et `.json` (lu par la livraison et par le delta de
la version suivante). Aucun horodatage de build : la synthèse est datée
par la VERSION (date du commit des intrants), deux contrôles du même
état produisent les mêmes octets.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from recode_icd.controle_fiches.lecture import Bibliotheque
from recode_icd.controle_fiches.provenance import (
    CAUSE_INEXPLIQUEE,
    ETAGE_INCONNU,
    MOTIF_FORMULATIONS,
)
from recode_icd.version import Version

PREFIXE_RAPPORT = "controle_fiches_"
_VALEUR_ROMAINE = {"I": 1, "V": 5, "X": 10, "L": 50}


def _rang_romain(chapitre: str) -> int:
    total = 0
    for rang, lettre in enumerate(chapitre):
        valeur = _VALEUR_ROMAINE.get(lettre, 0)
        suivante = _VALEUR_ROMAINE.get(chapitre[rang + 1], 0) if rang + 1 < len(chapitre) else 0
        total += -valeur if valeur < suivante else valeur
    return total


def stats_bibliotheque(bib: Bibliotheque, provenance: list[dict[str, Any]]) -> dict[str, Any]:
    """Chiffres du volet A pour une bibliothèque."""
    lignes = [p for p in provenance if p["bibliotheque"] == bib.nom]
    chapitre_de = dict(bib.index.select("code", "chapter").iter_rows())
    par_fiche: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in lignes:
        par_fiche[p["code"]].append(p)
    avec_section = [c for c, f in bib.fiches.items() if f.section(MOTIF_FORMULATIONS) is not None]

    def _a(code: str, prefixe_vague: str) -> bool:
        return any(p["vague"].startswith(prefixe_vague) for p in par_fiche.get(code, []))

    par_chapitre: dict[str, dict[str, int]] = {}
    for code in bib.fiches:
        ch = par_chapitre.setdefault(
            str(chapitre_de.get(code) or "?"),
            {
                "fiches": 0,
                "avec_formulations": 0,
                "formulations": 0,
                "1-relevés": 0,
                "1-mistral": 0,
                "2-historique": 0,
                "fiches_sans_verifie_rendu": 0,
            },
        )
        ch["fiches"] += 1
        ch["fiches_sans_verifie_rendu"] += 0 if _a(code, "1-") else 1
    for code in avec_section:
        par_chapitre[str(chapitre_de.get(code) or "?")]["avec_formulations"] += 1
    for p in lignes:
        ch = par_chapitre[str(chapitre_de.get(p["code"]) or "?")]
        ch["formulations"] += 1
        if p["vague"] in ch:
            ch[p["vague"]] += 1
    return {
        "fiches": len(bib.fiches),
        "fiches_absentes_du_disque": len(bib.absentes),
        "fiches_avec_formulations": len(avec_section),
        "formulations": len(lignes),
        "fiches_avec_verifie_rendu": sum(1 for c in avec_section if _a(c, "1-")),
        "fiches_avec_releve_rendu": sum(1 for c in avec_section if _a(c, "1-relevés")),
        "fiches_sans_verifie_rendu": sum(1 for c in bib.fiches if not _a(c, "1-")),
        "origines_inconnues": sum(1 for p in lignes if p["etage"] == ETAGE_INCONNU),
        "origines_non_admises": sum(
            1 for p in lignes if p["anomalie"].startswith("origine_non_admise")
        ),
        "par_etage": dict(sorted(Counter(p["etage"] for p in lignes).items())),
        "par_famille": dict(sorted(Counter(p["famille"] for p in lignes).items())),
        "par_vague": dict(sorted(Counter(p["vague"] for p in lignes).items())),
        "par_chapitre": dict(sorted(par_chapitre.items(), key=lambda kv: _rang_romain(kv[0]))),
    }


def synthese(
    version: Version,
    bibliotheques: list[Bibliotheque],
    provenance: list[dict[str, Any]],
    causes: list[dict[str, Any]],
    ecarts: list[dict[str, Any]],
    avertissements: list[str],
) -> dict[str, Any]:
    """La synthèse machine (JSON) d'un contrôle."""
    par_cause: dict[str, dict[str, dict[str, int]]] = {}
    for c in causes:
        cle = "avec_section" if c["a_section_formulations"] else "sans_section"
        d = par_cause.setdefault(c["bibliotheque"], {}).setdefault(
            c["cause"], {"avec_section": 0, "sans_section": 0}
        )
        d[cle] += 1
    par_controle: dict[str, dict[str, int]] = {}
    for e in ecarts:
        d = par_controle.setdefault(f"{e['controle']}/{e['sens']}", {"total": 0, "arbitres": 0})
        d["total"] += 1
        d["arbitres"] += 1 if e.get("arbitre") else 0
    stats = {b.nom: stats_bibliotheque(b, provenance) for b in bibliotheques}
    non_arbitres = sum(1 for e in ecarts if not e.get("arbitre"))
    inconnues = sum(s["origines_inconnues"] for s in stats.values())
    non_admises = sum(s["origines_non_admises"] for s in stats.values())
    inexpliquees = sum(1 for c in causes if c["cause"] == CAUSE_INEXPLIQUEE)
    invariants = {
        "zero_formulation_d_origine_inconnue": inconnues == 0,
        "zero_formulation_d_origine_non_admise": non_admises == 0,
        "zero_fiche_sans_rendu_inexpliquee": inexpliquees == 0,
        "zero_ecart_non_arbitre": non_arbitres == 0,
        "arbre_propre": not version.sale,
    }
    return {
        "version": version.longue,
        "hash": version.courte,
        "kit": version.kit,
        "horodatage_commit": version.horodatage,
        "vert": all(invariants.values()),
        "invariants": invariants,
        "ecarts_non_arbitres": non_arbitres,
        "ecarts": dict(sorted(par_controle.items())),
        "bibliotheques": stats,
        "fiches_sans_rendu_verifie_malgre_csv": par_cause,
        "avertissements": avertissements,
    }


# ----------------------------------------------------------------------
# Delta contre la version précédente
# ----------------------------------------------------------------------


def _aplatit(valeur: Any, prefixe: str = "") -> dict[str, float]:
    plat: dict[str, float] = {}
    if isinstance(valeur, bool):
        return plat
    if isinstance(valeur, int | float):
        plat[prefixe] = valeur
    elif isinstance(valeur, dict):
        for cle, v in valeur.items():
            plat.update(_aplatit(v, f"{prefixe}.{cle}" if prefixe else str(cle)))
    return plat


def rapport_precedent(reports_dir: Path, courant: dict[str, Any]) -> dict[str, Any] | None:
    """Le rapport de la version qui précède, par horodatage de commit."""
    candidats: list[dict[str, Any]] = []
    for chemin in sorted(reports_dir.glob(f"{PREFIXE_RAPPORT}*.json")):
        autre = json.loads(chemin.read_text(encoding="utf-8"))
        if autre.get("version") == courant["version"]:
            continue
        if str(autre.get("horodatage_commit", "")) <= str(courant["horodatage_commit"]):
            candidats.append(autre)
    if not candidats:
        return None
    return max(candidats, key=lambda a: (str(a.get("horodatage_commit", "")), str(a["version"])))


def delta(precedent: dict[str, Any], courant: dict[str, Any]) -> list[tuple[str, float, float]]:
    """`(indicateur, avant, après)` pour chaque chiffre qui a bougé."""
    cles = (
        "ecarts_non_arbitres",
        "ecarts",
        "bibliotheques",
        "fiches_sans_rendu_verifie_malgre_csv",
    )
    avant = _aplatit({c: precedent.get(c, {}) for c in cles})
    apres = _aplatit({c: courant.get(c, {}) for c in cles})
    return [
        (cle, avant.get(cle, 0), apres.get(cle, 0))
        for cle in sorted(set(avant) | set(apres))
        if avant.get(cle, 0) != apres.get(cle, 0)
    ]


# ----------------------------------------------------------------------
# Rendu Markdown
# ----------------------------------------------------------------------


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.1f} %".replace(".", ",") if d else "—"


def _table(entetes: list[str], lignes: list[list[Any]]) -> str:
    out = ["| " + " | ".join(entetes) + " |", "|" + "---|" * len(entetes)]
    out += ["| " + " | ".join(str(c) for c in ligne) + " |" for ligne in lignes]
    return "\n".join(out)


def rend_markdown(s: dict[str, Any], precedent: dict[str, Any] | None) -> str:
    """Le rapport qualité d'une version."""
    blocs: list[str] = [
        f"# Contrôle des fiches — version {s['version']}",
        f"Kit **{s['kit']}** · commit des intrants `{s['hash']}` ({s['horodatage_commit']}) · "
        f"verdict : **{'VERT' if s['vert'] else 'ROUGE'}** "
        f"({s['ecarts_non_arbitres']} écart(s) non arbitré(s)).",
        "Produit par `recode-icd controle-fiches` : les fiches RENDUES, lues par l'index, "
        "confrontées aux données. Détail ligne à ligne : "
        "`controle_fiches_formulations.csv`, `controle_fiches_ecarts.csv`, "
        "`controle_fiches_sans_rendu.csv`.",
        "## Invariants",
        _table(
            ["Invariant", "État"],
            [
                [nom.replace("_", " "), "tenu" if ok else "**VIOLÉ**"]
                for nom, ok in s["invariants"].items()
            ],
        ),
    ]
    if s["avertissements"]:
        blocs += ["## Avertissements", "\n".join(f"- {a}" for a in s["avertissements"])]

    blocs.append("## Chiffres des bibliothèques")
    blocs.append(
        _table(
            [
                "Bibliothèque",
                "Fiches",
                "Avec Formulations",
                "Formulations",
                "≥ 1 vérifiée (vague 1)",
                "≥ 1 relevée",
                "Sans vérifiée rendue",
            ],
            [
                [
                    nom,
                    b["fiches"],
                    b["fiches_avec_formulations"],
                    b["formulations"],
                    f"{b['fiches_avec_verifie_rendu']} ({_pct(b['fiches_avec_verifie_rendu'], b['fiches_avec_formulations'])})",
                    f"{b['fiches_avec_releve_rendu']} ({_pct(b['fiches_avec_releve_rendu'], b['fiches_avec_formulations'])})",
                    b["fiches_sans_verifie_rendu"],
                ]
                for nom, b in s["bibliotheques"].items()
            ],
        )
    )
    blocs.append("## Volet A — provenance des formulations rendues")
    for nom, b in s["bibliotheques"].items():
        total = b["formulations"]
        blocs.append(f"### {nom}")
        blocs.append(
            f"Origine inconnue : **{b['origines_inconnues']}** · origine non admise "
            f"(R1 ou registre) : **{b['origines_non_admises']}**."
        )
        for titre, cle in (
            ("Famille", "par_famille"),
            ("Vague", "par_vague"),
            ("Étage de rapprochement", "par_etage"),
        ):
            blocs.append(
                _table(
                    [titre, "Formulations", "Part"],
                    [[k, v, _pct(v, total)] for k, v in b[cle].items()],
                )
            )
        blocs.append(
            _table(
                [
                    "Chapitre",
                    "Fiches",
                    "Avec Formulations",
                    "Formulations",
                    "1-relevés",
                    "1-mistral",
                    "2-historique",
                    "Fiches sans vérifiée rendue",
                ],
                [
                    [
                        ch,
                        c["fiches"],
                        c["avec_formulations"],
                        c["formulations"],
                        c["1-relevés"],
                        c["1-mistral"],
                        c["2-historique"],
                        c["fiches_sans_verifie_rendu"],
                    ]
                    for ch, c in b["par_chapitre"].items()
                ],
            )
        )
    blocs.append("### Fiches à synonymes vérifiés au CSV, aucun rendu — une cause par fiche")
    lignes_causes = [
        [nom, cause, d["avec_section"], d["sans_section"], d["avec_section"] + d["sans_section"]]
        for nom, causes in s["fiches_sans_rendu_verifie_malgre_csv"].items()
        for cause, d in sorted(causes.items())
    ]
    blocs.append(
        _table(
            ["Bibliothèque", "Cause", "Fiches avec section Formulations", "Sans section", "Total"],
            lignes_causes,
        )
        if lignes_causes
        else "Aucune."
    )
    blocs.append("## Volet B — écarts fiches ↔ données")
    blocs.append(
        _table(
            ["Contrôle / sens", "Écarts", "Arbitrés", "Non arbitrés"],
            [
                [k, v["total"], v["arbitres"], v["total"] - v["arbitres"]]
                for k, v in s["ecarts"].items()
            ],
        )
        if s["ecarts"]
        else "Zéro écart sur les contrôles consignes, statut MCO, exclusions héritées, index et tampon."
    )
    blocs.append("## Delta contre la version précédente")
    if precedent is None:
        blocs.append("Premier rapport : pas de version précédente.")
    else:
        mouvements = delta(precedent, s)
        blocs.append(f"Version précédente : **{precedent['version']}**.")
        blocs.append(
            _table(
                ["Indicateur", "Avant", "Après", "Δ"],
                [[cle, a, b, f"{b - a:+g}"] for cle, a, b in mouvements],
            )
            if mouvements
            else "Aucun chiffre n'a bougé."
        )
    return "\n\n".join(blocs) + "\n"


__all__ = (
    "PREFIXE_RAPPORT",
    "delta",
    "rapport_precedent",
    "rend_markdown",
    "stats_bibliotheque",
    "synthese",
)
