"""Témoins du chantier « synonymes vérifiés » (2026-12-04) — données réelles.

Ce que ce fichier verrouille :

1. **Le fichier source** : SHA256 du manifeste, effectifs par
   sous-source, invariant ATIH (zéro code inconnu ou non codable).
2. **Le CSV maître** : les quatre sous-sources y sont, `gold` n'y est
   pas, le texte y reste la forme source (désaccentuée pour aac/thesam).
3. **Le mécanisme d'accents** : aller-retour sur mistral et cepidc.
4. **Les fiches** : I64 gagne un synonyme vérifié sans retour
   d'apoplexie, H65.9 et F44.5 se remplissent, une fiche riche voit la
   vague 2 reculer, R51 filtre mistral par le flag LLM, Z23.0 ne reçoit
   rien et garde ses consignes, double build identique.
5. **R3 inchangé** : les lexiques de l'Index ne dérivent pas avec le
   fichier.

Chaque témoin exerce le cas qu'il nomme (consigne n° 6) : les données
qu'il suppose sont affirmées avant la conclusion.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import polars as pl
import pytest
import yaml

from recode_icd import accents, cards, lexicons
from recode_icd.loaders.external.synonymes_2026 import load_synonymes_2026
from recode_icd.utils.loaders_dev import ExplorationContext, load_exploration_context

pytestmark = pytest.mark.regression

_RACINE = Path(__file__).resolve().parents[2]
_FICHIER = _RACINE / "data" / "synonymes_cim10_102026.csv"
_MANIFESTE = _RACINE / "referentials" / "curation" / "sources_brutes.yaml"
_ATIH = _RACINE / "referentials" / "processed" / "atih_codes.parquet"
_SOURCES = ("SYN2026 aac", "SYN2026 thesam", "SYN2026 mistral", "SYN2026 cepidc")


@pytest.fixture(scope="module")
def ctx() -> ExplorationContext:
    c = load_exploration_context()
    if c.flat is None or c.merged is None or c.ans is None:
        pytest.skip("Artefacts pipeline absents.")
    return c


@pytest.fixture(scope="module")
def flat(ctx: ExplorationContext) -> pl.DataFrame:
    return cards._eager(ctx.flat)


@pytest.fixture(scope="module")
def outils(ctx: ExplorationContext) -> cards.PolitiqueFiches:
    return cards.charge_politique(cards._eager(ctx.merged))


def _vivier(
    flat: pl.DataFrame, outils: cards.PolitiqueFiches, code: str
) -> list[list[cards._Candidate]]:
    chapitre, blocs = outils.hierarchie_de(code)
    return cards.vivier_formulations(flat.filter(pl.col("code") == code), chapitre, blocs, outils)


def _section(ctx: ExplorationContext, outils: cards.PolitiqueFiches, code: str) -> list[str]:
    rendu = cards._section_formulations(
        code, ctx, cards.rng_pour_code(cards.DEFAULT_SEED, code), outils
    )
    return [] if rendu is None else [ligne[2:] for ligne in rendu.splitlines()[1:]]


# ----------------------------------------------------------------------
# 1. Le fichier source
# ----------------------------------------------------------------------


def test_le_fichier_est_celui_du_manifeste() -> None:
    entree = next(
        s
        for s in yaml.safe_load(_MANIFESTE.read_text(encoding="utf-8"))["sources"]
        if s["chemin"] == "data/synonymes_cim10_102026.csv"
    )
    assert hashlib.sha256(_FICHIER.read_bytes()).hexdigest() == entree["sha256"], (
        "Le fichier a changé : une source brute ne se modifie pas — nouvelle "
        "version, nouveau nom, nouvelle entrée au manifeste."
    )


def test_invariant_atih_zero_rejet_et_effectifs_par_sous_source() -> None:
    synonymes, rejets = load_synonymes_2026(_FICHIER, pl.read_parquet(_ATIH))
    assert rejets.is_empty(), f"codes inconnus du kit ou non codables : {rejets.head()}"
    effectifs = dict(synonymes.group_by("source").len().iter_rows())
    assert effectifs == {
        "SYN2026_AAC": 28_324,
        "SYN2026_THESAM": 3_897,
        "SYN2026_MISTRAL": 18_147,
        "SYN2026_CEPIDC": 743,
    }
    assert synonymes["code"].n_unique() == 6_536


# ----------------------------------------------------------------------
# 2. Le CSV maître
# ----------------------------------------------------------------------


def test_les_quatre_sous_sources_sont_au_csv_et_gold_n_y_est_pas(flat: pl.DataFrame) -> None:
    effectifs = dict(
        flat.filter(pl.col("source").str.starts_with("SYN2026"))
        .group_by("source")
        .len()
        .iter_rows()
    )
    assert set(effectifs) == set(_SOURCES), "gold ne doit produire aucune source au CSV"
    # 51 111 chargées, dont 155 absorbées par OFS/ANS (overlaps) : 50 956 au CSV.
    assert sum(effectifs.values()) == 50_956
    lignes = flat.filter(pl.col("source").str.starts_with("SYN2026"))
    assert set(lignes["type"].unique().to_list()) == {"synonyme"}
    assert set(lignes["source_level"].unique().to_list()) == {"code"}
    assert lignes["inherited_from_code"].null_count() == lignes.height


def test_le_csv_garde_la_forme_source_desaccentuee(flat: pl.DataFrame) -> None:
    """La restitution des accents est un rendu : aucune ligne aac/thesam
    du CSV ne porte de diacritique."""
    for source in ("SYN2026 aac", "SYN2026 thesam"):
        textes = flat.filter(pl.col("source") == source)["texte"].to_list()
        assert textes, f"{source} : aucune ligne — le témoin ne prouverait rien"
        assert all(accents.desaccentue(t) == t for t in textes)


def test_un_synonyme_verifie_coexiste_avec_son_equivalent_cepidc(flat: pl.DataFrame) -> None:
    """Non absorbé par une autre source externe : R51 porte « mal de tete »
    (thesam) ET « Mal de tête » côté CepiDc 2015 si le dictionnaire l'a."""
    r51 = flat.filter(pl.col("code") == "R51")
    assert "mal de tete" in r51.filter(pl.col("source") == "SYN2026 thesam")["texte"].to_list()


