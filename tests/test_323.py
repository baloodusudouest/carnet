"""3.23 : « Racines au lieu de Treemich, partout ». carnet ne lit l'arbre que dans Gramps Web (Racines) et n'y écrit
jamais ; les valeurs de la base passent à « arbre » (schéma 15) ; échanges renommés sans compatibilité ; liens
« Ouvrir dans Racines ». Personnes et arbre INVENTÉS (dépôt public)."""
from __future__ import annotations

import json

import pytest

from . import journal_aide
from app import actions, base as base_, coffre, famille, liaisons, maison, traiter
from app.base import Base

from .test_228 import c  # noqa: F401 — fixture réutilisée (coffre Contacts compris)
from .test_carnet import services  # noqa: F401

PAUL, CLAIRE = "DDDD-4444", "AAAA-1111"
ANCIEN = "tree" + "mich"          # valeur d'avant la 3.23, écrite ainsi pour que `git grep` ne la confonde pas avec du code


# ================================================================ migration de la base (schéma 15)

def _base_322(chemin, cle: str = "") -> None:
    """Une base telle que la 3.22 la laisse : arbre_masques.<ancienne colonne>, anciennes valeurs partout."""
    b = Base(chemin, cle)
    b.executer("DROP TABLE arbre_masques")
    b.executer(f"CREATE TABLE arbre_masques ({ANCIEN} TEXT PRIMARY KEY, le TEXT NOT NULL)")
    with b.transaction() as cx:
        cx.execute(f"INSERT INTO arbre_masques({ANCIEN}, le) VALUES ('t-rose', '2026-12-01')")
        for uid, service, ext in (("u1", ANCIEN, "t-claire"), ("u1", "immich", "im-claire"), ("u2", ANCIEN, "t-paul")):
            cx.execute("INSERT INTO liaisons(uid, service, ext_id, statut, le) VALUES (?,?,?,'confirmee','2026-12-01')",
                       (uid, service, ext))
        cx.execute("INSERT INTO refus(uid, service, ext_id) VALUES ('u3', ?, 't-autre')", (ANCIEN,))
        cx.execute("INSERT INTO automatiques(le, service, sujet, cible, avant, apres) VALUES "
                   "('2026-11-01', ?, 'mariage', 't-claire|t-paul', NULL, '2010-06-12')", (ANCIEN,))
        cx.execute("INSERT INTO automatiques(le, service, sujet, cible, avant, apres) VALUES "
                   "('2026-11-02', 'icloud', 'fete', 'u1', NULL, '--08-11')")
        cx.execute("INSERT INTO deces(uid, date, origine, le) VALUES ('u2', '2024-02-03', ?, '2026-12-01')", (ANCIEN,))
        cx.execute("INSERT INTO deces(uid, date, origine, le) VALUES ('u4', NULL, 'main', '2026-12-01')")
        cx.execute("INSERT INTO genres(uid, genre, origine, le) VALUES ('u1', 'femme', ?, '2026-12-01')", (ANCIEN,))
        cx.execute("INSERT INTO attentes(groupe, info) VALUES ('Famille', ?)", (ANCIEN,))
        cx.execute("INSERT INTO attentes(groupe, info) VALUES ('Famille', 'immich')")
        cx.execute("INSERT INTO exceptions(uid, info, le) VALUES ('u1', ?, '2026-12-01')", (ANCIEN,))
        cx.execute("INSERT INTO ignores(motif, cle, le) VALUES ('nom', ?, '2026-12-01')", (f"u1|{ANCIEN}|Claire Martin",))
        cx.execute("INSERT INTO ignores(motif, cle, le) VALUES ('nom', 'u1|immich|Claire Martin', '2026-12-01')")
        cx.execute("INSERT INTO ignores(motif, cle, le) VALUES (?, 'u1|homme|femme', '2026-12-01')", (f"genre_{ANCIEN}",))
        cx.execute("INSERT INTO ignores(motif, cle, le) VALUES ('mariage_different', 'a|b|x', '2026-12-01')")
        cx.execute("INSERT INTO ignores(motif, cle, le) VALUES ('doublon', 'u1|u2', '2026-12-01')")
        cx.execute("INSERT INTO kv(cle, valeur) VALUES (?, 'true')", (f"genre_{ANCIEN}_coupe",))
        cx.execute("INSERT INTO kv(cle, valeur) VALUES ('auto_famille', 'true')")
    b.cx.execute("PRAGMA user_version = 14")
    b.fermer()


