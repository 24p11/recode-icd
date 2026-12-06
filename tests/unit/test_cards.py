"""Tests pytest minimaux pour `recode_icd.cards`.

- Smoke : `build_card` s'exécute sans erreur sur 1-2 codes
- Régression : sortie A18.1 contient des éléments attendus (titre,
  sections, contenu spécifique)

La garantie de non-régression principale reste la comparaison
byte-à-byte sur les 7 fiches témoins (cf workflow chantier).
"""

from __future__ import annotations

import random
import re

import polars as pl
import pytest

from recode_icd import policy as policy_module
from recode_icd.cards import (
    DEFAULT_SEED,
    BuildSummary,
    build_card,
    build_cards_library,
)
from recode_icd.utils.loaders_dev import ExplorationContext, load_exploration_context
from recode_icd.version import Version

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def ctx() -> ExplorationContext:
    """Contexte avec sources externes (requis pour Formulations)."""
    c = load_exploration_context(with_external=True)
    if c.flat is None or c.merged is None or c.ans is None or c.ofs_codes is None:
        pytest.skip("Artefacts pipeline absents.")
    return c


# ----------------------------------------------------------------------
# Smoke tests
# ----------------------------------------------------------------------


def test_build_card_smoke_a18_1(ctx: ExplorationContext) -> None:
    """build_card produit un markdown non vide pour A18.1."""
    rng = random.Random(DEFAULT_SEED)
    card = build_card("A18.1", ctx, rng)
    # Règle d'évolution d'interface (guide d'usage) : l'enveloppe peut
    # gagner des attributs — on la lit PAR ATTRIBUT, jamais par chaîne
    # exacte.
    enveloppe = re.match(r'<fiche_code((?:\s+[\w-]+="[^"]*")*)>\n', card)
    assert enveloppe is not None
    assert dict(re.findall(r'([\w-]+)="([^"]*)"', enveloppe.group(1)))["code"] == "A18.1"
    assert card.endswith("</fiche_code>\n")
    assert len(card) > 500


def test_build_card_smoke_u07_1_post_2006(ctx: ExplorationContext) -> None:
    """U07.1 est un code post-2006 absent du CSV → utilise le fallback ANS.
    Doit produire une fiche valide sans erreur."""
    rng = random.Random(DEFAULT_SEED)
    card = build_card("U07.1", ctx, rng)
    assert "U07.1" in card
    assert "COVID" in card or "vapotage" in card or "Syndrome respiratoire" in card


def test_build_card_deterministic_same_seed(ctx: ExplorationContext) -> None:
    """Deux appels avec le même seed produisent des sorties identiques."""
    card1 = build_card("A18.1", ctx, random.Random(DEFAULT_SEED))
    card2 = build_card("A18.1", ctx, random.Random(DEFAULT_SEED))
    assert card1 == card2


# ----------------------------------------------------------------------
# Régression légère — A18.1
# ----------------------------------------------------------------------


def test_build_card_a18_1_has_expected_sections(ctx: ExplorationContext) -> None:
    """A18.1 doit avoir : titre + Position + Périmètre + À ne pas décrire
    + Formulations. Pas de Localisations anatomiques (pas type=D)."""
    rng = random.Random(DEFAULT_SEED)
    card = build_card("A18.1", ctx, rng)
    assert "# A18.1 — Tuberculose de l'appareil génito-urinaire" in card
    assert "## Position dans la classification" in card
    assert "## Périmètre clinique du code" in card
    assert "## À ne pas décrire" in card
    assert "## Formulations cliniques alternatives" in card
    assert "## Localisations anatomiques" not in card


def test_build_card_a18_1_has_heritage_inclusions(ctx: ExplorationContext) -> None:
    """A18.1 doit montrer les inclusions héritées du chapitre I et du
    bloc A15-A19 (chantier 2026-06-06 sur Périmètre étendu)."""
    rng = random.Random(DEFAULT_SEED)
    card = build_card("A18.1", ctx, rng)
    assert "Inclusions héritées du chapitre I :" in card
    assert "Inclusions héritées du bloc A15-A19 :" in card
    assert "Au niveau du code :" in card


def test_build_card_a18_1_exclusions_in_general_to_specific_order(
    ctx: ExplorationContext,
) -> None:
    """À ne pas décrire : ordre chapter > block > … (chantier 2026-06-06)."""
    rng = random.Random(DEFAULT_SEED)
    card = build_card("A18.1", ctx, rng)
    pos_chap = card.find("(hérité du chapitre I)")
    pos_bloc = card.find("(hérité du bloc A15-A19)")
    assert pos_chap > 0
    assert pos_bloc > pos_chap, "chapitre doit venir avant bloc"


