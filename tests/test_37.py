"""3.7 : GET /bastide/contacts (jeton dédié BASTIDE_CARNET_JETON, groupe iCloud demandé, champs limités, décédés exclus)
et le format lu par le connecteur de Bastide. Personnes et sociétés d'essai inventées, aucun réseau."""
from __future__ import annotations

import json

from app import config

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401

JETON = {"Authorization": "Bearer jeton-bastide-essai"}
CHAMPS = {"uid", "nom", "entreprise", "emails", "telephones"}


def _poser(c, uid, fiche):
    """Pose une fiche d'essai directement dans la base (comme la lecture d'iCloud), puis vide la mémoire."""
    c.base.executer("INSERT OR REPLACE INTO fiches (uid, href, etag, texte, fiche, photo, lu_le) VALUES (?, ?, 'e', 'x', ?, 1, '2026-12-02')",
                    (uid, f"/{uid}.vcf", json.dumps(fiche)))
    c.oublier()


def _client(c, monkeypatch, jeton="jeton-bastide-essai"):
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    object.__setattr__(c.cfg, "bastide_jeton", jeton)
    return TestClient(main.app)


def _fiches(c):
    _poser(c, "BAS-1", {"prenom": "", "nom": "", "societe": "Agence Exemple", "groupes": ["Bastide"],
                        "courriels": [{"valeur": "Gestion@Agence.example"}, {"valeur": "compta@agence.example"}],
                        "telephones": [{"valeur": "+33500000001", "affichage": "05 00 00 00 01"}, {"valeur": "+33500000002"}],
                        "adresses": [{"rue": "1 rue Inventée"}], "anniversaire": "1980-02-03", "notes": "note privée",
                        "fonction": "Directrice"})
    _poser(c, "BAS-2", {"prenom": "Ana", "nom": "TEST", "societe": "", "groupes": ["bastide", "Amis"],
                        "courriels": [], "telephones": [], "anniversaire": "1990-05-06", "notes": "autre note"})
    _poser(c, "BAS-3", {"prenom": "Hors", "nom": "GROUPE", "groupes": ["Amis"], "courriels": [{"valeur": "x@y.example"}]})
    _poser(c, "BAS-4", {"prenom": "Défunt", "nom": "TEST", "groupes": ["Bastide"], "courriels": [{"valeur": "d@y.example"}]})
    c.base.executer("INSERT INTO deces (uid, date, origine, le) VALUES (?, ?, 'main', '2026-12-01')", ("BAS-4", "2020-02-29"))
    c.oublier()


def test_37_porte_fermee_sans_jeton_ou_mauvais_jeton(c, monkeypatch):  # noqa: F811
    from app import maison
    monkeypatch.setenv("MAISON_JETON", "jeton-commun-essai")
    with _client(c, monkeypatch, jeton="") as client:                       # jeton dédié vide : fermé, même avec « Bearer »
        assert client.get("/bastide/contacts").status_code == 401
        assert client.get("/bastide/contacts", headers={"Authorization": "Bearer "}).status_code == 401
        assert client.get("/bastide/contacts", headers=JETON).status_code == 401
    with _client(c, monkeypatch) as client:
        assert client.get("/bastide/contacts").status_code == 401
        assert client.get("/bastide/contacts", headers={"Authorization": "Bearer autre"}).status_code == 401
        # ni le jeton commun ni celui de Home Assistant n'ouvrent /bastide/
        assert client.get("/bastide/contacts", headers={"Authorization": "Bearer jeton-commun-essai"}).status_code == 401
        assert client.get("/bastide/contacts", headers={"Authorization": "Bearer " + c.cfg.ha_token}).status_code == 401
        assert client.get("/bastide/contacts", headers=JETON).status_code == 200
        assert client.get("/bastide/contacts", headers=JETON).headers["cache-control"] == "no-store"
        # et le jeton de Bastide n'ouvre pas les autres portes
        assert client.get("/gazette/personnes", headers=JETON).status_code == 401
        assert client.get("/ha/contacts", headers=JETON).status_code == 401


