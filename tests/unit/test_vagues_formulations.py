"""Composition par vagues de la section Formulations — données synthétiques.

Chantier « synonymes vérifiés » (2026-12-04). Chaque test exerce LE cas
qu'il nomme (consigne n° 6) : la vague 2 n'est pas « absente », elle est
présente dans les données et doit reculer ; la dédup inter-vagues a un
vrai doublon à départager ; le flag LLM a une vraie ligne à filtrer.
"""

from __future__ import annotations

import random
from pathlib import Path

import polars as pl
import pytest

from recode_icd import cards
from recode_icd.accents import ConfigAccents, LexiqueAccents
from recode_icd.lexicons import Lexiques
from recode_icd.policy import PolicyError, load_policy

pytestmark = pytest.mark.unit

_BASE = """\
familles: [OFS, ANS, INDEX, APHP, ORPHANET, CEPIDC, LLM, VERIFIE]
familles_sources:
  "CIM-10": OFS
  "CIM-10 index": INDEX
  "CepiDc 2015": CEPIDC
  "SYN2026 mistral": LLM
prefixes_familles:
  "AP-HP": APHP
  "SYN2026": VERIFIE
familles_formulations: [VERIFIE, LLM, INDEX, APHP, CEPIDC]
familles_externes: [APHP, ORPHANET, CEPIDC, LLM, VERIFIE]
familles_llm: [LLM]
plafond_famille_feuilles: 3
plafond_famille_categories: 4
defaut: {sources_externes: true, generation_llm: true}
chapitres:
  XVIII: {sources_externes: true, generation_llm: false}
  XXI: {sources_externes: false, generation_llm: false}
normalisation_index: {active: false}
"""
_VAGUES = "vagues_formulations:\n  - [VERIFIE, LLM]\n  - [INDEX, APHP, CEPIDC]\n"


def _outils(
    tmp_path: Path, yaml: str = _BASE + _VAGUES, accents: LexiqueAccents | None = None
) -> cards.PolitiqueFiches:
    chemin = tmp_path / "chapter_policy.yaml"
    chemin.write_text(yaml, encoding="utf-8")
    return cards.PolitiqueFiches(
        policy=load_policy(chemin),
        lexiques=Lexiques(rections={}, casse=frozenset(), juxtaposition={}),
        hierarchie={},
        **({"accents": accents} if accents is not None else {}),
    )


def _sub(lignes: list[tuple[str, str]], code: str = "I10") -> pl.DataFrame:
    return pl.DataFrame(
        {
            "code": [code] * len(lignes),
            "source": [source for source, _ in lignes],
            "texte": [texte for _, texte in lignes],
        }
    )


def _compose(
    outils: cards.PolitiqueFiches, sub: pl.DataFrame, chapitre: str | None = None
) -> list[cards._Candidate]:
    vivier = cards.vivier_formulations(sub, chapitre, [], outils)
    return cards._compose_vagues(
        vivier, outils, outils.policy.plafond_famille_feuilles, random.Random(0)
    )


def test_vague_1_pleine_la_vague_2_n_est_pas_appelee(tmp_path: Path) -> None:
    outils = _outils(tmp_path)
    sub = _sub(
        [
            ("SYN2026 aac", "hta"),
            ("SYN2026 aac", "hypertension"),
            ("SYN2026 thesam", "tension elevee"),
            ("CIM-10 index", "Hypertension artérielle maligne"),
            ("CepiDc 2015", "poussée hypertensive"),
        ]
    )
    retenues = _compose(outils, sub)
    assert {c.famille for c in retenues} == {"VERIFIE"}, "la vague 2 recule"
    assert len(retenues) == 3


def test_vague_1_courte_la_vague_2_complete_jusqu_au_plafond(tmp_path: Path) -> None:
    outils = _outils(tmp_path)
    sub = _sub(
        [
            ("SYN2026 aac", "hta"),
            ("CIM-10 index", "Hypertension maligne"),
            ("CIM-10 index", "Hypertension bénigne"),
            ("CIM-10 index", "Hypertension essentielle"),
            ("CepiDc 2015", "poussée hypertensive"),
        ]
    )
    retenues = _compose(outils, sub)
    assert len(retenues) == 3, "complément JUSQU'AU plafond, pas au-delà"
    assert [c.texte for c in retenues if c.famille == "VERIFIE"] == ["hta"]
    assert sum(c.famille in {"INDEX", "CEPIDC"} for c in retenues) == 2


