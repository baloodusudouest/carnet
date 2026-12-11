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
    journal = str([dict(l) for l in c.base.tous("SELECT * FROM journal")])
    assert "Alimentation modifiée depuis Registre" in journal and "kiwi" not in journal
