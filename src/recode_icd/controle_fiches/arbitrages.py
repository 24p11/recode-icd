"""Registre des écarts ARBITRÉS du contrôle des fiches.

`referentials/curation/controle_fiches_arbitrages.yaml` — une entrée n'y
entre que sur verdict humain (`decide_par`, `date`, patron `relu_par`
des curés). Deux formes :

- `identite` : l'identité exacte d'un écart ;
- `motif` + `n_attendu` : une classe d'écarts (glob sur l'identité). Le
  compte est OBLIGATOIRE et doit tomber juste : un écart nouveau dans la
  classe la désarbitre tout entière — un arbitrage de classe ne doit
  jamais avaler un écart que personne n'a vu.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_PATH = (
    Path(__file__).resolve().parents[3] / "referentials/curation/controle_fiches_arbitrages.yaml"
)


class ArbitrageInvalideError(ValueError):
    """Entrée du registre incomplète ou mal formée."""


@dataclass(frozen=True)
class Arbitrage:
    raison: str
    decide_par: str
    date: str
    identite: str | None = None
    motif: str | None = None
    n_attendu: int | None = None


def load_arbitrages(path: Path | None = None) -> tuple[Arbitrage, ...]:
    """Charge le registre ; une entrée sans verdict est refusée bruyamment."""
    path = path or DEFAULT_PATH
    if not path.is_file():
        return ()
    brut = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entrees: list[Arbitrage] = []
    for rang, e in enumerate(brut.get("arbitrages") or [], start=1):
        for champ in ("raison", "decide_par", "date"):
            if not str(e.get(champ) or "").strip():
                raise ArbitrageInvalideError(
                    f"{path.name} entrée {rang} : champ « {champ} » requis."
                )
        identite, motif = e.get("identite"), e.get("motif")
        if bool(identite) == bool(motif):
            raise ArbitrageInvalideError(
                f"{path.name} entrée {rang} : exactement un de « identite » / « motif »."
            )
        if motif and not isinstance(e.get("n_attendu"), int):
            raise ArbitrageInvalideError(
                f"{path.name} entrée {rang} : un « motif » exige « n_attendu » (entier)."
            )
        entrees.append(
            Arbitrage(
                str(e["raison"]),
                str(e["decide_par"]),
                str(e["date"]),
                identite,
                motif,
                e.get("n_attendu"),
            )
        )
    return tuple(entrees)


def applique(ecarts: list[dict[str, Any]], arbitrages: tuple[Arbitrage, ...]) -> list[str]:
    """Pose `arbitre` sur chaque écart ; retourne les avertissements.

    Avertissements : classe dont le compte ne tombe pas juste (elle
    n'arbitre alors rien), arbitrage devenu sans objet.
    """
    for ecart in ecarts:
        ecart["arbitre"] = ""
    avertissements: list[str] = []
    par_identite = {e["identite"]: e for e in ecarts}
    for arb in arbitrages:
        marque = f"{arb.decide_par} {arb.date} — {arb.raison}"
        if arb.identite is not None:
            cible = par_identite.get(arb.identite)
            if cible is None:
                avertissements.append(f"arbitrage sans objet : {arb.identite}")
            else:
                cible["arbitre"] = marque
            continue
        assert arb.motif is not None
        classe = [e for e in ecarts if fnmatch.fnmatchcase(e["identite"], arb.motif)]
        if len(classe) != arb.n_attendu:
            avertissements.append(
                f"classe « {arb.motif} » : {len(classe)} écarts, {arb.n_attendu} arbitrés — "
                "la classe n'arbitre rien tant que le compte ne tombe pas juste"
            )
            continue
        for e in classe:
            e["arbitre"] = marque
    return avertissements


__all__ = ("Arbitrage", "ArbitrageInvalideError", "applique", "load_arbitrages")
