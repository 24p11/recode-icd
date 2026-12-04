"""Restitution des accents des formulations livrées désaccentuées.

Deux sous-sources du fichier `synonymes_cim10_102026.csv` (`aac`,
`thesam`) sont livrées en minuscules **sans aucun accent**
(« stenose de la valvule de bauhin »). La section Formulations doit
refléter la langue des CRH : on restitue les accents **au rendu**, par
un lexique `mot désaccentué → mot accentué` DÉRIVÉ des ressources
accentuées du dépôt.

C'est une **transformation de rendu**, au même titre que R3 : le CSV
maître garde la forme source, seule référence auditable. Le registre
des formulations s'applique donc avant elle, sur la forme source.

Trois principes — on ne devine pas, on déclare :

1. **Le lexique est dérivé, jamais écrit à la main.** Pour chaque clé
   désaccentuée, on compte les formes attestées dans le corpus accentué
   (libellés, notes OFS/ANS, Index, AP-HP, ORPHANET, CepiDc, et les
   sous-sources accentuées du fichier). Statut par clé :

   - `nu` — seule la forme sans accent est attestée : rien à restituer ;
   - `unique` — une seule forme attestée, accentuée : restitution ;
   - `dominant` — plusieurs formes, la première pèse au moins
     `seuil_dominance` fois toutes les autres réunies : restitution de
     la dominante (les corpus portent des fautes d'accent isolées —
     « congenitale » 2 fois contre 8 124 « congénitale ») ;
   - `ambigu` — plusieurs formes sans dominante : **rien n'est
     restitué**, le mot reste désaccentué et part au rapport.

2. **Les ambigus se tranchent par déclaration** dans
   `referentials/curation/restitution_accents.yaml` (`declares`), mot
   par mot, avec leurs contextes d'exception (`a` vaut `à`, sauf en fin
   de formulation ou après « hepatite » — la lettre, pas la
   préposition). Une déclaration prime sur le lexique dérivé.

3. **Un mot inconnu du corpus reste tel quel** et part au rapport.

Le mécanisme se valide sur les sous-sources déjà accentuées :
désaccentuation puis restitution doit rendre l'original
(`valide_aller_retour`). Tout écart est un défaut du lexique.

Hors champ, délibérément : la casse (les sources sont en minuscules,
on ne recapitalise ni noms propres ni sigles) et les ligatures
(« oe » ne devient pas « œ »).
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl
import yaml

from recode_icd.policy import _RACINE_DEPOT, PolicyError

#: Déclarations (sources concernées, seuil, mots tranchés).
DEFAULT_ACCENTS_PATH = _RACINE_DEPOT / "referentials/curation/restitution_accents.yaml"
#: Nom du lexique dérivé, sous `referentials/processed/`.
NOM_LEXIQUE = "lexique_accents.parquet"

STATUT_NU = "nu"
STATUT_UNIQUE = "unique"
STATUT_DOMINANT = "dominant"
STATUT_AMBIGU = "ambigu"

#: Un mot : suite de lettres (sans chiffre ni tiret bas). Le trait
#: d'union et l'apostrophe séparent — « pre-sternal » se restitue
#: segment par segment, « l'etat » aussi.
_RE_MOT = re.compile(r"[^\W\d_]+")


def desaccentue(texte: str) -> str:
    """Retire les diacritiques, caractère pour caractère.

    La longueur est conservée (les ligatures `œ`/`æ` ne sont pas
    décomposées) : c'est ce qui permet de reporter la casse et de
    comparer « au caractère près ».
    """
    decompose = unicodedata.normalize("NFD", texte)
    return unicodedata.normalize(
        "NFC", "".join(c for c in decompose if not unicodedata.combining(c))
    )


@dataclass(frozen=True)
class Declaration:
    """Un mot ambigu tranché à la main."""

    forme: str
    #: Le mot reste tel quel s'il ouvre la formulation (« a-beta-… »).
    sauf_en_debut: bool = False
    #: Le mot reste tel quel s'il termine la formulation (« hepatite a ») —
    #: plus aucune lettre ni chiffre après lui.
    sauf_en_fin: bool = False
    #: Le mot reste tel quel après l'un de ces mots (désaccentués).
    sauf_apres: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ConfigAccents:
    """Contenu de `restitution_accents.yaml`."""

    #: Libellés de source CSV dont le texte est restitué au rendu.
    sources: frozenset[str] = frozenset()
    seuil_dominance: float = 20.0
    declares: dict[str, Declaration] = field(default_factory=dict)


#: Configuration inerte (fichier absent, contextes de test).
CONFIG_VIDE = ConfigAccents()


def load_config(path: Path | None = None) -> ConfigAccents:
    """Charge les déclarations ; un fichier absent rend la config inerte."""
    chemin = path if path is not None else DEFAULT_ACCENTS_PATH
    if not chemin.exists():
        return CONFIG_VIDE
    brut: dict[str, Any] = yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}
    declares: dict[str, Declaration] = {}
    for cle, valeur in (brut.get("declares") or {}).items():
        cle = str(cle)
        if isinstance(valeur, dict):
            decl = Declaration(
                forme=str(valeur["forme"]),
                sauf_en_debut=bool(valeur.get("sauf_en_debut", False)),
                sauf_en_fin=bool(valeur.get("sauf_en_fin", False)),
                sauf_apres=frozenset(str(m) for m in (valeur.get("sauf_apres") or [])),
            )
        else:
            decl = Declaration(forme=str(valeur))
        if desaccentue(cle) != cle or cle != cle.lower():
            raise PolicyError(
                f"restitution_accents : la clé « {cle} » doit être désaccentuée et en minuscules."
            )
        if desaccentue(decl.forme) != cle:
            raise PolicyError(
                f"restitution_accents : « {decl.forme} » n'est pas une forme accentuée de "
                f"« {cle} » — une déclaration ne change que les accents."
            )
        declares[cle] = decl
    return ConfigAccents(
        sources=frozenset(str(s) for s in (brut.get("sources") or [])),
        seuil_dominance=float(brut.get("seuil_dominance", 20.0)),
        declares=declares,
    )


# ----------------------------------------------------------------------
# Construction du lexique dérivé
# ----------------------------------------------------------------------


def compte_formes(textes: Iterable[str | None]) -> Counter[str]:
    """Occurrences de chaque mot (en minuscules) du corpus accentué.

    ⚠ **Une majuscule ne témoigne pas de son accent.** Les corpus
    écrivent « Etat », « Epilepsie », « Erosion » en tête d'entrée : la
    capitale y perd son accent par habitude typographique, pas parce que
    le mot n'en porte pas. Comptées telles quelles, ces formes font
    passer pour ambigus des centaines de mots sans ambiguïté (« etat »
    138 fois contre 2 743 « état »). Donc :

    - un mot **tout en capitales** (sigle, libellé en capitales) n'est
      pas compté : il ne dit rien des accents ;
    - un mot **à initiale capitale** est compté sous la forme attestée
      en minuscules qui ne diffère de lui que par l'accent de l'initiale
      (« Etat » crédite « état ») ; faute d'une telle forme, il est
      compté tel quel.
    """
    minuscules: Counter[str] = Counter()
    capitalises: Counter[str] = Counter()
    for texte in textes:
        if not texte:
            continue
        for mot in _RE_MOT.findall(texte):
            if mot == mot.lower():
                minuscules[mot] += 1
            elif len(mot) > 1 and mot == mot.upper():
                continue
            else:
                capitalises[mot.lower()] += 1

    # Formes minuscules indexées par (initiale désaccentuée, reste) : le
    # reste doit coïncider accents compris, seule l'initiale est libre.
    par_reste: dict[tuple[str, str], list[str]] = {}
    for forme in minuscules:
        par_reste.setdefault((desaccentue(forme[0]), forme[1:]), []).append(forme)

    compte = Counter(minuscules)
    for forme in sorted(capitalises):
        n = capitalises[forme]
        if forme in minuscules or desaccentue(forme[0]) != forme[0]:
            compte[forme] += n
            continue
        candidates = par_reste.get((forme[0], forme[1:]), [])
        if candidates:
            # La plus attestée ; l'ordre alphabétique départage, pour un
            # résultat indépendant de l'ordre de parcours.
            cible = min(candidates, key=lambda f: (-minuscules[f], f))
            compte[cible] += n
        else:
            compte[forme] += n
    return compte


def construit_lexique(formes: Counter[str], seuil_dominance: float) -> pl.DataFrame:
    """Lexique `cle → forme`, un statut par clé (cf. docstring du module).

    Colonnes : `cle`, `forme` (égale à `cle` quand rien n'est restitué),
    `statut`, `n_forme`, `n_autres`, `candidats` (« forme:n » joints par
    ` | `, par effectif décroissant). Tri par `cle` — déterministe.
    """
    par_cle: dict[str, Counter[str]] = {}
    for forme, n in formes.items():
        par_cle.setdefault(desaccentue(forme), Counter())[forme] = n

    lignes: list[dict[str, object]] = []
    for cle in sorted(par_cle):
        # Effectif décroissant, puis ordre alphabétique : sans le second
        # critère deux ex æquo permuteraient d'un build à l'autre.
        candidats = sorted(par_cle[cle].items(), key=lambda kv: (-kv[1], kv[0]))
        tete, n_tete = candidats[0]
        n_autres = sum(n for _, n in candidats[1:])
        if len(candidats) == 1:
            statut = STATUT_NU if tete == cle else STATUT_UNIQUE
            forme = tete
        elif n_tete >= seuil_dominance * n_autres:
            statut = STATUT_DOMINANT
            forme = tete
        else:
            statut = STATUT_AMBIGU
            forme = cle
        lignes.append(
            {
                "cle": cle,
                "forme": forme,
                "statut": statut,
                "n_forme": n_tete,
                "n_autres": n_autres,
                "candidats": " | ".join(f"{f}:{n}" for f, n in candidats),
            }
        )
    return pl.DataFrame(
        lignes,
        schema={
            "cle": pl.String,
            "forme": pl.String,
            "statut": pl.String,
            "n_forme": pl.Int64,
            "n_autres": pl.Int64,
            "candidats": pl.String,
        },
    )


def corpus_accentue(csv: pl.DataFrame, config: ConfigAccents) -> list[str]:
    """Textes du CSV maître servant de témoins d'accentuation.

    Tout le CSV — libellés et textes de toutes les sources — **sauf**
    les sources à restituer elles-mêmes : désaccentuées, elles
    attesteraient chaque mot sous sa forme nue et rendraient tout
    ambigu.
    """
    temoins = csv.filter(~pl.col("source").is_in(sorted(config.sources)))
    textes = temoins["texte"].drop_nulls().to_list()
    textes.extend(csv["libelle"].drop_nulls().unique().sort().to_list())
    return textes


def to_parquet(csv: pl.DataFrame, config: ConfigAccents, output_dir: Path) -> Path:
    """Construit et écrit le lexique dérivé."""
    lexique = construit_lexique(compte_formes(corpus_accentue(csv, config)), config.seuil_dominance)
    chemin = output_dir / NOM_LEXIQUE
    output_dir.mkdir(parents=True, exist_ok=True)
    lexique.write_parquet(chemin)
    return chemin


# ----------------------------------------------------------------------
# Restitution
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class LexiqueAccents:
    """Lexique dérivé + déclarations, prêt à restituer."""

    #: `cle → forme accentuée`, pour les seules clés à restituer.
    formes: dict[str, str] = field(default_factory=dict)
    #: Statut de chaque clé connue du corpus (rapport, relecture).
    statuts: dict[str, str] = field(default_factory=dict)
    config: ConfigAccents = CONFIG_VIDE

    def concerne(self, source: str) -> bool:
        """Cette source CSV est-elle restituée au rendu ?"""
        return source in self.config.sources

    def statut(self, mot: str) -> str:
        """`declare`, un statut du lexique, ou `inconnu`."""
        cle = mot.lower()
        if cle in self.config.declares:
            return "declare"
        return self.statuts.get(cle, "inconnu")

    def restitue(self, texte: str) -> str:
        """Rend `texte` avec ses accents ; la casse est conservée.

        Un mot qui porte déjà un diacritique n'est pas touché, un mot
        tout en capitales (sigle, lettre) non plus. Une
        déclaration prime sur le lexique dérivé, sauf dans ses contextes
        d'exception, où le mot reste tel quel.
        """
        mots = list(_RE_MOT.finditer(texte))
        if not mots:
            return texte
        morceaux: list[str] = []
        curseur = 0
        precedent: str | None = None
        for rang, occurrence in enumerate(mots):
            mot = occurrence.group()
            cle = mot.lower()
            rendu = mot
            # Un mot tout en capitales est un sigle ou une lettre (« A »,
            # « EME », « BK ») : il ne se restitue jamais — même règle que
            # pour le comptage du corpus.
            if desaccentue(mot) == mot and mot != mot.upper():
                declaration = self.config.declares.get(cle)
                if declaration is not None:
                    en_fin = not any(c.isalnum() for c in texte[occurrence.end() :])
                    exception = (
                        (declaration.sauf_en_debut and rang == 0)
                        or (declaration.sauf_en_fin and en_fin)
                        or (precedent is not None and precedent in declaration.sauf_apres)
                    )
                    if not exception:
                        rendu = _reporte_casse(mot, declaration.forme)
                else:
                    forme = self.formes.get(cle)
                    if forme is not None:
                        rendu = _reporte_casse(mot, forme)
            morceaux.append(texte[curseur : occurrence.start()])
            morceaux.append(rendu)
            curseur = occurrence.end()
            precedent = desaccentue(cle)
        morceaux.append(texte[curseur:])
        return "".join(morceaux)


#: Lexique inerte — `restitue` rend le texte inchangé.
LEXIQUE_VIDE = LexiqueAccents()


def _reporte_casse(mot: str, forme: str) -> str:
    """Applique à `forme` (minuscules) la casse de `mot`, lettre à lettre."""
    if len(mot) != len(forme):
        return forme
    return "".join(f.upper() if m.isupper() else f for m, f in zip(mot, forme, strict=True))


def load_lexique(
    processed_dir: Path | None = None, config_path: Path | None = None
) -> LexiqueAccents:
    """Charge le lexique dérivé et les déclarations.

    Sans lexique construit (contextes de test, dépôt avant `build
    lexicons`) : seules les déclarations s'appliquent.
    """
    config = load_config(config_path)
    dossier = (
        processed_dir if processed_dir is not None else _RACINE_DEPOT / "referentials/processed"
    )
    chemin = dossier / NOM_LEXIQUE
    if not chemin.exists():
        return LexiqueAccents(config=config)
    table = pl.read_parquet(chemin)
    a_restituer = table.filter(
        pl.col("statut").is_in([STATUT_UNIQUE, STATUT_DOMINANT])
        & (pl.col("forme") != pl.col("cle"))
    )
    return LexiqueAccents(
        formes=dict(zip(a_restituer["cle"].to_list(), a_restituer["forme"].to_list(), strict=True)),
        statuts=dict(zip(table["cle"].to_list(), table["statut"].to_list(), strict=True)),
        config=config,
    )


# ----------------------------------------------------------------------
# Validation du mécanisme
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class AllerRetour:
    """Résultat de la validation désaccentuation → restitution."""

    n_textes: int
    n_identiques: int
    #: `(original, restitué)` pour chaque texte non rendu à l'identique.
    ecarts: tuple[tuple[str, str], ...]

    @property
    def taux(self) -> float:
        return self.n_identiques / self.n_textes if self.n_textes else 1.0


def valide_aller_retour(
    textes: Iterable[str], lexique: LexiqueAccents, *, en_minuscules: bool = False
) -> AllerRetour:
    """Désaccentue puis restitue chaque texte ; compte les identités.

    `en_minuscules=True` met d'abord le texte en minuscules — la
    condition réelle des sources à restituer, où la majuscule ne
    distingue plus la lettre « A » de la préposition.
    """
    n = 0
    identiques = 0
    ecarts: list[tuple[str, str]] = []
    for texte in textes:
        original = texte.lower() if en_minuscules else texte
        n += 1
        rendu = lexique.restitue(desaccentue(original))
        if rendu == original:
            identiques += 1
        else:
            ecarts.append((original, rendu))
    return AllerRetour(n_textes=n, n_identiques=identiques, ecarts=tuple(ecarts))


__all__ = (
    "CONFIG_VIDE",
    "DEFAULT_ACCENTS_PATH",
    "LEXIQUE_VIDE",
    "NOM_LEXIQUE",
    "AllerRetour",
    "ConfigAccents",
    "Declaration",
    "LexiqueAccents",
    "compte_formes",
    "construit_lexique",
    "corpus_accentue",
    "desaccentue",
    "load_config",
    "load_lexique",
    "to_parquet",
    "valide_aller_retour",
)
