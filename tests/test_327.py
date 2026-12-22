"""3.27.0 : fiches « Foyer » et boutons « maintenir » au Journal. Personnes inventées, sans réseau."""
from __future__ import annotations

from datetime import date

import pytest

from app import actions, alimentation, carnet as carnet_, coffre, famille, fetes, fiches as F, foyers, historique, icloud
from app import journal as j_commun, personnes, racines, sorties, temps, traiter
from app.carnet import ErreurCarnet

from .test_228 import c  # noqa: F401
from .test_326 import _client, _entrer
from .test_carnet import carte_simple, services  # noqa: F401

FIXE = "TEL;TYPE=HOME,VOICE:05 62 00 00 01\r\nBDAY:1970-05-04\r\n"


@pytest.fixture
def maison_(c, services):  # noqa: F811
    """Une fiche commune « Alix & Bruno VERNET », la fiche d'Alix, et un journal commun."""
    for uid, nom, extra in (("FOY-1", "Alix & Bruno VERNET", FIXE),
                            ("ALX-1", "Alix VERNET", "TEL;TYPE=CELL:06 11 00 00 01\r\nBDAY:1980-03-02\r\n")):
        services["icloud"].modifier_sur_iphone(uid, carte_simple(uid, nom, extra))
    with c.ecriture():
        icloud.relire(c, "test")
    c.base.executer("DELETE FROM a_traiter")
    j = historique.JournalCarnet(c.cfg.state / "journal.db")
    historique.installer(c, j)
    yield c
    historique.retirer(c)


def _points(c, motif="foyer"):
    return [p for p in traiter.liste(c) if p["motif"] == motif]


def _lignes(c, quoi):
    """Les lignes d'une sorte, la plus récente d'abord."""
    with c.base.journal_commun._connexion() as cx:  # noqa: SLF001
        return [dict(r) for r in cx.execute("SELECT * FROM lignes WHERE quoi = ? ORDER BY id DESC", (quoi,))]


def test_detection_propose_et_le_refus_est_retenu(maison_):
    c = maison_
    [p] = _points(c)
    assert p["uid"] == "FOY-1" and p["tuile"] == "foyers"
    assert [(x["nom_fiche"], x["uid"]) for x in p["donnees"]["personnes"]] == [("Alix VERNET", "ALX-1"), ("Bruno VERNET", None)]
    assert next(t for t in traiter.tuiles(c) if t["cle"] == "foyers")["nombre"] == 1
    actions.repondre(c, p["id"], "ignorer")
    c.oublier()
    assert not _points(c) and not c.fiches()["FOY-1"].get("foyer")


@pytest.mark.parametrize("prenom,nom,attendu", [
    ("Alix et Bruno VERNET", "", True), ("", "M. et Mme VERNET", True), ("Mr & Mrs", "Vernet", True),
    ("Alix", "& Bruno VERNET", True), ("Alix & Bruno", "Le Goff", True),
    ("", "VERNET & Fils", False), ("", "Vernet et Cie", False), ("Etienne", "VERNET", False), ("Alix", "VERNET", False),
])
def test_detection_des_noms(prenom, nom, attendu):
    assert bool(foyers.noms_du_foyer({"prenom": prenom, "nom": nom})) is attendu


def test_nom_de_famille_en_plusieurs_mots():
    assert foyers.noms_du_foyer({"prenom": "Alix &", "nom": "Bruno VERNET"})[0] == [("Alix", "VERNET"), ("Bruno", "VERNET")]
    assert foyers.noms_du_foyer({"prenom": "Alix & Bruno", "nom": "Le Goff"})[0] == [("Alix", "Le Goff"), ("Bruno", "Le Goff")]


def test_foyer_cree_membres_puis_defait(maison_, services):  # noqa: F811
    c = maison_
    [p] = _points(c)
    actions.repondre(c, p["id"], "marquer")
    assert c.fiches()["FOY-1"]["foyer"] and not _points(c)
    foyers.ajouter(c, "FOY-1", "ALX-1")
    res = foyers.creer_membre(c, "FOY-1", "Bruno", "VERNET")
    bruno = res["uid"]
    assert foyers.carte(c)["FOY-1"] == ["ALX-1", bruno]
    cree = c.fiches()[bruno]
    assert cree["prenom"] == "Bruno" and not cree["telephones"] and not cree["adresses"]
    assert any("Bruno" in texte for _, texte in services["icloud"].cartes.values())
    with pytest.raises(ErreurCarnet):
        foyers.creer_membre(c, "FOY-1", "Alix", "VERNET")          # la fiche existe : à ajouter, pas à doubler
    with pytest.raises(ErreurCarnet):
        foyers.marquer(c, "ALX-1")                                  # un membre ne devient pas un foyer
    with pytest.raises(ErreurCarnet):
        foyers.ajouter(c, "FOY-1", "FOY-1")
    avant = dict(c.fiches()["FOY-1"])
    foyers.defaire(c, "FOY-1")
    assert not c.fiches()["FOY-1"].get("foyer") and not foyers.carte(c)
    assert {k: v for k, v in c.fiches()["FOY-1"].items()} == {k: v for k, v in avant.items() if k != "foyer"}
    # « Annuler » au Journal remet le foyer et ses membres
    ligne = _lignes(c, "foyer")[0]
    assert ligne["annulable"] and not ligne["maintenir"]
    c.base.journal_commun.annuler(ligne["id"])
    assert foyers.carte(c)["FOY-1"] == ["ALX-1", bruno]