def test_vague_1_vide_la_fiche_reste_celle_de_la_vague_2(tmp_path: Path) -> None:
    outils = _outils(tmp_path)
    sub = _sub([("CIM-10 index", "Hypertension maligne"), ("CepiDc 2015", "hta sévère")])
    assert sorted(c.texte for c in _compose(outils, sub)) == ["Hypertension maligne", "hta sévère"]


def test_dedup_inter_vagues_la_vague_1_gagne_et_donne_sa_provenance(tmp_path: Path) -> None:
    """Identiques aux accents, à la casse et à la ponctuation près."""
    outils = _outils(tmp_path)
    sub = _sub(
        [
            ("CepiDc 2015", "Hypertension artérielle, sévère"),
            ("SYN2026 aac", "hypertension arterielle severe"),
            ("CIM-10 index", "Hypertension maligne"),
        ]
    )
    vague_1, vague_2 = cards.vivier_formulations(sub, None, [], outils)
    assert [(c.source, c.texte) for c in vague_1] == [
        ("SYN2026 aac", "hypertension arterielle severe")
    ]
    assert [c.texte for c in vague_2] == ["Hypertension maligne"], (
        "le doublon CepiDc ne compte qu'une fois — il a perdu contre la vague 1"
    )


def test_dans_la_vague_1_le_synonyme_releve_prime_sa_copie_generee(tmp_path: Path) -> None:
    outils = _outils(tmp_path)
    sub = _sub(
        [("SYN2026 mistral", "Poussée hypertensive"), ("SYN2026 cepidc", "poussée hypertensive")]
    )
    (vague_1, _) = cards.vivier_formulations(sub, None, [], outils)
    assert [c.source for c in vague_1] == ["SYN2026 cepidc"]


def test_flag_llm_filtre_mistral_et_laisse_passer_les_synonymes_releves(tmp_path: Path) -> None:
    """Chapitre XVIII : `generation_llm: false` s'applique enfin à une
    source réelle — mistral disparaît, aac et thesam passent."""
    outils = _outils(tmp_path)
    sub = _sub(
        [
            ("SYN2026 mistral", "céphalée en casque"),
            ("SYN2026 aac", "mal de tete"),
            ("SYN2026 thesam", "cephalee"),
        ],
        code="R51",
    )
    sources = {c.source for c in _compose(outils, sub, chapitre="XVIII")}
    assert sources == {"SYN2026 aac", "SYN2026 thesam"}
    # Hors chapitre XVIII, la même ligne mistral passe : c'est bien le flag.
    assert "SYN2026 mistral" in {c.source for c in _compose(outils, sub)}


def test_sources_externes_false_ecarte_toute_la_vague_1(tmp_path: Path) -> None:
    """Chapitre XXI : VERIFIE est une famille externe, seul l'Index reste."""
    outils = _outils(tmp_path)
    sub = _sub(
        [
            ("SYN2026 aac", "angioplastie coronarienne"),
            ("SYN2026 mistral", "stent coronaire"),
            ("CepiDc 2015", "porteur de stent"),
            ("CIM-10 index", "Présence d'un implant coronaire"),
        ],
        code="Z95.5",
    )
    assert [c.source for c in _compose(outils, sub, chapitre="XXI")] == ["CIM-10 index"]


def test_les_accents_sont_restitues_au_rendu_pas_dans_les_donnees(tmp_path: Path) -> None:
    accents = LexiqueAccents(
        formes={"stenose": "sténose"},
        config=ConfigAccents(sources=frozenset({"SYN2026 aac"})),
    )
    outils = _outils(tmp_path, accents=accents)
    sub = _sub([("SYN2026 aac", "stenose aortique"), ("SYN2026 mistral", "stenose serree")])
    rendus = {c.source: c.texte for c in _compose(outils, sub)}
    assert rendus["SYN2026 aac"] == "sténose aortique"
    assert rendus["SYN2026 mistral"] == "stenose serree", "source non déclarée : intouchée"
    assert sub["texte"].to_list() == ["stenose aortique", "stenose serree"], "données intactes"


