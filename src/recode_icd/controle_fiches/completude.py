"""Volet B — complétude des fiches rendues face aux données.

Quatre contrôles, bidirectionnels quand cela a un sens. Chaque écart
porte son identité complète (`controle`, `bibliotheque`, `code`, `sens`,
`objet`) — c'est elle que le registre d'arbitrages désigne.

**Duplication DÉLIBÉRÉE des règles du rendu.** L'attendu est recalculé
ici depuis les données, sans appeler le code qui écrit les fiches :

- consignes : le filtrage de `recommendations.rendu.consignes_pour`
  (`rendu_fiche`, rôle `contexte`, centralité) est RÉÉCRIT dans
  `_consignes_attendues` ;
- statut MCO : la dérivation de `cards.statut_mco_de` est réécrite dans
  `_statut_attendu` ;
- exclusions : l'attendu vient des notes PROPRES à chaque ancêtre
  (`merged_codes`), en amont de la propagation et de l'export — pas des
  lignes déjà propagées du CSV de la feuille, sinon le contrôle
  comparerait la propagation à elle-même. Même doctrine pour les
  inclusions héritées du Périmètre clinique et pour les fiches
  catégories : TOUT ce qui affiche une provenance d'héritage est
  contrôlé, sinon le contrôle est asymétrique (verdict RF 2026-12-06).

Un contrôle qui appellerait le rendu partagerait ses défauts (leçon des
défauts symétriques, 2026-08-31). Si le rendu change ses règles, ce
module DOIT casser : on met alors à jour les deux, explicitement. Les
modules contrôlés portent le commentaire croisé.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from typing import Any

import polars as pl

from recode_icd._normalize import normalize_for_match
from recode_icd.controle_fiches.lecture import (
    TITRES_CATEGORIE,
    TITRES_FEUILLE,
    Bibliotheque,
)

Ecart = dict[str, Any]


def _ecart(
    controle: str, bib: Bibliotheque, code: str, sens: str, objet: str, detail: str
) -> Ecart:
    return {
        "controle": controle,
        "bibliotheque": bib.nom,
        "code": code,
        "sens": sens,
        "objet": objet,
        "detail": detail,
        "identite": f"{controle}|{bib.nom}|{code}|{sens}|{objet}",
    }


# ----------------------------------------------------------------------
# B1 — consignes du guide méthodologique
# ----------------------------------------------------------------------

#: Rôles qui délimitent une situation sans régir l'emploi du code : la
#: consigne ne se rend pas sur la fiche (pitfall « regi ≠ contexte »).
_ROLES_NON_RENDUS = ("contexte",)
#: Centralités rendues : `sujet` en puce, `exemple` en bloc cité.
_CENTRALITES_RENDUES = ("sujet", "exemple")

_RE_REC_ID = re.compile(r"^(?:> )?- \[([^\]]+)\]", re.MULTILINE)


def _consignes_attendues(rec_codes: pl.DataFrame, recs: pl.DataFrame) -> dict[str, set[str]]:
    """`code → rec_id attendus` — règles RÉÉCRITES, cf. docstring du module."""
    non_rendues = set(
        recs.filter(pl.col("rendu_fiche") == "non")["rec_id"].to_list()
        if "rendu_fiche" in recs.columns
        else []
    )
    attendues: dict[str, set[str]] = {}
    for code, rec_id, role, centralite in rec_codes.select(
        "code", "rec_id", "role", "centralite"
    ).iter_rows():
        if rec_id in non_rendues or role in _ROLES_NON_RENDUS:
            continue
        if centralite not in _CENTRALITES_RENDUES:
            continue
        attendues.setdefault(code, set()).add(rec_id)
    return attendues


def controle_consignes(
    bib: Bibliotheque, rec_codes: pl.DataFrame, recs: pl.DataFrame
) -> list[Ecart]:
    """Chaque consigne attendue est rendue ; chaque rec_id rendu est fondé."""
    attendues = _consignes_attendues(rec_codes, recs)
    connus = set(recs["rec_id"].to_list())
    ecarts: list[Ecart] = []
    for code, fiche in bib.fiches.items():
        corps = fiche.section(TITRES_FEUILLE["has_consignes"])
        rendus = set(_RE_REC_ID.findall(corps)) if corps else set()
        attendus = attendues.get(code, set())
        for rec_id in sorted(attendus - rendus):
            ecarts.append(
                _ecart(
                    "consignes", bib, code, "manquante", rec_id, "au parquet, absente de la fiche"
                )
            )
        for rec_id in sorted(rendus - attendus):
            detail = (
                "rendue sans association rendable pour ce code"
                if rec_id in connus
                else "rec_id inconnu du parquet"
            )
            ecarts.append(_ecart("consignes", bib, code, "en_trop", rec_id, detail))
    return ecarts


# ----------------------------------------------------------------------
# B2 — ligne de statut MCO
# ----------------------------------------------------------------------

#: Vocabulaire de la ligne de statut — RÉÉCRIT (source du rendu :
#: `loaders.atih.LIBELLES_STATUT`). Une divergence est un écart, voulu.
_LIBELLES_STATUT = {
    "codable": "codable en MCO, pas de restriction",
    "interdit_dp_dr": "codable en MCO, interdit en DP et DR",
    "cause_externe": "codable en MCO en DAS seulement (cause externe de morbidité)",
    "interdit_dp": "codable en MCO, interdit en DP",
    "pere_interdit": "non codable en MCO (catégorie non vide ou code père interdit)",
    "supprime": "supprimé du kit ATIH",
    "inconnu_atih": "inconnu du kit ATIH",
}


def _statut_attendu(ligne: dict[str, Any] | None) -> str:
    if ligne is None:
        return _LIBELLES_STATUT["inconnu_atih"]
    texte = _LIBELLES_STATUT.get(str(ligne["statut_mco"]), str(ligne["statut_mco"]))
    if ligne["supprime"] and ligne["supprime_millesime"]:
        texte = f"{texte} (SU{ligne['supprime_millesime']})"
    return texte


def controle_statut(bib: Bibliotheque, atih: pl.DataFrame) -> list[Ecart]:
    """La ligne « Statut MCO » de chaque fiche est conforme au kit."""
    par_code = {str(r["code"]): r for r in atih.iter_rows(named=True)}
    millesime = str(atih["millesime"][0]) if atih.height else ""
    ecarts: list[Ecart] = []
    for code, fiche in bib.fiches.items():
        statut = fiche.statut_mco
        if statut is None:
            ecarts.append(
                _ecart("statut_mco", bib, code, "absente", "ligne", "fiche sans ligne de statut")
            )
            continue
        attendu = _statut_attendu(par_code.get(code))
        if statut[1] != attendu:
            ecarts.append(
                _ecart(
                    "statut_mco",
                    bib,
                    code,
                    "divergente",
                    "libelle",
                    f"fiche « {statut[1]} » ≠ kit « {attendu} »",
                )
            )
        if statut[0] != millesime:
            ecarts.append(
                _ecart(
                    "statut_mco",
                    bib,
                    code,
                    "divergente",
                    "millesime",
                    f"fiche {statut[0]} ≠ kit {millesime}",
                )
            )
    return ecarts


# ----------------------------------------------------------------------
# B3 — exclusions héritées (« À ne pas décrire »)
# ----------------------------------------------------------------------

_RE_AMORCE_HERITEE = re.compile(
    r"^Affections relevant d'autres codes \(hérité (?:du chapitre|du bloc|de la catégorie) (.+)\) :$"
)
_AMORCE_CODE = "Affections relevant d'autres codes :"
_RE_AMORCE_FRERES = re.compile(r"^Formes spécifiées de la catégorie (.+) :$")
_RE_PARENTHESE_FINALE = re.compile(r"\s*\([^()]*\)\s*$")

_ANS, _OFS = "OWL_ANS", "OFS"


def _cles(ligne: str) -> set[str]:
    """Clés tolérantes d'une ligne, avec et sans son renvoi `(code)` final."""
    brut = ligne.strip()
    if brut.startswith("- "):
        brut = brut[2:]
    cles = {normalize_for_match(brut) or ""}
    cles.add(normalize_for_match(_RE_PARENTHESE_FINALE.sub("", brut)) or "")
    cles.discard("")
    return cles


