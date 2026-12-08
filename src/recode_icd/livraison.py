"""Exports additifs de la livraison (phase A du chantier codeur, 2026-10-18).

Trois livrables, construits à l'assemblage du paquet
(`scripts/preparer_livraison.py`) et versionnés par le nommage de
l'archive — jamais modifiés à la main :

- **`codes.csv`** — les 42 897 codes du kit ATIH, forme pointée ET
  forme `codeur` (`code_atih`, sans point, extension collée), libellé,
  `codable_mco`, `statut_mco`, millésime du kit, version de livraison.
  recode-icd devient la seule source de la liste des codes pour les
  consommateurs : la sélection « codable » selon la notice ATIH est
  faite ici, une fois pour toutes.
- **`formulations.csv`** — le vivier de recherche par mots-clés :
  formulations RENDUES, c'est-à-dire **après** les filtres de qualité
  (R1 périmètre par chapitre, R3 normalisation de l'Index, registre
  des formulations archaïques, restitution des accents, dédup entre
  vagues) et **sans** le plafond R2 — le plafond
  contient les fiches ; pour un index de recherche, c'est le rappel qui
  compte (verdict RF 2026-10-18 : deux usages, deux coupes, même
  vivier).
- **`extensions_preambule.md`** — généré du kit : ce qu'est une
  extension PMSI, la forme `codeur`, le fait qu'il n'existe PAS de
  sémantique transversale des « + » (le sens est porté par le libellé
  de chaque extension — les fiches de navigation portent le critère
  par nœud).
"""

from __future__ import annotations

import json
import re
import tarfile
from pathlib import Path
from typing import Any

import polars as pl

from recode_icd.cards import PolitiqueFiches, vivier_formulations
from recode_icd.version import Version

#: Les lignes du CSV maître qui sont des formulations : type synonyme,
#: familles de la section Formulations (synonymes vérifiés, Index,
#: AP-HP, CepiDc).
_TYPE_FORMULATION = "synonyme"


def construit_codes_csv(atih: pl.DataFrame, version_livraison: str) -> pl.DataFrame:
    """`codes.csv` : une ligne par code du kit ATIH, aucune exclusion.

    Les deux écritures sont présentes — `code_atih` est LA clé de
    `codeur` (sans point, extension collée : `Z992+0`), `code` la forme
    pointée du maître. `codable_mco` applique la règle gravée
    (type ≠ 3 et non supprimé) ; `statut_mco` détaille (codable,
    cause_externe, pere_interdit, interdit_dp, interdit_dp_dr,
    supprime).
    """
    return (
        atih.select(
            "code_atih",
            "code",
            pl.coalesce("libelle_long", "libelle_court").alias("libelle"),
            "codable_mco",
            "statut_mco",
            "interdit_dp",
            "interdit_dr",
            "interdit_das",
            pl.col("millesime").alias("millesime_kit"),
        )
        .with_columns(pl.lit(version_livraison).alias("version_livraison"))
        .sort("code_atih")
    )


def construit_formulations_csv(
    flat: pl.DataFrame,
    atih: pl.DataFrame,
    outils: PolitiqueFiches,
    version_livraison: str,
) -> tuple[pl.DataFrame, int]:
    """`formulations.csv` : le vivier rendu, sans plafond R2.

    C'est la sélection même des fiches (`cards.vivier_formulations` :
    vagues, R1 par famille admise, registre des formulations archaïques,
    restitution des accents, R3 pour l'Index, dédup tolérante par code et
    entre vagues — la plus prioritaire gagne et donne sa provenance), en
    CONSERVANT le libellé de source, et arrêtée avant R2. La clé est
    `code_atih` : les formulations d'un code inconnu du kit (non codable
    en MCO par définition) sont écartées, leur compte est retourné —
    jamais au silence.
    """
    candidates = flat.filter(pl.col("type") == _TYPE_FORMULATION)
    lignes: list[dict[str, object]] = []
    for sub in candidates.partition_by("code", maintain_order=True):
        code = str(sub["code"][0])
        chapitre, blocs = outils.hierarchie_de(code)
        for vague in vivier_formulations(sub, chapitre, blocs, outils):
            lignes.extend({"code": code, "formulation": c.texte, "source": c.source} for c in vague)

    brut = pl.DataFrame(
        lignes, schema={"code": pl.String, "formulation": pl.String, "source": pl.String}
    )
    joint = brut.join(atih.select("code", "code_atih"), on="code", how="left")
    hors_kit = joint.filter(pl.col("code_atih").is_null()).height
    final = (
        joint.filter(pl.col("code_atih").is_not_null())
        .select("code_atih", "formulation", "source")
        .with_columns(pl.lit(version_livraison).alias("version_livraison"))
        .sort("code_atih", "formulation", "source")
    )
    return final, hors_kit


