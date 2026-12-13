"""3.21 : contrat 4 (« À traiter » lu par l'Anneau, GET /api/maison/a-traiter) et groupes pour Racines
(`groupes` sur chaque contact de /racines/contacts, GET /racines/groupes). Personnes d'essai inventées (fiches AAAA-1111 et DDDD-4444)."""
from __future__ import annotations

from app import groupes as groupes_

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401
from .test_320 import RACINES, _racines
from .test_310 import COMMUN, _client

ANNEAU = {"Authorization": "Bearer cle-anneau-essai"}


# ================================================================ groupes pour Racines

def test_contacts_portent_leurs_groupes(c, monkeypatch):  # noqa: F811
    groupes_.creer(c, "Club de lecture")
    groupes_.changer_membres(c, "Club de lecture", ["AAAA-1111", "DDDD-4444"], "ajouter")
    groupes_.changer_membres(c, "Amis", ["AAAA-1111"], "ajouter")
    with _racines(c, monkeypatch) as client:
        contacts = client.get("/racines/contacts", headers=RACINES).json()["contacts"]
        assert all(isinstance(x["groupes"], list) for x in contacts)
        par_uid = {x["uid"]: x["groupes"] for x in contacts}
        assert par_uid["AAAA-1111"] == ["Amis", "Club de lecture", "Urgence"]       # triés
        assert par_uid["DDDD-4444"] == ["Club de lecture"]


def test_groupes_de_racines(c, monkeypatch):  # noqa: F811
    groupes_.creer(c, "Club de lecture")
    groupes_.changer_membres(c, "Club de lecture", ["AAAA-1111", "DDDD-4444"], "ajouter")
    with _racines(c, monkeypatch) as client:
        assert client.get("/racines/groupes").status_code == 401
        assert client.get("/racines/groupes", headers=COMMUN).status_code == 401          # jeton dédié seul
        r = client.get("/racines/groupes", headers=RACINES)
        assert r.status_code == 200 and set(r.json()) == {"groupes"}
        liste = r.json()["groupes"]
        assert all(set(g) == {"nom", "nombre"} for g in liste)
        noms = [g["nom"] for g in liste]
        assert noms == sorted(noms, key=str.casefold) and "Club de lecture" in noms and "Urgence" in noms
        nombre = {g["nom"]: g["nombre"] for g in liste}
        assert nombre["Club de lecture"] == 2 and nombre["Urgence"] == 1
        # même compte que les contacts rendus à Racines (fiches avec un prénom)
        contacts = client.get("/racines/contacts", headers=RACINES).json()["contacts"]
        assert nombre["Club de lecture"] == sum("Club de lecture" in x["groupes"] for x in contacts)


def test_groupes_comptent_seulement_les_fiches_avec_prenom(c):  # noqa: F811
    from app import racines
    groupes_.creer(c, "Club de lecture")
    groupes_.changer_membres(c, "Club de lecture", ["AAAA-1111", "DDDD-4444"], "ajouter")
    c.fiches()["AAAA-1111"]["prenom"] = ""            # fiche en mémoire sans prénom : ni contact, ni compte
    nombre = {g["nom"]: g["nombre"] for g in racines.groupes(c)["groupes"]}
    assert nombre["Club de lecture"] == 1 and nombre["Urgence"] == 0
    assert "AAAA-1111" not in {x["uid"] for x in racines.contacts(c)["contacts"]}


# ================================================================ contrat 4

def _attendus(c):  # noqa: F811
    from app import traiter
    return {t["cle"].replace("_", "-"): (t["nom"], t["nombre"]) for t in traiter.tuiles(c) if t["compte"]}


def test_a_traiter_acces(c, monkeypatch):  # noqa: F811
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    with _client(c, monkeypatch) as client:
        assert client.get("/api/maison/a-traiter").status_code == 401
        assert client.get("/api/maison/a-traiter", headers=COMMUN).status_code == 401      # MAISON_JETON ne suffit pas
        r = client.get("/api/maison/a-traiter", headers=ANNEAU)
        assert r.status_code == 200
        d = r.json()
        assert d["lien"] == "#/a-traiter"
        ids = {t["id"] for t in d["tuiles"]}
        assert {"icloud", "sans-groupe", "doublons", "propositions", "evenements"} <= ids
        assert not ids & {"incomplet", "sans-anniversaire", "genre"}                       # informations, pas des décisions
        attendu = _attendus(c)
        assert {t["id"]: (t["nom"], t["nombre"]) for t in d["tuiles"]} == attendu
        assert all(t["lien"] == f"#/a-traiter?tuile={t['id']}" for t in d["tuiles"])
        assert all("_" not in t["id"] for t in d["tuiles"])          # l'id doit passer le motif de AllerALaTuile


def test_a_traiter_un_geste_change_le_nombre(c, monkeypatch, services):  # noqa: F811
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    ic = services["icloud"]
    with _client(c, monkeypatch) as client:
        def nombre():
            return {t["id"]: t["nombre"] for t in client.get("/api/maison/a-traiter", headers=ANNEAU).json()["tuiles"]}
        avant = nombre()["icloud"]
        ic.modifier_sur_iphone("DDDD-4444", ic.texte("DDDD-4444").replace("+33 6 98 76 54 32", "+33 6 11 11 11 11"))
        with c.ecriture():
            from app import icloud
            icloud.relire(c)
        # Le calcul est gardé 60 s : la lecture suivante ne voit pas encore la modification relue en coulisse…
        assert nombre()["icloud"] == avant
        # …mais un geste d'écriture de l'écran l'oublie : la lecture suivante voit le nouveau nombre.
        assert client.post("/api/connexion", json={"mot_de_passe": "secret"}).status_code == 200      # session de l'écran
        point = next(p for p in client.get("/api/a-traiter").json() if p["tuile"] == "icloud")
        assert client.post(f"/api/a-traiter/{point['id']}", json={"action": "garder"}).status_code == 200
        assert nombre()["icloud"] == _attendus(c)["icloud"][1]


def test_oublier_apres_ecriture(c, monkeypatch):  # noqa: F811
    from app import main
    monkeypatch.setenv("ANNEAU_CLE", "cle-anneau-essai")
    with _client(c, monkeypatch) as client:
        client.get("/api/maison/a-traiter", headers=ANNEAU)
        appels = []
        vrai = main.A_TRAITER.oublier
        main.A_TRAITER.oublier = lambda: appels.append(1) or vrai()
        try:
            client.post("/api/connexion", json={"mot_de_passe": "secret"})          # une écriture
            appels.clear()
            client.get("/api/a-traiter")                                            # une lecture
            assert appels == []
            client.post("/api/a-traiter/inconnu:x", json={"action": "garder"})     # une écriture, même refusée
        finally:
            main.A_TRAITER.oublier = vrai
        assert appels == [1]                                      # une écriture oublie, une lecture non