def _etat(b: Base) -> dict:
    return {t: sorted(tuple(r) for r in b.tous(f'SELECT * FROM "{t}"'))
            for t in ("arbre_masques", "liaisons", "refus", "deces", "genres", "attentes", "exceptions", "ignores", "kv")} | \
        {"automatiques": sorted((r["service"], r["sujet"], r["cible"]) for r in b.tous("SELECT * FROM automatiques"))}


@pytest.mark.parametrize("cle", ["", "clé d'essai"])
def test_323_migration_d_une_base_322(tmp_path, cle):
    """En clair et chiffrée (SQLCipher, même voie que les migrations existantes) ; idempotente."""
    chemin = tmp_path / "carnet2.db"
    _base_322(chemin, cle)
    b = Base(chemin, cle)
    assert b.un("PRAGMA user_version")[0] == base_.VERSION == 16
    assert [r[1] for r in b.tous("PRAGMA table_info(arbre_masques)")] == ["arbre", "le"]
    assert [r["arbre"] for r in b.tous("SELECT arbre FROM arbre_masques")] == ["t-rose"]
    assert sorted((r["uid"], r["service"], r["ext_id"]) for r in b.tous("SELECT * FROM liaisons")) == \
        [("u1", "arbre", "t-claire"), ("u1", "immich", "im-claire"), ("u2", "arbre", "t-paul")]
    assert [tuple(r) for r in b.tous("SELECT * FROM refus")] == [("u3", "arbre", "t-autre")]
    assert sorted(r["service"] for r in b.tous("SELECT service FROM automatiques")) == ["arbre", "icloud"]
    assert {r["uid"]: r["origine"] for r in b.tous("SELECT * FROM deces")} == {"u2": "arbre", "u4": "main"}
    assert [r["origine"] for r in b.tous("SELECT origine FROM genres")] == ["arbre"]
    assert sorted(r["info"] for r in b.tous("SELECT info FROM attentes")) == ["arbre", "immich"]
    assert [r["info"] for r in b.tous("SELECT info FROM exceptions")] == ["arbre"]
    assert sorted((r["motif"], r["cle"]) for r in b.tous("SELECT * FROM ignores")) == \
        [("doublon", "u1|u2"), ("nom", "u1|arbre|Claire Martin"), ("nom", "u1|immich|Claire Martin")]
    assert b.lire(f"genre_{ANCIEN}_coupe") is None and b.lire("auto_famille") is True
    # Plus aucune ancienne valeur nulle part
    for table in ("liaisons", "refus", "automatiques", "deces", "genres", "attentes", "exceptions", "ignores", "kv"):
        assert ANCIEN not in json.dumps([list(r) for r in b.tous(f'SELECT * FROM "{table}"')], ensure_ascii=False)
    avant = _etat(b)
    assert b._migrer_arbre() == 0                                             # idempotente
    b.fermer()
    b = Base(chemin, cle)                                                     # rouvrir ne change rien
    assert _etat(b) == avant
    b.fermer()


def test_323_base_neuve_deja_au_bon_schema(tmp_path):
    b = Base(tmp_path / "neuve.db")
    assert [r[1] for r in b.tous("PRAGMA table_info(arbre_masques)")] == ["arbre", "le"]
    assert b._migrer_arbre() == 0
    b.fermer()


# ================================================================ jamais d'écriture dans l'arbre

