"""Tests de la restitution des accents (`recode_icd.accents`).

Trois garanties, chacune par invariant ABSOLU (une entrée choisie, un
résultat affirmé) et non par comparaison de deux sorties :

1. le lexique ne restitue que ce que le corpus atteste sans ambiguïté —
   un mot ambigu ou inconnu reste désaccentué ;
2. une majuscule ne témoigne pas de son accent (« Etat » ne rend pas
   « etat » ambigu), un sigle ne se restitue jamais ;
3. une déclaration ne change que les accents, et respecte ses contextes
   d'exception (« hepatite a » garde sa lettre).
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import polars as pl
import pytest

from recode_icd import accents
from recode_icd.accents import ConfigAccents, Declaration, LexiqueAccents
from recode_icd.policy import PolicyError

pytestmark = pytest.mark.unit


def _lexique(
    formes: dict[str, str], declares: dict[str, Declaration] | None = None
) -> LexiqueAccents:
    return LexiqueAccents(
        formes=formes,
        statuts={cle: accents.STATUT_UNIQUE for cle in formes},
        config=ConfigAccents(sources=frozenset({"S"}), declares=declares or {}),
    )


def test_desaccentue_conserve_la_longueur() -> None:
    assert accents.desaccentue("sténose aiguë du côlon") == "stenose aigue du colon"
    assert len(accents.desaccentue("épidermoïde")) == len("épidermoïde")
    # Les ligatures ne sont pas des accents : elles restent.
    assert accents.desaccentue("œdème") == "œdeme"


def test_compte_une_capitale_ne_temoigne_pas_de_son_accent() -> None:
    compte = accents.compte_formes(["état stable", "Etat de mal", "ETAT GRAVE", "Abcès"])
    assert compte["état"] == 2, "« Etat » crédite « état », seule forme minuscule compatible"
    assert "etat" not in compte
    assert "grave" not in compte, "un mot tout en capitales n'est pas compté"
    assert compte["abcès"] == 1


def test_compte_capitale_sans_forme_minuscule_comptee_telle_quelle() -> None:
    compte = accents.compte_formes(["Epulis maxillaire"])
    assert compte == Counter({"epulis": 1, "maxillaire": 1})


def test_lexique_un_statut_par_cle() -> None:
    formes = Counter(
        {
            "sténose": 100,  # unique accentué
            "fracture": 50,  # nu
            "congénitale": 400,
            "congenitale": 2,  # faute isolée → dominant
            "épilepsie": 30,
            "epilepsie": 10,  # 3× seulement → ambigu
        }
    )
    lexique = accents.construit_lexique(formes, seuil_dominance=20)
    par_cle = {r["cle"]: r for r in lexique.iter_rows(named=True)}
    assert par_cle["stenose"]["statut"] == accents.STATUT_UNIQUE
    assert par_cle["stenose"]["forme"] == "sténose"
    assert par_cle["fracture"]["statut"] == accents.STATUT_NU
    assert par_cle["congenitale"]["statut"] == accents.STATUT_DOMINANT
    assert par_cle["congenitale"]["forme"] == "congénitale"
    assert par_cle["epilepsie"]["statut"] == accents.STATUT_AMBIGU
    assert par_cle["epilepsie"]["forme"] == "epilepsie", "un ambigu n'est jamais restitué"
    assert lexique["cle"].to_list() == sorted(lexique["cle"].to_list())


def test_lexique_ex_aequo_deterministe() -> None:
    """Deux formes à égalité : l'ordre alphabétique départage, pas le hasard."""
    a = accents.construit_lexique(Counter({"crânio": 5, "cranio": 5}), 20)
    b = accents.construit_lexique(Counter({"cranio": 5, "crânio": 5}), 20)
    assert a.equals(b)
    assert a["candidats"][0] == "cranio:5 | crânio:5"


def test_restitue_conserve_la_casse_et_le_reste_du_texte() -> None:
    lexique = _lexique({"stenose": "sténose", "aortique": "aortique", "epaule": "épaule"})
    assert (
        lexique.restitue("stenose de l'epaule (droite), 30%") == "sténose de l'épaule (droite), 30%"
    )
    assert lexique.restitue("Stenose pre-sternale") == "Sténose pre-sternale"


