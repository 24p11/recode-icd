"""Génération de fiches markdown descriptives par code CIM-10.

Ce module factorise la logique historique du prototype
`scripts/explore/2026-06-01_card_prototype.py`. Il expose deux entrées
publiques :

- `build_card(code, ctx, rng)` : produit le markdown d'une fiche pour
  un code donné. Sortie déterministe pour un seed donné.
- `build_cards_library(...)` : génère la bibliothèque complète sous
  `output_dir/<chapitre_romain>/<code>.md` avec un fichier
  `_index.csv` récapitulatif.

Couplage à `ExplorationContext` (module dev-only) : assumé pour
limiter l'invasivité. Si la fonction doit un jour être utilisée hors
contexte exploratoire, sa signature pourra évoluer pour accepter les
DataFrames bruts.
"""

from __future__ import annotations

import logging
import random
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

from recode_icd import hierarchie, lexicons, normalize_index
from recode_icd import policy as policy_module
from recode_icd._normalize import normalize_for_match
from recode_icd.accents import LEXIQUE_VIDE, LexiqueAccents, load_lexique
from recode_icd.lexicons import Lexiques
from recode_icd.policy import ChapterPolicy, NormalisationIndex
from recode_icd.recommendations.rendu import rendre_section_consignes
from recode_icd.registre_formulations import (
    REGISTRE_VIDE,
    RegistreFormulations,
    load_registre,
)
from recode_icd.utils.loaders_dev import ExplorationContext, load_exploration_context
from recode_icd.version import Version, kit_atih, version_du_depot

log = logging.getLogger(__name__)


def rng_pour_code(seed: int, code: str) -> random.Random:
    """RNG dérivé du couple `(seed, code)`.

    **Pourquoi pas un RNG partagé.** Historiquement, un unique
    `random.Random(seed)` était créé avant la boucle de build et passé à
    toutes les fiches. Comme les tirages sont *conditionnels* (seules les
    familles dépassant leur plafond en consomment), l'état du générateur
    à la fiche *n* dépendait des données de toutes les précédentes : une
    fiche produite avec `--limit 5` ou `--chapter XXII` différait de la
    même fiche en build complet.

    Dériver par code rend chaque fiche indépendante de sa position. Le
    build reste déterministe à seed constant, et le devient aussi à
    périmètre variable.
    """
    return random.Random(f"{seed}:{code}")


def _eager(frame: pl.DataFrame | pl.LazyFrame | None) -> pl.DataFrame:
    """Collecte un LazyFrame en DataFrame ; assert que ce n'est pas None.

    Les helpers de ce module attendent un DataFrame eager. Cet adaptateur
    masque le type union exposé par ExplorationContext et fait remonter
    une erreur claire si le frame est absent.
    """
    assert frame is not None, "frame requis (None passé)"
    if isinstance(frame, pl.LazyFrame):
        return frame.collect()
    return frame


# ----------------------------------------------------------------------
# Constantes publiques
# ----------------------------------------------------------------------

DEFAULT_SEED = 42
INDEX_SAMPLE_SIZE = 10

#: Version du format d'index — contrat consommateurs (CONTRAT.md).
#: À incrémenter sur toute rupture du noyau garanti
#: (code, fichier, statut_mco, format_version).
FORMAT_VERSION = "1"

#: Source canonique du contrat, copiée à la racine de chaque
#: bibliothèque et embarquée dans le paquet de livraison.
_CHEMIN_CONTRAT = Path(__file__).resolve().parents[2] / "docs" / "livraison" / "CONTRAT.md"


def _ecrit_index(
    output_dir: Path,
    index_rows: list[dict[str, object]],
    ordered_cols: list[str],
    schema_overrides: dict[str, Any],
    version: Version | None = None,
) -> Path:
    """Écrit l'index canonique `index.csv` et la copie dépréciée `_index.csv`.

    Contrat (CONTRAT.md) : le canonique porte le noyau garanti
    `code, fichier, statut_mco, format_version` — `fichier` est le nom
    contractuel de l'ancien `filepath`. `_index.csv` garde le schéma
    historique, double-écrit pendant un cycle de livraison puis retiré.
    """
    df = pl.DataFrame(index_rows, schema_overrides=schema_overrides).select(ordered_cols)
    df.write_csv(output_dir / "_index.csv")  # déprécié — un cycle
    canonique = df.rename({"filepath": "fichier"}).with_columns(
        pl.lit(FORMAT_VERSION).alias("format_version")
    )
    if version is not None:
        # Colonne INFORMATIVE (hors noyau garanti, `format_version`
        # inchangée) : la forme longue du tampon, lue par des humains.
        # Placée en dernier — aucune colonne existante ne bouge.
        canonique = canonique.with_columns(pl.lit(version.longue).alias("version"))
    chemin = output_dir / "index.csv"
    canonique.write_csv(chemin)
    return chemin


def _copie_contrat(output_dir: Path) -> None:
    """Pose CONTRAT.md à la racine de la bibliothèque (l'index fait foi)."""
    if _CHEMIN_CONTRAT.exists():
        (output_dir / "CONTRAT.md").write_text(
            _CHEMIN_CONTRAT.read_text(encoding="utf-8"), encoding="utf-8"
        )
    else:  # dépôt tronqué (tests hors repo) : on le dit, sans échouer
        log.warning("CONTRAT.md introuvable (%s) — non copié.", _CHEMIN_CONTRAT)


def _nettoie_residus(output_dir: Path, fichiers_attendus: set[str]) -> int:
    """Supprime les fiches hors index — l'index fait foi (CONTRAT.md).

    Les résidus sont des fiches d'anciens builds dont le code est sorti
    du profil (1 709 mesurés le 2026-09-12, codes pères interdits ou
    inconnus du kit). Ne s'applique qu'aux builds COMPLETS : un build
    partiel (`--limit`, `--chapter`) écrirait un index partiel et
    raserait le reste de la bibliothèque.
    """
    n = 0
    for fiche in output_dir.rglob("*.md"):
        rel = str(fiche.relative_to(output_dir))
        if rel not in fichiers_attendus and fiche.name != "CONTRAT.md":
            fiche.unlink()
            n += 1
    return n


@dataclass(frozen=True)
class PolitiqueFiches:
    """Règles et lexiques nécessaires à l'assemblage d'une fiche.

    Regroupés en un objet pour n'être chargés qu'une fois par build : la
    politique est un petit YAML, mais les trois lexiques pèsent quelques
    dizaines de milliers de lignes et la hiérarchie se dérive de
    `merged_codes` (19 000 codes).
    """

    policy: ChapterPolicy
    lexiques: Lexiques
    #: `code → (chapitre, blocs)`, dérivé de `merged_codes`.
    hierarchie: dict[str, tuple[str | None, list[str]]]
    #: Formulations écartées pour registre archaïque (verdict RF) —
    #: filtre de rendu sur la forme source, cf. `registre_formulations`.
    registre: RegistreFormulations = REGISTRE_VIDE
    #: Restitution des accents des sources livrées désaccentuées —
    #: transformation de rendu, cf. `recode_icd.accents`.
    accents: LexiqueAccents = LEXIQUE_VIDE

    @property
    def config_normalisation(self) -> NormalisationIndex:
        return self.policy.normalisation_index

    def hierarchie_de(self, code: str) -> tuple[str | None, list[str]]:
        return self.hierarchie.get(code, (None, []))


def charge_politique(
    merged: pl.DataFrame,
    policy_path: Path | None = None,
    lexicons_dir: Path | None = None,
    registre_path: Path | None = None,
    accents_path: Path | None = None,
) -> PolitiqueFiches:
    """Charge politique, lexiques, hiérarchie, registre et accents pour un build."""
    pol = policy_module.load_policy(policy_path)
    dossier_lexiques = lexicons_dir or policy_module.DEFAULT_LEXICONS_DIR
    lex = lexicons.load_lexicons(dossier_lexiques)
    hier = {
        r["code"]: (r["chapitre"], list(r["blocs"] or []))
        for r in hierarchie.chapitre_et_blocs(merged).iter_rows(named=True)
    }
    return PolitiqueFiches(
        policy=pol,
        lexiques=lex,
        hierarchie=hier,
        registre=load_registre(pol, registre_path),
        accents=load_lexique(dossier_lexiques, accents_path),
    )


# ----------------------------------------------------------------------
# Sources de la section « Formulations cliniques alternatives »
# ----------------------------------------------------------------------
# Elles ne sont plus déclarées ici. La VÉRITÉ UNIQUE est le YAML
# `referentials/curation/chapter_policy.yaml` (`familles_sources`,
# `prefixes_familles`, `familles_formulations`), résolu par
# `recode_icd.policy`.
#
# Historiquement, `cards.py` portait des constantes de libellés que le
# YAML aurait dupliquées. Maintenir deux énumérations et les tester
# l'une contre l'autre ne fait que déplacer le risque de dérive : le
# 2026-08-13, ORPHANET a été admis dans les Formulations par le YAML
# alors que la constante l'excluait, et 1 467 fiches ont changé sans
# décision. Les constantes ont donc été supprimées plutôt que
# synchronisées.

# Ordre d'affichage des groupes dans les sections "Périmètre clinique"
# et "À ne pas décrire" : du plus large (chapitre) au plus spécifique
# (code feuille). Cohérent entre les deux sections.
_LEVEL_ORDER = ("chapter", "block", "category", "code")

# Amorces narratives par niveau d'héritage pour "À ne pas décrire".
_AMORCE_CODE_LEVEL = "Affections relevant d'autres codes :"
_AMORCE_HERITAGE_BY_LEVEL = {
    "category": "Affections relevant d'autres codes (hérité de la catégorie {parent}) :",
    "block": "Affections relevant d'autres codes (hérité du bloc {parent}) :",
    "chapter": "Affections relevant d'autres codes (hérité du chapitre {parent}) :",
}

# Amorces pour la section "Périmètre clinique du code".
_AMORCE_PERIMETRE_HERITAGE = {
    "chapter": "Inclusions héritées du chapitre {parent} :",
    "block": "Inclusions héritées du bloc {parent} :",
    "category": "Inclusions héritées de la catégorie {parent} :",
}
_AMORCE_PERIMETRE_CODE = "Au niveau du code :"

# Regex pour extraire le code frère à la fin d'un texte d'exclusion
# synthétisée (CIM-10 frères).
_SIBLING_CODE_RE = re.compile(r"\s*\(([A-Z]\d{2}(?:\.\d+)?)\)\s*$")

# Regex de détection des sections présentes dans un markdown généré
# (utilisé par `build_cards_library` pour remplir _index.csv). Les
# valeurs sont des fragments de regex, pas des titres littéraux : le
# titre de la section Consignes porte le millésime du guide, qui vient
# de la table (jamais d'une constante) et varie donc avec la base.
_SECTION_TITLES = {
    "has_perimetre": re.escape("Périmètre clinique du code"),
    "has_localisations": re.escape("Localisations anatomiques"),
    "has_exclusions": re.escape("À ne pas décrire"),
    "has_consignes": r"Consignes de codage \(guide méthodologique [^)]+\)",
    "has_formulations": re.escape("Formulations cliniques alternatives"),
    # Sections des notes de la CIM-10 (phase A du chantier codeur,
    # 2026-10-18) : colonnes informatives de l'index — `codeur` arbitre
    # lui-même quelles fiches valent leur coût en tokens.
    "has_definition": re.escape("Définition (CIM-10)"),
    "has_description_clinique": re.escape("Description clinique (OMS)"),
    "has_notes_cim": re.escape("Notes de la CIM-10"),
}