def redige_preambule_extensions(atih: pl.DataFrame) -> str:
    """`extensions_preambule.md`, généré du kit — jamais écrit à la main."""
    a_extension = atih.filter(pl.col("code_atih").str.contains("+", literal=True))
    n_ext = a_extension.height
    peres = a_extension.with_columns(pl.col("code_atih").str.split("+").list.first().alias("pere"))[
        "pere"
    ].n_unique()
    exemple = atih.filter(pl.col("code_atih").str.starts_with("Z992")).select(
        "code_atih", "libelle_court", "codable_mco"
    )
    lignes_exemple = "\n".join(
        f"| `{r['code_atih']}` | {r['libelle_court']} | {'oui' if r['codable_mco'] else 'non'} |"
        for r in exemple.iter_rows(named=True)
    )
    millesime = str(atih["millesime"][0])
    return f"""# Les extensions PMSI — préambule pour les consommateurs

> Généré du kit ATIH {millesime} ({n_ext} codes à extension « + »,
> portés par {peres} codes souches). Ne pas modifier à la main.

Une **extension PMSI** est un suffixe ajouté par l'ATIH à un code
CIM-10 pour distinguer des situations que l'OMS ne sépare pas. Dans la
forme `codeur` (sans point, extension collée), elle suit un « + » :
`Z992+0`, `K861+8`.

**Trois choses à savoir :**

1. **Il n'existe PAS de sémantique transversale des extensions.** Le
   « +0 » de `Z992+0` (hémodialyse) n'a rien à voir avec le « +0 »
   d'un autre code : le sens est porté par le LIBELLÉ de chaque
   extension. Pour savoir quelle information chercher dans le texte,
   lire les libellés des extensions du code — la fiche de navigation
   du code souche les rassemble avec le critère qui les départage.
2. **Un code souche à extensions peut être lui-même codable.**
   Exemple, la famille `Z992` (kit {millesime}) :

   | Code | Libellé | Codable |
   |---|---|---|
{lignes_exemple}

   Proposer `Z992` n'est donc pas une erreur de RUM : c'est un code
   valide, moins précis. L'affinage vers l'extension est proposé quand
   le texte porte l'information, jamais imposé. À l'inverse, un père
   interdit (`E11`, `R521`) n'est JAMAIS codable : la correction est
   obligatoire (`codes.csv`, colonne `codable_mco`).
3. **L'extension « ni » n'existe pas au kit {millesime}** (0 code sur
   {atih.height}). Une forme comme `E11ni` ne se résoudra jamais ;
   seul « + » introduit une extension.
"""


__all__ = (
    "construit_codes_csv",
    "construit_formulations_csv",
    "redige_preambule_extensions",
)


