"""3.20 : portes pour Racines (/racines/, jeton DÉDIÉ RACINES_CARNET_JETON) : contacts, liaison à l'arbre et son
retrait, date tranchée écrite dans iCloud. Fiches d'essai inventées (Claire et Paul MARTIN)."""
from __future__ import annotations

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401
from .test_310 import COMMUN, HA, _client

RACINES = {"Authorization": "Bearer jeton-racines-essai"}


def _racines(c, monkeypatch):  # noqa: F811
    import dataclasses
    c.cfg = dataclasses.replace(c.cfg, racines_jeton="jeton-racines-essai")
    return _client(c, monkeypatch)


def _contact(client, nom):
    return next(x for x in client.get("/racines/contacts", headers=RACINES).json()["contacts"] if x["nom"] == nom)


def test_portes_de_racines(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:                    # jeton dédié vide : porte fermée, même au jeton commun
        assert client.get("/racines/contacts", headers=COMMUN).status_code == 401
    with _racines(c, monkeypatch) as client:
        for appel in (lambda h: client.get("/racines/contacts", headers=h),
                      lambda h: client.post("/racines/liaison", json={}, headers=h),
                      lambda h: client.post("/racines/deliaison", json={}, headers=h),
                      lambda h: client.post("/racines/date", json={}, headers=h)):
            assert appel({}).status_code == 401
            assert appel(HA).status_code == 401
            assert appel(COMMUN).status_code == 401              # le jeton commun n'ouvre pas l'écriture dans iCloud


def test_contacts_liaison_retrait_et_date(c, monkeypatch):  # noqa: F811
    with _racines(c, monkeypatch) as client:
        paul = _contact(client, "Paul MARTIN")
        assert set(paul) == {"uid", "nom", "prenom", "nom_famille", "naissance", "decede", "deces", "treemich",
                             "immich_id", "proche", "groupes"}
        assert paul["treemich"] == "" and paul["nom_famille"] == "MARTIN"
        assert client.post("/racines/liaison", headers=RACINES,
                           json={"uid": paul["uid"], "treemich": "g-paul"}).status_code == 200
        assert _contact(client, "Paul MARTIN")["treemich"] == "g-paul"
        claire = _contact(client, "Claire MARTIN")
        refus = client.post("/racines/liaison", headers=RACINES, json={"uid": claire["uid"], "treemich": "g-paul"})
        assert refus.status_code >= 400                                  # déjà liée à un autre contact
        # retrait (Annuler dans Racines) : seulement si c'est bien cette liaison, et sans refus noté
        r = client.post("/racines/deliaison", headers=RACINES, json={"uid": paul["uid"], "treemich": "g-autre"})
        assert r.json()["retire"] is False and _contact(client, "Paul MARTIN")["treemich"] == "g-paul"
        r = client.post("/racines/deliaison", headers=RACINES, json={"uid": paul["uid"], "treemich": "g-paul"})
        assert r.json()["retire"] is True and _contact(client, "Paul MARTIN")["treemich"] == ""
        assert not c.base.un("SELECT 1 FROM refus WHERE uid = ? AND ext_id = 'g-paul'", (paul["uid"],))
        assert client.post("/racines/liaison", headers=RACINES,
                           json={"uid": claire["uid"], "treemich": "g-paul"}).status_code == 200

        # date : la valeur vue doit être celle de carnet, sinon rien n'est écrit
        attendu = paul["naissance"]
        change = client.post("/racines/date", headers=RACINES, json={"uid": paul["uid"], "champ": "naissance",
                                                                    "date": "1980-04-02", "attendu": "1911-01-01"})
        assert change.status_code >= 400 and "changé" in change.json()["detail"]
        d = client.post("/racines/date", headers=RACINES,
                        json={"uid": paul["uid"], "champ": "naissance", "date": "1980-04-02", "attendu": attendu})
        assert d.status_code == 200, d.text
        assert c.fiche(paul["uid"])["anniversaire"] == "1980-04-02"
        perdue = client.post("/racines/date", headers=RACINES, json={"uid": paul["uid"], "champ": "naissance",
                                                                     "date": "1900-04-02"})
        assert perdue.status_code >= 400 and c.fiche(paul["uid"])["anniversaire"] == "1980-04-02"
        assert client.post("/racines/date", headers=RACINES,
                           json={"uid": paul["uid"], "champ": "autre", "date": "1980"}).status_code >= 400
        assert client.get("/racines/rien", headers=RACINES).status_code == 404


def test_lecture_seule(c, monkeypatch):  # noqa: F811
    with _racines(c, monkeypatch) as client:
        paul = _contact(client, "Paul MARTIN")
        import dataclasses
        c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
        assert client.post("/racines/liaison", headers=RACINES,
                           json={"uid": paul["uid"], "treemich": "g-paul"}).status_code >= 400


def test_deces_recopie_de_l_arbre_jamais_rendu(c, monkeypatch):  # noqa: F811
    from app import racines
    with _racines(c, monkeypatch) as client:
        paul = _contact(client, "Paul MARTIN")
        c.base.executer("INSERT INTO deces(uid, date, origine, le) VALUES (?,?,?,?)",
                        (paul["uid"], "1999-01-01", "treemich", "2026-12-13T00:00:00"))
        assert paul["uid"] not in racines._deces_propres(c)
        assert _contact(client, "Paul MARTIN")["deces"] == ""