# ----------------------------------------------------------------------
# Section 1 — Position dans la classification
# ----------------------------------------------------------------------


def _section_hierarchy(code: str, ctx: ExplorationContext) -> str | None:
    """Construit la section 1 via nested set sur ctx.ans.

    Pour un code de type=category (3 caractères, ex R51), on omet la
    ligne "Catégorie" pour éviter la redondance avec le titre.
    """
    ans = _eager(ctx.ans)
    assert ans is not None
    row = ans.filter(pl.col("code") == code)
    if row.is_empty():
        return None
    r = row.row(0, named=True)
    left_v, right_v = r["left"], r["right"]
    self_type = r["type"]

    parents = (
        ans.filter((pl.col("left") < left_v) & (pl.col("right") > right_v))
        .sort("depth")
        .select(["code", "label", "type"])
    )

    lines = ["## Position dans la classification"]
    for p in parents.iter_rows(named=True):
        ptype, pcode, plabel = p["type"], p["code"], p["label"]
        if ptype == "chapter":
            lines.append(f"- Chapitre {pcode} : {plabel}")
        elif ptype == "block":
            lines.append(f"- Bloc {pcode} : {plabel}")
        elif ptype == "category":
            if self_type == "category":
                continue
            lines.append(f"- Catégorie {pcode} : {plabel}")
    if len(lines) == 1:
        return None
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Section 1bis — Localisations anatomiques (codes type=D chap XIII)
# ----------------------------------------------------------------------


def _is_type_d_code(code: str, ctx: ExplorationContext) -> bool:
    """Code 5e position du chapitre XIII (ofs_type=='D' AND depth==5).

    Critère strictement identique à celui du retypage dans
    `merge.py::retype_chap13_altlabels`.
    """
    ofs_codes = _eager(ctx.ofs_codes)
    assert ofs_codes is not None
    row = ofs_codes.filter(pl.col("code").str.strip_chars("()") == code)
    if row.is_empty():
        return False
    r = row.row(0, named=True)
    return r.get("ofs_type") == "D" and r.get("depth") == 5


def _section_localisations(code: str, ctx: ExplorationContext) -> str | None:
    """Section 'Localisations anatomiques' — codes type=D chap XIII uniquement.

    Source : `type=inclusion, source=ANS, source_level=code` (les
    ex-altLabel ANS retypés par le chantier 2026-06-06). Dichotomie
    atomiques vs bloc multi-ligne via la présence de `\\n`.
    """
    if not _is_type_d_code(code, ctx):
        return None

    csv = _eager(ctx.flat)
    assert csv is not None
    sub = csv.filter(
        (pl.col("code") == code)
        & (pl.col("type") == "inclusion")
        & (pl.col("source") == "ANS")
        & (pl.col("source_level") == "code")
    )
    if sub.is_empty():
        return None

    atomiques: list[str] = []
    blocs: list[str] = []
    for t in sub["texte"].drop_nulls().to_list():
        if "\n" in t:
            blocs.append(t.rstrip())
        else:
            atomiques.append(t)
    atomiques.sort(key=lambda s: normalize_for_match(s) or "")

    if not atomiques and not blocs:
        return None

    lines = ["## Localisations anatomiques"]
    for a in atomiques:
        lines.append(f"- {a}")
    if blocs:
        lines.append("")
        lines.append("Bloc d'inclusion :")
        lines.append("\n\n".join(blocs))
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Section 2 — Périmètre clinique du code
# ----------------------------------------------------------------------


def _dedup_tolerant_preserve_order(texts: list[str]) -> list[str]:
    """Dédup tolérante : conserve la première occurrence par clé normalisée."""
    seen: set[str] = set()
    out: list[str] = []
    for t in texts:
        norm = normalize_for_match(t) or ""
        if norm in seen:
            continue
        seen.add(norm)
        out.append(t)
    return out


_PROFONDEURS: dict[int, dict[str, int]] = {}


def _profondeur_des_noeuds(ctx: ExplorationContext) -> dict[str, int]:
    """`nœud → profondeur` dans le nested set (chapitre = 1), mémoïsé."""
    merged = _eager(ctx.merged)
    cache = _PROFONDEURS.get(id(merged))
    if cache is None:
        cache = {
            code: len(str(path).split("/"))
            for code, path in merged.select("code", "path").iter_rows()
        }
        _PROFONDEURS.clear()
        _PROFONDEURS[id(merged)] = cache
    return cache


def _par_ancetre(
    rows: pl.DataFrame, ctx: ExplorationContext
) -> list[tuple[str | None, pl.DataFrame]]:
    """Découpe les lignes d'UN niveau par ancêtre, du plus large au plus proche.

    Un même niveau peut compter plusieurs ancêtres (blocs imbriqués,
    catégorie puis sous-catégorie ; sur une fiche catégorie, la
    catégorie et ses sous-catégories). Les fondre sous l'amorce du
    premier attribue à l'un les notes de l'autre — défaut relevé par
    `controle-fiches` le 2026-12-06, d'abord sur les exclusions des
    feuilles, puis sur le Périmètre clinique et les fiches catégories.
    Toute section qui AFFICHE une provenance d'héritage passe par ici.
    """
    profondeur = _profondeur_des_noeuds(ctx)
    parents = rows["inherited_from_code"].unique(maintain_order=True).to_list()
    parents.sort(key=lambda p: (profondeur.get(p, 99), p or ""))
    return [(p, rows.filter(pl.col("inherited_from_code").eq_missing(p))) for p in parents]


def _perimeter_heritage_block(sub: pl.DataFrame, level: str, ctx: ExplorationContext) -> str | None:
    """Blocs d'inclusions héritées d'un niveau — un par ancêtre.

    ⚠ COMMENTAIRE CROISÉ — attendu recalculé indépendamment par
    `controle_fiches.completude.controle_perimetre`.
    """
    rows = sub.filter((pl.col("type") == "inclusion") & (pl.col("source_level") == level))
    blocs: list[str] = []
    for parent, du_parent in _par_ancetre(rows, ctx):
        # Certains textes (notamment ANS) finissent par un \n qui casse
        # l'espacement déterministe ; on rstripe avant toute manipulation.
        texts = _dedup_tolerant_preserve_order(
            [t.rstrip() for t in du_parent["texte"].to_list() if t]
        )
        if not texts:
            continue
        texts.sort(key=lambda t: normalize_for_match(t) or "")
        amorce = _AMORCE_PERIMETRE_HERITAGE[level].format(parent=parent or "?")
        blocs.append(amorce + "\n" + "\n".join(f"- {t}" for t in texts))
    return "\n\n".join(blocs) if blocs else None


def _cles_de_lignes(texte: str) -> set[str]:
    """Clés tolérantes des LIGNES d'un texte (puces et retraits ignorés)."""
    cles = {normalize_for_match(ligne.strip().lstrip("-•").strip()) for ligne in texte.splitlines()}
    return {c for c in cles if c}


def _perimeter_code_level_block(sub: pl.DataFrame, deja_rendu: Sequence[str] = ()) -> str | None:
    """Bloc niveau code de "Périmètre clinique".

    OFS d'abord (synonymes + inclusions). Repli quand OFS n'apporte rien
    à ce niveau : les synonymes ANS, puis les INCLUSIONS ANS de niveau
    code, **par bloc entier** — un bloc est écarté si toutes ses lignes
    sont déjà rendues sur la fiche (synonymes ANS, blocs hérités,
    section Localisations — `deja_rendu` —, bloc précédent), rendu
    entier sinon, jamais amputé (verdict RF du 2026-12-06). La dédup
    tolérante compare des textes entiers : elle n'absorbe pas un bloc
    contre ses atomes (D68.6 : trois synonymes = les trois lignes du
    bloc) ; au chapitre XIII ces inclusions sont les localisations.

    ⚠ COMMENTAIRE CROISÉ — règle RÉÉCRITE indépendamment par
    `controle_fiches.completude.controle_perimetre_niveau_code`. Si
    elle change ici, le contrôle doit casser : mettre à jour les deux.
    """
    primary = sub.filter(
        ((pl.col("type") == "synonyme") | (pl.col("type") == "inclusion"))
        & (pl.col("source") == "CIM-10")
        & (pl.col("source_level") == "code")
    )
    texts = primary["texte"].drop_nulls().to_list()

    if not texts:
        fallback = sub.filter(
            (pl.col("type") == "synonyme")
            & (pl.col("source") == "ANS")
            & (pl.col("source_level") == "code")
        )
        texts = fallback["texte"].drop_nulls().to_list()
        rendues = {c for t in (*texts, *deja_rendu) for c in _cles_de_lignes(t)}
        blocs_ans = sub.filter(
            (pl.col("type") == "inclusion")
            & (pl.col("source") == "ANS")
            & (pl.col("source_level") == "code")
        )
        for bloc in blocs_ans["texte"].drop_nulls().to_list():
            cles = _cles_de_lignes(bloc)
            if cles <= rendues:
                continue  # tout est déjà sur la fiche : bloc écarté, entier
            texts.append(bloc.rstrip())
            rendues |= cles

    if not texts:
        return None

    texts = _dedup_tolerant_preserve_order(texts)
    texts.sort(key=lambda t: normalize_for_match(t) or "")
    return _AMORCE_PERIMETRE_CODE + "\n" + "\n".join(f"- {t}" for t in texts)


def _section_perimeter(code: str, ctx: ExplorationContext) -> str | None:
    """Périmètre clinique du code : inclusions héritées + niveau code.

    Ordre des sous-sections : général → spécifique
    (chapter > block > category > code).
    """
    csv = _eager(ctx.flat)
    assert csv is not None
    sub = csv.filter(pl.col("code") == code)

    if sub.is_empty():
        return _section_perimeter_from_ans(code, ctx)

    parts: list[str] = []
    for level in ("chapter", "block", "category"):
        block = _perimeter_heritage_block(sub, level, ctx)
        if block:
            parts.append(block)
    # Ce que la fiche rend déjà ailleurs : blocs hérités ci-dessus et
    # section Localisations (codes type D du chapitre XIII).
    code_block = _perimeter_code_level_block(sub, [*parts, _section_localisations(code, ctx) or ""])
    if code_block:
        parts.append(code_block)

    if not parts:
        return None
    return "## Périmètre clinique du code\n\n" + "\n\n".join(parts)