def test_annuler_un_ajout_demande_de_maintenir(maison_):
    c = maison_
    foyers.marquer(c, "FOY-1")
    marque = _lignes(c, "foyer")[0]
    foyers.ajouter(c, "FOY-1", "ALX-1")
    ajout = _lignes(c, "foyer")[0]
    assert marque["maintenir"] and ajout["maintenir"]
    with pytest.raises(j_commun.PlusAnnulable):                      # le foyer a changé depuis
        c.base.journal_commun.annuler(marque["id"])
    c.base.journal_commun.annuler(ajout["id"])
    assert foyers.carte(c)["FOY-1"] == []
    c.base.journal_commun.annuler(marque["id"])
    assert not c.fiches()["FOY-1"].get("foyer")


def test_lecture_seule_lie_mais_ne_cree_pas(maison_):
    import dataclasses
    c = maison_
    c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
    foyers.marquer(c, "FOY-1")
    foyers.ajouter(c, "FOY-1", "ALX-1")
    n = len(c.fiches())
    with pytest.raises(carnet_.LectureSeule):
        foyers.creer_membre(c, "FOY-1", "Bruno", "VERNET")
    assert len(c.fiches()) == n


def test_foyer_absent_des_listes_de_personnes(maison_):
    c = maison_
    c.base.executer("INSERT INTO liaisons(uid, service, ext_id, statut, le) VALUES ('FOY-1','immich','im-foy','confirmee','x')")
    c.oublier()
    pid = personnes.de(c, "FOY-1")
    foyers.marquer(c, "FOY-1", confirme=True)
    foyers.ajouter(c, "FOY-1", "ALX-1")
    nom = "Alix & Bruno VERNET"
    for liste in (sorties.ha_personnes(c)["personnes"], sorties.gazette_personnes(c)["personnes"],
                  sorties.registre_personnes(c)["personnes"], sorties.douze_points_personnes(c)["personnes"],
                  sorties.sillage_personnes(c)["personnes"], racines.contacts(c)["contacts"],
                  sorties.ha_anniversaires(c)["anniversaires"]):
        assert not any(nom in str(x) or pid == x.get("personne_id") for x in liste)
    with pytest.raises(LookupError):
        sorties.ha_invite(c, nom)
    assert not any(x["personne_id"] == pid for x in sorties.ha_contacts(c)["contacts"])
    fiche = next(x for x in sorties.ha_contacts(c, avec_foyers=True)["contacts"] if x["personne_id"] == pid)
    assert fiche["foyer"] and fiche["membres"] == [personnes.de(c, "ALX-1")]
    assert fiche["naissance"] is None and fiche["jour"] is None and fiche["proche"] is False
    assert not any(a["uid"] == "FOY-1" for a in famille.fetes_a_ecrire(c))
    assert not [p for p in traiter.liste(c) if p.get("uid") == "FOY-1" and p["motif"] in ("genre", "foyer", "doublon")]
    with pytest.raises(ErreurCarnet):
        actions.fusionner(c, "ALX-1", "FOY-1", {})


def test_alimentation_lue_sur_les_membres_jamais_recopiee(maison_):
    c = maison_
    foyers.marquer(c, "FOY-1")
    foyers.ajouter(c, "FOY-1", "ALX-1")
    alimentation.definir(c, "ALX-1", {"allergies": "arachide"})
    d = foyers.fiche(c, "FOY-1")
    assert d["foyer"] and d["membres"][0]["alimentation"]["allergies"] == ["arachide"]
    assert alimentation.de_personne(c, personnes.de(c, "FOY-1")) is None
    assert [p["nom_fiche"] for p in d["proposes"]] == ["Bruno VERNET"]
    assert foyers.fiche(c, "ALX-1")["membre_de"] == [{"uid": "FOY-1", "nom": c.fiches()["FOY-1"]["prenom"] + " " + c.fiches()["FOY-1"]["nom"]}]


