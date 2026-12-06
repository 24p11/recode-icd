"""Volet A — provenance des formulations RENDUES.

Chaque puce de la section « Formulations cliniques alternatives » d'une
fiche est rapprochée de sa ligne d'origine au CSV maître, en trois
étages déclarés, l'étage étant porté par l'attribution :

1. `1-exacte` — la forme rendue est la forme source, octet pour octet ;
2. `2-index-normalisee` — la forme rendue est celle que
   `normalize_index` (R3) donne d'une entrée de l'Index vol3 ;
3. `3-accents` — la forme rendue est la forme source après restitution
   des accents (lexique du chantier synonymes vérifiés) ;
   `3-tolerante` — dernier recours : égalité à la clé tolérante
   (accents, casse, ponctuation).

**Limite assumée.** Les étages 2 et 3 REJOUENT les transformations du
rendu (`normalize_index.forme_normalisee`, `accents.restitue`) : ils
ATTRIBUENT une réécriture à sa ligne source, ils ne VÉRIFIENT pas le
normalisateur — qui a ses propres témoins. L'invariant contrôlé ici est
autre : zéro formulation d'origine inconnue, et aucune formulation dont
la seule origine possible est une ligne que R1 ou le registre devaient
écarter.

Quand plusieurs lignes source donnent la même forme rendue, la ligne
attribuée est celle que le rendu retient : vague la plus prioritaire,
puis ordre des familles dans la vague ; les autres sont comptées
(`n_autres_lignes`).
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import polars as pl

from recode_icd import normalize_index
from recode_icd._normalize import normalize_for_match
from recode_icd.cards import PolitiqueFiches
from recode_icd.controle_fiches.lecture import Bibliotheque, puces

MOTIF_FORMULATIONS = r"Formulations cliniques alternatives"

ETAGE_EXACT = "1-exacte"
ETAGE_INDEX = "2-index-normalisee"
ETAGE_ACCENTS = "3-accents"
ETAGE_TOLERANT = "3-tolerante"
ETAGE_INCONNU = "inconnue"

#: Libellé de vague par famille de la politique — la vague 1 se lit en
#: deux provenances (relevés / générés), la vague 2 est l'historique.
_SUFFIXE_VAGUE = {"VERIFIE": "relevés", "LLM": "mistral"}
_PREFIXE_SYN = "SYN2026"

#: Suffixe `(code)` des puces de fiche catégorie.
_RE_CODE_FINAL = re.compile(r"^(.*) \(([A-Z]\d{2}(?:\.[\w.+-]+)?)\)$")


@dataclass(frozen=True)
class LigneSource:
    """Une ligne du CSV maître admissible à la section Formulations."""

    code: str
    source: str
    texte: str
    famille: str


def lignes_source(flat: pl.DataFrame, outils: PolitiqueFiches) -> dict[str, list[LigneSource]]:
    """`code → lignes` du CSV maître dont la famille peut nourrir la section."""
    par_code: dict[str, list[LigneSource]] = defaultdict(list)
    familles = outils.policy.familles_formulations
    for code, source, texte in flat.select("code", "source", "texte").iter_rows():
        if not texte:
            continue
        famille = outils.policy.famille_de(str(source))
        if famille in familles:
            par_code[code].append(LigneSource(code, str(source), texte, famille))
    return par_code


def libelle_famille(ligne: LigneSource) -> str:
    """Famille au format du rapport : `SYN2026:aac`, `INDEX`, `APHP`…"""
    if ligne.source.startswith(_PREFIXE_SYN + " "):
        return ligne.source.replace(" ", ":", 1)
    return "CEPIDC_2015" if ligne.famille == "CEPIDC" else ligne.famille


def libelle_vague(famille: str, outils: PolitiqueFiches) -> str:
    """`1-relevés`, `1-mistral`, `2-historique`."""
    for rang, vague in enumerate(outils.policy.vagues, start=1):
        if famille in vague:
            return f"{rang}-{_SUFFIXE_VAGUE.get(famille, 'historique')}"
    return "hors-vague"


def _priorite(famille: str, outils: PolitiqueFiches) -> tuple[int, int]:
    for rang, vague in enumerate(outils.policy.vagues):
        if famille in vague:
            return (rang, vague.index(famille))
    return (99, 99)


def forme_rendue(ligne: LigneSource, outils: PolitiqueFiches) -> tuple[str | None, str]:
    """La forme que le rendu donne de `ligne`, et l'étage correspondant.

    Rejeu des transformations de rendu — cf. « Limite assumée ».
    """
    texte = ligne.texte
    etage = ETAGE_EXACT
    if outils.accents.concerne(ligne.source):
        restitue = outils.accents.restitue(texte)
        if restitue != texte:
            texte, etage = restitue, ETAGE_ACCENTS
    if ligne.famille == "INDEX" and outils.config_normalisation.active:
        forme = normalize_index.forme_normalisee(
            texte, outils.lexiques, outils.config_normalisation
        )
        if forme is None:
            return None, ETAGE_INDEX
        if forme != ligne.texte:
            etage = ETAGE_INDEX
        texte = forme
    return texte, etage


def _motif_non_admise(
    ligne: LigneSource, admises: frozenset[str], outils: PolitiqueFiches
) -> str | None:
    if ligne.famille not in admises:
        return "R1"
    if outils.registre.est_ecartee(ligne.code, ligne.source, ligne.texte):
        return "registre"
    return None


def rapproche(
    formulation: str,
    lignes: list[LigneSource],
    admises: frozenset[str],
    outils: PolitiqueFiches,
) -> dict[str, Any]:
    """Attribue une formulation rendue à sa ligne source."""
    cle = normalize_for_match(formulation) or ""
    candidats: list[tuple[tuple[int, int, int, int], LigneSource, str, str | None]] = []
    for ligne in lignes:
        rendu, etage = forme_rendue(ligne, outils)
        if rendu == formulation:
            rang_etage = 0
        elif cle and cle in (normalize_for_match(rendu) or "", normalize_for_match(ligne.texte)):
            rang_etage, etage = 1, ETAGE_TOLERANT
        else:
            continue
        motif = _motif_non_admise(ligne, admises, outils)
        candidats.append(
            (
                (0 if motif is None else 1, rang_etage, *_priorite(ligne.famille, outils)),
                ligne,
                etage,
                motif,
            )
        )
    if not candidats:
        return {
            "famille": "",
            "source": "",
            "vague": "",
            "etage": ETAGE_INCONNU,
            "texte_source": "",
            "n_autres_lignes": 0,
            "anomalie": "origine_inconnue",
        }
    candidats.sort(key=lambda c: c[0])
    _, ligne, etage, motif = candidats[0]
    return {
        "famille": libelle_famille(ligne),
        "source": ligne.source,
        "vague": libelle_vague(ligne.famille, outils),
        "etage": etage,
        "texte_source": ligne.texte,
        "n_autres_lignes": len(candidats) - 1,
        "anomalie": f"origine_non_admise:{motif}" if motif else "",
    }


def _hierarchie(
    code: str, repli: str | None, outils: PolitiqueFiches
) -> tuple[str | None, list[str]]:
    chapitre, blocs = outils.hierarchie_de(code)
    if chapitre is None and repli is not None:
        chapitre, blocs = outils.hierarchie_de(repli)
    return chapitre, blocs


def controle_provenance(
    bib: Bibliotheque,
    sources: dict[str, list[LigneSource]],
    outils: PolitiqueFiches,
) -> list[dict[str, Any]]:
    """Une ligne par formulation rendue de la bibliothèque."""
    lignes: list[dict[str, Any]] = []
    for code, fiche in bib.fiches.items():
        corps = fiche.section(MOTIF_FORMULATIONS)
        if corps is None:
            continue
        items = puces(corps)
        codes_source: list[str] = []
        textes: list[str] = []
        for item in items:
            if bib.est_categories:
                m = _RE_CODE_FINAL.match(item)
                textes.append(m.group(1) if m else item)
                codes_source.append(m.group(2) if m else "")
            else:
                textes.append(item)
                codes_source.append(code)
        repli = next((c for c in codes_source if c), None) if bib.est_categories else None
        chapitre, blocs = _hierarchie(code, repli, outils)
        admises = outils.policy.familles_admises(chapitre, blocs)
        for texte, code_source in zip(textes, codes_source, strict=True):
            attribution = rapproche(texte, sources.get(code_source, []), admises, outils)
            lignes.append(
                {
                    "bibliotheque": bib.nom,
                    "code": code,
                    "chapitre": chapitre or "",
                    "code_source": code_source,
                    "formulation": texte,
                    **attribution,
                }
            )
    return lignes


# ----------------------------------------------------------------------
# Fiches dont le code a des synonymes vérifiés au CSV, aucun rendu
# ----------------------------------------------------------------------

CAUSE_R1_EXTERNES = "R1 — sources externes exclues de la plage"
CAUSE_R1_LLM = "R1 — génération LLM interdite sur la plage"
CAUSE_REGISTRE = "registre des formulations écartées"
CAUSE_DEDUP = "dédup — forme déjà rendue sous une autre provenance"
CAUSE_PLAFOND = "plafond R2 atteint sans elle"
CAUSE_INEXPLIQUEE = "INEXPLIQUÉ"


def causes_sans_rendu(
    bib: Bibliotheque,
    provenance: list[dict[str, Any]],
    sources: dict[str, list[LigneSource]],
    outils: PolitiqueFiches,
) -> list[dict[str, Any]]:
    """Une cause par fiche feuille à synonymes SYN2026 au CSV sans rendu."""
    rendues: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ligne in provenance:
        if ligne["bibliotheque"] == bib.nom:
            rendues[ligne["code"]].append(ligne)
    plafond = outils.policy.plafond_famille_feuilles
    resultat: list[dict[str, Any]] = []
    for code, fiche in bib.fiches.items():
        syn = [s for s in sources.get(code, []) if s.source.startswith(_PREFIXE_SYN)]
        if not syn:
            continue
        de_la_fiche = rendues.get(code, [])
        if any(r["source"].startswith(_PREFIXE_SYN) for r in de_la_fiche):
            continue
        chapitre, blocs = outils.hierarchie_de(code)
        admises = outils.policy.familles_admises(chapitre, blocs)
        regle = outils.policy.regle_pour(chapitre, blocs)
        restantes = [s for s in syn if s.famille in admises]
        if not restantes:
            cause = CAUSE_R1_EXTERNES if not regle.sources_externes else CAUSE_R1_LLM
        else:
            vivantes = [
                s for s in restantes if not outils.registre.est_ecartee(s.code, s.source, s.texte)
            ]
            cles_rendues = {normalize_for_match(r["formulation"]) for r in de_la_fiche}
            if not vivantes:
                cause = CAUSE_REGISTRE
            elif all(
                normalize_for_match(forme_rendue(s, outils)[0]) in cles_rendues for s in vivantes
            ):
                cause = CAUSE_DEDUP
            elif len(de_la_fiche) >= plafond:
                cause = CAUSE_PLAFOND
            else:
                cause = CAUSE_INEXPLIQUEE
        resultat.append(
            {
                "bibliotheque": bib.nom,
                "code": code,
                "chapitre": chapitre or "",
                "a_section_formulations": fiche.section(MOTIF_FORMULATIONS) is not None,
                "n_syn2026_csv": len(syn),
                "cause": cause,
            }
        )
    return resultat


__all__ = (
    "CAUSE_INEXPLIQUEE",
    "ETAGE_INCONNU",
    "LigneSource",
    "causes_sans_rendu",
    "controle_provenance",
    "forme_rendue",
    "lignes_source",
    "rapproche",
)