def _blocs_herites(
    corps: str, re_heritee: re.Pattern[str], amorces_code: tuple[str, ...]
) -> dict[str, list[str]]:
    """`ancêtre affiché → lignes rendues` ; `""` = niveau du code."""
    blocs: dict[str, list[str]] = {}
    courant: str | None = None
    for ligne in corps.splitlines():
        if not ligne.strip():
            continue
        m = re_heritee.match(ligne)
        if m:
            courant = m.group(1)
            blocs.setdefault(courant, [])
        elif ligne in amorces_code:
            courant = ""
            blocs.setdefault(courant, [])
        elif _RE_AMORCE_FRERES.match(ligne):
            courant = None  # frères synthétisés : hors de ce contrôle
        elif courant is not None:
            blocs[courant].append(ligne)
    return blocs


def blocs_exclusions(corps: str) -> dict[str, list[str]]:
    """Blocs de « À ne pas décrire » ; frères synthétisés ignorés."""
    return _blocs_herites(corps, _RE_AMORCE_HERITEE, (_AMORCE_CODE,))


_RE_AMORCE_PERIMETRE = re.compile(
    r"^Inclusions héritées (?:du chapitre|du bloc|de la catégorie) (.+) :$"
)
_AMORCES_PERIMETRE_CODE = ("Au niveau du code :", "Au niveau des codes :")