def test_323_aucune_ecriture_dans_l_arbre(c, services):  # noqa: F811
    """Toutes les synchronisations, la nuit et les gestes d'À traiter : aucune requête d'écriture vers Gramps."""
    from app import connexion, genres, nuit, photos
    tm = services["arbre"]
    tm.mariages[("t-claire", "t-paul")] = "2010-06-12"
    tm.deces["t-paul"] = "2024-02-03"
    liaisons.lier(c, CLAIRE, "arbre", "t-claire")
    liaisons.lier(c, PAUL, "arbre", "t-paul")
    liaisons.lier(c, PAUL, "immich", "im-paul")
    famille.regler(c, "famille", True)
    genres.definir(c, CLAIRE, "homme")
    for s in ("arbre", "immich", "icloud"):
        connexion.synchroniser(c, s)
    nuit.passer(c, "test")
    photos.poser(c, PAUL, "p1")
    assert c.fiche(PAUL)["mariage"] == "2010-06-12" and c.fiche(PAUL)["deces"] == "2024-02-03"    # arbre → iCloud
    assert tm.ecrits == []
    # Le client de l'arbre n'a plus aucune méthode d'écriture
    for geste in ("maj_naissance", "maj_mariage", "maj_deces", "maj_genre", "renommer", "creer_couple",
                  "importer_vignette", "exporter_gedcom"):
        assert not hasattr(c.arbre(), geste)
    assert not hasattr(c, "arbre_ecrit") and not hasattr(c, "exiger_arbre") and not hasattr(c, "treem" + "ich")


def test_323_anciens_gestes_repondent_se_corrige_dans_racines(c, services):  # noqa: F811
    """Un point « nom à reporter » dans l'arbre et une écriture automatique faite dans l'arbre avant la 3.15 :
    « Se corrige dans Racines. », sans erreur et sans rien écrire."""
    tm = services["arbre"]
    tm.autres = [{"id": "t-jo", "name": "Jo MARTEN", "gender": "MALE"}]
    _ecrire = actions.valider
    f = c.fiche(PAUL)
    f["prenom"] = "Paulo"
    _ecrire(c, PAUL, f, etag_vu=actions._etag(c, PAUL))
    liaisons.lier(c, PAUL, "arbre", "t-paul")
    liaisons.donnees(c, rafraichir=True)
    [p] = [x for x in traiter.liste(c) if x["motif"] == "nom" and x["donnees"]["service"] == "arbre"]
    assert p["tuile"] == "arbre"
    assert actions.repondre(c, p["id"], "renommer") == {"ok": True, "message": "Se corrige dans Racines."}
    assert [x for x in traiter.liste(c) if x["motif"] == "nom"]                 # le point reste (ou « Ignorer »)
    c.base.executer("INSERT INTO automatiques(le, service, sujet, cible, avant, apres) VALUES "
                    "('2026-11-01', 'arbre', 'mariage', 't-claire|t-paul', NULL, '2010-06-12')")
    j = next(x for x in journal_aide.automatiques(c) if x["service"] == "arbre")
    assert j["defaisable"] is False
    r = famille.defaire(c, j["id"])
    assert r["message"] == "Se corrige dans Racines." and r["defaite"] is False
    assert tm.ecrits == [] and not next(x for x in journal_aide.automatiques(c) if x["service"] == "arbre")["defaite"]


# ================================================================ échanges avec les autres applis