def test_la_dedup_se_fait_sur_la_forme_restituee(tmp_path: Path) -> None:
    """La restitution crée des doublons, comme R3 : elle vient avant la dédup."""
    accents = LexiqueAccents(
        formes={"stenose": "sténose"},
        config=ConfigAccents(sources=frozenset({"SYN2026 aac"})),
    )
    outils = _outils(tmp_path, accents=accents)
    sub = _sub([("SYN2026 aac", "stenose"), ("CepiDc 2015", "Sténose")])
    vague_1, vague_2 = cards.vivier_formulations(sub, None, [], outils)
    assert [c.texte for c in vague_1] == ["sténose"] and vague_2 == []


def test_sans_vagues_declarees_une_vague_unique_dans_l_ordre_historique(tmp_path: Path) -> None:
    """Politique antérieure au chantier : comportement d'avant, plafond
    par famille sans complément — Index 3 + CepiDc 3."""
    outils = _outils(tmp_path, yaml=_BASE)
    assert outils.policy.vagues == (("INDEX", "APHP", "CEPIDC", "LLM", "VERIFIE"),)
    sub = _sub(
        [("CIM-10 index", f"Index {i}") for i in range(5)]
        + [("CepiDc 2015", f"cepidc {i}") for i in range(5)]
    )
    retenues = _compose(outils, sub)
    assert [c.famille for c in retenues] == ["INDEX"] * 3 + ["CEPIDC"] * 3


def test_composition_deterministe(tmp_path: Path) -> None:
    outils = _outils(tmp_path)
    sub = _sub([("SYN2026 aac", f"synonyme {i}") for i in range(9)])
    assert _compose(outils, sub) == _compose(outils, sub)


@pytest.mark.parametrize(
    ("vagues", "motif"),
    [
        ("vagues_formulations:\n  - [VERIFIE, LLM]\n  - [INDEX, APHP]\n", "absentes des vagues"),
        (
            "vagues_formulations:\n  - [VERIFIE, LLM, INDEX]\n  - [INDEX, APHP, CEPIDC]\n",
            "répétée",
        ),
        (
            "vagues_formulations:\n  - [VERIFIE, LLM, ORPHANET]\n  - [INDEX, APHP, CEPIDC]\n",
            "étrangères",
        ),
    ],
)
def test_une_famille_oubliee_repetee_ou_etrangere_est_refusee(
    tmp_path: Path, vagues: str, motif: str
) -> None:
    """Une famille oubliée ne serait plus jamais rendue — en silence."""
    chemin = tmp_path / "chapter_policy.yaml"
    chemin.write_text(_BASE + vagues, encoding="utf-8")
    with pytest.raises(PolicyError, match=motif):
        load_policy(chemin)


def test_categorie_complement_jusqu_au_plafond_des_categories(tmp_path: Path) -> None:
    outils = _outils(tmp_path)
    sub = pl.DataFrame(
        {
            "code": ["I10.0", "I10.1"] + ["I10.0"] * 6,
            "source": ["SYN2026 aac", "SYN2026 thesam"] + ["CIM-10 index"] * 6,
            "texte": ["hta", "hypertension"] + [f"Index {i}" for i in range(6)],
        }
    )
    vivier = cards.vivier_formulations(sub, None, [], outils, tri_par_code=True)
    retenues = cards._compose_vagues(
        vivier, outils, outils.policy.plafond_famille_categories, random.Random(0)
    )
    assert len(retenues) == 4
    assert sum(c.famille == "VERIFIE" for c in retenues) == 2


def test_le_plafond_borne_la_fiche_entiere_des_la_vague_1(tmp_path: Path) -> None:
    """Verdict RF 2026-12-04 : 10 / 20 au TOTAL de la fiche, plus par
    famille — deux familles pleines en vague 1 ne dépassent pas le plafond."""
    outils = _outils(tmp_path)
    plafond = outils.policy.plafond_famille_feuilles
    sub = _sub(
        [("SYN2026 aac", f"releve {i}") for i in range(5)]
        + [("SYN2026 mistral", f"genere {i}") for i in range(5)]
        + [("CepiDc 2015", f"cepidc {i}") for i in range(5)]
    )
    retenues = _compose(outils, sub)
    assert len(retenues) == plafond
    assert {c.famille for c in retenues} <= {"VERIFIE", "LLM"}, "la vague 2 n'est pas appelée"
