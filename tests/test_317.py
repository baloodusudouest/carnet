"""3.17 (Racines 0.3.2) : demi-frères et sœurs — enfants de deux familles qui ont un parent en commun — transmis comme
SIBLING_OF, comme Racines les montre. Arbre INVENTÉ."""
from __future__ import annotations

import httpx

from app.liens import GrampsArbre
from tests import test_316 as base


def test_317_demi_freres_par_un_parent_commun(monkeypatch):
    familles = base.FAMILLES + [
        {"handle": "f4", "father_handle": "h1", "mother_handle": "h6", "type": "Married",
         "child_ref_list": [{"ref": "h10"}], "event_ref_list": []},          # Armand + Inès → Sam
    ]
    monkeypatch.setattr(base, "FAMILLES", familles)
    arbre = GrampsArbre("http://gramps", "carnet", "x", transport=httpx.MockTransport(base.FauxGramps()))
    arbre.personnes()
    r = {(x["de"], x["vers"], x["type"]) for x in arbre.relations()}
    assert ("t-sam", "t-camille", "SIBLING_OF") in r and ("t-camille", "t-sam", "SIBLING_OF") in r   # par Armand
    assert ("t-sam", "t-karim", "SIBLING_OF") in r                                                   # par Inès
    assert ("t-sam", "t-sam", "SIBLING_OF") not in r
    assert ("t-karim", "t-camille", "SIBLING_OF") not in r                                           # aucun parent commun