def _section_perimeter_from_ans(code: str, ctx: ExplorationContext) -> str | None:
    """Fallback pour les codes absents du CSV (ex : U07.1)."""
    ans = _eager(ctx.ans)
    assert ans is not None
    row = ans.filter(pl.col("code") == code)
    if row.is_empty():
        return None
    r = row.row(0, named=True)
    texts: list[str] = []
    if r["synonymes"]:
        texts.extend(s for s in r["synonymes"] if s)
    if r["inclusion_note"]:
        texts.append(r["inclusion_note"])
    if not texts:
        return None
    texts = _dedup_tolerant_preserve_order(texts)
    texts.sort(key=lambda t: normalize_for_match(t) or "")
    lines = ["## Périmètre clinique du code"]
    lines.extend(f"- {t}" for t in texts)
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Section 3 — À ne pas décrire
# ----------------------------------------------------------------------


def _amorce_for(level: str, parent: str | None) -> str:
    if level == "code":
        return _AMORCE_CODE_LEVEL
    return _AMORCE_HERITAGE_BY_LEVEL[level].format(parent=parent or "?")


def _block_for_level(group: pl.DataFrame, level: str) -> str | None:
    """Rend l'amorce + les blocs textuels d'un même niveau d'héritage."""
    rows = list(group.iter_rows(named=True))
    if not rows:
        return None
    parent = rows[0]["inherited_from_code"]
    amorce = _amorce_for(level, parent)
    texts = [(r["texte"] or "").rstrip() for r in rows]
    texts = [t for t in texts if t]
    if not texts:
        return None
    return f"{amorce}\n\n" + "\n".join(texts)


def _sibling_label(text: str) -> str:
    """Retire `(Jxx.x)` final du libellé d'un frère synthétisé."""
    return _SIBLING_CODE_RE.sub("", text)


def _siblings_block(siblings: pl.DataFrame, parent_category: str) -> str:
    """Sous-section des frères (en fin de "À ne pas décrire")."""
    rows = list(siblings.iter_rows(named=True))
    rows.sort(key=lambda r: normalize_for_match(_sibling_label(r["texte"])) or "")
    lines = [f"Formes spécifiées de la catégorie {parent_category} :"]
    for r in rows:
        text = r["texte"] or ""
        m = _SIBLING_CODE_RE.search(text)
        sibling_code = m.group(1) if m else "?"
        label = _sibling_label(text)
        lines.append(f"- {label} [→ {sibling_code}]")
    return "\n".join(lines)


def _section_exclusions(code: str, ctx: ExplorationContext) -> str | None:
    """Section 3 — "À ne pas décrire".

    Stratégie : ANS primaire (les blocs ANS contiennent les exclusions
    OFS atomiques + des entrées absentes d'OFS), fallback OFS si ANS
    vide. Format narratif par niveau d'héritage + frères en fin si
    code en `.8`.
    """
    csv = _eager(ctx.flat)
    assert csv is not None

    sub = csv.filter(pl.col("code") == code)
    if sub.is_empty():
        return _section_exclusions_from_ans(code, ctx)

    excl = sub.filter(pl.col("type") == "exclusion")
    if excl.is_empty():
        return None

    ans_excl = excl.filter(pl.col("source") == "ANS")
    siblings = excl.filter(pl.col("source") == "CIM-10 frères")

    primary = excl.filter(pl.col("source") == "CIM-10") if ans_excl.is_empty() else ans_excl

    if primary.is_empty() and siblings.is_empty():
        return None

    # ⚠ COMMENTAIRE CROISÉ — la règle « ANS primaire, repli OFS » et les
    # amorces sont réécrites dans `controle_fiches.completude`
    # (`controle_exclusions`), qui recalcule l'attendu depuis les notes
    # propres de chaque ancêtre : changer l'une doit faire casser l'autre.
    # Une amorce PAR ANCÊTRE, du plus large au plus proche. Un même
    # niveau peut compter plusieurs ancêtres (blocs imbriqués, catégorie
    # puis sous-catégorie) : les regrouper sous l'amorce du premier
    # attribuait à E83 les exclusions de E83.5 — défaut relevé par
    # `controle-fiches` le 2026-12-06 (1 278 fiches de génération).
    parts: list[str] = []
    for level in _LEVEL_ORDER:
        group = primary.filter(pl.col("source_level") == level)
        for _parent, du_parent in _par_ancetre(group, ctx):
            block = _block_for_level(du_parent, level)
            if block:
                parts.append(block)

    if not siblings.is_empty():
        parent_category = code.split(".")[0]
        parts.append(_siblings_block(siblings, parent_category))

    if not parts:
        return None
    return "## À ne pas décrire\n\n" + "\n\n".join(parts)


def _section_exclusions_from_ans(code: str, ctx: ExplorationContext) -> str | None:
    """Fallback pour les codes absents du CSV (ex : U07.1)."""
    ans = _eager(ctx.ans)
    assert ans is not None
    row = ans.filter(pl.col("code") == code)
    if row.is_empty():
        return None
    r = row.row(0, named=True)
    items = [s.rstrip() for s in (r["exclusion_notes"] or []) if s]
    items = [t for t in items if t]
    if not items:
        return None
    body = "\n".join(items)
    return f"## À ne pas décrire\n\n{_AMORCE_CODE_LEVEL}\n\n{body}"


# ----------------------------------------------------------------------
# Section 5bis — Consignes de codage (guide méthodologique MCO)
# ----------------------------------------------------------------------


# ----------------------------------------------------------------------
# Sections des notes de la CIM-10 (chantier notes OFS/ANS, RF 2026-09-14)
# ----------------------------------------------------------------------
# Trois destinations rendues sur une fiche de code : « Définition
# (CIM-10) » et « Description clinique (OMS) » entre le Périmètre
# clinique et les consignes, « Notes de la CIM-10 » après les consignes
# du guide (provenances et millésimes différents, jamais fondus). Les
# non-rendues restent dans la base (type note du CSV), la fiche
# n'affiche que le verdict. Une note héritée d'un bloc (héritage borné,
# verdict par ligne) porte sa provenance ; une note de chapitre ne
# descend jamais (jurisprudence).

_DEST_NOTE_DEFINITION = "fiche du code (définition)"
_DEST_NOTE_DESCRIPTION = "section Description clinique (OMS)"
_DEST_NOTE_NOTES = "section Notes de la CIM-10"
_DEST_NOTE_BLOC = "fiche de bloc (bibliothèque catégories) + héritage borné vers les feuilles"


def _notes_par_section(sub: pl.DataFrame) -> dict[str, list[str]]:
    """Répartit les lignes `type=note` d'un code entre les trois sections.

    Une note héritée par verdict de bloc se range selon sa CLASSE
    (description → Description clinique, définition → Définition, le
    reste → Notes de la CIM-10) et porte sa provenance de bloc.
    """
    if "note_destination" not in sub.columns:
        return {}
    sections: dict[str, list[str]] = {"definition": [], "description": [], "notes": []}
    vus: set[str] = set()
    lignes = sub.filter(pl.col("type") == "note").sort("texte")
    for ligne in lignes.iter_rows(named=True):
        dest = ligne["note_destination"] or ""
        texte = ligne["texte"] or ""
        cle = normalize_for_match(texte) or ""
        if not texte or cle in vus or dest == "non_rendue":
            continue
        vus.add(cle)
        herite = ligne["inherited_from_code"]
        suffixe = f" *(note du bloc {herite})*" if herite else ""
        if dest == _DEST_NOTE_DEFINITION:
            sections["definition"].append(texte + suffixe)
        elif dest == _DEST_NOTE_DESCRIPTION:
            sections["description"].append(texte + suffixe)
        elif dest == _DEST_NOTE_NOTES:
            sections["notes"].append(texte + suffixe)
        elif dest == _DEST_NOTE_BLOC:
            classe = ligne["classe_note"] or ""
            if classe == "description_clinique":
                sections["description"].append(texte + suffixe)
            elif classe == "definition":
                sections["definition"].append(texte + suffixe)
            else:
                sections["notes"].append(texte + suffixe)
    return sections


def _section_definition_cim(code: str, ctx: ExplorationContext) -> str | None:
    """« ## Définition (CIM-10) » — prose, entre Périmètre et consignes."""
    sub = _eager(ctx.flat).filter(pl.col("code") == code)
    textes = _notes_par_section(sub).get("definition", [])
    if not textes:
        return None
    return "## Définition (CIM-10)\n\n" + "\n\n".join(textes)


def _section_description_clinique(code: str, ctx: ExplorationContext) -> str | None:
    """« ## Description clinique (OMS) » — prose, avant les consignes."""
    sub = _eager(ctx.flat).filter(pl.col("code") == code)
    textes = _notes_par_section(sub).get("description", [])
    if not textes:
        return None
    return "## Description clinique (OMS)\n\n" + "\n\n".join(textes)


def _section_notes_cim(code: str, ctx: ExplorationContext) -> str | None:
    """« ## Notes de la CIM-10 » — après les consignes du guide."""
    sub = _eager(ctx.flat).filter(pl.col("code") == code)
    textes = _notes_par_section(sub).get("notes", [])
    if not textes:
        return None
    lignes = ["## Notes de la CIM-10"]
    lignes.extend(f"- {t}" for t in textes)
    return "\n".join(lignes)


def _section_consignes(code: str, ctx: ExplorationContext) -> str | None:
    """Section « Consignes de codage » depuis les tables du guide MCO.

    Règles de sélection et de forme dans
    `recode_icd.recommendations.rendu` (prototype validé :
    `scripts/explore/rendu_recommandations_fiches.py`). Contrat
    `(code, ctx)` comme les sections 2 à 5 — sans `rng` ni `outils`, la
    section est structurellement hors chapter_policy : R1/R2/R3
    gouvernent les Formulations, pas les consignes.

    Retourne None si les tables sont absentes (les fiches restent
    constructibles sans le guide ; `build_cards_library` porte alors un
    avertissement) ou si aucune consigne ne vise le code.
    """
    if ctx.recommendations is None or ctx.recommendation_codes is None:
        return None
    return rendre_section_consignes(
        _eager(ctx.recommendation_codes), _eager(ctx.recommendations), code
    )


# ----------------------------------------------------------------------
# Section 4 — Formulations cliniques alternatives
# ----------------------------------------------------------------------


# ----------------------------------------------------------------------
# Composition de la section Formulations — R1, R3 puis R2
# ----------------------------------------------------------------------
# Ordre load-bearing, DANS chaque vague : familles admises (R1) →
# registre des formulations (forme source) → restitution des accents et
# normalisation de l'Index (R3), les deux transformations de rendu →
# dédup tolérante → plafond par famille (R2). Les transformations
# viennent AVANT la dédup parce qu'elles créent des doublons : deux
# entrées d'index distinctes peuvent se réduire à la même forme.
#
# Les vagues (`vagues_formulations` du YAML) se composent dans l'ordre
# déclaré : la vague 1 d'abord ; une vague de complément n'est appelée
# que si la fiche est encore sous le plafond, et ne fait que la
# compléter. Dédup inter-vagues tolérante : la plus prioritaire gagne.
#
# Priorité de dédup DANS une vague : la première famille rencontrée
# gagne, dans l'ordre que la vague déclare. Sans vagues déclarées, une
# vague unique dans l'ordre historique Index > AP-HP > CepiDc, cohérent
# avec `_EXTERNAL_ORDER` du merge (les formulations télégraphiques
# cèdent devant les libellés plus riches) — comportement d'avant le
# chantier « synonymes vérifiés », octet pour octet.