def construit_descendants_codables(
    ctx_resolution: object,
    atih: pl.DataFrame,
    version_livraison: str,
) -> pl.DataFrame:
    """`descendants_codables.csv` — la liste de la boucle de correction.

    Une ligne par couple (nœud du kit, descendant codable avec fiche).
    Périmètre : tout nœud du kit ayant au moins un descendant codable,
    qu'il soit lui-même NON codable (E11, R521 — correction
    obligatoire) ou CODABLE avec des descendants plus précis (Z992,
    M142, 49 cas — affinage proposé, verdict RF 2026-10-18) : les deux
    régimes de la boucle consomment la même liste.

    **Même logique que le résolveur, pas une seconde implémentation** :
    les descendants viennent de `couverture._descendants` et le filtre
    « avec fiche » de la carte `ctx.fiches` — exactement ce que
    `resoudre_code` renvoie dans `codes_avec_fiche` (invariant testé).
    L'ordre (`ordre_kit`) est l'ordre du fichier du kit ATIH.
    """
    from recode_icd import couverture

    ctx = ctx_resolution  # ContexteResolution (import différé : cycle)
    merged: pl.DataFrame = ctx.merged  # type: ignore[attr-defined]
    fiches: dict[str, str] = ctx.fiches  # type: ignore[attr-defined]

    ordre_kit = {c: i for i, c in enumerate(atih["code_atih"].to_list())}
    kit_par_code: dict[str, tuple[str, str]] = {
        r["code"]: (
            r["code_atih"],
            str(r["libelle_long"] or r["libelle_court"] or ""),
        )
        for r in atih.iter_rows(named=True)
    }
    codable_kit: dict[str, bool] = dict(atih.select("code", "codable_mco").iter_rows())

    lignes: list[dict[str, object]] = []
    for noeud in merged.iter_rows(named=True):
        code = str(noeud["code"])
        if code not in kit_par_code:
            continue  # blocs, chapitres, codes du maître inconnus du kit
        if _entier_nœud(noeud["right"]) == _entier_nœud(noeud["left"]) + 1:
            continue  # feuille : rien à lister
        descendants = couverture._descendants(merged, noeud)
        avec_fiche = [d for d in descendants if d in fiches and d in kit_par_code]
        if not avec_fiche:
            continue
        noeud_atih, noeud_libelle = kit_par_code[code]
        for descendant in avec_fiche:
            code_atih, libelle = kit_par_code[descendant]
            lignes.append(
                {
                    "noeud_atih": noeud_atih,
                    "noeud_libelle": noeud_libelle,
                    # Les deux régimes de la boucle sans re-jointure :
                    # False = correction obligatoire (E11), True =
                    # affinage proposé, jamais imposé (Z992).
                    "noeud_codable": bool(codable_kit.get(code, False)),
                    "code_atih": code_atih,
                    "libelle": libelle,
                    "ordre_kit": ordre_kit.get(code_atih, 10**9),
                    "_ordre_noeud": ordre_kit.get(noeud_atih, 10**9),
                }
            )
    return (
        pl.DataFrame(lignes)
        .sort("_ordre_noeud", "ordre_kit")
        .drop("_ordre_noeud")
        .with_columns(pl.lit(version_livraison).alias("version_livraison"))
    )


def _entier_nœud(valeur: object) -> int:
    assert isinstance(valeur, int)
    return valeur


# ======================================================================
# Verrou de livraison et journal des générations (2026-12-06)
# ======================================================================
# Le contrôle des fiches n'est pas un outil qu'on pense à lancer : c'est
# l'étage obligé entre le build et la livraison. `verifie_livrable`
# REFUSE d'archiver sans description humaine, sur des intrants modifiés,
# ou sans rapport qualité VERT de la version courante (dérogation
# explicite possible, tracée au journal). `ajoute_au_journal` inscrit la
# livraison dans `docs/livraison/GENERATIONS.md` sans jamais réécrire
# une entrée passée.

#: Sous cette ligne, les entrées — la plus récente en premier.
MARQUE_JOURNAL = "<!-- ENTREES — la plus récente en premier ; le script insère sous cette ligne -->"
_RE_SOURCES = re.compile(r"^<!-- sources: (\{.*\}) -->$", re.MULTILINE)


class LivraisonRefuseeError(RuntimeError):
    """La livraison ne peut pas partir — le message dit pourquoi."""


def chemin_rapport(reports_dir: Path, version: Version, suffixe: str = ".json") -> Path:
    return reports_dir / f"controle_fiches_{version.longue}{suffixe}"