def blocs_perimetre(corps: str) -> dict[str, list[str]]:
    """Blocs du « Périmètre clinique » (fiches feuilles et catégories)."""
    return _blocs_herites(corps, _RE_AMORCE_PERIMETRE, _AMORCES_PERIMETRE_CODE)


def _notes_propres(
    merged: pl.DataFrame, colonne: str
) -> tuple[dict[str, dict[str, list[str]]], dict[str, list[str]]]:
    """`code → {source → lignes}` et `code → ancêtres` depuis `merged_codes`.

    `colonne` : `exclusions` ou `inclusions` — les notes PROPRES du nœud,
    en amont de la propagation.
    """
    propres: dict[str, dict[str, list[str]]] = {}
    ancetres: dict[str, list[str]] = {}
    for code, path, textes, par_source in merged.select(
        "code", "path", colonne, f"{colonne}_per_source"
    ).iter_rows():
        ancetres[code] = [a for a in str(path).split("/") if a != code]
        lignes: dict[str, list[str]] = {}
        for texte, source in zip(textes or [], par_source or [], strict=False):
            for ligne in str(texte).splitlines():
                if ligne.strip():
                    lignes.setdefault(str(source), []).append(ligne)
        if lignes:
            propres[code] = lignes
    return propres, ancetres


def _toutes(par_source: dict[str, list[str]]) -> list[str]:
    return [ligne for lignes in par_source.values() for ligne in lignes]


def _compare_blocs(
    controle: str,
    bib: Bibliotheque,
    code: str,
    rendus: dict[str, list[str]],
    attendues_par_noeud: dict[str, list[str]],
    admises_par_noeud: dict[str, list[str]] | None = None,
) -> list[Ecart]:
    """Deux sens, par nœud affiché.

    Sens 1 — chaque ligne ATTENDUE d'un nœud est rendue quelque part
    dans la section. Sens 2 — chaque ligne rendue SOUS l'amorce d'un
    nœud appartient à ce nœud (`admises_par_noeud` si l'ensemble toléré
    est plus large que l'attendu), et tout nœud affiché est de la
    famille (`attendues_par_noeud` en liste tous les nœuds légitimes).
    """
    ecarts: list[Ecart] = []
    admises_par_noeud = admises_par_noeud or attendues_par_noeud
    toutes_rendues = {c for lignes in rendus.values() for ligne in lignes for c in _cles(ligne)}
    for noeud, attendues in attendues_par_noeud.items():
        for ligne in attendues:
            if not (_cles(ligne) & toutes_rendues):
                ecarts.append(
                    _ecart(
                        controle,
                        bib,
                        code,
                        "manquante",
                        f"{noeud}:{ligne[:80]}",
                        "portée par ce nœud, absente de la fiche",
                    )
                )
    for affiche, lignes in rendus.items():
        if not affiche:
            continue  # niveau du code : hors héritage
        if affiche not in admises_par_noeud:
            ecarts.append(
                _ecart(
                    controle,
                    bib,
                    code,
                    "en_trop",
                    f"{affiche}:amorce",
                    "nœud affiché étranger à la hiérarchie de la fiche",
                )
            )
            continue
        cles_admises = {c for ligne in admises_par_noeud[affiche] for c in _cles(ligne)}
        for ligne in lignes:
            if not (_cles(ligne) & cles_admises):
                ecarts.append(
                    _ecart(
                        controle,
                        bib,
                        code,
                        "en_trop",
                        f"{affiche}:{ligne[:80]}",
                        "rendue sous ce nœud, absente de ses données",
                    )
                )
    return ecarts