@dataclass(frozen=True)
class _Candidate:
    """Une formulation prête à rendre, avec sa provenance."""

    texte: str
    famille: str
    code: str
    #: Libellé de source CSV — la provenance affichée par `formulations.csv`.
    source: str = ""


def _candidates_formulations(
    sub: pl.DataFrame,
    chapitre: str | None,
    blocs: list[str],
    outils: PolitiqueFiches,
    familles: tuple[str, ...] | None = None,
) -> list[_Candidate]:
    """Applique R1, le registre, les accents et R3 aux lignes d'une vague.

    `familles` est la liste ordonnée des familles de la vague ; omise,
    toutes les familles de la section, vague après vague. Retourne les
    formulations retenues, dans cet ordre de priorité. Les entrées
    d'Index écartées par R3 disparaissent ici ; **le CSV, lui, n'est pas
    touché** — seule la forme rendue change.
    """
    if familles is None:
        familles = tuple(f for vague in outils.policy.vagues for f in vague)
    admises = outils.policy.familles_admises(chapitre, blocs)
    retenues: dict[str, list[_Candidate]] = {f: [] for f in familles}
    for ligne in sub.iter_rows(named=True):
        texte = ligne["texte"]
        if not texte:
            continue
        source = str(ligne["source"])
        famille = outils.policy.famille_de(source)
        if famille not in admises or famille not in retenues:
            continue
        # Registre des formulations écartées (registre archaïque, verdict
        # RF) : filtre sur la FORME SOURCE, donc avant toute
        # transformation de rendu. Couvre toutes les familles de la
        # section, LLM comprise.
        if outils.registre.est_ecartee(str(ligne["code"]), source, texte):
            continue
        if outils.accents.concerne(source):
            texte = outils.accents.restitue(texte)
        if famille == "INDEX" and outils.config_normalisation.active:
            texte = normalize_index.forme_normalisee(
                texte, outils.lexiques, outils.config_normalisation
            )
            if texte is None:
                continue
        retenues[famille].append(_Candidate(texte, famille, ligne["code"], source))
    return [c for famille in familles for c in retenues[famille]]


def _dedup_candidates(
    candidates: list[_Candidate], vues: set[str] | None = None
) -> list[_Candidate]:
    """Dédup tolérante, premier rencontré gagne (ordre de priorité).

    `vues` porte les clés déjà prises par les vagues précédentes : il est
    mis à jour en place, c'est lui qui fait la dédup inter-vagues.
    """
    vues = vues if vues is not None else set()
    gardees: list[_Candidate] = []
    for candidate in candidates:
        cle = normalize_for_match(candidate.texte) or ""
        if cle in vues:
            continue
        vues.add(cle)
        gardees.append(candidate)
    return gardees


def _plafonne_par_famille(
    candidates: list[_Candidate],
    plafond: int,
    rng: random.Random,
    familles: tuple[str, ...],
) -> list[_Candidate]:
    """R2 — au plus `plafond` entrées par famille, tirage reproductible.

    Le tirage (et non une troncature) préserve en espérance la diversité
    interne de chaque famille.
    """
    par_famille: dict[str, list[_Candidate]] = {}
    for candidate in candidates:
        par_famille.setdefault(candidate.famille, []).append(candidate)
    gardees: list[_Candidate] = []
    for famille in familles:
        lot = par_famille.get(famille, [])
        gardees.extend(rng.sample(lot, plafond) if len(lot) > plafond else lot)
    return gardees


def _tri_par_code(candidate: _Candidate) -> tuple[str, str]:
    return (candidate.code, normalize_for_match(candidate.texte) or "")


def vivier_formulations(
    sub: pl.DataFrame,
    chapitre: str | None,
    blocs: list[str],
    outils: PolitiqueFiches,
    *,
    tri_par_code: bool = False,
) -> list[list[_Candidate]]:
    """Le vivier rendu, vague par vague, AVANT tout plafond.

    Une liste par vague, dans l'ordre de priorité ; la dédup tolérante
    est faite dans la vague et entre vagues (la plus prioritaire gagne).
    C'est la sélection que partagent les fiches (qui plafonnent ensuite)
    et `formulations.csv` (qui ne plafonne pas).

    `tri_par_code` : fiches catégories — le plus petit code gagne la
    dédup au sein d'une vague, comportement historique conservé.
    """
    vues: set[str] = set()
    vagues: list[list[_Candidate]] = []
    for familles in outils.policy.vagues:
        candidates = _candidates_formulations(sub, chapitre, blocs, outils, familles)
        if tri_par_code:
            candidates.sort(key=_tri_par_code)
        vagues.append(_dedup_candidates(candidates, vues))
    return vagues


def _compose_vagues(
    vivier: list[list[_Candidate]],
    outils: PolitiqueFiches,
    plafond: int,
    rng: random.Random,
) -> list[_Candidate]:
    """Compose la section : `plafond` est le total de la fiche.

    Sémantique de R2 depuis le 2026-12-04 (verdict RF) : le plafond
    borne la **fiche entière**, les vagues de priorité décidant qui
    l'occupe. Une vague n'est appelée que si la fiche est encore
    **sous** `plafond`, et ne fournit que ce qui manque pour l'atteindre
    — la première vague comprise. Dans une vague, R2 par famille
    d'abord (aucune famille ne dépasse `plafond`), tirage reproductible
    sur l'ensemble de la vague ensuite : ses familles sont de même rang.
    Sans vagues déclarées (`plafond_total_fiche` faux), R2 reste le
    plafond par famille d'avant le chantier.
    """
    retenues: list[_Candidate] = []
    total = outils.policy.plafond_total_fiche
    for familles, candidates in zip(outils.policy.vagues, vivier, strict=True):
        reste = plafond - len(retenues)
        if total and reste <= 0:
            break
        lot = _plafonne_par_famille(candidates, plafond, rng, familles)
        if total and len(lot) > reste:
            lot = rng.sample(lot, reste)
        retenues.extend(lot)
    return retenues


def _section_formulations(
    code: str,
    ctx: ExplorationContext,
    rng: random.Random,
    outils: PolitiqueFiches,
) -> str | None:
    """Formulations d'une fiche feuille — vagues, R1, R3, dédup, R2."""
    csv = _eager(ctx.flat)
    sub = csv.filter(pl.col("code") == code)
    if sub.is_empty():
        return None

    chapitre, blocs = outils.hierarchie_de(code)
    vivier = vivier_formulations(sub, chapitre, blocs, outils)
    candidates = _compose_vagues(vivier, outils, outils.policy.plafond_famille_feuilles, rng)
    if not candidates:
        return None

    textes = sorted((c.texte for c in candidates), key=lambda t: normalize_for_match(t) or "")
    lines = ["## Formulations cliniques alternatives"]
    lines.extend(f"- {t}" for t in textes)
    return "\n".join(lines)


# ----------------------------------------------------------------------
# Orchestrateur — fonction publique build_card
# ----------------------------------------------------------------------


def _title(code: str, ctx: ExplorationContext) -> str:
    """Titre de la fiche (libellé : CSV en priorité, fallback ANS)."""
    csv = _eager(ctx.flat)
    assert csv is not None
    sub = csv.filter(pl.col("code") == code)
    if not sub.is_empty():
        lib = sub.row(0, named=True)["libelle"]
        if lib:
            return f"# {code} — {lib}"
    ans = _eager(ctx.ans)
    assert ans is not None
    row = ans.filter(pl.col("code") == code)
    if not row.is_empty():
        return f"# {code} — {row.row(0, named=True)['label']}"
    return f"# {code}"


def codes_codables(merged: pl.DataFrame) -> frozenset[str]:
    """Les codes codables en MCO selon le kit joint à `merged` (D4).

    Exige la colonne `codable_mco` **et** un kit effectivement joint :
    sans lui, le profil `generation` est inapplicable — on le dit,
    plutôt que de construire 16 000 fiches en croyant filtrer.
    """
    if "codable_mco" not in merged.columns or merged["codable_mco"].null_count() == merged.height:
        raise ValueError(
            "Profil `generation` : merged_codes ne porte pas le statut MCO du kit ATIH "
            "(lancer `recode-icd build atih` puis `build merged`)."
        )
    return frozenset(merged.filter(pl.col("codable_mco"))["code"].to_list())


def statut_mco_de(code: str, ctx: ExplorationContext) -> tuple[int | None, str] | None:
    """`(type_mco, statut)` du code selon le kit ATIH, ou None sans kit.

    Source : `ctx.atih` (`atih_codes.parquet`) ; à défaut, les colonnes
    jointes de `merged` (`build merged --atih`). Un code que le kit ne
    connaît pas est `inconnu_atih` — ce n'est pas une absence
    d'information, c'est un code non codable en MCO. Sans kit du tout,
    None : la fiche ne porte pas de ligne de statut plutôt qu'une fausse.
    """
    # ⚠ COMMENTAIRE CROISÉ — dérivation réécrite indépendamment dans
    # `controle_fiches.completude._statut_attendu` (vocabulaire compris),
    # à dessein : la changer ici doit faire casser le contrôle.
    from recode_icd.loaders.atih import STATUT_INCONNU

    if ctx.atih is not None:
        atih = _eager(ctx.atih)
        ligne = atih.filter(pl.col("code") == code)
        if ligne.is_empty():
            return (None, STATUT_INCONNU)
        r = ligne.row(0, named=True)
        statut = str(r["statut_mco"])
        if r["supprime"] and r["supprime_millesime"]:
            statut = f"{statut}:{r['supprime_millesime']}"
        return (int(r["type_mco"]), statut)
    merged = _eager(ctx.merged)
    if "statut_mco" not in merged.columns:
        return None
    ligne = merged.filter(pl.col("code") == code)
    if ligne.is_empty() or ligne["statut_mco"][0] is None:
        return None
    r = ligne.row(0, named=True)
    return (None if r["type_mco"] is None else int(r["type_mco"]), str(r["statut_mco"]))


def troncs_de_composition(ctx: ExplorationContext) -> frozenset[str]:
    """Les troncs de classe `tronc_composition` (catégories du chapitre XX, D5)."""
    if ctx.composition_troncs is None:
        return frozenset()
    troncs = _eager(ctx.composition_troncs)
    return frozenset(troncs.filter(pl.col("classe") == "tronc_composition")["tronc"].to_list())


def _tronc(code: str, ctx: ExplorationContext) -> dict[str, Any] | None:
    if ctx.composition_troncs is None:
        return None
    ligne = _eager(ctx.composition_troncs).filter(pl.col("tronc") == code)
    return None if ligne.is_empty() else ligne.row(0, named=True)


_POSITION_LIBELLE = {"lieu": "lieu", "activite": "activité", "precision": "précision"}


