"""3.10 : Registre lit les personnes et l'alimentation des invités, et écrit les modifications d'alimentation
(préfixe /registre/, jeton commun). Fiches d'essai inventées (Claire et Paul MARTIN)."""
from __future__ import annotations

from app import alimentation, liaisons

from .test_228 import c  # noqa: F401 — fixture réutilisée (coffre Contacts compris)
from .test_carnet import services  # noqa: F401

COMMUN = {"Authorization": "Bearer jeton-commun-essai"}
HA = {"Authorization": "Bearer jeton-ha"}


def _client(c, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setenv("MAISON_JETON", "jeton-commun-essai")
    main.ETAT["carnet"] = c
    return TestClient(main.app)


def test_portes_du_registre(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:
        for chemin in ("/registre/personnes", "/registre/aliments?personne_id=x"):
            assert client.get(chemin).status_code == 401
            assert client.get(chemin, headers=HA).status_code == 401           # le jeton de HA n'ouvre pas /registre/
        assert client.post("/registre/aliments/modifier", json={}).status_code == 401
        assert client.get("/ha/aliments?personne_id=x", headers=COMMUN).status_code == 401   # ni l'inverse


def test_personnes_pour_registre(c, monkeypatch):  # noqa: F811
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    with _client(c, monkeypatch) as client:
        r = client.get("/registre/personnes", headers=COMMUN)
        assert r.status_code == 200
        personnes = r.json()["personnes"]
        paul = next(p for p in personnes if p["nom"] == "Paul MARTIN")
        assert set(paul) == {"personne_id", "nom", "prenom", "immich_id"}
        assert paul["immich_id"] == "im-paul" and paul["personne_id"]
        assert all(p["personne_id"] for p in personnes)


def test_aliments_lecture_et_modification(c, monkeypatch):  # noqa: F811
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    alimentation.definir(c, "DDDD-4444", {"intolerances": "lactose", "plaisirs": "chips", "note": "café serré"})
    with _client(c, monkeypatch) as client:
        ident = client.get("/registre/personnes", headers=COMMUN).json()["personnes"]
        ident = next(p["personne_id"] for p in ident if p["nom"] == "Paul MARTIN")
        r = client.get("/registre/aliments", params={"personne_id": ident}, headers=COMMUN).json()
        assert r["intolerances"] == ["lactose"] and r["plaisirs"] == ["chips"] and r["note"] == "café serré"
        assert client.get("/registre/aliments", headers=COMMUN).status_code == 400
        assert client.get("/registre/aliments", params={"personne_id": "p-0000000000"},
                          headers=COMMUN).status_code == 404
        m = client.post("/registre/aliments/modifier", headers=COMMUN,
                        json={"operation": "registre-0001", "personne_id": ident,
                              "ajouts": {"allergies": ["kiwi"], "non_aimes": ["céleri"]}})
        assert m.status_code == 200 and m.json()["allergies"] == ["kiwi"] and m.json()["non_aimes"] == ["céleri"]
        # même opération renvoyée : rien de plus
        again = client.post("/registre/aliments/modifier", headers=COMMUN,
                            json={"operation": "registre-0001", "personne_id": ident,
                                  "ajouts": {"allergies": ["kiwi"], "non_aimes": ["céleri"]}})
        assert again.json()["deja"] is True and again.json()["allergies"] == ["kiwi"]
        # retirer une allergie sans confirmation : refusé
        assert client.post("/registre/aliments/modifier", headers=COMMUN,
                           json={"operation": "registre-0002", "personne_id": ident,
                                 "retraits": {"allergies": ["kiwi"]}}).status_code == 400
        ok = client.post("/registre/aliments/modifier", headers=COMMUN,
                         json={"operation": "registre-0003", "personne_id": ident, "confirme": True,
                               "retraits": {"allergies": ["kiwi"]}})
        assert ok.status_code == 200 and ok.json()["allergies"] == []
    from tests.journal_aide import lignes as _lignes
    journal = str(_lignes(c))
    assert "Alimentation modifiée depuis Registre" in journal and "kiwi" not in journal


def test_311_sejours_de_registre(c, monkeypatch):  # noqa: F811
    """3.11 : séjour annoncé par Registre rangé comme événement de chaque invité ; version déjà reçue sans effet ;
    annulé : retiré ; jamais rouvert."""
    from app import evenements
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    with _client(c, monkeypatch) as client:
        ident = next(p["personne_id"] for p in client.get("/registre/personnes", headers=COMMUN).json()["personnes"]
                     if p["nom"] == "Paul MARTIN")
        corps = {"version": 1, "chambre": "Chambre bleue", "lit": 1, "arrivee": "2027-03-12", "depart": "2027-03-14",
                 "etat": "reserve", "invites": [{"nom": "Paul MARTIN", "personne_id": ident}]}
        assert client.put("/registre/sejours/01ABC", json=corps).status_code == 401
        r = client.put("/registre/sejours/01ABC", headers=COMMUN, json=corps)
        assert r.status_code == 200 and r.json() == {"version_recue": 1}
        ev = [e for e in evenements.tous(c) if e["appli"] == "registre"]
        assert len(ev) == 1 and ev[0]["cle"] == "01abc" and ev[0]["type"] == "sejour" and ev[0]["date"] == "2027-03-12"
        assert client.put("/registre/sejours/01ABC", headers=COMMUN,
                          json={**corps, "version": 1, "arrivee": "2027-04-01", "depart": "2027-04-03"}).json() == {"version_recue": 1}
        assert [e["date"] for e in evenements.tous(c) if e["appli"] == "registre"] == ["2027-03-12"]
        client.put("/registre/sejours/01ABC", headers=COMMUN, json={**corps, "version": 2, "etat": "annule"})
        assert [e for e in evenements.tous(c) if e["appli"] == "registre"] == []
        assert client.put("/registre/sejours/01ABC", headers=COMMUN,
                          json={**corps, "version": 3}).json() == {"version_recue": 3}
        assert [e for e in evenements.tous(c) if e["appli"] == "registre"] == []          # jamais rouvert
        assert client.put("/registre/sejours/02X", headers=COMMUN, json={**corps, "etat": "x"}).status_code == 400