def test_build_card_m01_08_has_localisations_section(ctx: ExplorationContext) -> None:
    """M01.08 (type=D chap XIII) doit avoir la section Localisations
    anatomiques (chantier 2026-06-06)."""
    rng = random.Random(DEFAULT_SEED)
    card = build_card("M01.08", ctx, rng)
    assert "## Localisations anatomiques" in card
    # Composantes attendues de la 5e position "autres"
    for loc in ("tronc", "cou", "crâne", "côtes", "tête", "colonne vertébrale"):
        assert loc in card.lower()


# ----------------------------------------------------------------------
# build_cards_library — smoke avec limit
# ----------------------------------------------------------------------


def test_build_cards_library_with_limit(ctx: ExplorationContext, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """build_cards_library produit N fiches + _index.csv quand limit=N."""
    summary = build_cards_library(
        ctx=ctx,
        output_dir=tmp_path / "lib",
        limit=5,
        progress=False,
    )
    assert isinstance(summary, BuildSummary)
    assert summary.n_codes_total == 5
    assert summary.n_written == 5
    assert summary.n_errors == 0
    assert summary.index_path.is_file()
    # 5 fiches .md doivent exister sous des sous-dossiers chapter/ —
    # CONTRAT.md, posé à la racine par le build, n'est pas une fiche.
    md_files = [f for f in (tmp_path / "lib").rglob("*.md") if f.name != "CONTRAT.md"]
    assert len(md_files) == 5
    assert (tmp_path / "lib" / "CONTRAT.md").is_file()


def test_build_cards_library_chapter_filter(ctx: ExplorationContext, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """build_cards_library filtre par chapitre romain."""
    summary = build_cards_library(
        ctx=ctx,
        output_dir=tmp_path / "lib",
        chapter_filter="XXII",
        progress=False,
    )
    # Chapitre XXII : 33 codes en juin 2026 ; depuis D3/D4, les codables
    # sans ligne (U07.2..9, U08.9, U09.9, U12.9, résistances U82/U83+x)
    # s'ajoutent et les non-codables sortent du profil `generation`.
    assert 20 <= summary.n_written <= 70
    # Toutes les fiches doivent être sous tmp_path/lib/XXII/.
    chap_dir = tmp_path / "lib" / "XXII"
    assert chap_dir.is_dir()
    md_in_xxii = list(chap_dir.glob("*.md"))
    assert len(md_in_xxii) == summary.n_written


def test_build_cards_library_index_csv_schema(ctx: ExplorationContext, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """L'index canonique contient les colonnes attendues (contrat v1)."""
    import polars as pl

    summary = build_cards_library(
        ctx=ctx,
        output_dir=tmp_path / "lib",
        limit=3,
        progress=False,
    )
    index = pl.read_csv(summary.index_path)
    expected = {
        "code",
        "chapter",
        "fichier",
        "format_version",
        "version",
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
    }
    assert set(index.columns) == expected
    assert index.height == 3


# ----------------------------------------------------------------------
# _detect_sections
# ----------------------------------------------------------------------


def test_detect_sections_via_build_card(ctx: ExplorationContext) -> None:
    """Le rendu A18.1 doit déclencher les regex de détection de sections."""
    from recode_icd.cards import _detect_sections

    rng = random.Random(DEFAULT_SEED)
    card = build_card("A18.1", ctx, rng)
    sections = _detect_sections(card)
    assert sections["has_perimetre"] is True
    assert sections["has_exclusions"] is True
    assert sections["has_formulations"] is True
    assert sections["has_localisations"] is False  # A18.1 pas type=D
    # A18.1 n'est visé que par ANT-01 (chapitre I), non rendue depuis
    # l'arbitrage n° 10 (rendu_fiche=non) : pas de section Consignes.
    assert sections["has_consignes"] is False


def test_detect_sections_consignes_millesime_variable() -> None:
    """Le titre de la section Consignes porte le millésime lu dans la
    table — la détection doit accepter n'importe quel millésime."""
    from recode_icd.cards import _detect_sections

    for millesime in ("2026-provisoire", "2027"):
        card = f"## Consignes de codage (guide méthodologique {millesime})\n\n- [X] y"
        assert _detect_sections(card)["has_consignes"] is True
    assert _detect_sections("## Consignes de codage\n")["has_consignes"] is False


def test_rang_romain_ordre_de_la_classification() -> None:
    """Le rapport par chapitre se trie par valeur romaine, pas par le
    nested set ANS (qui ordonne alphabétiquement : IX entre IV et V)."""
    from recode_icd.cards import _rang_romain

    chapitres = [
        "I",
        "II",
        "III",
        "IV",
        "V",
        "VI",
        "VII",
        "VIII",
        "IX",
        "X",
        "XI",
        "XII",
        "XIII",
        "XIV",
        "XV",
        "XVI",
        "XVII",
        "XVIII",
        "XIX",
        "XX",
        "XXI",
        "XXII",
    ]
    assert sorted(chapitres, key=_rang_romain) == chapitres
    assert _rang_romain("hors-classification") > _rang_romain("XXII")


# ----------------------------------------------------------------------
# Statut MCO (kit ATIH) — chantier couverture ATIH, D1
# ----------------------------------------------------------------------


def test_la_fiche_porte_son_statut_mco_sous_le_titre(ctx: ExplorationContext) -> None:
    """Filtre de génération : la ligne suit immédiatement le titre.

    Témoins : un code codable sans restriction, un père interdit (`W00`,
    catégorie du chapitre XX), un code supprimé (`M07.20`, SU09) et un
    code inconnu du kit (`M16.00`, localisation du chapitre XIII).
    """
    if ctx.atih is None:
        pytest.skip("atih_codes.parquet absent (`recode-icd build atih`).")
    attendus = {
        "A18.1": "Statut MCO (kit ATIH 2025) : codable en MCO, pas de restriction.",
        "W00": "Statut MCO (kit ATIH 2025) : non codable en MCO (catégorie non vide ou code père interdit).",
        "M07.20": "Statut MCO (kit ATIH 2025) : supprimé du kit ATIH (SU09).",
        "M16.00": "Statut MCO (kit ATIH 2025) : inconnu du kit ATIH.",
    }
    for code, ligne in attendus.items():
        card = build_card(code, ctx, random.Random(DEFAULT_SEED))
        lignes = card.splitlines()
        titre = next(i for i, ligne_ in enumerate(lignes) if ligne_.startswith("# "))
        # Un tronc de composition (W00, D5) ouvre sur son marquage : le
        # statut vient juste après ; sinon le statut suit le titre.
        decalage = 4 if lignes[titre + 2].startswith("**Tronc de composition") else 2
        assert lignes[titre + decalage] == ligne, (code, lignes[titre : titre + 5])


def test_lindex_porte_type_et_statut_mco(ctx: ExplorationContext, tmp_path) -> None:  # type: ignore[no-untyped-def]
    if ctx.atih is None:
        pytest.skip("atih_codes.parquet absent (`recode-icd build atih`).")
    import polars as pl

    summary = build_cards_library(ctx=ctx, output_dir=tmp_path / "lib", limit=3, progress=False)
    index = pl.read_csv(summary.index_path)
    assert {"type_mco", "statut_mco"} <= set(index.columns)
    assert index["statut_mco"].null_count() == 0
    assert set(index["statut_mco"].to_list()) <= {
        "codable",
        "interdit_dp_dr",
        "cause_externe",
        "interdit_dp",
        "pere_interdit",
        "supprime",
        "inconnu_atih",
    }


# ----------------------------------------------------------------------
# Profils de bibliothèque (chantier couverture ATIH, D4)
# ----------------------------------------------------------------------


def test_le_profil_generation_exclut_les_non_codables(ctx: ExplorationContext, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Chapitre XXII (codes U) : `controle` construit tout, `generation`
    écarte ce qui n'est pas codable — et l'index de chaque bibliothèque
    en témoigne, autoportant."""
    if ctx.atih is None:
        pytest.skip("atih_codes.parquet absent (`recode-icd build atih`).")
    import polars as pl

    controle = build_cards_library(
        ctx=ctx,
        output_dir=tmp_path / "controle",
        chapter_filter="XXII",
        progress=False,
        profil="controle",
    )
    generation = build_cards_library(
        ctx=ctx, output_dir=tmp_path / "generation", chapter_filter="XXII", progress=False
    )
    idx_controle = pl.read_csv(controle.index_path)
    idx_generation = pl.read_csv(generation.index_path)
    non_codables = {"pere_interdit", "supprime", "inconnu_atih"}
    assert generation.profil == "generation" and controle.n_exclus_non_codables == 0
    assert idx_generation.filter(pl.col("statut_mco").is_in(non_codables)).is_empty()
    assert idx_controle.height >= idx_generation.height
    assert generation.n_exclus_non_codables > 0, "le CSV porte des non-codables avant D4"


def test_profil_generation_sans_kit_joint_echoue_bruyamment() -> None:
    """Sans statut MCO dans merged, filtrer « les codables » serait un mensonge."""
    import polars as pl

    from recode_icd.cards import codes_codables

    with pytest.raises(ValueError, match="statut MCO"):
        codes_codables(pl.DataFrame({"code": ["A00"]}))
    with pytest.raises(ValueError, match="statut MCO"):
        codes_codables(
            pl.DataFrame(
                {"code": ["A00"], "codable_mco": [None]},
                schema_overrides={"codable_mco": pl.Boolean},
            )
        )


# ----------------------------------------------------------------------
# Chapitre XX par composition — troncs (D5)
# ----------------------------------------------------------------------


def test_la_fiche_de_tronc_ouvre_sur_son_marquage(ctx: ExplorationContext) -> None:
    """Garde-fou 2 : le marquage est la première ligne sous le titre, avant
    le statut et tout contenu ; la section de composition suit la position."""
    if ctx.composition_troncs is None:
        pytest.skip("Tables de composition absentes (`recode-icd build atih`).")
    card = build_card("W00", ctx, random.Random(DEFAULT_SEED))
    lignes = card.splitlines()
    titre = next(i for i, ligne_ in enumerate(lignes) if ligne_.startswith("# "))
    assert lignes[titre + 2].startswith("**Tronc de composition (chapitre XX) — non codable seul")
    assert lignes[titre + 4].startswith("Statut MCO (kit ATIH 2025) : non codable")
    assert "## Composition MCO (kit ATIH 2025)" in card
    assert "### 4e caractère — lieu (obligatoire)" in card
    assert "### 5e caractère — activité (facultatif)" in card
    assert "- `0` : domicile" in card


def test_un_tronc_codable_a_la_section_sans_le_marquage(ctx: ExplorationContext) -> None:
    if ctx.composition_troncs is None:
        pytest.skip("Tables de composition absentes.")
    card = build_card("V01.0", ctx, random.Random(DEFAULT_SEED))
    assert "Tronc de composition" not in card
    assert "## Composition MCO (kit ATIH 2025)" in card
    assert "### 5e caractère — activité (facultatif)" in card


def test_le_profil_generation_admet_les_troncs_par_exception(
    ctx: ExplorationContext, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    """`W00` (type 3) est construit en génération avec la classe
    `tronc_composition` ; sans l'exception, il en sort."""
    if ctx.composition_troncs is None or ctx.atih is None:
        pytest.skip("Tables absentes.")
    import polars as pl

    avec = build_cards_library(
        ctx=ctx, output_dir=tmp_path / "gen", chapter_filter="XX", progress=False
    )
    index = pl.read_csv(avec.index_path)
    w00 = index.filter(pl.col("code") == "W00")
    assert w00.height == 1 and w00["classe_generation"][0] == "tronc_composition"
    assert w00["statut_mco"][0] == "pere_interdit"
    assert index.filter(pl.col("classe_generation") == "tronc_composition").height >= 200

    sans_exception = tmp_path / "policy.yaml"
    sans_exception.write_text(
        policy_module.DEFAULT_POLICY_PATH.read_text(encoding="utf-8").replace(
            "    exceptions: [tronc_composition]\n", ""
        ),
        encoding="utf-8",
    )
    sans = build_cards_library(
        ctx=ctx,
        output_dir=tmp_path / "gen_sans",
        chapter_filter="XX",
        progress=False,
        policy_path=sans_exception,
    )
    index_sans = pl.read_csv(sans.index_path)
    assert index_sans.filter(pl.col("code") == "W00").is_empty()


# ----------------------------------------------------------------------
# Tampon de version (chantier contrôle des fiches, 2026-12-06)
# ----------------------------------------------------------------------

_TAMPON = Version("2026-12-04", "88e944a", "atih-2025")


def test_tampon_en_attributs_d_enveloppe_hash_seul(ctx: ExplorationContext) -> None:
    """`version` = le hash SEUL : jamais de date, jamais en ligne de contenu."""
    card = build_card("A18.1", ctx, random.Random(DEFAULT_SEED), version=_TAMPON)
    premiere, _, reste = card.partition("\n")
    assert premiere == '<fiche_code code="A18.1" version="88e944a" kit="atih-2025">'
    assert not re.search(r"\d{4}-\d{2}-\d{2}", premiere)
    assert "88e944a" not in reste and "2026-12-04" not in card
    sans = build_card("A18.1", ctx, random.Random(DEFAULT_SEED))
    assert reste == sans.partition("\n")[2]  # le tampon ne change RIEN d'autre


def test_exclusions_une_amorce_par_ancetre(ctx: ExplorationContext) -> None:
    """E83.50 hérite de E83 ET de E83.5 : deux amorces, chacune ses lignes.

    Défaut relevé par `controle-fiches` le 2026-12-06 : les deux ancêtres
    de niveau « catégorie » étaient fondus sous l'amorce du premier.
    """
    card = build_card("E83.50", ctx, random.Random(DEFAULT_SEED))
    e83 = "Affections relevant d'autres codes (hérité de la catégorie E83) :"
    e835 = "Affections relevant d'autres codes (hérité de la catégorie E83.5) :"
    assert e83 in card and e835 in card and card.index(e83) < card.index(e835)
    sous_e83 = card[card.index(e83) : card.index(e835)]
    sous_e835 = card[card.index(e835) :]
    assert "maladies de la glande parathyroïde" in sous_e83
    assert "chondrocalcinose" not in sous_e83 and "chondrocalcinose" in sous_e835


def test_perimetre_une_amorce_par_ancetre(ctx: ExplorationContext) -> None:
    """E11.00 hérite de E11 ET de E11.0 : deux amorces, chacune ses lignes.

    Même défaut que les exclusions (chantier amorces, 2026-12-06) : le
    coma de E11.0 était annoncé « hérité de la catégorie E11 ».
    """
    card = build_card("E11.00", ctx, random.Random(DEFAULT_SEED))
    e11 = "Inclusions héritées de la catégorie E11 :"
    e110 = "Inclusions héritées de la catégorie E11.0 :"
    assert e11 in card and e110 in card and card.index(e11) < card.index(e110)
    sous_e11 = card[card.index(e11) : card.index(e110)]
    sous_e110 = card[card.index(e110) : card.index("## ", card.index(e110))]
    assert "type II" in sous_e11 and "Coma" not in sous_e11
    assert "Coma" in sous_e110 and "type II" not in sous_e110


# ----------------------------------------------------------------------
# Repli ANS au niveau du code — absorption ligne à ligne (2026-12-06)
# ----------------------------------------------------------------------


def _niveau_code(lignes: list[tuple[str, str, str]]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "type": [t for t, _, _ in lignes],
            "source": [s for _, s, _ in lignes],
            "texte": [x for _, _, x in lignes],
            "source_level": ["code"] * len(lignes),
        }
    )


def test_repli_ans_bloc_entier_ou_rien() -> None:
    """Écarté si toutes ses lignes sont déjà rendues, rendu ENTIER sinon."""
    from recode_icd.cards import _perimeter_code_level_block

    sub = _niveau_code(
        [
            ("synonyme", "ANS", "Syndrome des antiphospholipides"),
            # tout est dit par le synonyme : écarté (cas D68.6)
            ("inclusion", "ANS", "Syndrome des antiphospholipides\n"),
            # une ligne nouvelle : rendu entier, la ligne redite comprise
            (
                "inclusion",
                "ANS",
                "Présence d'anticoagulant lupique\nSyndrome des antiphospholipides",
            ),
            # dit par la section Localisations (chapitre XIII) : écarté
            ("inclusion", "ANS", "péroné\ntibia"),
        ]
    )
    bloc = _perimeter_code_level_block(sub, ["## Localisations anatomiques\n- péroné\n- tibia"])
    assert bloc == (
        "Au niveau du code :\n"
        "- Présence d'anticoagulant lupique\nSyndrome des antiphospholipides\n"
        "- Syndrome des antiphospholipides"
    )


def test_repli_ans_ofs_prime() -> None:
    """Dès qu'OFS apporte une ligne au niveau du code, ANS ne s'ajoute pas."""
    from recode_icd.cards import _perimeter_code_level_block

    sub = _niveau_code(
        [("synonyme", "CIM-10", "épuisement"), ("inclusion", "ANS", "Asthénie\nLéthargie")]
    )
    assert _perimeter_code_level_block(sub) == "Au niveau du code :\n- épuisement"


def test_repli_ans_temoins_reels(ctx: ExplorationContext) -> None:
    """F10.00 retrouve l'inclusion de F10.0 ; D68.6 et le chapitre XIII ne bougent pas."""
    f10 = build_card("F10.00", ctx, random.Random(DEFAULT_SEED))
    assert "Intoxication pathologique" in f10 and "« Mauvais voyages » (drogues)" in f10
    d686 = build_card("D68.6", ctx, random.Random(DEFAULT_SEED))
    assert d686.count("Syndrome des antiphospholipides") == 1
    m0026 = build_card("M00.26", ctx, random.Random(DEFAULT_SEED))
    assert "## Localisations anatomiques" in m0026 and m0026.count("- péroné") == 1
    perimetre = m0026.partition("## Périmètre clinique du code")[2].split("\n## ")[0]
    assert "péroné" not in perimetre
