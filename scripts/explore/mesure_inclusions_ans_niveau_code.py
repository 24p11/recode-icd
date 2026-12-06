"""Mesure d'effet — inclusions ANS de niveau code dans le Périmètre clinique.

Chantier amorces (2026-12-06), verdict RF : rendre les inclusions ANS de
niveau code quand OFS n'apporte rien à ce niveau. Aujourd'hui le bloc
« Au niveau du code » rend OFS (synonymes + inclusions), repli sur les
seuls SYNONYMES ANS. Règle candidate : le repli prend aussi les
INCLUSIONS ANS.

Sortie : volume par chapitre, doublons avec l'existant de la fiche,
échantillon hors F10-F19.
"""

from __future__ import annotations

import random
import sys

import polars as pl

from recode_icd._normalize import normalize_for_match
from recode_icd.cards import _dedup_tolerant_preserve_order, _eager
from recode_icd.utils.loaders_dev import load_exploration_context

ctx = load_exploration_context()
flat = _eager(ctx.flat)
assert flat is not None
index = pl.read_csv("outputs/cards_library_controle/index.csv", infer_schema_length=0)
generation = set(
    pl.read_csv("outputs/cards_library/index.csv", infer_schema_length=0)["code"].to_list()
)
chapitre = dict(index.select("code", "chapter").iter_rows())

niveau_code = flat.filter(
    pl.col("code").is_in(index["code"].to_list())
    & pl.col("type").is_in(["synonyme", "inclusion"])
    & pl.col("source").is_in(["CIM-10", "ANS"])
)
par_code: dict[str, dict[str, list[str]]] = {}
for code, typ, source, niveau, texte in niveau_code.select(
    "code", "type", "source", "source_level", "texte"
).iter_rows():
    if not texte:
        continue
    d = par_code.setdefault(code, {"ofs": [], "ans_syn": [], "ans_incl": [], "herite": []})
    if niveau != "code":
        if typ == "inclusion":
            d["herite"].append(texte)
    elif source == "CIM-10":
        d["ofs"].append(texte)
    elif typ == "synonyme":
        d["ans_syn"].append(texte)
    else:
        d["ans_incl"].append(texte)


def cles(textes: list[str]) -> set[str]:
    return {normalize_for_match(ligne) or "" for t in textes for ligne in t.splitlines()} - {""}


touchees: dict[str, list[str]] = {}
masquees_par_ofs = 0
doublons_herite = 0
absorbees = 0
for code, d in par_code.items():
    if not d["ans_incl"]:
        continue
    if d["ofs"]:
        # OFS prime : la règle candidate ne change rien — combien d'inclusions
        # ANS restent sans équivalent OFS sur ces fiches ?
        if cles(d["ans_incl"]) - cles(d["ofs"]):
            masquees_par_ofs += 1
        continue
    avant = _dedup_tolerant_preserve_order(d["ans_syn"])
    apres = _dedup_tolerant_preserve_order(d["ans_syn"] + d["ans_incl"])
    ajout = [t for t in apres if t not in avant]
    absorbees += (
        len(d["ans_syn"]) + len(d["ans_incl"]) - len(apres) - (len(d["ans_syn"]) - len(avant))
    )
    if not ajout:
        continue
    touchees[code] = ajout
    if cles(ajout) & cles(d["herite"]):
        doublons_herite += 1

f1x = {c for c in touchees if c[:2] == "F1"}
print(
    f"fiches touchées (controle) : {len(touchees)} ; dont generation : {len(set(touchees) & generation)}"
)
print(f"  F10-F19 : {len(f1x)} ; hors F10-F19 : {len(touchees) - len(f1x)}")
print(f"  lignes ajoutées : {sum(len(v) for v in touchees.values())}")
print(f"  absorbées par la dédup tolérante (ANS syn ≈ ANS incl) : {absorbees}")
print(f"  fiches où un ajout redouble une inclusion HÉRITÉE déjà rendue : {doublons_herite}")
print(f"fiches où OFS prime et masque une inclusion ANS sans équivalent OFS : {masquees_par_ofs}")
par_chap: dict[str, list[int]] = {}
for code in touchees:
    c = par_chap.setdefault(chapitre[code], [0, 0])
    c[0] += 1
    c[1] += code in generation
print("par chapitre (controle / generation) :")
for chap, (n, g) in sorted(par_chap.items(), key=lambda kv: -kv[1][0]):
    print(f"  {chap:6} {n:5} {g:5}")

hors = sorted(c for c in touchees if c not in f1x)
graine = int(sys.argv[1]) if len(sys.argv) > 1 else 4242
for code in sorted(random.Random(graine).sample(hors, min(20, len(hors)))):
    d = par_code[code]
    print(
        f"\n=== {code} (chap. {chapitre[code]}) — synonymes ANS déjà rendus : {len(d['ans_syn'])}"
    )
    for t in touchees[code]:
        print("  + " + t.rstrip().replace("\n", "\n    "))