def test_api_du_foyer(maison_, monkeypatch):
    c = maison_
    with _client(c, monkeypatch) as client:
        _entrer(client)
        assert client.post("/api/contacts/FOY-1/foyer").status_code == 200
        assert client.post("/api/contacts/FOY-1/foyer/membres", json={"membre": "ALX-1"}).status_code == 200
        d = client.get("/api/contacts/FOY-1").json()
        assert d["foyer"] and [m["uid"] for m in d["membres"]] == ["ALX-1"]
        liste = {x["uid"]: x for x in client.get("/api/contacts").json()}
        assert liste["FOY-1"]["foyer"] and liste["FOY-1"]["membres"] == ["ALX-1"] and not liste["ALX-1"]["foyer"]
        assert client.post("/api/contacts/FOY-1/foyer/retirer", json={"membre": "ALX-1"}).status_code == 200
        assert client.post("/api/contacts/FOY-1/foyer/defaire").status_code == 200
        assert client.post("/api/contacts/FOY-1/foyer/defaire").status_code == 400


def test_annuler_qui_efface_une_date_demande_de_maintenir(maison_):
    """Reste C6 : une ligne d'écriture automatique dont la valeur d'avant était vide."""
    c = maison_
    le = temps.iso(temps.maintenant())
    c.base.noter_automatique(le, "icloud", "fete", "ALX-1", None, "--03-02")
    c.base.noter_automatique(le, "icloud", "fete", "FOY-1", "--01-01", "--03-02")
    neuve, remplacee = sorted(_lignes(c, "automatique"), key=lambda l: l["id"])
    assert neuve["maintenir"] and not remplacee["maintenir"]
    # une ligne écrite avant la 3.27 (sans « maintenir ») est rattrapée à la reprise
    j = c.base.journal_commun
    with j._transaction() as cx:  # noqa: SLF001
        cx.execute("UPDATE lignes SET maintenir = 0")
    historique.verifier_lignes(c, j)
    assert [bool(l["maintenir"]) for l in sorted(_lignes(c, "automatique"), key=lambda l: l["id"])] == [True, False]


# ---------------------------------------------------------------- relecture

def test_les_tables_de_prenoms_ne_sont_jamais_touchees():
    assert fetes.pour("Julien") == "--08-02" and fetes.pour("Julienne") == "--02-16"


def _foyer(c, *membres):
    foyers.marquer(c, "FOY-1", confirme=True)
    for m in membres:
        foyers.ajouter(c, "FOY-1", m)
    return personnes.de(c, "FOY-1")


def test_allergies_d_un_foyer_reunion_des_membres(maison_):
    c = maison_
    pid = _foyer(c)
    lire = lambda: sorties.ha_aliments(c, pid)  # noqa: E731
    assert lire()["statut"] == "inconnu" and sorties.ha_allergies(c, pid)["allergies"] == "inconnu"   # sans membre
    alimentation.definir(c, "FOY-1", {"aucune": True})
    assert lire()["statut"] == "inconnu" and not lire()["aucune"]     # jamais « aucune » depuis le foyer seul
    bruno = foyers.creer_membre(c, "FOY-1", "Bruno", "VERNET")["uid"]
    foyers.ajouter(c, "FOY-1", "ALX-1")
    alimentation.definir(c, "ALX-1", {"aucune": True})
    assert lire()["statut"] == "inconnu"                              # un membre inconnu
    alimentation.definir(c, bruno, {"aucune": True})
    assert lire()["statut"] == "aucune"
    alimentation.definir(c, "ALX-1", {"allergies": "arachide"})
    alimentation.definir(c, bruno, {"intolerances": "lactose"})
    alimentation.definir(c, "FOY-1", {"allergies": "kiwi"})           # posée avant, pas encore reportée
    r = lire()
    assert r["statut"] == "a_connaitre" and set(r["allergies"]) == {"arachide", "kiwi"} and r["intolerances"] == ["lactose"]
    assert sorties.ha_allergies(c, pid)["allergies"] == "a_connaitre"
    assert sorties.ha_allergies(c, nom="Alix & Bruno VERNET")["personne_id"] == pid      # réservation au nom du foyer
    assert pid not in [p["personne_id"] for p in sorties.ha_aliments_annuaire(c)["personnes"]]


