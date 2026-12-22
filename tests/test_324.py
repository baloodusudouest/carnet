"""3.24 : tuile « Lieux à préciser » — fiches placées au centre de leur commune ou introuvables ; le propriétaire colle les
coordonnées ou le lien Google Maps de la maison (« manuel »), ou garde la commune (« ville_ok »). Faux Nominatim,
aucun réseau. Personnes et adresses inventées."""
from __future__ import annotations

import pytest

from app import lieux, traiter

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401
from .test_39 import RUE_A, FauxNominatim, _horloge, _poser, _vider

RUE_V = {"type": "domicile", "rue": "9 avenue Fictive Le Hameau", "cp": "99002", "ville": "Bourgessai", "pays": "France"}
RUE_X = {"type": "domicile", "rue": "Nulle part", "cp": "", "ville": "Introuvable", "pays": "France"}


def _calculer(c):
    _, attendre, horloge = _horloge()
    return lieux.calculer(c, appeler=FauxNominatim(), attendre=attendre, horloge=horloge)


def _trois(c):
    _vider(c)
    _poser(c, "M-1", {"prenom": "Ana", "nom": "MAISON", "adresses": [RUE_A]})
    _poser(c, "V-1", {"prenom": "Bea", "nom": "VILLE", "adresses": [RUE_V]})
    _poser(c, "V-2", {"prenom": "Cyr", "nom": "VOISIN", "adresses": [dict(RUE_V)]})   # même adresse
    _poser(c, "X-1", {"prenom": "Dan", "nom": "PERDU", "adresses": [RUE_X]})
    b = _calculer(c)
    assert b["maison"] == 1 and b["ville"] == 2 and b["introuvables"] == 1


@pytest.mark.parametrize("texte, attendu", [
    ("44.15, 0.61", (44.15, 0.61)),
    ("44.153712, 0.612345", (44.153712, 0.612345)),
    ("  (44.15 ; -0.61) ", (44.15, -0.61)),
    ("44.15 0.61", (44.15, 0.61)),
    ("https://www.google.com/maps/place/Maison/@44.10,0.50,17z/data=!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d44.1537!4d0.6123",
     (44.1537, 0.6123)),                                                   # le repère, pas le centre de la vue
    ("https://www.google.com/maps/@44.1537,0.6123,18z", (44.1537, 0.6123)),
    ("https://www.google.com/maps/search/?api=1&query=44.1537%2C0.6123", (44.1537, 0.6123)),
    ("https://maps.google.com/?q=44.1537,0.6123", (44.1537, 0.6123)),
    ("https://www.google.com/maps/search/44.1537,+0.6123?entry=tts", (44.1537, 0.6123)),
])
def test_324_lire_point(texte, attendu):
    assert lieux.lire_point(texte) == attendu


@pytest.mark.parametrize("texte", ["", "chez Bea", "95, 10", "0, 0", "44.15", "https://maps.app.goo.gl/AbCdEf",
                                   "https://www.google.com/maps/place/Bourgessai"])
def test_324_lire_point_refuse(texte):
    with pytest.raises(ValueError) as e:
        lieux.lire_point(texte)
    assert str(e.value)                                   # une phrase pour l'écran