def verifie_livrable(
    *,
    version: Version,
    description: str | None,
    reports_dir: Path,
    deroger: str | None = None,
) -> dict[str, Any]:
    """La synthèse du rapport qualité, ou `LivraisonRefuseeError`.

    Trois refus sans dérogation possible : pas de description (elle est
    HUMAINE, c'est la seule chose de l'entrée de journal qu'on ne dérive
    pas), intrants modifiés (le tampon ne certifierait rien), rapport de
    la version courante absent (rien n'a été contrôlé). Un rapport ROUGE
    se déroge — explicitement, avec un motif, tracé au journal.
    """
    if not (description or "").strip():
        raise LivraisonRefuseeError(
            'Description obligatoire : --description "ce que cette génération apporte".'
        )
    if version.sale:
        raise LivraisonRefuseeError(
            f"Intrants du build modifiés ({version.longue}) : committer, rebâtir, contrôler."
        )
    chemin = chemin_rapport(reports_dir, version)
    if not chemin.is_file():
        raise LivraisonRefuseeError(
            f"Rapport qualité absent pour la version {version.longue} ({chemin.name}) : "
            "lancer `recode-icd controle-fiches` (ou `recode-icd cards tout`)."
        )
    synthese: dict[str, Any] = json.loads(chemin.read_text(encoding="utf-8"))
    if not synthese.get("vert") and not (deroger or "").strip():
        violes = [nom for nom, ok in synthese.get("invariants", {}).items() if not ok]
        raise LivraisonRefuseeError(
            f"Rapport qualité ROUGE pour {version.longue} — {synthese.get('ecarts_non_arbitres')} "
            f"écart(s) non arbitré(s), invariants violés : {violes}. Corriger, arbitrer "
            '(controle_fiches_arbitrages.yaml, sur verdict), ou --deroger "motif".'
        )
    return synthese


#: Les bibliothèques embarquées dans l'archive : nom du dossier dans le
#: paquet → rôle. Deux rôles, jamais confondus (CONTRAT.md, « Périmètre
#: de l'archive »).
BIBLIOTHEQUES_LIVREES: dict[str, str] = {
    "cards_library": "emissibles",
    "cards_library_categories": "consultation",
}

#: Le garde-fou d'usage de la bibliothèque des catégories — une seule
#: rédaction, reprise par LIVRAISON.md ; le guide d'usage et le CONTRAT
#: la portent aussi (testé). Sans lui, le prochain consommateur tire une
#: catégorie comme un code : l'erreur symétrique du chapitre XX.
GARDE_FOU_CATEGORIES = (
    "Les fiches de `cards_library_categories/` ne sont PAS des codes émissibles : "
    "consultation et contexte de la classification ; ne jamais tirer un code de cet "
    "index pour la génération — la liste des émissibles est `cards_library/index.csv`, "
    "classe `emissible`."
)


def embarque_bibliotheque(
    tar: tarfile.TarFile, bibliotheque: Path, prefixe: str, version: Version
) -> int:
    """Ajoute une bibliothèque à l'archive, DEPUIS SON INDEX ; rend le compte.

    `prefixe` est le chemin du dossier dans l'archive. L'index fait foi
    (CONTRAT.md) : seules les fiches qu'il énumère sont embarquées, un
    `.md` hors index reste sur le disque. Refus bruyants : index
    canonique absent, index d'une autre version que la version courante
    (bibliothèque périmée), fiche à l'index absente du disque.
    """
    chemin_index = bibliotheque / "index.csv"
    if not chemin_index.is_file():
        raise LivraisonRefuseeError(
            f"Index canonique absent ({chemin_index}) : lancer `recode-icd cards tout`."
        )
    index = pl.read_csv(chemin_index, infer_schema_length=0)
    versions = set(index["version"].to_list()) if "version" in index.columns else set()
    if versions != {version.longue}:
        raise LivraisonRefuseeError(
            f"{bibliotheque.name} : index {sorted(versions)} ≠ version courante "
            f"{version.longue} — bibliothèque périmée, rebâtir (`recode-icd cards tout`)."
        )
    fiches = sorted(index["fichier"].to_list())
    absentes = [f for f in fiches if not (bibliotheque / f).is_file()]
    if absentes:
        raise LivraisonRefuseeError(
            f"{bibliotheque.name} : {len(absentes)} fiche(s) à l'index absente(s) du disque "
            f"(ex. {absentes[0]})."
        )
    # Double écriture de l'index tant que la transition court ; le
    # CONTRAT accompagne chaque bibliothèque (autoportance, D4).
    for nom in ("index.csv", "_index.csv", "CONTRAT.md"):
        if (bibliotheque / nom).is_file():
            tar.add(bibliotheque / nom, arcname=f"{prefixe}/{nom}")
    for fiche in fiches:
        tar.add(bibliotheque / fiche, arcname=f"{prefixe}/{fiche}")
    return len(fiches)


