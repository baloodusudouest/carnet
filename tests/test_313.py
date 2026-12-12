"""3.13 : séjours passés de Registre 0.7.0 — `repris` relié aux séjours de Home Assistant sans doublon, `test` marqué sans
rien supprimer, livre d'or par séjour et mots sans séjour, capacités de /health. Personnes inventées (Paul MARTIN,
Claire MARTIN)."""
from __future__ import annotations

from app import evenements, journaux, liaisons, personnes

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401

COMMUN = {"Authorization": "Bearer jeton-commun-essai"}
HA = {"Authorization": "Bearer jeton-ha"}


def _client(c, monkeypatch, jeton="jeton-commun-essai"):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setenv("MAISON_JETON", jeton)
    main.ETAT["carnet"] = c
    return TestClient(main.app)


def _sejour(version=1, **plus):
    base = {"version": version, "chambre": "ami", "chambre_nom": "Chambre d'Ami", "lit": 1, "arrivee": "2026-11-20",
            "depart": "2026-11-22", "etat": "termine", "invites": [], "repris": True, "test": False}
    return base | plus


def _ha_sejour(c, ident, debut="2026-11-20", fin="22/11/2026", cle="sejour-ami-2026-11-20-paul_martin"):
    d = debut
    evenements.recevoir(c, "home-assistant", cle, {
        "type": "sejour", "date": d, "titre": "Séjour — Chambre d'Ami",
        "resume": f"Du {d[8:10]}/{d[5:7]}/{d[:4]} au {fin}", "personnes": [{"personne_id": ident, "role": "invité"}]})


def _paul(c):
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    return personnes.de(c, "DDDD-4444")


def _mot(c, nom, le, message, chambre=""):
    journaux.recevoir_livre(c, {"invites": nom, "message": message, "chambre": chambre, "le": le})