def _ligne_tronc(code: str, ctx: ExplorationContext) -> str | None:
    """Marquage d'un tronc de composition — la PREMIÈRE ligne sous le titre.

    Avant le statut, avant tout contenu (garde-fou 2 de D5) : un
    consommateur qui lit la fiche sait d'abord que ce code ne s'émet pas
    seul. Les troncs codables (`V01.0`) n'ont pas de marquage : ils
    s'émettent, la composition y est facultative.
    """
    tronc = _tronc(code, ctx)
    if tronc is None or tronc["classe"] != "tronc_composition":
        return None
    positions = list(tronc["positions"])
    parts = [
        f"{'du lieu' if p == 'lieu' else "de l'activité" if p == 'activite' else 'de la précision'} ({4 + i}e caractère)"
        for i, p in enumerate(positions)
    ]
    composition = ", ".join(parts[:-1]) + " et " + parts[-1] if len(parts) > 1 else parts[0]
    return (
        f"**Tronc de composition (chapitre XX) — non codable seul : se compose "
        f"{composition}.** Voir « Composition MCO »."
    )


def _section_composition(code: str, ctx: ExplorationContext) -> str | None:
    """« Composition MCO (kit ATIH 2025) » : positions, tables, forme `+`."""
    tronc = _tronc(code, ctx)
    if tronc is None or ctx.composition_valeurs is None:
        return None
    valeurs = _eager(ctx.composition_valeurs)
    positions = list(tronc["positions"])
    debut = 4 if len(code.replace(".", "")) == 3 else 5
    seul = tronc["classe"] == "tronc_composition"
    lignes = ["## Composition MCO (kit ATIH 2025)", ""]
    if seul:
        lignes.append(
            f"Ce code ne s'émet pas seul : le code MCO se forme en ajoutant à `{code}` "
            f"les caractères ci-dessous, dans l'ordre. {tronc['n_codes_composes']} codes composés "
            f"sont autorisés en MCO (jamais en DP ni en DR : cause externe de morbidité)."
        )
    else:
        lignes.append(
            f"`{code}` s'émet tel quel ; il peut se préciser en ajoutant les caractères "
            f"ci-dessous, dans l'ordre ({tronc['n_codes_composes']} codes composés autorisés)."
        )
    for i, position in enumerate(positions):
        rang = debut + i
        obligatoire = seul and i == 0
        admis = {
            "lieu": str(tronc["valeurs_lieu"]),
            "activite": str(tronc["valeurs_activite"]),
        }.get(position)
        if position == "precision":
            table = valeurs.filter((pl.col("table") == "precision") & (pl.col("tronc") == code))
        else:
            table = valeurs.filter((pl.col("table") == position) & pl.col("tronc").is_null())
            if admis:
                table = table.filter(pl.col("valeur").is_in(list(admis)))
        lignes.append("")
        lignes.append(
            f"### {rang}e caractère — {_POSITION_LIBELLE[position]}"
            + (" (obligatoire)" if obligatoire else " (facultatif)")
        )
        lignes.append("")
        for r in table.sort("valeur").iter_rows(named=True):
            lignes.append(f"- `{r['valeur']}` : {r['libelle']}")
    if tronc["forme_plus"]:
        lignes.append("")
        lignes.append(
            f"Forme `+` : `{code.replace('.', '')}+<activité>` précise l'activité sans le lieu."
        )
    return "\n".join(lignes)


def _ligne_statut_mco(code: str, ctx: ExplorationContext) -> str | None:
    """« Statut MCO (kit ATIH 2025) : … » — la ligne qui suit le titre.

    Filtre de génération (un code non codable ne se tire jamais) et
    rappel de la position autorisée. Le libellé vient de
    `loaders.atih.LIBELLES_STATUT`, seule source du vocabulaire.
    """
    from recode_icd.loaders.atih import LIBELLES_STATUT, MILLESIME_DEFAUT

    statut = statut_mco_de(code, ctx)
    if statut is None:
        return None
    _type, token = statut
    cle, _, su = token.partition(":")
    texte = LIBELLES_STATUT.get(cle, cle)
    if su:
        texte = f"{texte} (SU{su})"
    millesime = MILLESIME_DEFAUT
    if ctx.atih is not None:
        atih = _eager(ctx.atih)
        if "millesime" in atih.columns and atih.height:
            millesime = str(atih["millesime"][0])
    return f"Statut MCO (kit ATIH {millesime}) : {texte}."


def build_card(
    code: str,
    ctx: ExplorationContext,
    rng: random.Random,
    outils: PolitiqueFiches | None = None,
    version: Version | None = None,
) -> str:
    """Construit la fiche markdown descriptive d'un code CIM-10.

    `version` : tampon de la génération, posé en ATTRIBUTS de l'enveloppe
    (`version="88e944a" kit="atih-2025"`) — le hash seul, jamais la date,
    jamais en ligne de contenu (cf. `recode_icd.version`). None : fiche
    sans tampon (tests unitaires ; `build_cards_library` tamponne toujours).

    Args:
        code : code CIM-10 (ex. "A18.1", "M01.08").
        ctx : contexte d'exploration chargé avec `with_external=True`
            (sources externes nécessaires à la section "Formulations
            cliniques alternatives"). Doit avoir `flat`, `merged`,
            `ans`, `ofs_codes` non-None.
        rng : générateur aléatoire pour l'échantillonnage déterministe
            des entrées Index CIM-10 vol3 (cf `INDEX_SAMPLE_SIZE`).
            Même seed → même fiche.

    Returns:
        Markdown sous forme `<fiche_code code="X">\\n\\n# X — ...
        \\n...\\n</fiche_code>\\n`. Les sections vides sont omises.

    Sections produites (dans l'ordre) :
        1. Titre + libellé, puis la ligne « Statut MCO (kit ATIH) » —
           filtre de génération et position autorisée (D1)
        2. Position dans la classification
        3. Localisations anatomiques (codes type=D chap XIII uniquement)
        4. Périmètre clinique du code (héritages + niveau code)
        5. À ne pas décrire (exclusions héritées + frères pour .8)
        6. Consignes de codage (guide méthodologique MCO) — les
           consignes positionnelles prolongent les exclusions, le
           normatif reste groupé avant le lexical
        7. Formulations cliniques alternatives (Index + AP-HP)
    """
    sections = [
        _title(code, ctx),
        _ligne_tronc(code, ctx),
        _ligne_statut_mco(code, ctx),
        _section_hierarchy(code, ctx),
        _section_composition(code, ctx),
        _section_localisations(code, ctx),
        _section_perimeter(code, ctx),
        _section_definition_cim(code, ctx),
        _section_description_clinique(code, ctx),
        _section_exclusions(code, ctx),
        _section_consignes(code, ctx),
        _section_notes_cim(code, ctx),
        _section_formulations(code, ctx, rng, outils or charge_politique(_eager(ctx.merged))),
    ]
    body = "\n\n".join(s for s in sections if s)
    tampon = version.attributs() if version is not None else ""
    return f'<fiche_code code="{code}"{tampon}>\n\n{body}\n\n</fiche_code>\n'


# ----------------------------------------------------------------------
# Bibliothèque complète — build_cards_library
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class BuildSummary:
    """Résumé d'une génération de bibliothèque.

    `n_consignes` / `consignes_par_chapitre` comptent les fiches portant
    la section « Consignes de codage » (feuilles uniquement — les fiches
    catégories ne la portent pas). `avertissements` signale notamment
    l'absence des tables du guide MCO : les fiches restent
    constructibles, la section est simplement omise partout.
    """

    n_codes_total: int
    n_written: int
    n_errors: int
    elapsed_seconds: float
    output_dir: Path
    index_path: Path
    errors: tuple[tuple[str, str], ...]
    n_consignes: int = 0
    consignes_par_chapitre: tuple[tuple[str, int], ...] = ()
    avertissements: tuple[str, ...] = ()
    #: Profil de bibliothèque (D4) et nombre de codes du CSV écartés
    #: parce que non codables en MCO (0 pour le profil `controle`).
    profil: str = policy_module.PROFIL_DEFAUT
    n_exclus_non_codables: int = 0
    #: Fiches hors index supprimées par le build (l'index fait foi —
    #: CONTRAT.md). 0 sur un build partiel, qui ne nettoie pas.
    n_residus_nettoyes: int = 0
    #: Tampon de la génération (forme longue), cf. `recode_icd.version`.
    version: str = ""


def _version_de_build(
    ctx: ExplorationContext, version: Version | None
) -> tuple[Version, str | None]:
    """Tampon du build et, si les intrants sont modifiés, l'avertissement.

    Sans `version` explicite, dérivée du dépôt — échec bruyant hors git
    (`VersionIntrouvableError`) plutôt qu'une bibliothèque sans tampon.
    """
    if version is None:
        from recode_icd.loaders.atih import MILLESIME_DEFAUT

        millesime = MILLESIME_DEFAUT
        if ctx.atih is not None:
            atih = _eager(ctx.atih)
            if "millesime" in atih.columns and atih.height:
                millesime = str(atih["millesime"][0])
        version = version_du_depot(kit_atih(millesime))
    if not version.sale:
        return version, None
    msg = (
        f"Intrants du build modifiés et non committés — tampon {version.longue} : "
        "bibliothèque NON livrable (committer, puis rebâtir)."
    )
    log.warning(msg)
    return version, msg


def _detect_sections(card: str) -> dict[str, bool]:
    """Detection par regex des 5 sections principales dans le markdown."""
    return {
        key: bool(re.search(rf"^## {pattern}$", card, re.MULTILINE))
        for key, pattern in _SECTION_TITLES.items()
    }


_VALEUR_ROMAINE = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _rang_romain(chapitre: str) -> tuple[int, str]:
    """Valeur numérique d'un chapitre romain (I..XXII), pour le tri.

    Un libellé non romain se classe après les chapitres, par ordre
    lexicographique — le tri reste total et déterministe.
    """
    total = 0
    for gauche, droite in zip(chapitre, chapitre[1:] + " ", strict=True):
        valeur = _VALEUR_ROMAINE.get(gauche)
        if valeur is None:
            return (1 << 30, chapitre)
        total += -valeur if valeur < _VALEUR_ROMAINE.get(droite, 0) else valeur
    return (total, chapitre)


def _code_to_chapter_map(merged: pl.DataFrame) -> dict[str, str]:
    """Construit le map `code → chapitre romain` via merged.path."""
    rows = merged.with_columns(pl.col("path").str.split("/").list.get(0).alias("chap")).select(
        "code", "chap"
    )
    return {r["code"]: r["chap"] for r in rows.iter_rows(named=True)}


def _label_merged(merged: pl.DataFrame, code: str) -> str:
    """Libellé d'un code via `merged` (codes sans ligne au CSV, D3)."""
    row = merged.filter(pl.col("code") == code)
    return "" if row.is_empty() else (row["label"][0] or "")


def _source_existence(merged: pl.DataFrame, code: str) -> str | None:
    """`OWL_ANS` ou `ATIH` (code injecté depuis le kit, D3) ; None sans la colonne."""
    if "source_existence" not in merged.columns:
        return None
    row = merged.filter(pl.col("code") == code)
    return None if row.is_empty() else str(row["source_existence"][0])