def controle_perimetre(bib: Bibliotheque, merged: pl.DataFrame) -> list[Ecart]:
    """Inclusions héritées du « Périmètre clinique » des fiches feuilles.

    Toutes sources confondues (pas de règle « ANS primaire » pour les
    inclusions) : chaque inclusion d'un ancêtre est rendue, chaque
    inclusion rendue sous un ancêtre lui appartient.
    """
    propres, ancetres = _notes_propres(merged, "inclusions")
    ecarts: list[Ecart] = []
    for code, fiche in bib.fiches.items():
        if code not in ancetres:
            continue
        corps = fiche.section(TITRES_FEUILLE["has_perimetre"])
        rendus = blocs_perimetre(corps) if corps else {}
        attendues = {a: _toutes(propres.get(a, {})) for a in ancetres[code]}
        ecarts += _compare_blocs("perimetre", bib, code, rendus, attendues)
    return ecarts


def _cle_de_ligne(ligne: str) -> str:
    return normalize_for_match(ligne.strip().lstrip("-•").strip()) or ""


def _lignes(textes: Iterable[str]) -> list[str]:
    return [ligne for t in textes for ligne in t.splitlines() if _cle_de_ligne(ligne)]


def controle_perimetre_niveau_code(bib: Bibliotheque, flat: pl.DataFrame) -> list[Ecart]:
    """Bloc « Au niveau du code » en REPLI ANS — règle d'absorption réécrite.

    ⚠ COMMENTAIRE CROISÉ — duplication DÉLIBÉRÉE de la règle de
    `cards._perimeter_code_level_block` (verdict RF du 2026-12-06) :
    quand OFS n'apporte rien au niveau du code, le bloc rend les
    synonymes ANS puis chaque inclusion ANS de niveau code **par bloc
    entier** — écarté si toutes ses lignes sont déjà rendues sur la
    fiche (synonymes ANS, blocs hérités, section Localisations, bloc
    précédent), rendu entier sinon, jamais amputé. Si le rendu change
    sa règle, ce contrôle doit casser : mettre à jour les deux.

    Périmètre du contrôle : les fiches où la règle s'exerce (aucune
    ligne OFS de niveau code, au moins une inclusion ANS de niveau
    code). Le « déjà rendu » se lit SUR LA FICHE ; l'attendu du bloc se
    compare au rendu ligne à ligne, en multiensemble — un bloc rendu
    alors qu'il devait être écarté double ses lignes, un bloc amputé en
    perd.
    """
    niveau_code = flat.filter(
        (pl.col("source_level") == "code")
        & pl.col("type").is_in(["synonyme", "inclusion"])
        & pl.col("source").is_in(["CIM-10", "ANS"])
        & pl.col("texte").is_not_null()
        & pl.col("code").is_in(list(bib.fiches))
    )
    ofs: set[str] = set()
    synonymes: dict[str, list[str]] = {}
    blocs: dict[str, list[str]] = {}
    for code, typ, source, texte in niveau_code.select(
        "code", "type", "source", "texte"
    ).iter_rows():
        if source == "CIM-10":
            ofs.add(code)
        elif typ == "synonyme":
            synonymes.setdefault(code, []).append(texte)
        else:
            blocs.setdefault(code, []).append(texte)
    ecarts: list[Ecart] = []
    for code, blocs_ans in blocs.items():
        if code in ofs:
            continue  # OFS prime : la règle de repli ne s'exerce pas
        fiche = bib.fiches[code]
        rendus = blocs_perimetre(fiche.section(TITRES_FEUILLE["has_perimetre"]) or "")
        ailleurs = [ligne for amorce, lignes in rendus.items() if amorce for ligne in lignes]
        ailleurs += (fiche.section(TITRES_FEUILLE["has_localisations"]) or "").splitlines()
        syn = synonymes.get(code, [])
        deja = {_cle_de_ligne(ligne) for ligne in _lignes([*syn, *ailleurs])}
        gardes: list[str] = []
        for bloc in blocs_ans:
            cles = {_cle_de_ligne(ligne) for ligne in _lignes([bloc])}
            if cles <= deja:
                continue
            gardes.append(bloc)
            deja |= cles
        textes: list[str] = []
        vus: set[str] = set()
        for texte in [*syn, *gardes]:  # dédup tolérante, textes entiers
            cle = normalize_for_match(texte) or ""
            if cle not in vus:
                vus.add(cle)
                textes.append(texte)
        attendu = Counter(_cle_de_ligne(ligne) for ligne in _lignes(textes))
        exemples = {_cle_de_ligne(ligne): ligne.strip() for ligne in _lignes(textes)}
        lignes_rendues = _lignes(rendus.get("", []))
        rendu = Counter(_cle_de_ligne(ligne) for ligne in lignes_rendues)
        exemples_rendus = {_cle_de_ligne(ligne): ligne.strip() for ligne in lignes_rendues}
        for cle in sorted(attendu.keys() | rendu.keys()):
            if rendu[cle] < attendu[cle]:
                ecarts.append(
                    _ecart(
                        "perimetre",
                        bib,
                        code,
                        "manquante",
                        f"code:{exemples[cle][:80]}",
                        "ligne d'une inclusion ANS de niveau code attendue, absente du bloc",
                    )
                )
            elif rendu[cle] > attendu[cle]:
                ecarts.append(
                    _ecart(
                        "perimetre",
                        bib,
                        code,
                        "en_trop",
                        f"code:{exemples_rendus[cle][:80]}",
                        "ligne rendue au niveau du code au-delà de l'attendu "
                        "(bloc qui devait être écarté, ou ligne étrangère)",
                    )
                )
    return ecarts