def test_313_capacites(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:
        r = client.get("/health")
        assert r.status_code == 200 and {"repris", "test"} <= set(r.json()["capacites"])


def test_313_repris_relie_sans_doublon(c, monkeypatch):  # noqa: F811
    ident = _paul(c)
    _ha_sejour(c, ident)
    avant = evenements.tous(c)
    with _client(c, monkeypatch) as client:
        corps = _sejour(invites=[{"nom": "Paul MARTIN", "personne_id": ident}])
        r = client.put("/registre/sejours/01REPRIS", headers=COMMUN, json=corps)
        assert r.status_code == 200 and r.json() == {"version_recue": 1}
        # aucun effet de bord : pas de second séjour, rien de modifié dans les événements
        assert [(e["appli"], e["cle"]) for e in evenements.tous(c)] == [(e["appli"], e["cle"]) for e in avant]
        assert [e for e in evenements.tous(c) if e["appli"] == "registre"] == []
        lien = c.base.lire("registre_versions")["01repris"]["liens"]
        assert lien == [["home-assistant", "sejour-ami-2026-11-20-paul_martin"]]
        # rejouée : sans effet
        assert client.put("/registre/sejours/01REPRIS", headers=COMMUN, json=corps).json() == {"version_recue": 1}
        assert c.base.lire("registre_versions")["01repris"]["liens"] == lien
        # le séjour repris est connu de carnet (livre d'or) alors qu'il n'a créé aucun événement
        assert client.get("/registre/sejours/01REPRIS/livre-or", headers=COMMUN).json() == []


def test_313_convention_de_dates(c):  # noqa: F811
    """Registre : départ inclus. Home Assistant : fin exclusive (le calendrier). Départ inclus au 22 : un séjour de HA
    qui finit le 22 ou le 23 est le même ; le 21 ou le 24 ne l'est pas ; l'arrivée doit être la même."""
    ident = _paul(c)
    _ha_sejour(c, ident, fin="22/11/2026", cle="inclus")
    _ha_sejour(c, ident, fin="23/11/2026", cle="exclusif")
    _ha_sejour(c, ident, fin="21/11/2026", cle="trop-court")
    _ha_sejour(c, ident, fin="24/11/2026", cle="trop-long")
    _ha_sejour(c, ident, debut="2026-11-19", fin="22/11/2026", cle="autre-arrivee")
    assert sorted(k for _, k in evenements.relier_a_ha(c, "2026-11-20", "2026-11-22", {ident})) == ["exclusif", "inclus"]
    assert evenements.relier_a_ha(c, "2026-11-20", "2026-11-22", {"p-0000000000"}) == []
    assert evenements.relier_a_ha(c, "2026-11-20", "2026-11-22", set()) == []


def test_313_test_marque_et_jamais_supprime(c, monkeypatch):  # noqa: F811
    ident = _paul(c)
    _ha_sejour(c, ident)
    with _client(c, monkeypatch) as client:
        # séjour de Registre (non repris) marqué test : événement gardé, marqué
        corps = _sejour(repris=False, etat="reserve", invites=[{"nom": "Paul MARTIN", "personne_id": ident}])
        assert client.put("/registre/sejours/01TEST", headers=COMMUN, json=corps).status_code == 200
        assert [e["test"] for e in evenements.de_personne(c, ident) if e["appli"] == "registre"] == [False]
        client.put("/registre/sejours/01TEST", headers=COMMUN, json={**corps, "version": 2, "test": True})
        mine = [e for e in evenements.de_personne(c, ident) if e["appli"] == "registre"]
        assert len(mine) == 1 and mine[0]["test"] is True
        # inverse
        client.put("/registre/sejours/01TEST", headers=COMMUN, json={**corps, "version": 3, "test": False})
        assert [e["test"] for e in evenements.de_personne(c, ident) if e["appli"] == "registre"] == [False]
        # séjour repris marqué test : le séjour de HA relié est marqué, rien n'est supprimé
        rep = _sejour(invites=[{"nom": "Paul MARTIN", "personne_id": ident}], test=True)
        client.put("/registre/sejours/01REP", headers=COMMUN, json=rep)
        ha = [e for e in evenements.de_personne(c, ident) if e["appli"] == "home-assistant"]
        assert len(ha) == 1 and ha[0]["test"] is True
        client.put("/registre/sejours/01REP", headers=COMMUN, json={**rep, "version": 2, "test": False})
        assert [e["test"] for e in evenements.de_personne(c, ident) if e["appli"] == "home-assistant"] == [False]
        assert client.put("/registre/sejours/01REP", headers=COMMUN, json={**rep, "version": 3, "test": "oui"}).status_code == 400


def _preparer_mots(c, monkeypatch):
    ident = _paul(c)
    _mot(c, "Paul MARTIN", "2026-11-20", "Mot de l'arrivée, ancien, chambre vide")
    _mot(c, "Paul MARTIN", "2026-11-23", "Mot du lendemain du départ", "Chambre d'Ami")
    _mot(c, "Paul MARTIN", "2026-11-24", "Mot à J+2")
    _mot(c, "Paul MARTIN", "2026-11-21", "Mot d'une autre chambre", "Chambre bleue")
    _mot(c, "Claire MARTIN", "2026-11-21", "Mot d'une non-invitée", "")
    _mot(c, "Quelqu'un d'Inconnu", "2026-11-21", "Mot sans signataire reconnu")
    return ident


def test_313_livre_or_du_sejour(c, monkeypatch):  # noqa: F811
    ident = _preparer_mots(c, monkeypatch)
    with _client(c, monkeypatch) as client:
        client.put("/registre/sejours/01LO", headers=COMMUN,
                   json=_sejour(invites=[{"nom": "Paul MARTIN", "personne_id": ident}]))
        r = client.get("/registre/sejours/01LO/livre-or", headers=COMMUN)
        assert r.status_code == 200
        mots = r.json()
        # chambre vide acceptée, lendemain du départ affiché, J+2 et autre chambre écartés, non-invité écarté
        assert [m["message"] for m in mots] == ["Mot de l'arrivée, ancien, chambre vide", "Mot du lendemain du départ"]
        assert set(mots[0]) == {"id", "signataire", "personne_id", "cle", "cles", "message", "signataires", "chambre", "le",
                                "place", "motif"}   # 3.14 : nouveaux champs + anciens de la 3.13
        assert [{k: x[k] for k in ("personne_id", "nom")} for x in mots[0]["signataires"]] == [{"personne_id": ident, "nom": "Paul MARTIN"}] and mots[0]["chambre"] == ""
        assert mots[0]["place"] == "auto" and mots[0]["motif"] == ""
        assert client.get("/registre/sejours/INCONNU/livre-or", headers=COMMUN).status_code == 404
        # sans_sejour : tout le reste, dont le mot à J+2 et l'autre chambre
        sans = client.get("/registre/livre-or", params={"sans_sejour": 1}, headers=COMMUN)
        assert sans.status_code == 200
        assert sorted(m["message"] for m in sans.json()) == sorted([
            "Mot à J+2", "Mot d'une autre chambre", "Mot d'une non-invitée", "Mot sans signataire reconnu"])
        assert client.get("/registre/livre-or", headers=COMMUN).status_code == 400


def test_313_chambre_du_sejour_acceptee_par_nom_ou_identifiant(c, monkeypatch):  # noqa: F811
    ident = _paul(c)
    _mot(c, "Paul MARTIN", "2026-11-21", "Par le nom", "Chambre d'Ami")
    _mot(c, "Paul MARTIN", "2026-11-22", "Par l'identifiant", "ami")
    with _client(c, monkeypatch) as client:
        client.put("/registre/sejours/01CH", headers=COMMUN, json=_sejour(invites=[{"nom": "Paul MARTIN", "personne_id": ident}]))
        assert len(client.get("/registre/sejours/01CH/livre-or", headers=COMMUN).json()) == 2


def test_313_sejour_annule_est_inconnu(c, monkeypatch):  # noqa: F811
    ident = _paul(c)
    _mot(c, "Paul MARTIN", "2026-11-21", "Un mot")
    with _client(c, monkeypatch) as client:
        corps = _sejour(repris=False, etat="reserve", invites=[{"nom": "Paul MARTIN", "personne_id": ident}])
        client.put("/registre/sejours/01AN", headers=COMMUN, json=corps)
        assert len(client.get("/registre/sejours/01AN/livre-or", headers=COMMUN).json()) == 1
        client.put("/registre/sejours/01AN", headers=COMMUN, json={**corps, "version": 2, "etat": "annule"})
        assert client.get("/registre/sejours/01AN/livre-or", headers=COMMUN).status_code == 404
        assert [m["message"] for m in client.get("/registre/livre-or?sans_sejour=1", headers=COMMUN).json()] == ["Un mot"]


def test_313_sejour_recu_avant_la_313_reste_lisible(c, monkeypatch):  # noqa: F811
    """Un séjour reçu en 3.11 (kv sans dates) est relu dans son événement."""
    ident = _paul(c)
    _mot(c, "Paul MARTIN", "2026-11-21", "Un mot")
    with _client(c, monkeypatch) as client:
        client.put("/registre/sejours/01OLD", headers=COMMUN, json=_sejour(
            repris=False, etat="reserve", invites=[{"nom": "Paul MARTIN", "personne_id": ident}]))
        v = c.base.lire("registre_versions")
        v["01old"] = {"version": v["01old"]["version"], "etat": "reserve"}
        c.base.ecrire("registre_versions", v)
        assert len(client.get("/registre/sejours/01OLD/livre-or", headers=COMMUN).json()) == 1


def test_313_jeton_vide_porte_fermee(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch, jeton="") as client:
        for chemin in ("/registre/sejours/01X/livre-or", "/registre/livre-or?sans_sejour=1"):
            assert client.get(chemin).status_code in (401, 503)
            assert client.get(chemin, headers={"Authorization": "Bearer "}).status_code in (401, 503)
            assert client.get(chemin, headers=COMMUN).status_code in (401, 503)
            assert client.get(chemin, headers=HA).status_code in (401, 503)
    with _client(c, monkeypatch) as client:
        for chemin in ("/registre/sejours/01X/livre-or", "/registre/livre-or?sans_sejour=1"):
            assert client.get(chemin).status_code == 401
            assert client.get(chemin, headers=HA).status_code == 401
