"""Fixtures communes.

Le tampon de version des fiches se dérive du dépôt git (dernier commit
des intrants, `+dirty` si intrants modifiés). Les tests ne doivent pas
dépendre de l'état de l'arbre de travail : un tampon FIXE est substitué
dans `recode_icd.cards`. La dérivation réelle a ses propres tests
(`tests/unit/test_version.py`), sur des dépôts temporaires.
"""

from __future__ import annotations

import pytest

from recode_icd.version import Version

VERSION_TEST = Version(
    date="2026-01-02", hash="abc1234", kit="atih-2025", horodatage="2026-01-02T03:04:05+01:00"
)


@pytest.fixture(autouse=True)
def _version_fixe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("recode_icd.cards.version_du_depot", lambda kit, racine=None: VERSION_TEST)
