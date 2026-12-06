"""Le contrôle des fiches se contrôle — bibliothèque synthétique, écarts injectés.

Leçon des défauts symétriques : un contrôle n'est prouvé que sur un cas
qui l'exerce (consigne n° 6). Chaque contrôle a donc DEUX témoins : la
bibliothèque saine ne lève rien, l'écart injecté est DÉTECTÉ.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from recode_icd import cards, controle_fiches
from recode_icd.accents import ConfigAccents, LexiqueAccents
from recode_icd.controle_fiches import arbitrages, lecture, provenance, rapport
from recode_icd.lexicons import Lexiques
from recode_icd.policy import load_policy
from recode_icd.version import Version

pytestmark = pytest.mark.unit

VERSION = Version("2026-12-06", "abc1234", "atih-2025", False, "2026-12-06T10:00:00+01:00")

_POLITIQUE = """\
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
plafond_famille_feuilles: 10
plafond_famille_categories: 20
defaut: {sources_externes: true, generation_llm: true}
chapitres:
  XVIII: {sources_externes: true, generation_llm: false}
  XXI: {sources_externes: false, generation_llm: false}
normalisation_index: {active: true}
vagues_formulations:
  - [VERIFIE, LLM]
  - [INDEX, APHP, CEPIDC]
"""

_STATUT = "Statut MCO (kit ATIH 2025) : codable en MCO, pas de restriction."
_ENTETES = [
    "code",
    "chapter",
    "fichier",
    "has_perimetre",
    "has_localisations",
    "has_exclusions",
    "has_consignes",
    "has_formulations",
    "has_definition",
    "has_description_clinique",
    "has_notes_cim",
    "nb_chars",
    "format_version",
    "version",
]

_EXCLUSIONS_E835 = """\
## À ne pas décrire

Affections relevant d'autres codes (hérité de la catégorie E83) :

carence en vitamine D (E55.-)

Affections relevant d'autres codes (hérité de la catégorie E83.5) :

chondrocalcinose (M11.1-M11.2)"""


_PERIMETRE_E835 = """\
## Périmètre clinique du code

Inclusions héritées de la catégorie E83 :
- trouble du métabolisme des minéraux

Inclusions héritées de la catégorie E83.5 :
- Hypercalcémie hypocalciurique familiale"""


#: R50.9 : repli ANS au niveau du code. Le synonyme « fatigue chronique »
#: absorbe l'inclusion atomique homonyme ; le bloc « Asthénie / fatigue
#: chronique », partiellement nouveau, est rendu ENTIER.
_PERIMETRE_R509 = """\
## Périmètre clinique du code