def controle_heritage_categories(
    bib: Bibliotheque, merged: pl.DataFrame, codes_csv: frozenset[str]
) -> list[Ecart]:
    """Provenances d'héritage des fiches CATÉGORIES — exclusions et périmètre.

    Une fiche catégorie agrège ses feuilles : les nœuds légitimes sous
    une amorce d'héritage sont les ancêtres de la catégorie, la
    catégorie elle-même et ses descendants qui ont eux-mêmes des
    descendants au CSV (`codes_csv` ne sert qu'à cette appartenance —
    jamais ses lignes propagées). Le niveau « codes » agrégé n'affiche
    pas de provenance d'héritage : hors de ce contrôle.

    Exclusions : règle du rendu réécrite — ANS primaire PAR NIVEAU, repli
    OFS si le niveau n'a aucune ligne ANS ; le sens 2 admet les deux
    sources du nœud.
    """
    excl, ancetres = _notes_propres(merged, "exclusions")
    incl, _ = _notes_propres(merged, "inclusions")
    types = dict(merged.select("code", "type").iter_rows())
    descendants: dict[str, set[str]] = {}
    for code in codes_csv:
        for a in ancetres.get(code, []):
            descendants.setdefault(a, set()).add(code)
    ecarts: list[Ecart] = []
    for code, fiche in bib.fiches.items():
        if code not in ancetres or types.get(code) != "category":
            continue  # fiches de bloc / chapitre : notes seules
        feuilles = descendants.get(code, set()) | ({code} & codes_csv)
        internes = {
            a
            for f in feuilles
            for a in ancetres.get(f, [])
            if a == code or code in ancetres.get(a, [])
        }
        noeuds = [*ancetres[code], *sorted(internes)]
        if not feuilles:
            noeuds = []

        def _niveau(noeud: str) -> str:
            return str(types.get(noeud))

        # -- périmètre : toutes sources
        corps = fiche.section(TITRES_CATEGORIE["has_perimetre"])
        rendus = blocs_perimetre(corps) if corps else {}
        attendues = {n: _toutes(incl.get(n, {})) for n in noeuds}
        ecarts += _compare_blocs("perimetre", bib, code, rendus, attendues)

        # -- exclusions : ANS primaire par niveau
        corps = fiche.section(TITRES_CATEGORIE["has_exclusions"])
        rendus = blocs_exclusions(corps) if corps else {}
        niveaux_ans = {_niveau(n) for n in noeuds if _ANS in excl.get(n, {})}
        attendues = {
            n: excl.get(n, {}).get(_ANS if _niveau(n) in niveaux_ans else _OFS, []) for n in noeuds
        }
        admises = {n: _toutes(excl.get(n, {})) for n in noeuds}
        ecarts += _compare_blocs("exclusions", bib, code, rendus, attendues, admises)
    return ecarts


