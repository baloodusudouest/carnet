"""3.28 : corriger l'arbre depuis « À traiter » : carnet demande à Racines (POST /externe/carnet/nom et /mariage, jeton dédié),
qui écrit. Nom de naissance d'abord, confirmation avant de perdre un nom, et l'autre sens (nom de l'arbre sur la fiche).
Personnes et arbre INVENTÉS."""
from __future__ import annotations

import dataclasses
import json

import httpx
import pytest

from app import actions, liaisons, traiter
from app.carnet import ErreurCarnet
from app.garde import LectureSeule

from .test_228 import c  # noqa: F401
from .test_carnet import services  # noqa: F401

PAUL = "DDDD-4444"


class FauxRacines:
    """Les deux portes de Racines 0.13.0 ; écrit dans le faux Gramps comme le ferait Racines."""
    def __init__(self, gramps):
        self.gramps, self.recus, self.reponse = gramps, [], None

    def __call__(self, r: httpx.Request) -> httpx.Response:
        if r.headers.get("authorization") != "Bearer jeton-racines":
            return httpx.Response(401, json={"detail": "non"})
        corps = json.loads(r.content)
        self.recus.append((r.url.path, corps))
        if isinstance(self.reponse, Exception):
            raise self.reponse
        if self.reponse:
            return self.reponse
        if r.url.path == "/externe/carnet/nom":
            g = next(x for x in self.gramps.autres if x["id"] == corps["personne"])
            assert g["name"] == corps["attendu"]
            g["name"] = f"{corps['prenoms']} {corps['nom']}"
        else:
            j, m, a = corps["date"].split("/")
            self.gramps.mariages[tuple(sorted((corps["a"], corps["b"])))] = f"{a}-{m}-{j}"
        return httpx.Response(200, json={"ok": True, "ecrit": True})


@pytest.fixture
def racines(c, services):  # noqa: F811
    c.cfg = dataclasses.replace(c.cfg, racines_jeton="jeton-racines")
    r = FauxRacines(services["arbre"])
    c.transports["racines"] = httpx.MockTransport(r)
    return r


def _point(c, services, nom_arbre, **fiche):  # noqa: F811
    """Paul MARTIN relié à une personne de l'arbre appelée `nom_arbre` ; rend le point « Nom à reporter »."""
    services["arbre"].autres = [{"id": "t-x", "name": nom_arbre, "gender": "MALE"}]
    if fiche:
        actions.valider(c, PAUL, {**c.fiche(PAUL), **fiche}, etag_vu=actions._etag(c, PAUL))
    liaisons.lier(c, PAUL, "arbre", "t-x")
    liaisons.donnees(c, rafraichir=True)
    return _actuel(c)


def _actuel(c):  # noqa: F811
    return next((p for p in traiter.liste(c) if p["motif"] == "nom" and p["donnees"]["service"] == "arbre"), None)


def _repondre(c, p, action, confirme=False):  # noqa: F811
    return actions.repondre(c, p["id"], action, {"vu": p["donnees"]["voulu"], "confirme": confirme})


def test_nom_ecrit_par_racines_et_point_regle(c, services, racines):  # noqa: F811
    p = _point(c, services, "Paull")                       # sans nom de famille dans l'arbre : rien n'est perdu
    assert p["donnees"]["racines"] and p["donnees"]["ecrivable"] and p["donnees"]["confirmer_arbre"] == []
    r = _repondre(c, p, "renommer")
    assert r["ok"] and "Racines" in r["message"]
    assert racines.recus == [("/externe/carnet/nom", {"personne": "t-x", "attendu": "Paull", "prenoms": "Paul", "nom": "MARTIN"})]
    assert _actuel(c) is None
    liaisons.donnees(c, rafraichir=True)
    assert _actuel(c) is None                               # et après une vraie relecture de l'arbre
    assert services["arbre"].ecrits == []                   # carnet lui-même n'écrit jamais dans Gramps


def test_autre_nom_de_famille_se_confirme(c, services, racines):  # noqa: F811
    p = _point(c, services, "Paul DURAND")
    r = _repondre(c, p, "renommer")
    assert r["ok"] is False and "DURAND" in r["a_confirmer"][0] and racines.recus == []
    assert _repondre(c, p, "renommer", confirme=True)["ok"] and len(racines.recus) == 1


def test_nom_de_naissance_d_abord(c, services, racines):  # noqa: F811
    p = _point(c, services, "Paul MARTIN", nom_naissance="DURAND")
    assert p["donnees"]["voulu"] == "Paul DURAND" and p["donnees"]["naissance"]
    assert _repondre(c, p, "renommer")["ok"] and racines.recus[0][1]["nom"] == "DURAND"
    assert _actuel(c) is None and c.fiche(PAUL)["nom"] == "MARTIN"


def test_nom_de_naissance_deja_dans_l_arbre_aucun_point(c, services, racines):  # noqa: F811
    assert _point(c, services, "Paul DURAND", nom_naissance="DURAND") is None


@pytest.mark.parametrize("prenoms, nom, confirme", [
    ("Paul Marie Jean", "MARTIN", True), ("Paul Martin", "", False), ("Pol", "MARTIN", False), ("PAUL", "Martin", False)])