def _libelle_of(csv: pl.DataFrame, code: str) -> str:
    """Libellé d'un code via la colonne `libelle` du CSV (1ère ligne)."""
    row = csv.filter(pl.col("code") == code)
    if row.is_empty():
        return ""
    val = row["libelle"][0]
    return val or ""


def build_cards_library(
    *,
    ctx: ExplorationContext | None = None,
    output_dir: Path = Path("outputs/cards_library"),
    chapter_filter: str | None = None,
    limit: int | None = None,
    seed: int = DEFAULT_SEED,
    progress: bool = True,
    policy_path: Path | None = None,
    lexicons_dir: Path | None = None,
    profil: str = policy_module.PROFIL_DEFAUT,
    version: Version | None = None,
) -> BuildSummary:
    """Génère la bibliothèque complète de fiches CIM-10.

    `version` : tampon de la génération ; None → dérivé du dépôt
    (`version_du_depot` : dernier commit des intrants, `+dirty` si
    intrants modifiés). Hors dépôt git, passer une `Version` explicite.

    `profil` (D4) : `generation` (défaut) ne construit que les codes
    codables en MCO — statut du kit ATIH joint à `merged` ; `controle`
    construit tout. Chaque profil a sa bibliothèque et son `_index.csv`.

    Args:
        ctx : contexte d'exploration ; chargé automatiquement avec
            `with_external=True` si None.
        output_dir : dossier racine de sortie (sous-dossiers
            `<chapitre_romain>/<code>.md` créés à l'intérieur).
        chapter_filter : ne génère que les codes d'un chapitre donné
            (notation romaine, ex. "XIII"). None → tous.
        limit : limite à N codes (utile pour tests). None → tous.
        seed : seed du `random.Random` partagé entre toutes les fiches.
        progress : si True, log un message tous les 1 000 codes.

    Returns:
        BuildSummary avec compteurs et chemin du `_index.csv`.

    Fichiers produits :
        - `output_dir/<chapter>/<code>.md` pour chaque code feuille
        - `output_dir/_index.csv` avec métadonnées de chaque fiche

    Comportement en cas d'erreur sur une fiche : log warning, skip,
    continue. Les codes en échec sont listés dans `BuildSummary.errors`.
    """
    if ctx is None:
        ctx = load_exploration_context(with_external=True)
    csv = _eager(ctx.flat)
    merged = _eager(ctx.merged)
    code_to_chap = _code_to_chapter_map(merged)

    # Liste des codes uniques du CSV, dans l'ordre lexicographique
    # déterministe.
    # Codes construits : ceux du CSV, plus les codes codables du référentiel
    # (D3 — un code codable auquel aucune source n'attache de ligne a
    # quand même une fiche : titre, position, statut, consignes, notes
    # ANS). Sans statut MCO dans merged, les seuls codes du CSV.
    codes_all = set(csv["code"].unique().to_list())
    if "codable_mco" in merged.columns and merged["codable_mco"].null_count() < merged.height:
        codes_all |= set(codes_codables(merged))
    # Troncs de composition du chapitre XX (D5) : construits dans toutes
    # les bibliothèques ; en génération, admis par l'exception du profil.
    troncs_composition = troncs_de_composition(ctx)
    codes_all |= troncs_composition
    codes = sorted(c for c in codes_all if code_to_chap.get(c) is not None)
    outils = charge_politique(merged, policy_path, lexicons_dir)
    regle_profil = outils.policy.profil(profil)
    n_exclus_non_codables = 0
    if regle_profil.codables_seulement:
        codables = codes_codables(merged)
        admis = troncs_composition if "tronc_composition" in regle_profil.exceptions else set()
        avant = len(codes)
        codes = [c for c in codes if c in codables or c in admis]
        n_exclus_non_codables = avant - len(codes)
    if chapter_filter is not None:
        codes = [c for c in codes if code_to_chap.get(c) == chapter_filter]
    if limit is not None:
        codes = codes[:limit]

    output_dir.mkdir(parents=True, exist_ok=True)
    avertissements: list[str] = []
    version, avertissement_version = _version_de_build(ctx, version)
    if avertissement_version:
        avertissements.append(avertissement_version)
    if ctx.recommendations is None or ctx.recommendation_codes is None:
        msg = (
            "Tables du guide MCO absentes (recommendations.parquet / "
            "recommendation_codes.parquet) — section « Consignes de codage » "
            "omise sur toutes les fiches. Lancer `recode-icd build guide-mco`."
        )
        avertissements.append(msg)
        log.warning(msg)
    index_rows: list[dict[str, object]] = []
    errors: list[tuple[str, str]] = []
    t0 = time.perf_counter()
    n_written = 0

    for i, code in enumerate(codes, 1):
        try:
            card = build_card(code, ctx, rng_pour_code(seed, code), outils, version)
            chapter = code_to_chap[code]
            chap_dir = output_dir / chapter
            chap_dir.mkdir(parents=True, exist_ok=True)
            fname = f"{code}.md"
            (chap_dir / fname).write_text(card, encoding="utf-8")
            sections = _detect_sections(card)
            statut = statut_mco_de(code, ctx)
            index_rows.append(
                {
                    "code": code,
                    "chapter": chapter,
                    "filepath": f"{chapter}/{fname}",
                    "libelle": _libelle_of(csv, code) or _label_merged(merged, code),
                    "type_mco": None if statut is None else statut[0],
                    "statut_mco": None if statut is None else statut[1].partition(":")[0],
                    "source_existence": _source_existence(merged, code),
                    "classe_generation": (
                        "tronc_composition" if code in troncs_composition else "emissible"
                    ),
                    "nb_chars": len(card),
                    **sections,
                }
            )
            n_written += 1
        except Exception as exc:
            errors.append((code, str(exc)))
            log.warning("Échec build_card(%s) : %s", code, exc)
            continue

        if progress and i % 1000 == 0:
            log.info(
                "Progression : %d / %d codes (%.1fs écoulées)",
                i,
                len(codes),
                time.perf_counter() - t0,
            )

    # Écriture de l'index (canonique index.csv + _index.csv déprécié),
    # copie du contrat, nettoyage des résidus sur build complet.
    index_path = output_dir / "index.csv"
    n_residus = 0
    if index_rows:
        ordered_cols = [
            "code",
            "chapter",
            "filepath",
            "libelle",
            "has_perimetre",
            "has_localisations",
            "has_exclusions",
            "has_consignes",
            "has_formulations",
            "has_definition",
            "has_description_clinique",
            "has_notes_cim",
            "type_mco",
            "statut_mco",
            "source_existence",
            "classe_generation",
            "nb_chars",
        ]
        index_path = _ecrit_index(
            output_dir,
            index_rows,
            ordered_cols,
            {
                "type_mco": pl.Int64,
                "statut_mco": pl.String,
                "source_existence": pl.String,
                "classe_generation": pl.String,
            },
            version,
        )
        _copie_contrat(output_dir)
        if limit is None and chapter_filter is None:
            n_residus = _nettoie_residus(output_dir, {str(r["filepath"]) for r in index_rows})

    # Comptage des fiches portant la section Consignes, par chapitre,
    # dans l'ordre de la classification. Le nested set ANS ne convient
    # pas comme clé de tri : il ordonne les chapitres alphabétiquement
    # (IX entre IV et V) — d'où la valeur du chiffre romain.
    par_chapitre: dict[str, int] = {}
    for row in index_rows:
        if row["has_consignes"]:
            par_chapitre[str(row["chapter"])] = par_chapitre.get(str(row["chapter"]), 0) + 1
    consignes_par_chapitre = tuple(sorted(par_chapitre.items(), key=lambda kv: _rang_romain(kv[0])))

    elapsed = time.perf_counter() - t0
    return BuildSummary(
        n_codes_total=len(codes),
        n_written=n_written,
        n_errors=len(errors),
        elapsed_seconds=elapsed,
        output_dir=output_dir,
        index_path=index_path,
        errors=tuple(errors),
        n_consignes=sum(par_chapitre.values()),
        consignes_par_chapitre=consignes_par_chapitre,
        avertissements=tuple(avertissements),
        profil=profil,
        n_exclus_non_codables=n_exclus_non_codables,
        n_residus_nettoyes=n_residus,
        version=version.longue,
    )


# ======================================================================
# Bibliothèque de fiches catégories 3-car
# ======================================================================
#
# Architecture parallèle à `build_card` / `build_cards_library` mais au
# niveau des catégories 3-caractères (A18, M01, J18, R51…). Une fiche
# catégorie agrège les contenus de ses feuilles descendantes depuis le
# CSV maître, avec des règles spécifiques :
# - inclusions héritées dédupliquées sans mention de source
# - inclusions / formulations niveau code agrégées avec mention `(code)`
# - exclusions toutes sans mention de source
# - pas de section "Localisations anatomiques" (cf chap XIII : ces
#   inclusions ANS sont au niveau 5-car, hors scope catégorie)
# - section "Codes enfants directs" omise pour les catégories qui sont
#   elles-mêmes des feuilles (R51, J22…)


_AMORCE_CATEGORY_CODE_LEVEL = "Au niveau des codes :"
_CATEGORY_SECTION_TITLES = {
    "has_perimetre": "Périmètre clinique",
    "has_exclusions": "À ne pas décrire",
    "has_formulations": "Formulations cliniques alternatives",
}

# Échantillonnage des formulations cliniques au niveau catégorie.
# Sans plafond, une catégorie comme A18 (9 enfants) agrège ~28 KB de
# formulations Index/AP-HP, ce qui produit une fiche >30 KB difficile
# à consommer. Avec une limite haute, on plafonne la section
# Formulations en échantillonnant déterministiquement via `rng` quand
# le nombre d'entrées dépasse `CATEGORY_FORMULATIONS_MAX`.
CATEGORY_FORMULATIONS_MAX = 50


def _category_direct_children(category_code: str, merged: pl.DataFrame) -> list[tuple[str, str]]:
    """Enfants directs de `category_code` : codes de longueur +2 (point + 1 chiffre).

    Pour A18 (3 chars) : retourne A18.0, A18.1, … (5 chars).
    Pour M01 : retourne M01.0..M01.8 (4-car au sens CIM, 5 chars) et
    pas les sous-enfants M01.00..M01.98 (5-car CIM / 6 chars).
    """
    expected_len = len(category_code) + 2
    enfants = (
        merged.filter(
            (
                pl.col("code").str.starts_with(f"{category_code}.")
                # extension PMSI collée : `T08+0`, `F03+1`, `M45+0`…
                | pl.col("code").str.starts_with(f"{category_code}+")
            )
            & (pl.col("code").str.len_chars() == expected_len)
        )
        .select("code", "label")
        .sort("code")
    )
    return [(r["code"], r["label"] or "") for r in enfants.iter_rows(named=True)]