def sources_majeures(manifeste: dict[str, Any]) -> dict[str, str]:
    """`nom de fichier → SHA court` des sources brutes du manifeste."""
    return {
        Path(str(s["chemin"])).name: str(s["sha256"])[:12] for s in manifeste.get("sources") or []
    }


def sources_de_la_derniere_entree(journal: str) -> dict[str, str] | None:
    """Sources enregistrées par l'entrée la plus récente (None si aucune)."""
    m = _RE_SOURCES.search(journal)
    return json.loads(m.group(1)) if m else None


def redige_entree(
    *,
    version: Version,
    date_livraison: str,
    description: str,
    synthese: dict[str, Any],
    sources: dict[str, str],
    sources_precedentes: dict[str, str] | None,
    nouveautes: str | None,
    deroger: str | None = None,
) -> str:
    """L'entrée de journal d'une livraison — tout est dérivé sauf `description`."""
    generation = synthese.get("bibliotheques", {}).get("generation", {})
    lignes_sources = []
    for nom, sha in sorted(sources.items()):
        if sources_precedentes is None:
            etat = ""
        elif nom not in sources_precedentes:
            etat = " — **nouvelle**"
        elif sources_precedentes[nom] != sha:
            etat = f" — **mise à jour** (était `{sources_precedentes[nom]}`)"
        else:
            etat = " — inchangée"
        lignes_sources.append(f"`{nom}` (SHA `{sha}`){etat}")
    rapport = f"reports/controle_fiches_{version.longue}.md"
    blocs = [
        f"## {version.longue} — livrée le {date_livraison}",
        f"**{description.strip()}**",
        "\n".join(
            [
                f"- Version : `{version.longue}` · kit `{version.kit}` · "
                f"archive `recode-icd_fiches_generation_{version.hash}_{version.kit}.tar.gz`",
                "- Sources : " + (" ; ".join(lignes_sources) or "aucune au manifeste"),
                f"- Chiffres : {generation.get('fiches', '?')} fiches · "
                f"{generation.get('formulations', '?')} formulations · "
                f"{generation.get('fiches_avec_verifie_rendu', '?')} fiches servies par les "
                "synonymes vérifiés",
                f"- Rapport qualité : [{rapport}](../../{rapport}) — "
                + ("vert" if synthese.get("vert") else "**ROUGE**"),
                "- Note de nouveautés : "
                + (f"[{nouveautes}]({nouveautes})" if nouveautes else "aucune"),
                *([f"- **Dérogation** : {deroger.strip()}"] if deroger and deroger.strip() else []),
            ]
        ),
        f"<!-- sources: {json.dumps(sources, sort_keys=True, ensure_ascii=False)} -->",
    ]
    return "\n\n".join(blocs) + "\n"


def ajoute_au_journal(journal: Path, entree: str, version: Version) -> bool:
    """Insère `entree` en tête des entrées ; ne réécrit JAMAIS le passé.

    Retourne False (sans rien écrire) si la version a déjà son entrée —
    relivrer la même génération ne duplique ni ne modifie le journal.
    """
    contenu = journal.read_text(encoding="utf-8")
    if contenu.count(MARQUE_JOURNAL) != 1:
        raise LivraisonRefuseeError(f"{journal.name} : marque d'insertion absente ou dupliquée.")
    if f"\n## {version.longue} — " in contenu:
        return False
    avant, apres = contenu.split(MARQUE_JOURNAL)
    passe = apres.lstrip("\n")  # les entrées existantes : recopiées à l'octet
    journal.write_text(
        f"{avant}{MARQUE_JOURNAL}\n\n{entree}" + (f"\n{passe}" if passe else ""),
        encoding="utf-8",
    )
    return True
