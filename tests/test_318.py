"""3.18 (Racines 0.5.0) : une fiche fusionnée dans Racines garde l'ancien identifiant en attribut « id fusionné » ;
les liaisons de carnet qui le portent suivent la fusion. Arbre INVENTÉ."""
from __future__ import annotations

import httpx

from app.liens import GrampsArbre
from tests import test_316 as base


def test_318_alias_lus_dans_gramps(monkeypatch):
    personnes = [dict(p) for p in base.PERSONNES]
    denis = next(p for p in personnes if p["handle"] == "h4")
    denis["attribute_list"] = denis["attribute_list"] + [{"_class": "Attribute", "type": "id fusionné",
                                                          "value": "t-denis-bis"}]
    monkeypatch.setattr(base, "PERSONNES", personnes)
    arbre = GrampsArbre("http://gramps", "carnet", "x", transport=httpx.MockTransport(base.FauxGramps()))
    arbre.personnes()
    assert arbre.alias() == {"t-denis-bis": "t-denis"}


def test_318_liaisons_suivent_la_fusion(tmp_path, monkeypatch):
    import dataclasses

    from app.carnet import Carnet
    from tests.test_carnet import _config
    c = Carnet(dataclasses.replace(_config(tmp_path), arbre="gramps"), {})

    class Arbre:
        def alias(self):
            return {"t-ancien": "t-garde"}
    monkeypatch.setattr(c, "treemich", lambda: Arbre())
    with c.base.transaction() as cx:
        cx.execute("INSERT OR REPLACE INTO liaisons(uid, service, ext_id, statut, le) VALUES (?,?,?,?,?)",
                   ("u1", "treemich", "t-ancien", "sur", "2026-12-13"))
        cx.execute("INSERT OR REPLACE INTO liaisons(uid, service, ext_id, statut, le) VALUES (?,?,?,?,?)",
                   ("u2", "treemich", "t-autre", "sur", "2026-12-13"))
    assert c.liaison("u1")["treemich"] == "t-garde"
    assert c.liaisons()["u1"]["treemich"] == "t-garde" and c.liaisons()["u2"]["treemich"] == "t-autre"


def test_319_deux_contacts_sur_la_meme_personne_signales(tmp_path, monkeypatch):
    import dataclasses

    from app import traiter
    from app.carnet import Carnet
    from tests.test_carnet import _config
    c = Carnet(dataclasses.replace(_config(tmp_path), arbre="gramps"), {})

    class Arbre:
        def alias(self):
            return {"t-ancien": "t-garde"}
    monkeypatch.setattr(c, "treemich", lambda: Arbre())
    monkeypatch.setattr(c, "fiches", lambda: {"u1": {"prenom": "Léon", "nom": "ORME"},
                                               "u2": {"prenom": "Léon", "nom": "Orme"}})
    with c.base.transaction() as cx:
        for uid, tid in (("u1", "t-ancien"), ("u2", "t-garde")):
            cx.execute("INSERT OR REPLACE INTO liaisons(uid, service, ext_id, statut, le) VALUES (?,?,?,?,?)",
                       (uid, "treemich", tid, "confirmee", "2026-12-13"))
    points = [p for p in traiter.calcules(c) if p["motif"] == "arbre_partage"]
    assert len(points) == 1 and points[0]["donnees"]["treemich"] == "t-garde"
    assert sorted([points[0]["donnees"]["a"], points[0]["donnees"]["b"]]) == ["u1", "u2"]
