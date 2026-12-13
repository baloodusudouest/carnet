"""3.22 : page Accueil du coffre Contacts écrite par carnet (Nexlore n'exécute pas les requêtes de SilverBullet).
Personnes inventées seulement."""
from __future__ import annotations

from datetime import date, datetime

import pytest

from app import alimentation, coffre, evenements as E, personnes, temps

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401

PAUL, CLAIRE = "DDDD-4444", "AAAA-1111"


@pytest.fixture
def jour():
    """Le 22 décembre 2026 : le mois suivant (janvier 2027) s'ajoute aux anniversaires."""
    temps.fixer(datetime(2026, 12, 22, 9, 0, tzinfo=temps.ZONE))
    yield date(2026, 12, 22)
    temps.fixer(None)


def _registre(c, rid, arrivee, depart, invites, etat="reserve", chambre="Chambre d'Ami", **extra):
    corps = {"version": 1, "etat": etat, "arrivee": arrivee, "depart": depart, "chambre": "ami", "chambre_nom": chambre,
             "invites": [{"personne_id": i} for i in invites], **extra}
    return E.recevoir_registre(c, rid, corps)


def _accueil(c):
    return (c.cfg.contacts / coffre.ACCUEIL).read_text(encoding="utf-8")


def test_322_accueil_quatre_sections(c, jour):  # noqa: F811
    paul, claire = personnes.de(c, PAUL), personnes.de(c, CLAIRE)
    alimentation.definir(c, PAUL, {"allergies": ["arachide"], "note": "Pas de noix non plus"})
    alimentation.definir(c, CLAIRE, {"allergies": ["kiwi"]})                    # pas invitée : n'apparaît pas
    _registre(c, "01A", "2027-01-05", "2027-01-08", [paul])                     # dans les 60 jours
    _registre(c, "01B", "2027-03-01", "2027-03-04", [claire])                   # trop loin
    _registre(c, "01C", "2026-12-26", "2026-12-28", [claire], etat="annule")    # annulé
    _registre(c, "01D", "2026-12-27", "2026-12-29", [claire], test=True)        # test
    b = coffre.synchroniser(c)
    assert b["accueil"] == "cree"
    t = _accueil(c)
    assert t.startswith("---\ntype: accueil\ntags:\n  - accueil\ncarnet: présente\n")
    assert "### Décembre 2026" in t and "### Janvier 2027" in t
    assert "- 09 janvier : [[Paul MARTIN]] — 44 ans" in t                       # âge atteint en janvier 2027
    assert "**Du 05/01/2027 au 08/01/2027 — Chambre d'Ami** : [[Paul MARTIN]]" in t
    assert "⚠ Paul MARTIN : allergies : arachide ; note : Pas de noix non plus" in t
    assert "## Allergies à connaître" in t and "- [[Paul MARTIN]] : allergies : arachide" in t
    assert "kiwi" not in t and "04/03/2027" not in t and "26/12/2026" not in t and "27/12/2026" not in t
    assert "## Derniers événements" in t
    assert t.index("## Anniversaires") < t.index("## Prochains séjours") < t.index("## Allergies") < t.index("## Derniers")
    assert "<!-- carnet:debut" in t and "## Mes notes" in t


def test_322_rien_de_change_rien_d_ecrit_et_mes_notes_gardees(c, jour):  # noqa: F811
    coffre.synchroniser(c)
    p = c.cfg.contacts / coffre.ACCUEIL
    p.write_text(p.read_text(encoding="utf-8") + "Mon mot à moi.\n", encoding="utf-8")
    temps.fixer(datetime(2026, 12, 23, 9, 0, tzinfo=temps.ZONE))                 # un autre jour, même contenu
    b = coffre.synchroniser(c)
    assert b["accueil"] == "inchange"
    paul = personnes.de(c, PAUL)
    _registre(c, "01E", "2027-01-10", "2027-01-12", [paul])
    assert coffre.synchroniser(c)["accueil"] == "mis_a_jour"
    t = _accueil(c)
    assert "Mon mot à moi." in t and "10/01/2027" in t


def test_322_page_sans_bloc_laissee(c, jour):  # noqa: F811
    p = c.cfg.contacts / coffre.ACCUEIL
    p.write_text("# Mon accueil à la main\n", encoding="utf-8")
    b = coffre.synchroniser(c)
    assert b["accueil"] == "sans_bloc" and p.read_text(encoding="utf-8") == "# Mon accueil à la main\n"


def test_322_lecture_seule_et_compte_seulement(c, jour):  # noqa: F811
    b = coffre.synchroniser(c, ecrire=False)
    assert b["accueil"] == "cree" and not (c.cfg.contacts / coffre.ACCUEIL).exists()


def test_322_textes_rendus_inoffensifs(c, jour):  # noqa: F811
    paul = personnes.de(c, PAUL)
    alimentation.definir(c, PAUL, {"allergies": ["arachide"], "note": "a\n<!-- carnet:fin -->\n[[piège]] | ---"})
    _registre(c, "01F", "2027-01-05", "2027-01-08", [paul], chambre="Bleue <!-- carnet:fin -->")
    coffre.synchroniser(c)
    t = _accueil(c)
    bloc = t[t.index("<!-- carnet:debut"):]
    assert bloc.count("<!-- carnet:fin -->") == 1 and "[[piège]]" not in t
    assert coffre.synchroniser(c)["accueil"] == "inchange"                     # le bloc n'a pas été cassé


def test_322_seance_dans_le_futur_et_mois_courant_seul(c):  # noqa: F811
    temps.fixer(datetime(2026, 12, 10, 9, 0, tzinfo=temps.ZONE))              # avant le 20 : décembre seul
    try:
        paul = personnes.de(c, PAUL)
        _registre(c, "01G", "2026-12-30", "2027-01-02", [paul])
        coffre.synchroniser(c)
        t = _accueil(c)
        assert "### Décembre 2026" in t and "Janvier 2027" not in t and "Rien ce mois-ci." in t
        assert "## Derniers événements" in t and "30/12/2026 : [[" not in t.split("## Derniers événements")[1]
    finally:
        temps.fixer(None)


def test_322_accueil_n_est_ni_contact_ni_evenement(c, jour):  # noqa: F811
    coffre.synchroniser(c)
    inv = coffre._inventaire(c.cfg.contacts)
    assert all(p.name != coffre.ACCUEIL for d in inv.values() for p in d.values())