Au niveau du code :
- Asthénie
fatigue chronique
- fatigue chronique"""


def _fiche(
    code: str,
    *,
    statut: str | None = _STATUT,
    perimetre: str = "",
    exclusions: str = "",
    consignes: str = "",
    formulations: tuple[str, ...] = (),
    tampon: str = ' version="abc1234" kit="atih-2025"',
) -> str:
    blocs = [f"# {code} — libellé"]
    if statut:
        blocs.append(statut)
    if perimetre:
        blocs.append(perimetre)
    if exclusions:
        blocs.append(exclusions)
    if consignes:
        blocs.append(consignes)
    if formulations:
        blocs.append(
            "## Formulations cliniques alternatives\n" + "\n".join(f"- {f}" for f in formulations)
        )
    return f'<fiche_code code="{code}"{tampon}>\n\n' + "\n\n".join(blocs) + "\n\n</fiche_code>\n"


#: La bibliothèque saine — chaque fiche exerce un contrôle.
_SAINES: dict[str, tuple[str, str]] = {
    # volet A : trois étages (exact, accents, Index normalisé) + vague 2
    "I10": (
        "IX",
        _fiche(
            "I10",
            formulations=("HTA", "poussée fébrile", "hypertension", "tension élevée"),
            consignes="## Consignes de codage (guide méthodologique 2026)\n\n- [HTA-01] Coder I10.",
        ),
    ),
    # volet B3 : exclusions et inclusions de deux ancêtres de même niveau
    "E83.50": ("IV", _fiche("E83.50", perimetre=_PERIMETRE_E835, exclusions=_EXCLUSIONS_E835)),
    # R1 : chapitre XXI, sources externes exclues — l'Index reste admis
    "Z00.0": ("XXI", _fiche("Z00.0", formulations=("bilan de santé",))),
    # R1 : chapitre XVIII, génération LLM interdite
    "R50.9": ("XVIII", _fiche("R50.9", perimetre=_PERIMETRE_R509)),
}


def _ecrit_bibliotheque(dossier: Path, fiches: dict[str, tuple[str, str]]) -> None:
    lignes = []
    for code, (chapitre, texte) in fiches.items():
        (dossier / chapitre).mkdir(parents=True, exist_ok=True)
        (dossier / chapitre / f"{code}.md").write_text(texte, encoding="utf-8")
        sections = {
            cle: str("## " + titre.replace("\\", "").split(" (guide")[0] in texte).lower()
            for cle, titre in lecture.TITRES_FEUILLE.items()
        }
        lignes.append(
            {
                "code": code,
                "chapter": chapitre,
                "fichier": f"{chapitre}/{code}.md",
                **sections,
                "nb_chars": str(len(texte)),
                "format_version": "1",
                "version": VERSION.longue,
            }
        )
    pl.DataFrame(lignes, schema=dict.fromkeys(_ENTETES, pl.String)).write_csv(dossier / "index.csv")


@pytest.fixture
def outils(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> cards.PolitiqueFiches:
    chemin = tmp_path / "chapter_policy.yaml"
    chemin.write_text(_POLITIQUE, encoding="utf-8")
    # R3 simulée : « Tête, complément » → « tête » (le vrai normalisateur
    # a ses témoins ; ici on vérifie que l'étage 2 lui ATTRIBUE la forme).
    monkeypatch.setattr(
        provenance.normalize_index,
        "forme_normalisee",
        lambda texte, lexiques, config: texte.split(",")[0].lower(),
    )
    return cards.PolitiqueFiches(
        policy=load_policy(chemin),
        lexiques=Lexiques(rections={}, casse=frozenset(), juxtaposition={}),
        hierarchie={
            "I10": ("IX", []),
            "E83.50": ("IV", []),
            "Z00.0": ("XXI", []),
            "R50.9": ("XVIII", []),
        },
        accents=LexiqueAccents(
            formes={"febrile": "fébrile", "poussee": "poussée"},
            config=ConfigAccents(sources=frozenset({"SYN2026 aac"})),
        ),
    )


def _donnees() -> dict[str, Any]:
    flat = pl.DataFrame(
        {
            "code": ["I10", "I10", "I10", "I10", "I10", "Z00.0", "Z00.0", "R50.9"] + ["R50.9"] * 3,
            "type": ["synonyme"] * 9 + ["inclusion"] * 2,
            "source_level": ["code"] * 11,
            "source": [
                "SYN2026 thesam",
                "SYN2026 aac",
                "CIM-10 index",
                "CepiDc 2015",
                "SYN2026 mistral",
                "CIM-10 index",
                "SYN2026 aac",
                "SYN2026 mistral",
                "ANS",
                "ANS",
                "ANS",
            ],
            "texte": [
                "HTA",
                "poussee febrile",
                "Hypertension, artérielle",
                "tension élevée",
                "HTA",
                "Bilan de santé, général",
                "check-up",
                "fatigue",
                "fatigue chronique",
                "Fatigue chronique",
                "Asthénie\nfatigue chronique",
            ],
        }
    )
    merged = pl.DataFrame(
        {
            "code": ["IV", "E83", "E83.5", "E83.50", "IX", "I10", "XXI", "Z00.0", "XVIII", "R50.9"],
            "path": [
                "IV",
                "IV/E83",
                "IV/E83/E83.5",
                "IV/E83/E83.5/E83.50",
                "IX",
                "IX/I10",
                "XXI",
                "XXI/Z00.0",
                "XVIII",
                "XVIII/R50.9",
            ],
            "type": ["chapter", "category", "category", "category", "chapter", "category"]
            + ["chapter", "category"] * 2,
            "inclusions": [
                [],
                ["trouble du métabolisme des minéraux"],
                ["Hypercalcémie hypocalciurique familiale"],
                *[[]] * 7,
            ],
            "inclusions_per_source": [[], ["OFS"], ["OWL_ANS"], *[[]] * 7],
            "exclusions": [
                [],
                ["carence en vitamine D (E55.-)", "carence vitaminique"],
                ["chondrocalcinose (M11.1-M11.2)"],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
            ],
            "exclusions_per_source": [
                [],
                ["OWL_ANS", "OFS"],
                ["OWL_ANS"],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
            ],
        }
    )
    atih = pl.DataFrame(
        {
            "code": ["I10", "E83.50", "Z00.0", "R50.9"],
            "statut_mco": ["codable"] * 4,
            "supprime": [False] * 4,
            "supprime_millesime": [None] * 4,
            "millesime": ["2025"] * 4,
        },
        schema_overrides={"supprime_millesime": pl.String},
    )
    recs = pl.DataFrame({"rec_id": ["HTA-01", "HTA-02"], "rendu_fiche": ["oui", "non"]})
    rec_codes = pl.DataFrame(
        {
            "code": ["I10", "I10", "I10"],
            "rec_id": ["HTA-01", "HTA-02", "HTA-03"],
            "role": ["DP", "DP", "contexte"],
            "centralite": ["sujet", "sujet", "sujet"],
        }
    )
    return {"flat": flat, "merged": merged, "atih": atih, "recs": recs, "rec_codes": rec_codes}


def _controle(
    tmp_path: Path,
    outils: cards.PolitiqueFiches,
    fiches: dict[str, tuple[str, str]] | None = None,
    *,
    version: Version = VERSION,
    arbitrages_yaml: str | None = None,
    **donnees: Any,
) -> controle_fiches.Resultat:
    dossier = tmp_path / "bib"
    _ecrit_bibliotheque(dossier, fiches or _SAINES)
    chemin_arbitrages = tmp_path / "arbitrages.yaml"
    if arbitrages_yaml is not None:
        chemin_arbitrages.write_text(arbitrages_yaml, encoding="utf-8")
    return controle_fiches.execute(
        version=version,
        racine=tmp_path,
        outils=outils,
        bibliotheques={"generation": "bib"},
        arbitrages_path=chemin_arbitrages,
        **{**_donnees(), **donnees},
    )


def _avec(code: str, **modifs: Any) -> dict[str, tuple[str, str]]:
    """La bibliothèque saine, la fiche `code` réécrite avec `modifs`."""
    base: dict[str, dict[str, Any]] = {
        "I10": {
            "formulations": ("HTA", "poussée fébrile", "hypertension", "tension élevée"),
            "consignes": "## Consignes de codage (guide méthodologique 2026)\n\n- [HTA-01] Coder I10.",
        },
        "E83.50": {"perimetre": _PERIMETRE_E835, "exclusions": _EXCLUSIONS_E835},
        "Z00.0": {"formulations": ("bilan de santé",)},
        "R50.9": {"perimetre": _PERIMETRE_R509},
    }
    fiches = dict(_SAINES)
    fiches[code] = (_SAINES[code][0], _fiche(code, **{**base[code], **modifs}))
    return fiches


def _identites(resultat: controle_fiches.Resultat, controle: str) -> list[str]:
    return [e["identite"] for e in resultat.ecarts if e["controle"] == controle]


# ----------------------------------------------------------------------
# La bibliothèque saine
# ----------------------------------------------------------------------


def test_bibliotheque_saine_verte(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    resultat = _controle(tmp_path, outils)
    assert resultat.ecarts == []
    assert resultat.vert and all(resultat.synthese["invariants"].values())


def test_trois_etages_et_priorite_de_vague(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    resultat = _controle(tmp_path, outils)
    par_forme = {p["formulation"]: p for p in resultat.provenance if p["code"] == "I10"}
    # « HTA » existe en relevé (thesam) ET en généré (mistral) : le relevé
    # prime, l'autre ligne est comptée.
    assert par_forme["HTA"]["famille"] == "SYN2026:thesam"
    assert par_forme["HTA"]["vague"] == "1-relevés" and par_forme["HTA"]["etage"] == "1-exacte"
    assert par_forme["HTA"]["n_autres_lignes"] == 1
    assert par_forme["poussée fébrile"]["etage"] == "3-accents"
    assert par_forme["poussée fébrile"]["texte_source"] == "poussee febrile"
    assert par_forme["hypertension"]["etage"] == "2-index-normalisee"
    assert par_forme["hypertension"]["famille"] == "INDEX"
    assert par_forme["tension élevée"]["famille"] == "CEPIDC_2015"
    assert par_forme["tension élevée"]["vague"] == "2-historique"


def test_une_cause_par_fiche_sans_rendu(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    resultat = _controle(tmp_path, outils)
    causes = {c["code"]: c for c in resultat.causes}
    assert set(causes) == {"Z00.0", "R50.9"}  # I10 rend ses vérifiés
    assert causes["Z00.0"]["cause"] == provenance.CAUSE_R1_EXTERNES
    assert causes["Z00.0"]["a_section_formulations"] is True
    assert causes["R50.9"]["cause"] == provenance.CAUSE_R1_LLM


# ----------------------------------------------------------------------
# Volet A — écarts injectés
# ----------------------------------------------------------------------


def test_origine_inconnue_detectee(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    fiches = _avec("I10", formulations=("HTA", "formulation venue de nulle part"))
    resultat = _controle(tmp_path, outils, fiches)
    assert _identites(resultat, "provenance") == [
        "provenance|generation|I10|origine_inconnue|formulation venue de nulle part"
    ]
    assert not resultat.synthese["invariants"]["zero_formulation_d_origine_inconnue"]
    assert not resultat.vert


def test_origine_non_admise_par_r1_detectee(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    """« check-up » n'existe qu'en SYN2026 sur un code du chapitre XXI."""
    resultat = _controle(tmp_path, outils, _avec("Z00.0", formulations=("check-up",)))
    assert _identites(resultat, "provenance") == [
        "provenance|generation|Z00.0|origine_non_admise:R1|check-up"
    ]
    assert not resultat.synthese["invariants"]["zero_formulation_d_origine_non_admise"]


# ----------------------------------------------------------------------
# Volet B — écarts injectés
# ----------------------------------------------------------------------


def test_consigne_manquante_detectee(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    resultat = _controle(tmp_path, outils, _avec("I10", consignes=""))
    identites = _identites(resultat, "consignes")
    assert identites == ["consignes|generation|I10|manquante|HTA-01"]
    # … et l'index, qui annonce encore la section ? Non : il est écrit
    # depuis la fiche. Seule la consigne manque.
    assert _identites(resultat, "index") == []


@pytest.mark.parametrize(
    ("rec_id", "detail"),
    [
        ("HTA-02", "rendu_fiche=non"),
        ("HTA-03", "rôle contexte"),
        ("XXX-99", "inconnu"),
    ],
)
def test_consigne_en_trop_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches, rec_id: str, detail: str
) -> None:
    consignes = (
        "## Consignes de codage (guide méthodologique 2026)\n\n"
        f"- [HTA-01] Coder I10.\n- [{rec_id}] {detail}."
    )
    resultat = _controle(tmp_path, outils, _avec("I10", consignes=consignes))
    assert _identites(resultat, "consignes") == [f"consignes|generation|I10|en_trop|{rec_id}"]


def test_consigne_exemple_en_bloc_cite_reconnue(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    donnees = _donnees()
    rec_codes = pl.concat(
        [
            donnees["rec_codes"],
            pl.DataFrame(
                {"code": ["I10"], "rec_id": ["HTA-04"], "role": ["regi"], "centralite": ["exemple"]}
            ),
        ]
    )
    recs = pl.concat(
        [donnees["recs"], pl.DataFrame({"rec_id": ["HTA-04"], "rendu_fiche": ["oui"]})]
    )
    consignes = (
        "## Consignes de codage (guide méthodologique 2026)\n\n- [HTA-01] Coder I10.\n\n"
        "> À titre d'exemple dans le guide :\n>\n> - [HTA-04] Exemple."
    )
    resultat = _controle(
        tmp_path, outils, _avec("I10", consignes=consignes), rec_codes=rec_codes, recs=recs
    )
    assert _identites(resultat, "consignes") == []


def test_statut_divergent_et_absent_detectes(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    faux = "Statut MCO (kit ATIH 2025) : codable en MCO, interdit en DP."
    resultat = _controle(tmp_path, outils, _avec("I10", statut=faux))
    assert _identites(resultat, "statut_mco") == ["statut_mco|generation|I10|divergente|libelle"]
    resultat = _controle(tmp_path, outils, _avec("I10", statut=None))
    assert _identites(resultat, "statut_mco") == ["statut_mco|generation|I10|absente|ligne"]


def test_exclusion_sous_le_mauvais_ancetre_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """Le défaut réel du 2026-12-06 : E83.5 rendu sous l'amorce de E83."""
    fusionnees = (
        "## À ne pas décrire\n\n"
        "Affections relevant d'autres codes (hérité de la catégorie E83) :\n\n"
        "carence en vitamine D (E55.-)\nchondrocalcinose (M11.1-M11.2)"
    )
    resultat = _controle(tmp_path, outils, _avec("E83.50", exclusions=fusionnees))
    assert _identites(resultat, "exclusions") == [
        "exclusions|generation|E83.50|en_trop|E83:chondrocalcinose (M11.1-M11.2)"
    ]