def test_37_groupe_champs_et_decedes(c, monkeypatch):  # noqa: F811
    _fiches(c)
    with _client(c, monkeypatch) as client:
        r = client.get("/bastide/contacts", headers=JETON)
        corps = r.json()
        assert corps["groupe"] == "Bastide" and corps["nombre"] == 2
        liste = corps["contacts"]
        assert [x["uid"] for x in liste] == ["BAS-1", "BAS-2"]            # BAS-3 hors groupe, BAS-4 décédé
        assert all(set(x) == CHAMPS for x in liste)
        agence = liste[0]
        assert agence["nom"] == "Agence Exemple" and agence["entreprise"] == "Agence Exemple"
        assert agence["emails"] == ["Gestion@Agence.example", "compta@agence.example"]
        assert agence["telephones"] == ["05 00 00 00 01", "+33500000002"]
        assert liste[1]["nom"] == "Ana TEST" and liste[1]["emails"] == [] and liste[1]["entreprise"] == ""   # groupe sans casse
        brut = r.text
        for interdit in ("1980", "1990", "note privée", "autre note", "Inventée", "Directrice", "photo", "naissance", "Défunt"):
            assert interdit not in brut
        # autre groupe demandé : « Amis » (BAS-2 y est aussi, BAS-3 seul)
        amis = client.get("/bastide/contacts", params={"groupe": "amis"}, headers=JETON).json()
        assert [x["uid"] for x in amis["contacts"]] == ["BAS-2", "BAS-3"] and amis["groupe"] == "amis"
        # groupe inconnu : liste vide (200), pas une erreur
        vide = client.get("/bastide/contacts", params={"groupe": "Inconnu"}, headers=JETON)
        assert vide.status_code == 200 and vide.json()["contacts"] == []
        # groupe vide : retombe sur « Bastide »
        assert client.get("/bastide/contacts", params={"groupe": " "}, headers=JETON).json()["nombre"] == 2


def test_37_format_lu_par_le_connecteur_de_bastide(c, monkeypatch):  # noqa: F811
    """Même lecture que app/connecteurs/carnet.py de Bastide (ClientCarnet.contacts) : dict avec la clé
    « contacts », chaque élément avec uid, nom, emails, telephones, entreprise ; les e-mails sont mis en minuscules là-bas."""
    _fiches(c)
    with _client(c, monkeypatch) as client:
        brut = client.get("/bastide/contacts", params={"groupe": "Bastide"}, headers=JETON).json()
    assert isinstance(brut, dict) and isinstance(brut["contacts"], list)
    for x in brut["contacts"]:
        assert x["uid"] and isinstance(x["nom"], str) and isinstance(x["entreprise"], str)
        assert all("@" in e for e in x["emails"]) and all(isinstance(t, str) for t in x["telephones"])


def test_37_variable_et_alias(monkeypatch):
    for v in ("BASTIDE_CARNET_JETON", "CARNET_JETON_BASTIDE"):
        monkeypatch.delenv(v, raising=False)
    assert config._env("BASTIDE_CARNET_JETON") == ""
    monkeypatch.setenv("CARNET_JETON_BASTIDE", "alias")
    assert (config._env("BASTIDE_CARNET_JETON") or config._env("CARNET_JETON_BASTIDE")) == "alias"


def test_37_fiche_connexion_bastide(c, monkeypatch):  # noqa: F811
    from app import main
    main.ETAT["carnet"] = c
    d = main.SERVICES._def["bastide"]
    assert d["genre"] == "maison" and d["cible"] == "bastide" and d["lit"].startswith("Bastide vient lire")
    assert d["reglage"] == "BASTIDE_CARNET_JETON"
    object.__setattr__(c.cfg, "bastide_jeton", "")
    assert not d["regle"]()
    object.__setattr__(c.cfg, "bastide_jeton", "x")
    assert d["regle"]()
