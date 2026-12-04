"""Supports de relecture du chantier « synonymes vérifiés » (STOP).

Pourquoi ce script existe
-------------------------
Avant le versement final (rebuild des bibliothèques, archive de
livraison), RF relit. Ce script produit, à graine fixée, les supports
de cette passe — la relecture est structurelle : l'outillage la dirige,
il ne la remplace pas.

1. `relecture_synonymes_verifies_<v>_graine<g>.csv` — **l'échantillon** :
   100 lignes tirées parmi les synonymes qui atteignent une fiche (R1
   appliqué), stratifiées sous-source × chapitre (une ligne au moins par
   strate non vide, le reste au prorata). Par ligne : forme source,
   forme restituée (accents), mots laissés désaccentués, fiche cible, et
   si la ligne est RETENUE dans la fiche par le tirage R2.
2. `relecture_accents_mots_<v>.csv` — **les mots à restitution
   ambiguë** : les déclarations proposées (à valider) et le résidu
   laissé désaccentué, avec leurs candidats au corpus, leur effectif
   dans les sources à restituer et des exemples.
3. `relecture_accents_inconnus_<v>.csv` — les mots absents du corpus
   accentué (laissés tels quels).
4. `relecture_accents_a_<v>.csv` — toutes les formulations portant le
   mot « a » : préposition restituée ou lettre conservée.
5. `relecture_registre_syn2026_<v>.csv` — les synonymes portant une
   **sonde du registre archaïque** (« croup », « hystérie »…), à
   trancher ligne à ligne. Sonde ≠ verdict : la colonne `proposition`
   ne rappelle que les verdicts déjà rendus sur une formulation
   équivalente du même code.

Usage
-----
    uv run python scripts/explore/relectures/export_relecture_synonymes_verifies.py --graine 4242
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import polars as pl

from recode_icd import accents, cards
from recode_icd._normalize import normalize_for_match
from recode_icd.utils.loaders_dev import load_exploration_context

SORTIE = Path(__file__).parent
sys.path.insert(0, str(SORTIE))
import export_relecture_registre_formulations as sondes  # noqa: E402

#: À incrémenter à chaque changement du lexique d'accents, des
#: déclarations ou de la composition par vagues — sinon deux relectures
#: se mélangent silencieusement.
VERSION_REGLE = "v1"
TAILLE_ECHANTILLON = 100
PREFIXE_SOURCES = "SYN2026"


def _allocation(effectifs: dict[tuple[str, str], int], total: int) -> dict[tuple[str, str], int]:
    """Une ligne par strate non vide, le reste au prorata (plus forts restes)."""
    strates = sorted(effectifs)
    if len(strates) >= total:
        # Plus de strates que de lignes : les plus peuplées d'abord.
        gardees = sorted(strates, key=lambda s: (-effectifs[s], s))[:total]
        return {s: 1 for s in gardees}
    allocation = {s: 1 for s in strates}
    reste = total - len(strates)
    masse = sum(effectifs.values())
    quotas = {s: reste * effectifs[s] / masse for s in strates}
    for s in strates:
        allocation[s] += int(quotas[s])
    manquantes = total - sum(allocation.values())
    for s in sorted(strates, key=lambda s: (-(quotas[s] - int(quotas[s])), s))[:manquantes]:
        allocation[s] += 1
    # Une strate ne peut pas donner plus qu'elle n'a.
    for s in strates:
        allocation[s] = min(allocation[s], effectifs[s])
    return allocation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graine", type=int, default=4242)
    args = parser.parse_args()

    ctx = load_exploration_context()
    flat = cards._eager(ctx.flat)
    outils = cards.charge_politique(cards._eager(ctx.merged))
    policy = outils.policy
    lexique = outils.accents
    index = pl.read_csv(
        SORTIE.parents[2] / "outputs/cards_library/index.csv", infer_schema_length=0
    )
    fichier_de = dict(zip(index["code"].to_list(), index["fichier"].to_list(), strict=True))

    synonymes = flat.filter(pl.col("source").str.starts_with(PREFIXE_SOURCES)).sort(
        ["code", "source", "texte"]
    )
    par_code = {
        str(sub["code"][0]): sub
        for sub in flat.filter(pl.col("type") == "synonyme").partition_by(
            "code", maintain_order=True
        )
    }

    def _retenues(code: str) -> set[tuple[str, str]]:
        """`(source, texte rendu)` des formulations retenues dans la fiche."""
        chapitre, blocs = outils.hierarchie_de(code)
        vivier = cards.vivier_formulations(par_code[code], chapitre, blocs, outils)
        section = cards._compose_vagues(
            vivier,
            outils,
            policy.plafond_famille_feuilles,
            cards.rng_pour_code(cards.DEFAULT_SEED, code),
        )
        return {(c.source, c.texte) for c in section}

    # -- 1. échantillon stratifié --------------------------------------
    strates: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for ligne in synonymes.iter_rows(named=True):
        code = str(ligne["code"])
        chapitre, blocs = outils.hierarchie_de(code)
        if policy.famille_de(ligne["source"]) not in policy.familles_admises(chapitre, blocs):
            continue  # R1 : n'atteint aucune fiche
        if outils.registre.est_ecartee(code, ligne["source"], ligne["texte"]):
            continue
        strates[(str(ligne["source"]), chapitre or "?")].append(ligne)
    allocation = _allocation({s: len(v) for s, v in strates.items()}, TAILLE_ECHANTILLON)
    rng = random.Random(args.graine)
    echantillon: list[dict[str, object]] = []
    cache_retenues: dict[str, set[tuple[str, str]]] = {}
    for strate in sorted(allocation):
        for ligne in rng.sample(strates[strate], allocation[strate]):
            code = str(ligne["code"])
            source = str(ligne["source"])
            texte = str(ligne["texte"])
            rendu = lexique.restitue(texte) if lexique.concerne(source) else texte
            if code not in cache_retenues:
                cache_retenues[code] = _retenues(code)
            residu = [
                f"{mot} ({lexique.statut(mot)})"
                for mot in accents._RE_MOT.findall(texte)
                if lexique.concerne(source) and lexique.statut(mot) in ("ambigu", "inconnu")
            ]
            echantillon.append(
                {
                    "code": code,
                    "libelle_officiel": ligne["libelle"],
                    "chapitre": strate[1],
                    "source": source,
                    "forme_source": texte,
                    "forme_restituee": rendu,
                    "accents_restitues": "oui" if rendu != texte else "non",
                    "mots_laisses_tels_quels": " | ".join(residu),
                    "fiche_cible": fichier_de.get(code, "(pas de fiche au profil generation)"),
                    "retenue_dans_la_fiche": "oui"
                    if (source, rendu) in cache_retenues[code]
                    else "non",
                    "verdict": "",
                    "commentaire": "",
                    "version_regle": VERSION_REGLE,
                    "graine": args.graine,
                }
            )
    echantillon.sort(
        key=lambda r: (cards._rang_romain(str(r["chapitre"])), str(r["source"]), str(r["code"]))
    )
    chemin = SORTIE / f"relecture_synonymes_verifies_{VERSION_REGLE}_graine{args.graine}.csv"
    pl.DataFrame(echantillon).write_csv(chemin)
    print(f"{chemin.name} : {len(echantillon)} lignes, {len(allocation)} strates")
    print("  par source :", dict(Counter(str(r["source"]) for r in echantillon)))

    # -- 2-4. accents ---------------------------------------------------
    a_restituer = synonymes.filter(pl.col("source").is_in(sorted(lexique.config.sources)))
    occurrences: Counter[str] = Counter()
    exemples: dict[str, list[str]] = defaultdict(list)
    lignes_a: list[dict[str, object]] = []
    for ligne in a_restituer.iter_rows(named=True):
        texte = str(ligne["texte"])
        mots = accents._RE_MOT.findall(texte)
        for mot in mots:
            occurrences[mot] += 1
            if len(exemples[mot]) < 3:
                exemples[mot].append(texte)
        if "a" in mots:
            lignes_a.append(
                {
                    "code": ligne["code"],
                    "source": ligne["source"],
                    "forme_source": texte,
                    "forme_restituee": lexique.restitue(texte),
                    "verdict": "",
                }
            )
    table = pl.read_parquet(SORTIE.parents[2] / "referentials/processed" / accents.NOM_LEXIQUE)
    candidats = dict(zip(table["cle"].to_list(), table["candidats"].to_list(), strict=True))
    statut_corpus = dict(zip(table["cle"].to_list(), table["statut"].to_list(), strict=True))

    mots_ambigus: list[dict[str, object]] = []
    for cle, declaration in sorted(lexique.config.declares.items()):
        mots_ambigus.append(
            {
                "mot": cle,
                "decision": "déclaré (proposé)",
                "forme_rendue": declaration.forme,
                "exceptions": "; ".join(
                    filter(
                        None,
                        [
                            "sauf en début" if declaration.sauf_en_debut else "",
                            "sauf en fin" if declaration.sauf_en_fin else "",
                            ("sauf après : " + ", ".join(sorted(declaration.sauf_apres)))
                            if declaration.sauf_apres
                            else "",
                        ],
                    )
                ),
                "statut_corpus": statut_corpus.get(cle, "inconnu"),
                "candidats_corpus": candidats.get(cle, ""),
                "occurrences_aac_thesam": occurrences.get(cle, 0),
                "exemples": " | ".join(exemples.get(cle, [])),
                "verdict": "",
            }
        )
    for mot, n in sorted(occurrences.items(), key=lambda kv: (-kv[1], kv[0])):
        if lexique.statut(mot) == "ambigu":
            mots_ambigus.append(
                {
                    "mot": mot,
                    "decision": "ambigu — laissé désaccentué",
                    "forme_rendue": mot,
                    "exceptions": "",
                    "statut_corpus": "ambigu",
                    "candidats_corpus": candidats.get(mot, ""),
                    "occurrences_aac_thesam": n,
                    "exemples": " | ".join(exemples[mot]),
                    "verdict": "",
                }
            )
    chemin = SORTIE / f"relecture_accents_mots_{VERSION_REGLE}.csv"
    pl.DataFrame(mots_ambigus).write_csv(chemin)
    n_declares = len(lexique.config.declares)
    print(
        f"{chemin.name} : {len(mots_ambigus)} mots "
        f"({n_declares} déclarés, {len(mots_ambigus) - n_declares} ambigus résiduels)"
    )

    inconnus = [
        {"mot": mot, "occurrences_aac_thesam": n, "exemples": " | ".join(exemples[mot])}
        for mot, n in sorted(occurrences.items(), key=lambda kv: (-kv[1], kv[0]))
        if lexique.statut(mot) == "inconnu"
    ]
    chemin = SORTIE / f"relecture_accents_inconnus_{VERSION_REGLE}.csv"
    pl.DataFrame(inconnus).write_csv(chemin)
    print(f"{chemin.name} : {len(inconnus)} mots inconnus du corpus accentué")

    chemin = SORTIE / f"relecture_accents_a_{VERSION_REGLE}.csv"
    pl.DataFrame(lignes_a).write_csv(chemin)
    print(f"{chemin.name} : {len(lignes_a)} formulations portant « a »")

    bilan = Counter()
    for mot, n in occurrences.items():
        bilan[lexique.statut(mot)] += n
    print("  occurrences de mots par statut (aac + thesam) :", dict(bilan))

    # -- 5. sondes du registre archaïque --------------------------------
    deja_ecartees: dict[tuple[str, str], str] = {}
    # Verdicts déjà rendus sur le même code ET la même sonde : ils priment
    # la proposition par défaut du script de sondes (« croup » y est donné
    # vivant sur J05.0, RF l'y a écarté le 2026-09-12).
    ecartees_par_sonde: Counter[tuple[str, str]] = Counter()
    for code, source, texte in sorted(outils.registre.ecartees):
        cle = normalize_for_match(texte) or ""
        deja_ecartees.setdefault((code, cle), source)
        terme_ecarte = sondes._sonde_pour(sondes._plie(texte))
        if terme_ecarte is not None:
            ecartees_par_sonde[(code, terme_ecarte)] += 1
    lignes_registre: list[dict[str, object]] = []
    for ligne in synonymes.iter_rows(named=True):
        code = str(ligne["code"])
        source = str(ligne["source"])
        texte = str(ligne["texte"])
        chapitre, blocs = outils.hierarchie_de(code)
        if policy.famille_de(source) not in policy.familles_admises(chapitre, blocs):
            continue
        rendu = lexique.restitue(texte) if lexique.concerne(source) else texte
        terme = sondes._sonde_pour(sondes._plie(rendu))
        if terme is None:
            continue
        equivalent = deja_ecartees.get((code, normalize_for_match(texte) or ""))
        garde = sondes._garde_pour(sondes._plie(rendu), code)
        n_meme_sonde = ecartees_par_sonde[(code, terme)]
        if equivalent is not None:
            proposition = f"ecarter — formulation équivalente déjà écartée ({equivalent})"
        elif n_meme_sonde:
            proposition = (
                f"à trancher — le registre écarte déjà {n_meme_sonde} formulation(s) "
                f"« {terme} » sur ce code"
            )
        elif garde:
            proposition = f"garder — {garde}"
        else:
            proposition = "à trancher"
        lignes_registre.append(
            {
                "code": code,
                "libelle_officiel": ligne["libelle"],
                "forme_rendue": rendu,
                "forme_source": texte,
                "source": source,
                "signal": f"sonde:{terme}",
                "proposition": proposition,
                "verdict": "",
            }
        )
    chemin = SORTIE / f"relecture_registre_syn2026_{VERSION_REGLE}.csv"
    pl.DataFrame(lignes_registre).write_csv(chemin)
    print(f"{chemin.name} : {len(lignes_registre)} synonymes portant une sonde du registre")


if __name__ == "__main__":
    main()