def test_prenoms_perdus_se_confirment(prenoms, nom, confirme):
    from app.vers_racines import examiner_nom
    r = examiner_nom({"prenom": "Paul", "nom": "MARTIN"}, {"prenoms": prenoms, "nom_famille": nom})
    assert bool(r["confirmer_arbre"]) is confirme


def test_fiche_sans_nom_n_efface_pas_l_arbre():
    from app.vers_racines import examiner_nom
    assert not examiner_nom({"prenom": "Paul"}, {"prenoms": "Paul", "nom_famille": "MARTIN"})["ecrivable"]
    assert not examiner_nom({"prenom": "Paul", "nom": "MARTIN"}, {"prenoms": "Jo Marten", "nom_famille": ""})["gardable"]


def test_garder_le_nom_de_l_arbre(c, services, racines):  # noqa: F811
    p = _point(c, services, "Paulin DURAND")
    r = _repondre(c, p, "garder_arbre")
    assert r["ok"] is False and "DURAND" in r["a_confirmer"][0] and c.fiche(PAUL)["prenom"] == "Paul"
    r = _repondre(c, p, "garder_arbre", confirme=True)
    f = c.fiche(PAUL)
    assert (f["prenom"], f["nom"]) == ("Paulin", "DURAND") and r["jeton"] and _actuel(c) is None and racines.recus == []
    actions.annuler(c, r["jeton"])
    assert c.fiche(PAUL)["nom"] == "MARTIN"


def test_garder_un_prenom_seul_ne_vide_pas_le_nom(c, services, racines):  # noqa: F811
    p = _point(c, services, "Paulin")
    assert "manque encore" in _repondre(c, p, "garder_arbre")["message"]
    assert (c.fiche(PAUL)["prenom"], c.fiche(PAUL)["nom"]) == ("Paulin", "MARTIN")


def test_fiche_changee_depuis_l_affichage(c, services, racines):  # noqa: F811
    p = _point(c, services, "Paull")
    for valeur in (None, {"vu": "Autre NOM"}):
        with pytest.raises(ErreurCarnet, match="a changé"):
            actions.repondre(c, p["id"], "renommer", valeur)
    assert racines.recus == []


@pytest.mark.parametrize("reponse, texte", [
    (httpx.ConnectError("x"), "rien n'a été écrit"), (httpx.ReadTimeout("x"), "avant de recommencer"),
    (httpx.Response(405), "0.13.0"), (httpx.Response(401), "jeton"), (httpx.Response(502, text="<html>"), "502"),
    (httpx.Response(409, json={"detail": "Le nom a changé dans l'arbre."}), "Le nom a changé dans l'arbre")])
def test_racines_refuse_ou_se_tait_le_point_reste(c, services, racines, reponse, texte):  # noqa: F811
    p = _point(c, services, "Paull")
    racines.reponse = reponse
    with pytest.raises(ErreurCarnet, match=texte):
        _repondre(c, p, "renommer")
    assert _actuel(c)["id"] == p["id"]


def test_lecture_seule(c, services, racines):  # noqa: F811
    p = _point(c, services, "Paull")
    c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
    with pytest.raises(LectureSeule):
        _repondre(c, p, "renommer")
    assert racines.recus == []


# ================================================================ mariage

def _mariage(c, services):  # noqa: F811
    liaisons.lier(c, PAUL, "arbre", "t-paul")
    liaisons.lier(c, "AAAA-1111", "arbre", "t-claire")
    liaisons.donnees(c, rafraichir=True)
    return next(p for p in traiter.liste(c) if p["motif"] == "mariage")


def test_mariage_dans_l_arbre_et_dans_icloud(c, services, racines):  # noqa: F811
    p = _mariage(c, services)
    assert p["donnees"]["racines"]
    r = actions.repondre(c, p["id"], "ecrire", "12/06/2010")
    assert r["fiches"] == 2 and "Racines" in r["message"]
    assert racines.recus == [("/externe/carnet/mariage", {"a": "t-claire", "b": "t-paul", "date": "12/06/2010"})]
    assert c.fiche(PAUL)["mariage"] == c.fiche("AAAA-1111")["mariage"] == "2010-06-12"
    assert not [x for x in traiter.liste(c) if x["motif"] == "mariage"]
    assert c.base.un("SELECT mariage FROM unions")["mariage"] == "2010-06-12"


def test_mariage_refuse_par_racines_rien_dans_icloud(c, services, racines):  # noqa: F811
    p = _mariage(c, services)
    racines.reponse = httpx.Response(409, json={"detail": "Ce couple n'est plus dans l'arbre."})
    with pytest.raises(ErreurCarnet, match="n'est plus"):
        actions.repondre(c, p["id"], "ecrire", "12/06/2010")
    with pytest.raises(ErreurCarnet, match="non reconnue"):
        actions.repondre(c, p["id"], "ecrire", "juin 2010")
    assert not c.fiche(PAUL).get("mariage") and len(racines.recus) == 1


def test_mariage_icloud_en_panne_le_dit(c, services, racines, monkeypatch):  # noqa: F811
    from app import famille
    p = _mariage(c, services)

    def panne(*a):
        raise ErreurCarnet("iCloud ne répond pas")
    monkeypatch.setattr(famille, "ecrire_partout", panne)
    with pytest.raises(ErreurCarnet, match="écrite dans Racines, mais pas sur toutes les fiches"):
        actions.repondre(c, p["id"], "ecrire", "12/06/2010")