def test_324_tuile_liste_et_point_manuel(c):  # noqa: F811
    _trois(c)
    l = lieux.a_preciser(c)
    assert [x["uid"] for x in l] == ["V-1", "V-2", "X-1"]          # par nom affiché : Bea, Cyr, Dan
    v = next(x for x in l if x["uid"] == "V-1")
    assert v["statut"] == "ville" and v["adresse"] == "9 avenue Fictive Le Hameau, 99002 Bourgessai, France"
    assert v["maps"].startswith("https://www.google.com/maps/search/?api=1&query=9%20avenue%20Fictive")
    t = {x["cle"]: x for x in traiter.tuiles(c)}["lieux"]
    assert t["nombre"] == 3 and t["compte"] is False                 # hors compteur
    # le point vaut pour les deux fiches à la même adresse ; Douze points y voit une maison
    r = lieux.poser_point(c, "V-1", "46.51, 2.49")
    assert r == {"ok": True, "fiches": 2, "lat": 46.51, "lon": 2.49}
    p = lieux.points(c)
    assert p["V-1"] == p["V-2"] == {"lat": 46.51, "lon": 2.49, "precision": "maison"}
    assert [x["uid"] for x in lieux.a_preciser(c)] == ["X-1"]
    # gardé au recalcul (la nuit, ou le bouton) tant que l'adresse ne change pas
    b = _calculer(c)
    assert b["calcules"] == 0 and lieux.points(c)["V-1"]["precision"] == "maison"
    assert lieux.compte(c)["manuel"] == 2
    # l'adresse change : recalculée, la fiche revient dans la tuile
    _poser(c, "V-1", {"prenom": "Bea", "nom": "VILLE", "adresses": [{**RUE_V, "rue": "10 avenue Fictive"}]})
    _calculer(c)
    assert {x["uid"] for x in lieux.a_preciser(c)} == {"X-1", "V-1"}
    assert lieux.points(c)["V-2"]["precision"] == "maison"            # l'autre fiche garde son point


def test_324_point_loin_de_la_commune(c):  # noqa: F811
    _trois(c)
    r = lieux.poser_point(c, "V-1", "43.0, -1.5")                     # commune d'essai : 46.5, 2.5
    assert r["ok"] is False and r["loin_km"] > 50 and "km" in r["message"]
    assert lieux.points(c)["V-1"]["precision"] == "ville"
    assert lieux.poser_point(c, "V-1", "43.0, -1.5", forcer=True)["ok"]
    assert lieux.points(c)["V-1"]["lat"] == 43.0
    # introuvable : pas de centre de commune, donc pas de garde de distance
    assert lieux.poser_point(c, "X-1", "43.0, -1.5")["ok"]


def test_324_la_commune_suffit(c):  # noqa: F811
    _trois(c)
    assert lieux.commune_suffit(c, "V-2") == {"ok": True, "fiches": 2}
    assert lieux.points(c)["V-1"] == {"lat": 46.5, "lon": 2.5, "precision": "ville"}
    assert [x["uid"] for x in lieux.a_preciser(c)] == ["X-1"]
    with pytest.raises(LookupError):
        lieux.commune_suffit(c, "X-1")                                 # introuvable : rien à garder
    with pytest.raises(LookupError):
        lieux.poser_point(c, "M-1", "44.1, 0.6")                       # déjà à la maison
    _calculer(c)
    assert lieux.points(c)["V-1"]["precision"] == "ville"             # gardé au recalcul


def test_324_api(c):  # noqa: F811
    from fastapi.testclient import TestClient

    from app import main
    _trois(c)
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        h = {}
        assert client.get("/api/lieux/a-preciser").status_code == 401
        assert client.post("/api/connexion", json={"mot_de_passe": "secret"}).status_code == 200
        assert len(client.get("/api/lieux/a-preciser").json()) == 3
        assert client.post("/api/lieux/V-1/point", json={"texte": "rien"}, headers=h).status_code == 422
        assert client.post("/api/lieux/M-1/point", json={"texte": "44.1, 0.6"}, headers=h).status_code == 409
        assert client.post("/api/lieux/V-1/point", json={"texte": "46.51, 2.49"}, headers=h).json()["fiches"] == 2
        assert client.post("/api/lieux/X-1/commune", headers=h).status_code == 409
        assert len(client.get("/api/lieux/a-preciser", headers=h).json()) == 1


def test_324_essai_compte_les_points_a_la_main(c):  # noqa: F811
    from app import connexion
    _trois(c)
    lieux.poser_point(c, "V-1", "46.51, 2.49")
    ok, texte = connexion.essai_lieux(c)
    assert ok and texte == "3 fiche(s) placée(s) (3 à la maison dont 2 donnée(s) à la main, 0 à la ville), 1 introuvable(s)."