def test_allergies_d_un_foyer_par_les_routes(maison_, monkeypatch):
    c = maison_
    pid = _foyer(c, "ALX-1")
    alimentation.definir(c, "ALX-1", {"allergies": "arachide"})
    ha, reg = {"Authorization": "Bearer jeton-ha"}, {"Authorization": "Bearer jeton-commun-essai"}
    with _client(c, monkeypatch) as client:
        assert client.get("/ha/aliments", params={"personne_id": pid}, headers=ha).json()["allergies"] == ["arachide"]
        assert client.get("/ha/allergies", params={"personne_id": pid}, headers=ha).json()["allergies"] == "a_connaitre"
        r = client.get("/registre/aliments", params={"personne_id": pid}, headers=reg)
        assert r.status_code == 200 and r.json()["allergies"] == ["arachide"], r.text
        for chemin, jeton in (("/registre/aliments", reg), ("/ha/aliments", ha)):       # 3.27.1
            d = client.get(chemin, params={"personne_id": pid}, headers=jeton).json()
            assert d["foyer"] is True and d["membres"] == [personnes.de(c, "ALX-1")]
            un = client.get(chemin, params={"personne_id": personnes.de(c, "ALX-1")}, headers=jeton).json()
            assert "foyer" not in un and "membres" not in un
        m = client.post("/ha/aliments/modifier", headers=ha,
                        json={"operation": "essai-foyer-1", "personne_id": pid, "ajouts": {"allergies": ["kiwi"]}})
        assert m.status_code == 409 and "foyer" in m.json()["detail"]


def test_accueil_du_coffre_remplace_le_foyer_par_ses_membres(maison_):
    c = maison_
    pid = _foyer(c, "ALX-1")
    alimentation.definir(c, "ALX-1", {"allergies": "arachide"})
    jour = date(2026, 12, 22)
    c.base.ecrire("registre_versions", {"s1": {"arrivee": "2026-12-23", "depart": "2026-12-24", "invites": [pid]}})
    texte = coffre.accueil(c, {}, {}, {}, jour)
    assert "Alix VERNET : allergies : arachide" in texte and "& " not in texte.split("## Prochains séjours")[1]


def test_marquer_annonce_ce_que_la_fiche_porte(maison_):
    c = maison_
    alimentation.definir(c, "FOY-1", {"allergies": "kiwi"})
    c.base.executer("INSERT INTO liaisons(uid, service, ext_id, statut, le) VALUES ('FOY-1','immich','im-foy','confirmee','x')")
    c.oublier()
    r = foyers.marquer(c, "FOY-1")
    assert not r["ok"] and len(r["a_confirmer"]) == 2 and not c.fiches()["FOY-1"].get("foyer")
    assert foyers.marquer(c, "FOY-1", confirme=True)["ok"] and c.fiches()["FOY-1"]["foyer"]


def test_creation_d_un_membre_puis_ajout_en_echec_donne_l_identifiant(maison_, monkeypatch):
    c = maison_
    _foyer(c)

    def echec(*a, **k):
        raise ErreurCarnet("panne inventée")
    monkeypatch.setattr(foyers, "ajouter", echec)
    with pytest.raises(ErreurCarnet) as err:
        foyers.creer_membre(c, "FOY-1", "Bruno", "VERNET")
    [uid] = [u for u, f in c.fiches().items() if f["prenom"] == "Bruno"]
    assert uid in str(err.value)


def test_contacts_exterieurs_personnes_seulement(maison_, monkeypatch):
    c = maison_
    pid = _foyer(c, "ALX-1")
    ha = {"Authorization": "Bearer jeton-ha"}
    with _client(c, monkeypatch) as client:
        sans = client.get("/ha/contacts", headers=ha).json()["contacts"]
        avec = client.get("/ha/contacts?foyers=1", headers=ha).json()["contacts"]
    assert pid not in [p["personne_id"] for p in sans] and len(avec) == len(sans) + 1
    assert all("foyer" not in p for p in sans)
    assert next(p for p in avec if p["personne_id"] == pid)["membres"] == [personnes.de(c, "ALX-1")]


@pytest.mark.parametrize("fiche_", [
    {"prenom": "", "nom": "Moët & Chandon"}, {"prenom": "Moët", "nom": "& Chandon"},
    {"prenom": "", "nom": "Agence Dupont & Durand"}, {"prenom": "Sophie", "nom": "Martin (et Paul)"},
    {"prenom": "Paul", "nom": "Durand / Bureau"}, {"prenom": "Alix & Bruno", "nom": "Vernet", "societe": "Atelier"},
])
def test_foyers_possibles_ecarte(fiche_):
    assert foyers.noms_du_foyer(fiche_) is None


def test_cle_foyer_jamais_ecrite(maison_, services):  # noqa: F811
    c = maison_
    _foyer(c)
    f = c.fiche("FOY-1")
    assert f["foyer"]
    assert "foyer" not in F.preparer(f, c.cfg.region)
    with c.ecriture():
        icloud.ecrire(c, "FOY-1", {**f, "notes": "essai"}, motif="essai")
    assert not any("foyer" in texte.lower() for _, texte in services["icloud"].cartes.values())