def _category_leaf_codes(category_code: str, csv: pl.DataFrame) -> list[str]:
    """Feuilles du CSV descendant de la catégorie, plus la catégorie
    elle-même si présente dans le CSV (cas R51).

    Ordre croissant alpha (déterminisme : la dédup tolérante garde le
    premier rencontré, donc le code le plus court / le plus petit).
    """
    # Deux formes de descendant : pointée (`A18.1`) et à extension PMSI
    # collée (`T08+0`). La seconde était oubliée : les fiches catégories
    # T08, T10 et T12 sortaient vides (relevé par `controle-fiches`,
    # 2026-12-06).
    sub = csv.filter(
        (pl.col("code") == category_code)
        | pl.col("code").str.starts_with(f"{category_code}.")
        | pl.col("code").str.starts_with(f"{category_code}+")
    )
    return sorted(sub["code"].unique().to_list())


def _category_title(code: str, ctx: ExplorationContext) -> str:
    """Titre fiche catégorie : merged en priorité (canonique), fallback ANS."""
    merged = _eager(ctx.merged)
    row = merged.filter(pl.col("code") == code)
    if not row.is_empty():
        lib = row.row(0, named=True)["label"]
        if lib:
            return f"# {code} — {lib}"
    ans = _eager(ctx.ans)
    row_ans = ans.filter(pl.col("code") == code)
    if not row_ans.is_empty():
        return f"# {code} — {row_ans.row(0, named=True)['label']}"
    return f"# {code}"


def _category_section_children(category_code: str, ctx: ExplorationContext) -> str | None:
    """Section "Codes enfants directs". Omise si aucun enfant."""
    merged = _eager(ctx.merged)
    enfants = _category_direct_children(category_code, merged)
    if not enfants:
        return None
    lines = ["## Codes enfants directs"]
    for code, label in enfants:
        lines.append(f"- {code} — {label}")
    return "\n".join(lines)


def _agg_heritage_block(
    sub: pl.DataFrame, level: str, amorce_template: dict[str, str], ctx: ExplorationContext
) -> str | None:
    """Blocs d'inclusions héritées agrégées — un par ancêtre (dédup
    tolérante, sans mention de source). Format identique à
    `_perimeter_heritage_block` mais sans filtre par type (passé via sub
    déjà filtré)."""
    rows = sub.filter(pl.col("source_level") == level)
    blocs: list[str] = []
    for parent, du_parent in _par_ancetre(rows, ctx):
        texts = _dedup_tolerant_preserve_order(
            [t.rstrip() for t in du_parent["texte"].to_list() if t]
        )
        if not texts:
            continue
        texts.sort(key=lambda t: normalize_for_match(t) or "")
        amorce = amorce_template[level].format(parent=parent or "?")
        blocs.append(amorce + "\n" + "\n".join(f"- {t}" for t in texts))
    return "\n\n".join(blocs) if blocs else None


def _category_section_perimeter(category_code: str, ctx: ExplorationContext) -> str | None:
    """Section "Périmètre clinique" agrégée.

    Sous-sections héritées (chapter/block/category) : dédupliquées sans
    mention de source.

    Sous-section "Au niveau des codes" : descripteurs OFS (synonyme
    CIM-10 niveau code) + inclusions ANS niveau code des feuilles,
    avec mention `(code)`, dédupliqués. Pour les codes type=D chap XIII,
    on ignore les inclusions ANS niveau code (couvertes par
    "Localisations anatomiques" des fiches feuilles).
    """
    csv = _eager(ctx.flat)
    leaves = _category_leaf_codes(category_code, csv)
    if not leaves:
        return None
    sub = csv.filter(pl.col("code").is_in(leaves))

    # Inclusions héritées (chapter/block/category) — dédup agressive sans source
    incl = sub.filter(pl.col("type") == "inclusion")
    parts: list[str] = []
    for level in ("chapter", "block", "category"):
        block = _agg_heritage_block(incl, level, _AMORCE_PERIMETRE_HERITAGE, ctx)
        if block:
            parts.append(block)

    # Niveau code : descripteurs OFS + inclusions ANS (sauf type=D chap XIII)
    code_entries: list[tuple[str, str]] = []  # (texte, code source)
    # Descripteurs OFS niveau code
    desc_ofs = sub.filter(
        (pl.col("type") == "synonyme")
        & (pl.col("source") == "CIM-10")
        & (pl.col("source_level") == "code")
    )
    for r in desc_ofs.iter_rows(named=True):
        if r["texte"]:
            code_entries.append((r["texte"], r["code"]))
    # Inclusions CIM-10 niveau code
    incl_ofs = sub.filter(
        (pl.col("type") == "inclusion")
        & (pl.col("source") == "CIM-10")
        & (pl.col("source_level") == "code")
    )
    for r in incl_ofs.iter_rows(named=True):
        if r["texte"]:
            code_entries.append((r["texte"], r["code"]))
    # Inclusions ANS niveau code SAUF si code type=D chap XIII
    incl_ans = sub.filter(
        (pl.col("type") == "inclusion")
        & (pl.col("source") == "ANS")
        & (pl.col("source_level") == "code")
    )
    for r in incl_ans.iter_rows(named=True):
        code = r["code"]
        if r["texte"] and not _is_type_d_code(code, ctx):
            code_entries.append((r["texte"], code))

    if code_entries:
        # Tri stable : par code croissant pour que le "premier rencontré"
        # en dédup soit déterministe et le plus court/petit.
        code_entries.sort(key=lambda e: (e[1], normalize_for_match(e[0]) or ""))
        seen: set[str] = set()
        kept: list[tuple[str, str]] = []
        for text, src_code in code_entries:
            norm = normalize_for_match(text) or ""
            if norm in seen:
                continue
            seen.add(norm)
            kept.append((text, src_code))
        kept.sort(key=lambda e: normalize_for_match(e[0]) or "")
        lines = [_AMORCE_CATEGORY_CODE_LEVEL]
        for text, src_code in kept:
            lines.append(f"- {text} ({src_code})")
        parts.append("\n".join(lines))

    if not parts:
        return None
    return "## Périmètre clinique\n\n" + "\n\n".join(parts)


def _category_section_exclusions(category_code: str, ctx: ExplorationContext) -> str | None:
    """Section "À ne pas décrire" agrégée.

    Toutes les sous-sections sans mention de source. ANS primaire
    (cohérent avec `_section_exclusions` feuille), fallback OFS si ANS
    vide à un niveau donné. Niveau code agrégé en fin avec amorce
    `_AMORCE_CODE_LEVEL`. Pas de frères (notion feuille).
    """
    csv = _eager(ctx.flat)
    leaves = _category_leaf_codes(category_code, csv)
    if not leaves:
        return None
    sub = csv.filter(pl.col("code").is_in(leaves))

    excl = sub.filter(pl.col("type") == "exclusion")
    if excl.is_empty():
        return None

    parts: list[str] = []
    for level in _LEVEL_ORDER:
        # ANS primaire, fallback OFS si vide à ce niveau précis
        ans_at_level = excl.filter((pl.col("source") == "ANS") & (pl.col("source_level") == level))
        if not ans_at_level.is_empty():
            primary_at_level = ans_at_level
        else:
            primary_at_level = excl.filter(
                (pl.col("source") == "CIM-10") & (pl.col("source_level") == level)
            )
        if primary_at_level.is_empty():
            continue
        # Niveau code : un seul bloc agrégé. Niveaux hérités : un bloc
        # PAR ANCÊTRE (cf. `_par_ancetre`).
        groupes = (
            [(None, primary_at_level)] if level == "code" else _par_ancetre(primary_at_level, ctx)
        )
        for parent, du_parent in groupes:
            texts = _dedup_tolerant_preserve_order(
                [(t or "").rstrip() for t in du_parent["texte"].to_list() if t]
            )
            texts = [t for t in texts if t]
            if not texts:
                continue
            amorce = _amorce_for(level, parent)
            if level == "code":
                # Niveau code : texte agrégé sans tri spécifique (les
                # exclusions niveau code sont souvent des textes courts ;
                # tri alpha).
                texts.sort(key=lambda t: normalize_for_match(t) or "")
                parts.append(f"{amorce}\n\n" + "\n".join(f"- {t}" for t in texts))
            else:
                # Niveaux hérités : bloc multi-ligne ANS rendu tel quel,
                # joint par \n.
                parts.append(f"{amorce}\n\n" + "\n".join(texts))

    if not parts:
        return None
    return "## À ne pas décrire\n\n" + "\n\n".join(parts)


def _category_section_formulations(
    category_code: str,
    ctx: ExplorationContext,
    rng: random.Random,
    outils: PolitiqueFiches,
) -> str | None:
    """Formulations agrégées d'une fiche catégorie.

    Même chaîne que les feuilles — vagues, R1, R3, dédup, R2 — avec
    **deux différences** :

    - le plafond par famille vaut 20 et non 10. Les viviers ne sont pas
      comparables : une fiche feuille tire d'un seul code, une catégorie
      agrège toutes ses feuilles (3 007 formulations pour C79). L'écart
      est calibré, pas subi (balayage 5/10/15/20/30 dans le document de
      trace) ;
    - un plafond **global** s'applique ensuite, et chaque entrée porte la
      mention `(code)` de la feuille dont elle provient.

    La politique est résolue sur la catégorie elle-même : ses feuilles
    partagent son chapitre et ses blocs.
    """
    csv = _eager(ctx.flat)
    leaves = _category_leaf_codes(category_code, csv)
    if not leaves:
        return None
    sub = csv.filter(pl.col("code").is_in(leaves))
    if sub.is_empty():
        return None

    chapitre, blocs = outils.hierarchie_de(category_code)
    if chapitre is None and leaves:
        # La catégorie peut être absente de `merged` ; on se rabat sur
        # une de ses feuilles, qui partage sa plage.
        chapitre, blocs = outils.hierarchie_de(leaves[0])

    # Tri par (code, texte_norm) avant dédup : le plus petit code gagne,
    # comportement historique conservé.
    vivier = vivier_formulations(sub, chapitre, blocs, outils, tri_par_code=True)
    candidates = _compose_vagues(vivier, outils, outils.policy.plafond_famille_categories, rng)
    if not candidates:
        return None
    if len(candidates) > outils.policy.plafond_global_categories:
        candidates = rng.sample(candidates, outils.policy.plafond_global_categories)

    candidates.sort(key=lambda c: normalize_for_match(c.texte) or "")
    lines = ["## Formulations cliniques alternatives"]
    lines.extend(f"- {c.texte} ({c.code})" for c in candidates)
    return "\n".join(lines)