def test_exclusion_d_ancetre_manquante_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    amputees = _EXCLUSIONS_E835.split(
        "\n\nAffections relevant d'autres codes (hérité de la catégorie E83.5)"
    )[0]
    resultat = _controle(tmp_path, outils, _avec("E83.50", exclusions=amputees))
    assert _identites(resultat, "exclusions") == [
        "exclusions|generation|E83.50|manquante|E83.5:chondrocalcinose (M11.1-M11.2)"
    ]


def test_exclusion_ofs_non_rendue_quand_ans_existe(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """ANS primaire : « carence vitaminique » (OFS) n'est pas attendue — ni tolérée."""
    avec_ofs = _EXCLUSIONS_E835.replace(
        "carence en vitamine D (E55.-)", "carence en vitamine D (E55.-)\ncarence vitaminique"
    )
    resultat = _controle(tmp_path, outils, _avec("E83.50", exclusions=avec_ofs))
    assert _identites(resultat, "exclusions") == [
        "exclusions|generation|E83.50|en_trop|E83:carence vitaminique"
    ]


def test_index_menteur_detecte(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    dossier = tmp_path / "bib"
    _ecrit_bibliotheque(dossier, _SAINES)
    index = pl.read_csv(dossier / "index.csv", infer_schema_length=0)
    index = index.with_columns(
        pl.when(pl.col("code") == "R50.9")
        .then(pl.lit("true"))
        .otherwise(pl.col("has_formulations"))
        .alias("has_formulations"),
        pl.when(pl.col("code") == "I10")
        .then(pl.lit("1"))
        .otherwise(pl.col("nb_chars"))
        .alias("nb_chars"),
    )
    index.write_csv(dossier / "index.csv")
    bib = lecture.lit_bibliotheque("generation", dossier)
    identites = {e["identite"] for e in controle_fiches.completude.controle_index(bib)}
    assert identites == {
        "index|generation|R50.9|divergente|has_formulations",
        "index|generation|I10|divergente|nb_chars",
    }


def test_la_liste_des_fiches_est_l_index_jamais_le_disque(tmp_path: Path) -> None:
    """Leçon des 1 709 fiches périmées : un résidu sur disque n'est pas lu."""
    dossier = tmp_path / "bib"
    _ecrit_bibliotheque(dossier, _SAINES)
    (dossier / "IX" / "I99.9.md").write_text(_fiche("I99.9"), encoding="utf-8")  # résidu
    (dossier / "XVIII" / "R50.9.md").unlink()  # à l'index, absente du disque
    bib = lecture.lit_bibliotheque("generation", dossier)
    assert "I99.9" not in bib.fiches and bib.absentes == ("XVIII/R50.9.md",)
    identites = [e["identite"] for e in controle_fiches.completude.controle_index(bib)]
    assert identites == ["index|generation|XVIII/R50.9.md|absente|fichier"]


# ----------------------------------------------------------------------
# Tampon de version
# ----------------------------------------------------------------------


def test_date_dans_l_attribut_version_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    fiches = _avec("R50.9", tampon=' version="2026-12-06.abc1234" kit="atih-2025"')
    resultat = _controle(tmp_path, outils, fiches)
    assert "tampon|generation|R50.9|divergente|date" in _identites(resultat, "tampon")


def test_bibliotheque_perimee_detectee(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    """Fiches bâties sur d'anciens intrants : le contrôle le dit, fiche par fiche."""
    courante = Version("2026-12-07", "fedcba9", "atih-2025", False, "2026-12-07T10:00:00+01:00")
    resultat = _controle(tmp_path, outils, version=courante)
    identites = _identites(resultat, "tampon")
    assert "tampon|generation|*|divergente|index" in identites
    assert "tampon|generation|I10|divergente|version" in identites
    assert not resultat.vert


def test_fiche_sans_tampon_detectee(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    resultat = _controle(tmp_path, outils, _avec("R50.9", tampon=""))
    assert _identites(resultat, "tampon") == ["tampon|generation|R50.9|absente|version"]


def test_arbre_sale_jamais_vert(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    sale = Version("2026-12-06", "abc1234", "atih-2025", True, "2026-12-06T10:00:00+01:00")
    fiches = {
        code: (ch, texte.replace('version="abc1234"', 'version="abc1234+dirty"'))
        for code, (ch, texte) in _SAINES.items()
    }
    dossier = tmp_path / "bib"
    _ecrit_bibliotheque(dossier, fiches)
    index = pl.read_csv(dossier / "index.csv", infer_schema_length=0)
    index.with_columns(pl.lit(sale.longue).alias("version")).write_csv(dossier / "index.csv")
    resultat = controle_fiches.execute(
        version=sale,
        racine=tmp_path,
        outils=outils,
        bibliotheques={"generation": "bib"},
        arbitrages_path=tmp_path / "absent.yaml",
        **_donnees(),
    )
    assert resultat.ecarts == [] and not resultat.vert


# ----------------------------------------------------------------------
# Arbitrages
# ----------------------------------------------------------------------

_ECART = "consignes|generation|I10|manquante|HTA-01"


def test_ecart_arbitre_par_identite_rend_le_rapport_vert(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    registre = (
        f'arbitrages:\n  - identite: "{_ECART}"\n    raison: consigne retirée du rendu\n'
        "    decide_par: RF\n    date: 2026-12-06\n"
    )
    resultat = _controle(tmp_path, outils, _avec("I10", consignes=""), arbitrages_yaml=registre)
    assert [e["arbitre"] for e in resultat.ecarts] == ["RF 2026-12-06 — consigne retirée du rendu"]
    assert resultat.synthese["ecarts"]["consignes/manquante"] == {"total": 1, "arbitres": 1}
    assert resultat.vert


def test_classe_arbitree_exige_un_compte_juste(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """Une classe ne doit jamais avaler un écart que personne n'a vu."""

    def _registre(n: int) -> str:
        return (
            'arbitrages:\n  - motif: "consignes|generation|*"\n'
            f"    n_attendu: {n}\n    raison: r\n    decide_par: RF\n    date: 2026-12-06\n"
        )

    fiches = _avec("I10", consignes="")
    assert _controle(tmp_path, outils, fiches, arbitrages_yaml=_registre(1)).vert
    faux = _controle(tmp_path, outils, fiches, arbitrages_yaml=_registre(2))
    assert not faux.vert and faux.ecarts[0]["arbitre"] == ""
    assert any("n'arbitre rien" in a for a in faux.synthese["avertissements"])


@pytest.mark.parametrize("champ", ["raison", "decide_par", "date"])
def test_arbitrage_sans_verdict_refuse(tmp_path: Path, champ: str) -> None:
    entree = {"identite": _ECART, "raison": "r", "decide_par": "RF", "date": "2026-12-06"}
    del entree[champ]
    chemin = tmp_path / "a.yaml"
    chemin.write_text(json.dumps({"arbitrages": [entree]}), encoding="utf-8")
    with pytest.raises(arbitrages.ArbitrageInvalideError, match=champ):
        arbitrages.load_arbitrages(chemin)


def test_arbitrage_de_classe_sans_compte_refuse(tmp_path: Path) -> None:
    chemin = tmp_path / "a.yaml"
    entree = {"motif": "consignes|*", "raison": "r", "decide_par": "RF", "date": "2026-12-06"}
    chemin.write_text(json.dumps({"arbitrages": [entree]}), encoding="utf-8")
    with pytest.raises(arbitrages.ArbitrageInvalideError, match="n_attendu"):
        arbitrages.load_arbitrages(chemin)


# ----------------------------------------------------------------------
# Rapport versionné et delta
# ----------------------------------------------------------------------


def test_rapport_ecrit_deterministe_et_delta(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    reports = tmp_path / "reports"
    premier = _controle(tmp_path, outils, _avec("I10", consignes=""))
    fichiers = controle_fiches.ecrit(premier, reports)
    md = reports / "controle_fiches_2026-12-06.abc1234.md"
    assert md in fichiers and md.with_suffix(".json").is_file()
    octets = {f.name: f.read_bytes() for f in fichiers}
    controle_fiches.ecrit(_controle(tmp_path, outils, _avec("I10", consignes="")), reports)
    assert {f.name: f.read_bytes() for f in fichiers} == octets  # aucun horodatage de build
    assert "ROUGE" in md.read_text(encoding="utf-8")
    assert "Premier rapport" in md.read_text(encoding="utf-8")

    # Version suivante, écart corrigé : le delta le montre.
    suivante = Version("2026-12-07", "fedcba9", "atih-2025", False, "2026-12-07T10:00:00+01:00")
    fiches = {
        code: (ch, texte.replace("abc1234", "fedcba9")) for code, (ch, texte) in _SAINES.items()
    }
    dossier = tmp_path / "bib"
    _ecrit_bibliotheque(dossier, fiches)
    index = pl.read_csv(dossier / "index.csv", infer_schema_length=0)
    index.with_columns(pl.lit(suivante.longue).alias("version")).write_csv(dossier / "index.csv")
    second = controle_fiches.execute(
        version=suivante,
        racine=tmp_path,
        outils=outils,
        bibliotheques={"generation": "bib"},
        arbitrages_path=tmp_path / "absent.yaml",
        reports_dir=reports,
        **_donnees(),
    )
    assert second.vert and second.precedent is not None
    assert second.precedent["version"] == "2026-12-06.abc1234"
    mouvements = dict(
        (cle, (a, b)) for cle, a, b in rapport.delta(second.precedent, second.synthese)
    )
    assert mouvements["ecarts_non_arbitres"] == (1, 0)
    assert mouvements["ecarts.consignes/manquante.total"] == (1, 0)
    controle_fiches.ecrit(second, reports)
    texte = (reports / "controle_fiches_2026-12-07.fedcba9.md").read_text(encoding="utf-8")
    assert "VERT" in texte and "Version précédente : **2026-12-06.abc1234**" in texte


# ----------------------------------------------------------------------
# Périmètre clinique et fiches catégories (chantier amorces, 2026-12-06)
# ----------------------------------------------------------------------


def test_inclusion_sous_le_mauvais_ancetre_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """Le même défaut d'amorce, côté Périmètre : E83.5 rendu sous E83."""
    fusionne = (
        "## Périmètre clinique du code\n\n"
        "Inclusions héritées de la catégorie E83 :\n"
        "- trouble du métabolisme des minéraux\n"
        "- Hypercalcémie hypocalciurique familiale"
    )
    resultat = _controle(tmp_path, outils, _avec("E83.50", perimetre=fusionne))
    assert _identites(resultat, "perimetre") == [
        "perimetre|generation|E83.50|en_trop|E83:- Hypercalcémie hypocalciurique familiale"
    ]


def test_inclusion_d_ancetre_manquante_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    ampute = _PERIMETRE_E835.split("\n\nInclusions héritées de la catégorie E83.5")[0]
    resultat = _controle(tmp_path, outils, _avec("E83.50", perimetre=ampute))
    assert _identites(resultat, "perimetre") == [
        "perimetre|generation|E83.50|manquante|E83.5:Hypercalcémie hypocalciurique familiale"
    ]


def test_amorce_d_un_noeud_etranger_detectee(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    etranger = _PERIMETRE_E835.replace("catégorie E83.5 :", "catégorie I10 :")
    resultat = _controle(tmp_path, outils, _avec("E83.50", perimetre=etranger))
    assert "perimetre|generation|E83.50|en_trop|I10:amorce" in _identites(resultat, "perimetre")


_ENTETES_CATEGORIES = [
    "code",
    "chapter",
    "fichier",
    "libelle",
    "n_enfants",
    "has_perimetre",
    "has_exclusions",
    "has_formulations",
    "type_mco",
    "statut_mco",
    "nb_chars",
    "format_version",
    "version",
]


def _controle_categorie(
    tmp_path: Path, outils: cards.PolitiqueFiches, perimetre: str, exclusions: str
) -> controle_fiches.Resultat:
    """Une bibliothèque de catégories à une fiche : E83, qui agrège E83.50."""
    texte = (
        '<fiche_category code="E83" version="abc1234" kit="atih-2025">\n\n# E83 — libellé\n\n'
        + exclusions
        + "\n\n"
        + perimetre.replace("Périmètre clinique du code", "Périmètre clinique")
        + "\n\n</fiche_category>\n"
    )
    dossier = tmp_path / "cat"
    (dossier / "IV").mkdir(parents=True)
    (dossier / "IV" / "E83.md").write_text(texte, encoding="utf-8")
    ligne = {
        "code": "E83",
        "chapter": "IV",
        "fichier": "IV/E83.md",
        "libelle": "libellé",
        "n_enfants": "1",
        "has_perimetre": "true",
        "has_exclusions": "true",
        "has_formulations": "false",
        "type_mco": "3",
        "statut_mco": "pere_interdit",
        "nb_chars": str(len(texte)),
        "format_version": "1",
        "version": VERSION.longue,
    }
    pl.DataFrame([ligne], schema=dict.fromkeys(_ENTETES_CATEGORIES, pl.String)).write_csv(
        dossier / "index.csv"
    )
    donnees = _donnees()
    # E83.50 est au CSV : c'est ce qui fait de E83.5 un nœud interne de E83.
    donnees["flat"] = pl.concat(
        [
            donnees["flat"],
            pl.DataFrame(
                {
                    "code": ["E83.50"],
                    "type": ["synonyme"],
                    "source_level": ["code"],
                    "source": ["ANS"],
                    "texte": ["x"],
                }
            ),
        ]
    )
    return controle_fiches.execute(
        version=VERSION,
        racine=tmp_path,
        outils=outils,
        bibliotheques={"categories": "cat"},
        arbitrages_path=tmp_path / "arbitrages.yaml",
        **donnees,
    )


def test_fiche_categorie_saine_verte(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    """La catégorie et son nœud interne sont des provenances légitimes."""
    resultat = _controle_categorie(tmp_path, outils, _PERIMETRE_E835, _EXCLUSIONS_E835)
    assert resultat.ecarts == []


def test_fiche_categorie_amorce_fusionnee_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """Le défaut d'amorce sur une fiche catégorie, dans les deux sections."""
    perimetre = (
        "## Périmètre clinique\n\nInclusions héritées de la catégorie E83 :\n"
        "- trouble du métabolisme des minéraux\n- Hypercalcémie hypocalciurique familiale"
    )
    exclusions = (
        "## À ne pas décrire\n\n"
        "Affections relevant d'autres codes (hérité de la catégorie E83) :\n\n"
        "carence en vitamine D (E55.-)\nchondrocalcinose (M11.1-M11.2)"
    )
    resultat = _controle_categorie(tmp_path, outils, perimetre, exclusions)
    assert _identites(resultat, "perimetre") == [
        "perimetre|categories|E83|en_trop|E83:- Hypercalcémie hypocalciurique familiale"
    ]
    assert _identites(resultat, "exclusions") == [
        "exclusions|categories|E83|en_trop|E83:chondrocalcinose (M11.1-M11.2)"
    ]


def test_fiche_categorie_note_de_noeud_interne_manquante_detectee(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """Sens 1 : ce que porte un nœud interne (E83.5) doit figurer sur la fiche."""
    perimetre = _PERIMETRE_E835.split("\n\nInclusions héritées de la catégorie E83.5")[0]
    exclusions = _EXCLUSIONS_E835.split(
        "\n\nAffections relevant d'autres codes (hérité de la catégorie E83.5)"
    )[0]
    resultat = _controle_categorie(tmp_path, outils, perimetre, exclusions)
    assert _identites(resultat, "perimetre") == [
        "perimetre|categories|E83|manquante|E83.5:Hypercalcémie hypocalciurique familiale"
    ]
    assert _identites(resultat, "exclusions") == [
        "exclusions|categories|E83|manquante|E83.5:chondrocalcinose (M11.1-M11.2)"
    ]


# ----------------------------------------------------------------------
# Repli ANS au niveau du code — absorption ligne à ligne (2026-12-06)
# ----------------------------------------------------------------------


def test_bloc_ans_ampute_detecte(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    """« Jamais amputé » : un bloc gardé doit être rendu ENTIER."""
    ampute = _PERIMETRE_R509.replace("- Asthénie\nfatigue chronique\n", "- fatigue chronique\n")
    resultat = _controle(tmp_path, outils, _avec("R50.9", perimetre=ampute))
    assert _identites(resultat, "perimetre") == [
        "perimetre|generation|R50.9|manquante|code:Asthénie"
    ]


def test_bloc_ans_absent_detecte(tmp_path: Path, outils: cards.PolitiqueFiches) -> None:
    """Le défaut d'avant le 2026-12-06 : l'inclusion ANS de niveau code muette."""
    sans = _PERIMETRE_R509.replace("- Asthénie\nfatigue chronique\n", "")
    resultat = _controle(tmp_path, outils, _avec("R50.9", perimetre=sans))
    assert _identites(resultat, "perimetre") == [
        "perimetre|generation|R50.9|manquante|code:Asthénie",
        "perimetre|generation|R50.9|manquante|code:fatigue chronique",
    ]


def test_bloc_ans_qui_devait_etre_ecarte_detecte(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """L'inclusion atomique déjà dite par le synonyme ne se rend pas une 2e fois."""
    double = _PERIMETRE_R509 + "\n- Fatigue chronique"
    resultat = _controle(tmp_path, outils, _avec("R50.9", perimetre=double))
    assert _identites(resultat, "perimetre") == [
        "perimetre|generation|R50.9|en_trop|code:- Fatigue chronique"
    ]


def test_repli_ans_hors_controle_quand_ofs_prime(
    tmp_path: Path, outils: cards.PolitiqueFiches
) -> None:
    """Une ligne OFS de niveau code : la règle de repli ne s'exerce pas."""
    flat = pl.concat(
        [
            _donnees()["flat"],
            pl.DataFrame(
                {
                    "code": ["R50.9"],
                    "type": ["synonyme"],
                    "source_level": ["code"],
                    "source": ["CIM-10"],
                    "texte": ["épuisement"],
                }
            ),
        ]
    )
    ofs = "## Périmètre clinique du code\n\nAu niveau du code :\n- épuisement"
    resultat = _controle(tmp_path, outils, _avec("R50.9", perimetre=ofs), flat=flat)
    assert _identites(resultat, "perimetre") == []