def test_restitue_ne_touche_ni_un_mot_deja_accentue_ni_un_sigle() -> None:
    lexique = _lexique({"eme": "ème", "bk": "bk", "stenose": "sténose", "cote": "côte"})
    assert lexique.restitue("côté") == "côté", "déjà accentué : intouché"
    assert lexique.restitue("2EME STENOSE") == "2EME STENOSE", "capitales : sigle, intouché"


def test_restitue_mot_inconnu_ou_ambigu_reste_desaccentue() -> None:
    lexique = _lexique({"stenose": "sténose"})
    assert lexique.restitue("stenose xyzose") == "sténose xyzose"
    assert lexique.statut("xyzose") == "inconnu"


def test_declaration_a_preposition_sauf_quand_c_est_la_lettre() -> None:
    declares = {
        "a": Declaration(
            forme="à",
            sauf_en_debut=True,
            sauf_en_fin=True,
            sauf_apres=frozenset({"hepatite", "ig"}),
        )
    }
    lexique = _lexique({"hepatite": "hépatite", "superieur": "supérieur"}, declares)
    assert lexique.restitue("infection a staphylocoques") == "infection à staphylocoques"
    assert lexique.restitue("hepatite aigue a") == "hépatite aigue a", "en fin : la lettre"
    assert lexique.restitue("cirrhose child a.") == "cirrhose child a."
    assert lexique.restitue("hepatite a recente") == "hépatite a recente", "après « hepatite »"
    assert lexique.restitue("a-beta-lipoproteinemie") == "a-beta-lipoproteinemie", "en tête"
    # « en fin » = plus de lettre ni de chiffre après : un chiffre suit ici.
    assert lexique.restitue("superieur a 30%") == "supérieur à 30%"
    assert lexique.statut("a") == "declare"


def test_declaration_prime_sur_le_lexique_derive() -> None:
    lexique = _lexique({"aigue": "aigüe"}, {"aigue": Declaration(forme="aiguë")})
    assert lexique.restitue("hepatite aigue") == "hepatite aiguë"


def test_config_refuse_une_declaration_qui_change_des_lettres(tmp_path: Path) -> None:
    chemin = tmp_path / "accents.yaml"
    chemin.write_text("declares:\n  colon: côlons\n", encoding="utf-8")
    with pytest.raises(PolicyError, match="accents"):
        accents.load_config(chemin)
    chemin.write_text("declares:\n  état: état\n", encoding="utf-8")
    with pytest.raises(PolicyError, match="désaccentuée"):
        accents.load_config(chemin)


def test_config_absente_inerte(tmp_path: Path) -> None:
    assert accents.load_config(tmp_path / "absent.yaml") is accents.CONFIG_VIDE
    lexique = accents.load_lexique(tmp_path, tmp_path / "absent.yaml")
    assert lexique.restitue("stenose") == "stenose"
    assert not lexique.concerne("SYN2026 aac")


def test_corpus_exclut_les_sources_a_restituer() -> None:
    """Désaccentuées, elles attesteraient chaque mot sous sa forme nue."""
    csv = pl.DataFrame(
        {
            "libelle": ["Sténose", "Sténose"],
            "source": ["CIM-10", "S"],
            "texte": ["sténose serrée", "stenose serree"],
        }
    )
    textes = accents.corpus_accentue(csv, ConfigAccents(sources=frozenset({"S"})))
    assert "stenose serree" not in textes
    assert "sténose serrée" in textes and "Sténose" in textes


def test_aller_retour_compte_les_identites() -> None:
    lexique = _lexique({"stenose": "sténose"})
    resultat = accents.valide_aller_retour(["sténose", "nécrose"], lexique)
    assert (resultat.n_textes, resultat.n_identiques) == (2, 1)
    assert resultat.ecarts == (("nécrose", "necrose"),)
    assert resultat.taux == 0.5


def test_to_parquet_deterministe(tmp_path: Path) -> None:
    csv = pl.DataFrame(
        {
            "libelle": ["Sténose", "État"],
            "source": ["CIM-10", "ANS"],
            "texte": ["sténose serrée", "état de mal"],
        }
    )
    config = ConfigAccents(sources=frozenset({"S"}))
    a = accents.to_parquet(csv, config, tmp_path / "a").read_bytes()
    b = accents.to_parquet(csv, config, tmp_path / "b").read_bytes()
    assert a == b