def build_category_card(
    category_code: str,
    ctx: ExplorationContext,
    rng: random.Random,
    outils: PolitiqueFiches | None = None,
    version: Version | None = None,
) -> str:
    """Construit la fiche markdown agrégée d'une catégorie 3-car.

    Args:
        category_code : code catégorie 3-car (ex. "A18", "M01", "R51").
        ctx : contexte d'exploration avec `with_external=True`.
        rng : utilisé pour l'échantillonnage déterministe des
            formulations cliniques quand le volume dépasse
            `CATEGORY_FORMULATIONS_MAX`.

    Returns:
        Markdown `<fiche_category code="X">\\n\\n# X — …\\n…\\n</fiche_category>\\n`.

    Sections produites :
        1. Titre + libellé
        2. Position dans la classification (chapter + block)
        3. Codes enfants directs (omise si catégorie = feuille)
        4. Périmètre clinique (héritages + niveau code agrégé)
        5. À ne pas décrire (héritages + niveau code agrégé)
        6. Formulations cliniques alternatives (agrégées, plafonnées
           à `CATEGORY_FORMULATIONS_MAX`)
    """
    sections = [
        _category_title(category_code, ctx),
        _section_hierarchy(category_code, ctx),
        _category_section_children(category_code, ctx),
        _category_section_perimeter(category_code, ctx),
        _sections_notes_attachees(category_code, ctx),
        _category_section_exclusions(category_code, ctx),
        _category_section_formulations(
            category_code, ctx, rng, outils or charge_politique(_eager(ctx.merged))
        ),
    ]
    body = "\n\n".join(s for s in sections if s)
    tampon = version.attributs() if version is not None else ""
    return f'<fiche_category code="{category_code}"{tampon}>\n\n{body}\n\n</fiche_category>\n'


# ----------------------------------------------------------------------
# Notes attachées à un nœud (catégorie, bloc, chapitre) — parquet
# ----------------------------------------------------------------------
# Les fiches de la bibliothèque des catégories lisent le PARQUET des
# notes (`notes_cim.parquet`), pas le CSV : une catégorie père interdit
# (F20, A15) ou un bloc n'ont pas de ligne au CSV, mais leurs notes
# rendues vivent sur leur fiche (verdict RF 2026-09-14).

_TITRES_NOTES = {
    "definition": "## Définition (CIM-10)",
    "description": "## Description clinique (OMS)",
    "notes": "## Notes de la CIM-10",
}


def _sections_notes_attachees(code: str, ctx: ExplorationContext) -> str | None:
    """Sections de notes d'un nœud, depuis `notes_cim.parquet`."""
    if ctx.notes_cim is None:
        return None
    notes = _eager(ctx.notes_cim).filter(
        (pl.col("code") == code) & (pl.col("destination") != "non_rendue")
    )
    if notes.is_empty():
        return None
    groupes: dict[str, list[str]] = {"definition": [], "description": [], "notes": []}
    vus: set[str] = set()
    for ligne in notes.sort("texte").iter_rows(named=True):
        texte = str(ligne["texte"])
        cle = normalize_for_match(texte) or ""
        if cle in vus:
            continue
        vus.add(cle)
        dest, classe = str(ligne["destination"]), str(ligne["classe_note"])
        if dest == _DEST_NOTE_DEFINITION or (
            dest not in (_DEST_NOTE_DESCRIPTION, _DEST_NOTE_NOTES) and classe == "definition"
        ):
            groupes["definition"].append(texte)
        elif dest == _DEST_NOTE_DESCRIPTION or classe == "description_clinique":
            groupes["description"].append(texte)
        else:
            groupes["notes"].append(texte)
    blocs: list[str] = []
    for nom in ("definition", "description"):
        if groupes[nom]:
            blocs.append(_TITRES_NOTES[nom] + "\n\n" + "\n\n".join(groupes[nom]))
    if groupes["notes"]:
        blocs.append("\n".join([_TITRES_NOTES["notes"], *[f"- {t}" for t in groupes["notes"]]]))
    return "\n\n".join(blocs) if blocs else None


def build_node_note_card(
    code: str, ctx: ExplorationContext, version: Version | None = None
) -> str | None:
    """Fiche d'un BLOC ou d'un CHAPITRE porteur de notes rendues.

    Nouvelles fiches de la bibliothèque des catégories (chantier notes,
    RF 2026-09-14) : un bloc dont une note est rendue (« fiche de bloc
    + héritage borné ») et un chapitre dont une note l'est (« fiche de
    chapitre, sans descente ») reçoivent une fiche minimale — titre,
    position, sections de notes. `None` si le nœud n'a aucune note
    rendue.
    """
    sections_notes = _sections_notes_attachees(code, ctx)
    if sections_notes is None:
        return None
    merged = _eager(ctx.merged)
    row = merged.filter(pl.col("code") == code)
    label = row.row(0, named=True)["label"] if not row.is_empty() else ""
    sections = [
        f"# {code} — {label}" if label else f"# {code}",
        _section_hierarchy(code, ctx),
        sections_notes,
    ]
    body = "\n\n".join(s for s in sections if s)
    tampon = version.attributs() if version is not None else ""
    return f'<fiche_node code="{code}"{tampon}>\n\n{body}\n\n</fiche_node>\n'


def _detect_category_sections(card: str) -> dict[str, bool]:
    """Détecte les sections principales d'une fiche catégorie."""
    return {
        key: bool(re.search(rf"^## {re.escape(title)}$", card, re.MULTILINE))
        for key, title in _CATEGORY_SECTION_TITLES.items()
    }


def build_categories_library(
    *,
    ctx: ExplorationContext | None = None,
    output_dir: Path = Path("outputs/cards_library_categories"),
    chapter_filter: str | None = None,
    limit: int | None = None,
    seed: int = DEFAULT_SEED,
    progress: bool = True,
    policy_path: Path | None = None,
    lexicons_dir: Path | None = None,
    version: Version | None = None,
) -> BuildSummary:
    """Génère la bibliothèque complète de fiches catégories 3-car.

    Itère sur les ~2 054 catégories 3-car de `merged` (type=category,
    len(code)=3), écrit `<chapter>/<code>.md` et produit `_index.csv`.
    """
    if ctx is None:
        ctx = load_exploration_context(with_external=True)
    merged = _eager(ctx.merged)

    cat_3car = merged.filter(
        (pl.col("type") == "category") & (pl.col("code").str.len_chars() == 3)
    ).with_columns(pl.col("path").str.split("/").list.get(0).alias("chapter"))
    if chapter_filter is not None:
        cat_3car = cat_3car.filter(pl.col("chapter") == chapter_filter)
    cat_3car = cat_3car.sort("code")
    if limit is not None:
        cat_3car = cat_3car.head(limit)

    output_dir.mkdir(parents=True, exist_ok=True)
    outils = charge_politique(merged, policy_path, lexicons_dir)
    version, avertissement_version = _version_de_build(ctx, version)
    index_rows: list[dict[str, object]] = []
    errors: list[tuple[str, str]] = []
    t0 = time.perf_counter()
    n_written = 0
    n_total = cat_3car.height

    for i, row in enumerate(cat_3car.iter_rows(named=True), 1):
        code = row["code"]
        chapter = row["chapter"]
        libelle = row["label"] or ""
        try:
            card = build_category_card(code, ctx, rng_pour_code(seed, code), outils, version)
            chap_dir = output_dir / chapter
            chap_dir.mkdir(parents=True, exist_ok=True)
            fname = f"{code}.md"
            (chap_dir / fname).write_text(card, encoding="utf-8")
            sections = _detect_category_sections(card)
            n_enfants = len(_category_direct_children(code, merged))
            statut = statut_mco_de(code, ctx)
            index_rows.append(
                {
                    "code": code,
                    "chapter": chapter,
                    "filepath": f"{chapter}/{fname}",
                    "libelle": libelle,
                    "n_enfants": n_enfants,
                    "type_mco": None if statut is None else statut[0],
                    "statut_mco": None if statut is None else statut[1].partition(":")[0],
                    "nb_chars": len(card),
                    **sections,
                }
            )
            n_written += 1
        except Exception as exc:
            errors.append((code, str(exc)))
            log.warning("Échec build_category_card(%s) : %s", code, exc)
            continue

        if progress and i % 500 == 0:
            log.info(
                "Progression catégories : %d / %d (%.1fs écoulées)",
                i,
                n_total,
                time.perf_counter() - t0,
            )

    # Fiches de BLOC et de CHAPITRE porteuses de notes rendues (chantier
    # notes OFS/ANS, RF 2026-09-14) : nouvelles fiches de cette
    # bibliothèque — un bloc dont une note est rendue, un chapitre dont
    # une note l'est (jamais de descente depuis un chapitre). Sur un
    # build partiel par chapitre, seuls les nœuds du chapitre filtré.
    if ctx.notes_cim is not None and limit is None:
        notes_noeuds = (
            _eager(ctx.notes_cim)
            .filter(
                pl.col("type_noeud").is_in(["bloc", "chapitre"])
                & (pl.col("destination") != "non_rendue")
            )
            .select("code", "type_noeud", "chapitre")
            .unique(subset=["code"])
            .sort("code")
        )
        for ligne_noeud in notes_noeuds.iter_rows(named=True):
            code = str(ligne_noeud["code"])
            chapter = (
                code if ligne_noeud["type_noeud"] == "chapitre" else str(ligne_noeud["chapitre"])
            )
            if not chapter:
                # Jamais d'écriture à la racine : une fiche sans chapitre
                # serait ensuite nettoyée comme résidu (cas U00-U49,
                # attrapé le 2026-09-23) — erreur bruyante, pas de fichier.
                errors.append((code, "chapitre vide au parquet des notes — fiche de nœud omise"))
                continue
            if chapter_filter is not None and chapter != chapter_filter:
                continue
            try:
                carte_noeud = build_node_note_card(code, ctx, version)
                if carte_noeud is None:
                    continue
                chap_dir = output_dir / chapter
                chap_dir.mkdir(parents=True, exist_ok=True)
                (chap_dir / f"{code}.md").write_text(carte_noeud, encoding="utf-8")
                statut = statut_mco_de(code, ctx)
                index_rows.append(
                    {
                        "code": code,
                        "chapter": chapter,
                        "filepath": f"{chapter}/{code}.md",
                        "libelle": _label_merged(_eager(ctx.merged), code),
                        "n_enfants": 0,
                        "type_mco": None if statut is None else statut[0],
                        "statut_mco": None if statut is None else statut[1].partition(":")[0],
                        "nb_chars": len(carte_noeud),
                        "has_perimetre": False,
                        "has_exclusions": False,
                        "has_formulations": False,
                    }
                )
                n_written += 1
            except Exception as exc:
                errors.append((code, str(exc)))
                log.warning("Échec build_node_note_card(%s) : %s", code, exc)

    index_path = output_dir / "index.csv"
    n_residus = 0
    if index_rows:
        ordered_cols = [
            "code",
            "chapter",
            "filepath",
            "libelle",
            "n_enfants",
            "has_perimetre",
            "has_exclusions",
            "has_formulations",
            "type_mco",
            "statut_mco",
            "nb_chars",
        ]
        index_path = _ecrit_index(
            output_dir,
            index_rows,
            ordered_cols,
            {"type_mco": pl.Int64, "statut_mco": pl.String},
            version,
        )
        _copie_contrat(output_dir)
        if limit is None and chapter_filter is None:
            n_residus = _nettoie_residus(output_dir, {str(r["filepath"]) for r in index_rows})

    elapsed = time.perf_counter() - t0
    return BuildSummary(
        n_codes_total=n_total,
        n_written=n_written,
        n_errors=len(errors),
        elapsed_seconds=elapsed,
        output_dir=output_dir,
        index_path=index_path,
        errors=tuple(errors),
        avertissements=(avertissement_version,) if avertissement_version else (),
        n_residus_nettoyes=n_residus,
        version=version.longue,
    )