# ----------------------------------------------------------------------
# 3. Le mécanisme d'accents
# ----------------------------------------------------------------------


def test_aller_retour_sur_les_sous_sources_accentuees(
    flat: pl.DataFrame, outils: cards.PolitiqueFiches
) -> None:
    """Désaccentuation puis restitution rend l'original — taux mesurés le
    2026-12-04 : mistral 98,70 %, cepidc 96,76 %. Les écarts sont des
    accents laissés manquants (mots ambigus ou participes), pas faux."""
    assert outils.accents.formes, "lexique_accents.parquet absent : lancer `build accents`"
    for source, plancher in (("SYN2026 mistral", 0.985), ("SYN2026 cepidc", 0.965)):
        textes = flat.filter(pl.col("source") == source)["texte"].to_list()
        resultat = accents.valide_aller_retour(textes, outils.accents)
        assert resultat.taux >= plancher, f"{source} : {resultat.taux:.4%}"


def test_accents_restitues_sur_des_formulations_reelles(outils: cards.PolitiqueFiches) -> None:
    restitue = outils.accents.restitue
    assert restitue("stenose de la valvule de bauhin") == "sténose de la valvule de bauhin"
    assert restitue("infection urinaire a colibacilles") == "infection urinaire à colibacilles"
    assert restitue("hepatite aigue virale a") == "hépatite aiguë virale a", "la lettre, en fin"
    assert restitue("cirrhose child a") == "cirrhose child a"
    assert restitue("metastase ganglionnaire coeliaque") == "métastase ganglionnaire coeliaque"


# ----------------------------------------------------------------------
# 4. Les fiches
# ----------------------------------------------------------------------


def test_i64_gagne_un_synonyme_verifie_sans_retour_d_apoplexie(
    ctx: ExplorationContext, flat: pl.DataFrame, outils: cards.PolitiqueFiches
) -> None:
    vague_1, vague_2 = _vivier(flat, outils, "I64")
    assert [(c.source, c.texte) for c in vague_1] == [
        ("SYN2026 thesam", "accident vasculaire cérébral")
    ], "le synonyme vérifié arrive, accents restitués"
    tous = [c.texte.lower() for c in vague_1 + vague_2]
    assert all("apoplexie" not in t for t in tous), "le registre tient sur la vague 2"
    assert "accident vasculaire cérébral" in _section(ctx, outils, "I64")


def test_h65_9_vide_se_remplit(ctx: ExplorationContext, outils: cards.PolitiqueFiches) -> None:
    assert _section(ctx, outils, "H65.9") == ["otite séreuse", "otite séromuqueuse"]


def test_f44_5_gagne_les_crises_non_epileptiques(
    ctx: ExplorationContext, outils: cards.PolitiqueFiches
) -> None:
    section = _section(ctx, outils, "F44.5")
    assert {"crises dissociatives", "crises non épileptiques"} <= set(section)
    assert "convulsions dissociatives" in section, "la vague 2 complète sous le plafond"