def _client(c, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    monkeypatch.setenv("RACINES_CARNET_JETON", "jeton-racines-essai")
    import dataclasses
    c.cfg = dataclasses.replace(c.cfg, racines_jeton="jeton-racines-essai")
    return TestClient(main.app)


def test_323_echanges_renommes(c, services, monkeypatch):  # noqa: F811
    liaisons.lier(c, CLAIRE, "arbre", "t-claire")
    liaisons.lier(c, CLAIRE, "immich", "im-claire")          # invitée possible pour /ha/invite
    r_ = {"Authorization": "Bearer jeton-racines-essai"}
    ha = {"Authorization": "Bearer jeton-ha"}
    with _client(c, monkeypatch) as client:
        contacts = client.get("/ha/contacts", headers=ha).json()["contacts"]
        claire = next(x for x in contacts if x["carnet_id"] == CLAIRE)
        assert claire["arbre_id"] == "t-claire" and not any(ANCIEN in k for x in contacts for k in x)
        invite = client.get("/ha/invite", params={"nom": "Claire MARTIN"}, headers=ha).json()
        assert invite["arbre_id"] == "t-claire" and not any(ANCIEN in k for k in invite)
        rc = client.get("/racines/contacts", headers=r_).json()["contacts"]
        assert next(x for x in rc if x["uid"] == CLAIRE)["arbre"] == "t-claire"
        assert not any(ANCIEN in k for x in rc for k in x)
        # POST /racines/liaison et /racines/deliaison : champ « arbre »
        assert client.post("/racines/liaison", headers=r_, json={"uid": PAUL, "arbre": "t-paul"}).json() == {"ok": True}
        assert c.liaison(PAUL)["arbre"] == "t-paul"
        assert client.post("/racines/liaison", headers=r_, json={"uid": PAUL, ANCIEN: "t-paul"}).status_code == 400
        assert client.post("/racines/deliaison", headers=r_, json={"uid": PAUL, "arbre": "t-paul"}).json()["retire"] is True
        assert "arbre" not in c.liaison(PAUL)
        # Tuile d'« À traiter » publiée pour l'Anneau (contrat 4) : id « arbre »
        from app import main
        ids = {t["cle"] for t in traiter.tuiles(c)}
        assert "arbre" in ids and ANCIEN not in ids and ANCIEN not in json.dumps(main._tuiles_a_traiter())


def test_323_fiche_ouvrir_dans_racines(c, services, monkeypatch):  # noqa: F811
    """Adresse de la fiche dans Racines : annuaire « Racines » + #/personne/<poignée Gramps> (route de Racines)."""
    from app import main
    liaisons.lier(c, CLAIRE, "arbre", "t-claire")
    liaisons.donnees(c, rafraichir=True)
    ancien = main.ANNUAIRE
    try:
        with _client(c, monkeypatch) as client:
            main.ETAT["sessions"].connecte = lambda cookies: True
            main.ANNUAIRE = maison.Annuaire(jeton="", lire=lambda: [])          # Anneau inconnu : pas de lien
            assert client.get(f"/api/contacts/{CLAIRE}").json()["arbre"] == \
                {"id": "t-claire", "masque": False, "racines": ""}
            main.ANNUAIRE = maison.Annuaire(jeton="j", lire=lambda: [{"nom": "Racines", "locale": "http://racines.exemple"}])
            f = client.get(f"/api/contacts/{CLAIRE}").json()
            assert f["arbre"]["racines"] == "http://racines.exemple/#/personne/h-t-claire"
            assert f["liaisons"]["arbre"]["id"] == "t-claire" and f["genre"]["arbre"] == ""
            assert client.get(f"/api/contacts/{PAUL}").json()["arbre"] is None
            # Arbre pas encore lu : l'accueil de Racines
            c.oublier("liens")
            assert client.get(f"/api/contacts/{CLAIRE}").json()["arbre"]["racines"] == "http://racines.exemple/"
            assert client.put("/api/arbre/masques/t-claire", json={"masque": True}).json() == {"arbre": "t-claire", "masque": True}
    finally:
        main.ANNUAIRE = ancien


def test_323_note_du_coffre_ouvrir_dans_racines(c, services, monkeypatch):  # noqa: F811
    liaisons.lier(c, CLAIRE, "arbre", "t-claire")
    liaisons.lier(c, PAUL, "arbre", "t-paul")
    liaisons.donnees(c, rafraichir=True)
    monkeypatch.setattr(coffre, "_annuaire", lambda: maison.Annuaire(
        jeton="j", lire=lambda: [{"nom": "Racines", "locale": "http://racines.exemple"}]))
    coffre.synchroniser(c)
    textes = "\n".join(p.read_text(encoding="utf-8") for p in (c.cfg.contacts / "Personnes").rglob("*.md"))
    assert "[Ouvrir dans Racines](http://racines.exemple/#/personne/h-t-claire)" in textes
    assert ANCIEN not in textes.lower()


def test_323_fiche_connexion_racines(c):  # noqa: F811
    from app import connexion, main
    # 3.26.0 : « Arbre (Racines) » et « Racines » ne font plus qu'une fiche
    assert main.FICHE_DE_CLE["arbre"] == "racines" and ANCIEN not in main.FICHE_DE_CLE
    assert connexion.SERVICES["arbre"][0] == "Arbre (Racines)" and ANCIEN not in connexion.SERVICES
    assert connexion.SERVICES["contacts"][1] == "Écrire les notes du coffre Contacts (Nexlore)"
    fiche = next(f for f in main.SERVICES.ids() if f == "racines")
    assert "arbre" not in main.SERVICES.ids() and main.SERVICES._def[fiche]["nom"] == "Racines" and "CARNET_GRAMPS_PASSWORD" in main.SERVICES._def[fiche]["reglage"]