def controle_exclusions(bib: Bibliotheque, merged: pl.DataFrame) -> list[Ecart]:
    """Les exclusions des ancêtres sont rendues, et rien n'est rendu à tort.

    Règle de source du rendu, réécrite : ANS primaire — dès qu'une
    exclusion ANS existe sur le code ou l'un de ses ancêtres, seules les
    lignes ANS se rendent ; sinon les lignes OFS.
    """
    propres, ancetres = _notes_propres(merged, "exclusions")
    ecarts: list[Ecart] = []
    for code, fiche in bib.fiches.items():
        if code not in ancetres:
            continue  # code hors nested set (tronc composé…) : rien à hériter
        chaine = [*ancetres[code], code]
        source = _ANS if any(_ANS in propres.get(n, {}) for n in chaine) else _OFS
        corps = fiche.section(TITRES_FEUILLE["has_exclusions"])
        rendus = blocs_exclusions(corps) if corps else {}
        cles_rendues_toutes = {
            c for lignes in rendus.values() for ligne in lignes for c in _cles(ligne)
        }
        for noeud in chaine:
            attendues = propres.get(noeud, {}).get(source, [])
            affiche = "" if noeud == code else noeud
            # Sens 1 — tout ce que l'ancêtre porte est rendu sur la fiche.
            for ligne in attendues:
                if not (_cles(ligne) & cles_rendues_toutes):
                    ecarts.append(
                        _ecart(
                            "exclusions",
                            bib,
                            code,
                            "manquante",
                            f"{noeud}:{ligne[:80]}",
                            "exclusion de l'ancêtre absente de la fiche",
                        )
                    )
            # Sens 2 — tout ce qui est rendu sous cet ancêtre lui appartient.
            cles_attendues = {c for ligne in attendues for c in _cles(ligne)}
            for ligne in rendus.get(affiche, []):
                if not (_cles(ligne) & cles_attendues):
                    ecarts.append(
                        _ecart(
                            "exclusions",
                            bib,
                            code,
                            "en_trop",
                            f"{noeud}:{ligne[:80]}",
                            "rendue sous cet ancêtre, absente de ses données",
                        )
                    )
        for affiche in rendus:
            if affiche and affiche not in chaine:
                ecarts.append(
                    _ecart(
                        "exclusions",
                        bib,
                        code,
                        "en_trop",
                        f"{affiche}:amorce",
                        "ancêtre affiché étranger à la hiérarchie du code",
                    )
                )
    return ecarts


# ----------------------------------------------------------------------
# B4 — index véridique
# ----------------------------------------------------------------------


def controle_index(bib: Bibliotheque) -> list[Ecart]:
    """Les colonnes `has_*` disent vrai, la fiche est bien celle du code."""
    titres = TITRES_CATEGORIE if bib.est_categories else TITRES_FEUILLE
    ecarts: list[Ecart] = [
        _ecart("index", bib, fichier, "absente", "fichier", "à l'index, absente du disque")
        for fichier in bib.absentes
    ]
    colonnes = [c for c in titres if c in bib.index.columns]
    for ligne in bib.index.iter_rows(named=True):
        code = str(ligne["code"])
        fiche = bib.fiches.get(code)
        if fiche is None:
            continue
        if fiche.attributs.get("code") != code:
            ecarts.append(
                _ecart(
                    "index",
                    bib,
                    code,
                    "divergente",
                    "code",
                    f"enveloppe code=« {fiche.attributs.get('code')} »",
                )
            )
        for colonne in colonnes:
            declare = str(ligne[colonne]).lower() == "true"
            reel = fiche.section(titres[colonne]) is not None
            if declare != reel:
                ecarts.append(
                    _ecart(
                        "index", bib, code, "divergente", colonne, f"index {declare} ≠ fiche {reel}"
                    )
                )
        if "nb_chars" in ligne and str(ligne["nb_chars"]) != str(len(fiche.texte)):
            ecarts.append(
                _ecart(
                    "index",
                    bib,
                    code,
                    "divergente",
                    "nb_chars",
                    f"index {ligne['nb_chars']} ≠ fiche {len(fiche.texte)}",
                )
            )
    return ecarts


__all__ = (
    "Ecart",
    "blocs_exclusions",
    "controle_consignes",
    "controle_exclusions",
    "controle_heritage_categories",
    "controle_index",
    "controle_perimetre",
    "controle_statut",
)