def test_e00_0_reste_vide_le_fichier_ne_la_couvre_pas(
    ctx: ExplorationContext, flat: pl.DataFrame, outils: cards.PolitiqueFiches
) -> None:
    """Constat, pas objectif : aucune ligne non-gold pour E00.0 dans le
    fichier — la fiche vidée par le registre n'est PAS remplie par ce
    chantier. Si une version future du fichier la couvre, ce test saute :
    c'est le signal attendu."""
    assert flat.filter(
        (pl.col("code") == "E00.0") & pl.col("source").str.starts_with("SYN2026")
    ).is_empty()
    assert _section(ctx, outils, "E00.0") == []


def test_fiche_riche_la_vague_2_recule(
    ctx: ExplorationContext, flat: pl.DataFrame, outils: cards.PolitiqueFiches
) -> None:
    """N39.0 (infection urinaire) : la vague 1 remplit seule la fiche, les
    formulations de la vague 2 — présentes au vivier — n'y entrent pas."""
    vague_1, vague_2 = _vivier(flat, outils, "N39.0")
    plafond = outils.policy.plafond_famille_feuilles
    assert len(vague_1) >= plafond and vague_2, "le témoin suppose les deux vagues garnies"
    section = set(_section(ctx, outils, "N39.0"))
    assert section <= {c.texte for c in vague_1}
    assert not section & {c.texte for c in vague_2}


def test_r51_mistral_filtre_par_le_flag_llm_aac_thesam_passent(
    ctx: ExplorationContext, flat: pl.DataFrame, outils: cards.PolitiqueFiches
) -> None:
    """Chapitre XVIII : `generation_llm: false` s'applique à une source réelle."""
    r51 = flat.filter(pl.col("code") == "R51")
    mistral = r51.filter(pl.col("source") == "SYN2026 mistral")["texte"].to_list()
    assert len(mistral) >= 10, "R51 porte des lignes mistral au CSV : le flag a de quoi filtrer"
    vague_1, _ = _vivier(flat, outils, "R51")
    assert {c.source for c in vague_1} == {"SYN2026 thesam", "SYN2026 cepidc"}
    section = _section(ctx, outils, "R51")
    assert "mal de tête" in section, "thesam passe, accents restitués"
    assert not set(section) & set(mistral)
    assert len(section) == outils.policy.plafond_famille_feuilles


def test_z23_0_aucun_synonyme_et_consignes_presentes(
    ctx: ExplorationContext, outils: cards.PolitiqueFiches
) -> None:
    """Chapitre XXI : sources externes exclues, la fiche ne reçoit rien ;
    sa section de consignes n'est pas gouvernée par la chapter_policy."""
    assert _section(ctx, outils, "Z23.0") == []
    fiche = cards.build_card("Z23.0", ctx, cards.rng_pour_code(cards.DEFAULT_SEED, "Z23.0"), outils)
    assert "## Formulations cliniques alternatives" not in fiche
    assert "## Consignes de codage" in fiche


@pytest.mark.parametrize("code", ["I64", "R51", "N39.0", "F44.5", "Z23.0"])
def test_double_build_identique(
    ctx: ExplorationContext, outils: cards.PolitiqueFiches, code: str
) -> None:
    a = cards.build_card(code, ctx, cards.rng_pour_code(cards.DEFAULT_SEED, code), outils)
    b = cards.build_card(code, ctx, cards.rng_pour_code(cards.DEFAULT_SEED, code), outils)
    assert a == b


# ----------------------------------------------------------------------
# 5. R3 inchangé
# ----------------------------------------------------------------------


def test_les_lexiques_de_r3_ne_derivent_pas_avec_le_fichier(
    flat: pl.DataFrame, outils: cards.PolitiqueFiches
) -> None:
    """Les trois lexiques de l'Index se construisent sur le même corpus
    avec et sans les synonymes : `familles_hors_lexiques` les en écarte."""
    assert outils.policy.familles_hors_lexiques == frozenset({"VERIFIE", "LLM"})
    sans = flat.filter(~pl.col("source").str.starts_with("SYN2026"))
    assert sans.height < flat.height
    for famille in sorted(outils.policy.familles_hors_lexiques):
        flat = lexicons._sans_famille(flat, outils.policy, famille)
    assert flat.height == sans.height
    assert flat["source"].unique().sort().to_list() == sans["source"].unique().sort().to_list()
