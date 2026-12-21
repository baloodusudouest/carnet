"""3.14 : ranger le livre d'or depuis Registre 0.8.0 — mots groupés par signataires, rattachement à la main,
détachement, séjour annulé, changement de signataire sans doublon, suppression sans retour (même au-delà de 500),
codes 404/409/422, lecture seule, jeton vide, capacité, migration. Personnes inventées (Paul MARTIN, Claire MARTIN,
Jean-Pierre DUBOIS)."""
from __future__ import annotations

import dataclasses
import json

from app import base as base_
from app import evenements, journaux, liaisons, personnes
from app.base import Base

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401

COMMUN = {"Authorization": "Bearer jeton-commun-essai"}
HA = {"Authorization": "Bearer jeton-ha"}
TEXTE = "Un mot très secret du livre d'or"


def _client(c, monkeypatch, jeton="jeton-commun-essai"):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setenv("MAISON_JETON", jeton)
    main.ETAT["carnet"] = c
    return TestClient(main.app)


def _sejour(version=1, **plus):
    base = {"version": version, "chambre": "ami", "chambre_nom": "Chambre d'Ami", "lit": 1, "arrivee": "2026-11-20",
            "depart": "2026-11-22", "etat": "termine", "invites": [], "repris": False, "test": False}
    return base | plus


def _ids(c):
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    return {"paul": personnes.de(c, "DDDD-4444"), "claire": personnes.de(c, "AAAA-1111"),
            "jp": personnes.de(c, "BBBB-2222")}


def _mot(c, noms, le="2026-11-21", message=TEXTE, chambre=""):
    journaux.recevoir_livre(c, {"invites": noms, "message": message, "chambre": chambre, "le": le})


def _poser(client, c, rid, pid, **plus):
    corps = _sejour(invites=[{"nom": "Paul MARTIN", "personne_id": pid}], etat="reserve", **plus)
    assert client.put(f"/registre/sejours/{rid}", headers=COMMUN, json=corps).status_code == 200
    return corps


def _du_sejour(client, rid):
    return client.get(f"/registre/sejours/{rid}/livre-or", headers=COMMUN).json()


def _sans(client):
    return client.get("/registre/livre-or?sans_sejour=1", headers=COMMUN).json()


def _put(client, cle, **corps):
    return client.put(f"/registre/livre-or/{cle}/sejour", headers=COMMUN, json=corps)


def test_314_capacite(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:
        assert {"repris", "test", "livre-or-rangement"} <= set(client.get("/health").json()["capacites"])


def test_314_un_mot_a_deux_signataires_est_un_seul_mot(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN & Claire MARTIN")
    assert len(c.base.tous("SELECT id FROM livre_or")) == 2
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        mots = _du_sejour(client, "01A")
        assert len(mots) == 1
        m = mots[0]
        cles = sorted(l["cle"] for l in c.base.tous("SELECT cle FROM livre_or"))
        assert m["cles"] == cles and m["cle"] == cles[0] and m["place"] == "auto" and m["motif"] == ""
        assert sorted(s["personne_id"] for s in m["signataires"]) == sorted([ids["paul"], ids["claire"]])
        assert {s["nom"] for s in m["signataires"]} == {"Paul MARTIN", "Claire MARTIN"}
        assert _sans(client) == []
        # un geste vaut pour tout le groupe (une ligne livre_or_sejour par clé)
        _poser(client, c, "01B", ids["paul"], arrivee="2026-12-01", depart="2026-12-03")
        assert _put(client, m["cle"], sejour_id="01B", auteur="hote").status_code == 200
        assert {l["cle"] for l in c.base.tous("SELECT cle FROM livre_or_sejour WHERE sejour_id = '01b'")} == set(cles)
        assert _du_sejour(client, "01A") == []
        assert [x["place"] for x in _du_sejour(client, "01B")] == ["main"]


def test_314_la_main_l_emporte_et_ne_bouge_pas(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    _mot(c, "Paul MARTIN", message="Un autre mot, resté automatique")
    with _client(c, monkeypatch) as client:
        corps = _poser(client, c, "01A", ids["paul"])
        _poser(client, c, "01B", ids["paul"], arrivee="2026-12-01", depart="2026-12-03")
        cle = next(m["cle"] for m in _du_sejour(client, "01A") if m["message"] == TEXTE)
        assert _put(client, cle, sejour_id="01B", auteur="maitre").status_code == 200
        assert [m["message"] for m in _du_sejour(client, "01A")] == ["Un autre mot, resté automatique"]
        assert [(m["message"], m["place"]) for m in _du_sejour(client, "01B")] == [(TEXTE, "main")]
        # les dates de A changent : le mot à la main reste sur B ; l'automatique suit la règle (il sort de A, tombe sans séjour)
        client.put("/registre/sejours/01A", headers=COMMUN, json={**corps, "version": 2, "arrivee": "2026-10-01",
                                                                  "depart": "2026-10-03"})
        assert [m["message"] for m in _du_sejour(client, "01B")] == [TEXTE]
        assert _du_sejour(client, "01A") == []
        assert [m["message"] for m in _sans(client)] == ["Un autre mot, resté automatique"]
        # et les dates de B changent : toujours sur B
        client.put("/registre/sejours/01B", headers=COMMUN, json={**corps, "version": 2, "arrivee": "2027-01-01",
                                                                  "depart": "2027-01-03"})
        assert [m["message"] for m in _du_sejour(client, "01B")] == [TEXTE]


def test_314_detacher_puis_retour_automatique(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        cle = _du_sejour(client, "01A")[0]["cle"]
        r = _put(client, cle, sejour_id=None, auteur="hote")
        assert r.status_code == 200 and r.json()["sejour_id"] is None
        assert _du_sejour(client, "01A") == []
        assert _sans(client) == []                       # hors séjour à la main : pas dans la tuile
        assert c.base.un("SELECT sejour_id FROM livre_or_sejour")["sejour_id"] == ""
        assert client.delete(f"/registre/livre-or/{cle}/sejour", headers=COMMUN).status_code == 200
        assert c.base.tous("SELECT * FROM livre_or_sejour") == []
        assert [m["place"] for m in _du_sejour(client, "01A")] == ["auto"]
        # rejoué : sans effet, sans erreur
        assert client.delete(f"/registre/livre-or/{cle}/sejour", headers=COMMUN).status_code == 200


def test_314_sejour_annule_le_mot_revient_avec_son_motif(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"], arrivee="2026-10-01", depart="2026-10-03")      # le mot n'est pas dans A
        corps = _poser(client, c, "01B", ids["paul"], arrivee="2026-12-01", depart="2026-12-03")
        cle = _sans(client)[0]["cle"]
        assert _put(client, cle, sejour_id="01B", auteur="maitre").status_code == 200
        assert _sans(client) == []
        client.put("/registre/sejours/01B", headers=COMMUN, json={**corps, "version": 2, "etat": "annule"})
        assert client.get("/registre/sejours/01B/livre-or", headers=COMMUN).status_code == 404
        sans = _sans(client)
        assert len(sans) == 1 and sans[0]["cle"] == cle and sans[0]["motif"] == "sejour_annule" and sans[0]["place"] == "main"
        # on ne range pas un mot sur un séjour annulé ; effacer le choix le rend à la règle
        assert _put(client, cle, sejour_id="01B", auteur="maitre").status_code == 422
        client.delete(f"/registre/livre-or/{cle}/sejour", headers=COMMUN)
        assert [m["motif"] for m in _sans(client)] == [""]
        # séjour devenu inconnu (retiré du registre de carnet) : même motif
        _put(client, cle, sejour_id="01A", auteur="maitre")
        v = c.base.lire("registre_versions")
        del v["01a"]
        c.base.ecrire("registre_versions", v)
        assert [m["motif"] for m in _sans(client)] == ["sejour_annule"]


def test_314_signataire_change_sans_doublon_et_fusion(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN & Claire MARTIN")
    _mot(c, "Paul MARTIN", message="Mot seul")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        deux = next(m for m in _du_sejour(client, "01A") if m["message"] == TEXTE)
        _put(client, deux["cle"], sejour_id="01A", auteur="maitre")
        # changer pour une personne qui n'a pas le mot : simple changement
        seul = next(m for m in _du_sejour(client, "01A") if m["message"] == "Mot seul")
        r = client.put(f"/registre/livre-or/{seul['cle']}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["paul"], "personne_id": ids["jp"], "auteur": "hote"})
        assert r.status_code == 200 and r.json()["fusionne"] is False
        assert [l["message"] for l in journaux.livre_or(c, ids["jp"])] == ["Mot seul"]
        # changer Paul en Claire alors que Claire a déjà ce mot : la ligne en double est supprimée
        r = client.put(f"/registre/livre-or/{deux['cle']}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["paul"], "personne_id": ids["claire"], "auteur": "maitre"})
        assert r.status_code == 200 and r.json()["fusionne"] is True
        lignes = c.base.tous("SELECT personne FROM livre_or WHERE message = ?", (TEXTE,))
        assert [l["personne"] for l in lignes] == [ids["claire"]]
        # le choix à la main n'a pas été perdu et le mot reste un seul mot
        apres = [m for m in _du_sejour(client, "01A") if m["message"] == TEXTE]
        assert len(apres) == 0 or apres[0]["place"] == "main"
        sej = client.get("/registre/livre-or?sans_sejour=1", headers=COMMUN).json()
        tous = [m for m in sej + _du_sejour(client, "01A") if m["message"] == TEXTE]
        assert len(tous) == 1 and [s["personne_id"] for s in tous[0]["signataires"]] == [ids["claire"]]
        # un renvoi complet de Home Assistant ne ressuscite pas la ligne supprimée
        _mot(c, "Paul MARTIN & Claire MARTIN")
        assert len(c.base.tous("SELECT id FROM livre_or WHERE message = ?", (TEXTE,))) == 1
        # le signataire n'est plus sur le mot : 409 ; personne inconnue : 422
        cle = tous[0]["cle"]
        r = client.put(f"/registre/livre-or/{cle}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["paul"], "personne_id": ids["jp"], "auteur": "maitre"})
        assert r.status_code == 409
        assert client.put(f"/registre/livre-or/{cle}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["claire"], "personne_id": "p-inexistant", "auteur": "maitre"}).status_code == 422
        assert client.put(f"/registre/livre-or/{cle}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["jp"], "personne_id": ids["claire"], "auteur": "maitre"}).status_code == 409


def test_314_fusion_de_personnes_suivie(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    with _client(c, monkeypatch) as client:
        with c.base.transaction() as cx:                      # la fiche de Paul est absorbée par celle de Jean-Pierre
            personnes.fusionner(cx, "BBBB-2222", "DDDD-4444")
        c.oublier()
        m = _sans(client)[0]
        assert m["signataires"][0]["personne_id"] == ids["jp"]                 # identité actuelle
        r = client.put(f"/registre/livre-or/{m['cle']}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["paul"], "personne_id": ids["claire"], "auteur": "hote"})   # ancien identifiant : suivi
        assert r.status_code == 200
        assert _sans(client)[0]["signataires"][0]["personne_id"] == ids["claire"]


def test_314_rattacher_livre_de_l_ecran_sans_doublon(c):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN & Quelqu'un d'Inconnu")
    inconnu = c.base.un("SELECT * FROM livre_or WHERE personne = ''")
    assert journaux.rattacher_livre(c, inconnu["id"], "DDDD-4444") == {"ok": True, "fusionne": True}
    assert [l["personne"] for l in c.base.tous("SELECT personne FROM livre_or")] == [ids["paul"]]
    _mot(c, "Autre Inconnu", message="Autre mot")
    autre = c.base.un("SELECT * FROM livre_or WHERE message = 'Autre mot'")
    assert journaux.rattacher_livre(c, autre["id"], "AAAA-1111")["fusionne"] is False
    assert c.base.un("SELECT personne FROM livre_or WHERE message = 'Autre mot'")["personne"] == ids["claire"]


def test_314_suppression_du_groupe_sans_retour(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN & Claire MARTIN")
    _mot(c, "Paul MARTIN", message="Un autre mot")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        cle = next(m["cle"] for m in _du_sejour(client, "01A") if m["message"] == TEXTE)
        _put(client, cle, sejour_id="01A", auteur="maitre")
        r = client.delete(f"/registre/livre-or/{cle}", headers=COMMUN)
        assert r.status_code == 200 and r.json()["supprimes"] == 2
        assert r.json()["message"] == journaux.MESSAGE_SUPPRESSION and "Home Assistant" in r.json()["message"]
        assert [l["message"] for l in c.base.tous("SELECT message FROM livre_or")] == ["Un autre mot"]
        assert c.base.tous("SELECT * FROM livre_or_sejour") == []
        assert len(c.base.tous("SELECT cle FROM livre_or_supprimes")) == 2
        assert journaux.livre_or(c, ids["claire"]) == []
        # renvoi complet de HA et nouvel envoi : le mot ne revient pas
        _mot(c, "Paul MARTIN & Claire MARTIN")
        assert client.post("/ha/livre-or", headers=HA, json={"invites": "Paul MARTIN & Claire MARTIN", "message": TEXTE,
                                                             "le": "2026-11-21"}).json()["nouveaux"] == 0
        assert [l["message"] for l in c.base.tous("SELECT message FROM livre_or")] == ["Un autre mot"]
        assert client.delete(f"/registre/livre-or/{cle}", headers=COMMUN).status_code == 404


def test_314_suppression_sans_plafond_de_500(c):  # noqa: F811
    _ids(c)
    n = 520
    for i in range(n):
        _mot(c, "Paul MARTIN", message=f"Essai {i}")
    for l in c.base.tous("SELECT id FROM livre_or ORDER BY id"):
        journaux.supprimer_livre(c, l["id"])
    assert c.base.tous("SELECT id FROM livre_or") == []
    assert c.base.un("SELECT count(*) AS n FROM livre_or_supprimes")["n"] == n
    for i in (0, 1, 19, 20, n - 1):                    # même les premiers, au-delà de 500 suppressions
        assert journaux.recevoir_livre(c, {"invites": "Paul MARTIN", "message": f"Essai {i}", "le": "2026-11-21"})["nouveaux"] == 0
    assert c.base.tous("SELECT id FROM livre_or") == []


def test_314_codes_404_409_422(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        cle = _du_sejour(client, "01A")[0]["cle"]
        assert _put(client, "inconnue", sejour_id="01A", auteur="maitre").status_code == 404
        assert client.delete("/registre/livre-or/inconnue/sejour", headers=COMMUN).status_code == 404
        assert client.delete("/registre/livre-or/inconnue", headers=COMMUN).status_code == 404
        assert client.put("/registre/livre-or/inconnue/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["paul"], "personne_id": ids["claire"], "auteur": "maitre"}).status_code == 404
        assert _put(client, cle, sejour_id="01Z", auteur="maitre").status_code == 422          # séjour inconnu de carnet
        assert _put(client, cle, sejour_id="01A", auteur="intrus").status_code == 422
        assert _put(client, cle, sejour_id="", auteur="maitre").status_code == 422
        assert _put(client, cle, auteur="maitre").status_code == 422                            # sejour_id absent
        assert _put(client, cle, sejour_id="01A", auteur="maitre", cles_attendues=["autre"]).status_code == 409
        assert _put(client, cle, sejour_id="01A", auteur="maitre", cles_attendues=[cle]).status_code == 200
        assert c.base.un("SELECT sejour_id FROM livre_or_sejour")["sejour_id"] == "01a"
        # le mot a changé (un signataire de plus est arrivé) : cles_attendues ne correspond plus
        _mot(c, "Paul MARTIN & Claire MARTIN")
        assert _put(client, cle, sejour_id="01A", auteur="maitre", cles_attendues=[cle]).status_code == 409


def test_314_lecture_seule_refuse_les_ecritures(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        cle = _du_sejour(client, "01A")[0]["cle"]
        c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
        assert _put(client, cle, sejour_id="01A", auteur="maitre").status_code == 409
        assert client.delete(f"/registre/livre-or/{cle}/sejour", headers=COMMUN).status_code == 409
        assert client.delete(f"/registre/livre-or/{cle}", headers=COMMUN).status_code == 409
        assert client.put(f"/registre/livre-or/{cle}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["paul"], "personne_id": ids["claire"], "auteur": "maitre"}).status_code == 409
        assert len(c.base.tous("SELECT id FROM livre_or")) == 1 and c.base.tous("SELECT * FROM livre_or_sejour") == []
        assert client.get(f"/registre/sejours/01A/livre-or", headers=COMMUN).status_code == 200      # la lecture reste permise


def test_314_jeton_vide_et_jeton_faux_porte_fermee(c, monkeypatch):  # noqa: F811
    appels = [("put", "/registre/livre-or/x/sejour", {"sejour_id": None, "auteur": "maitre"}),
              ("delete", "/registre/livre-or/x/sejour", None),
              ("put", "/registre/livre-or/x/signataire", {"ancien_personne_id": "", "personne_id": "p-1", "auteur": "maitre"}),
              ("delete", "/registre/livre-or/x", None)]
    with _client(c, monkeypatch, jeton="") as client:
        for methode, chemin, corps in appels:
            for h in ({}, {"Authorization": "Bearer "}, COMMUN, HA):
                assert getattr(client, methode)(chemin, headers=h, **({"json": corps} if corps else {})).status_code in (401, 503)
    with _client(c, monkeypatch) as client:
        for methode, chemin, corps in appels:
            for h in ({}, HA):
                assert getattr(client, methode)(chemin, headers=h, **({"json": corps} if corps else {})).status_code == 401


def test_314_gestes_au_journal_sans_le_texte(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        cle = _du_sejour(client, "01A")[0]["cle"]
        _put(client, cle, sejour_id=None, auteur="hote")
        client.delete(f"/registre/livre-or/{cle}/sejour", headers=COMMUN)
        client.put(f"/registre/livre-or/{cle}/signataire", headers=COMMUN, json={
            "ancien_personne_id": ids["paul"], "personne_id": ids["claire"], "auteur": "maitre"})
        client.delete(f"/registre/livre-or/{cle}", headers=COMMUN)
    from tests.journal_aide import lignes as _lignes
    lignes = _lignes(c, "registre", 50)
    gestes = [l["message"].split(" : ")[1].rstrip(".") for l in lignes if l["message"].startswith("Livre d'or rangé")]
    assert gestes == ["supprimé", "signataire changé", "retour à la règle automatique", "hors séjour"]
    assert TEXTE not in json.dumps(lignes, ensure_ascii=False) and "secret" not in json.dumps(lignes)
    assert {l["details"]["auteur"] for l in lignes} >= {"hote", "maitre"}


def test_314_migration_des_suppressions_sur_base_chiffree(tmp_path):
    chemin = tmp_path / "carnet3.db"
    b = Base(chemin, "clé d'essai")
    b.executer("DROP TABLE livre_or_sejour")
    b.executer("DROP TABLE livre_or_supprimes")                                # base telle que la 3.13 la laisse
    b.ecrire("livre_or_supprimes", ["aaa", "bbb", "ccc"])
    b.cx.execute("PRAGMA user_version = 13")
    b.fermer()
    b = Base(chemin, "clé d'essai")
    assert b.un("PRAGMA user_version")[0] == base_.VERSION == 15
    assert sorted(l["cle"] for l in b.tous("SELECT cle FROM livre_or_supprimes")) == ["aaa", "bbb", "ccc"]
    assert sorted(b.lire("livre_or_supprimes")) == ["aaa", "bbb", "ccc"]       # ligne kv gardée (retour arrière à la 3.13)
    assert [l[1] for l in b.tous("PRAGMA table_info(livre_or_sejour)")] == ["cle", "sejour_id", "auteur", "le"]
    b.fermer()
    b = Base(chemin, "clé d'essai")                                           # rouvrir ne change rien
    assert len(b.tous("SELECT cle FROM livre_or_supprimes")) == 3
    b.fermer()


def test_314_format_313_toujours_lisible(c, monkeypatch):  # noqa: F811
    """Registre 0.7.1 lit encore id, signataire, personne_id, message, chambre, le (ligne de référence = plus petite clé)."""
    ids = _ids(c)
    _mot(c, "Paul MARTIN & Claire MARTIN")
    _mot(c, "Quelqu'un d'Inconnu", message="Sans signataire reconnu")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"])
        m = _du_sejour(client, "01A")[0]
        ref = c.base.un("SELECT * FROM livre_or WHERE cle = ?", (m["cle"],))
        assert {k: m[k] for k in ("id", "signataire", "personne_id", "message", "chambre", "le")} == {
            "id": ref["id"], "signataire": ref["nom"], "personne_id": ref["personne"], "message": TEXTE,
            "chambre": "", "le": "2026-11-21"}
        sans = _sans(client)
        assert len(sans) == 1                         # un élément par mot
        assert sans[0]["signataire"] == "Quelqu'un d'Inconnu" and sans[0]["personne_id"] == "" and sans[0]["id"]


def _recu(c, message, secondes):
    """Décale la réception des lignes d'un mot (en secondes depuis une base fixe), pour les tests de regroupement."""
    from datetime import datetime, timedelta
    base = datetime(2026, 11, 21, 12, 0, 0)
    for i, l in enumerate(c.base.tous("SELECT id FROM livre_or WHERE message = ? ORDER BY id", (message,))):
        c.base.executer("UPDATE livre_or SET recu = ? WHERE id = ?", ((base + timedelta(seconds=secondes[i])).isoformat(), l["id"]))
    c.oublier()


def test_314_deux_merci_de_deux_sejours_restent_deux_mots(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN", message="Merci !")
    _mot(c, "Claire MARTIN", message="Merci !")
    with _client(c, monkeypatch) as client:
        _recu(c, "Merci !", [0, 2 * 86400])                       # deux envois à deux jours d'écart, même `le`
        assert sorted(len(m["cles"]) for m in _sans(client)) == [1, 1]
        _recu(c, "Merci !", [0, 5])                               # un seul envoi, signataires à 5 s
        assert [len(m["cles"]) for m in _sans(client)] == [2]
        _recu(c, "Merci !", [59 * 60 + 58, 60 * 60 + 1])          # de part et d'autre d'une minute pleine : toujours un mot
        assert [len(m["cles"]) for m in _sans(client)] == [2]
        _recu(c, "Merci !", [0, 61])
        assert [len(m["cles"]) for m in _sans(client)] == [1, 1]
        # supprimer un mot ne touche pas l'autre
        _recu(c, "Merci !", [0, 3600])
        premier = _sans(client)[0]
        assert client.delete(f"/registre/livre-or/{premier['cle']}", headers=COMMUN).json()["supprimes"] == 1
        assert len(c.base.tous("SELECT id FROM livre_or")) == 1


def test_314_suppression_avec_cles_vues_et_auteur(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN & Claire MARTIN")
    with _client(c, monkeypatch) as client:
        m = _sans(client)[0]
        url = f"/registre/livre-or/{m['cle']}"
        assert client.delete(url, headers=COMMUN, params={"cles": m["cles"][0], "auteur": "maitre"}).status_code == 409
        assert client.delete(url, headers=COMMUN, params={"cles": "autre,encore"}).status_code == 409
        assert client.delete(url, headers=COMMUN, params={"auteur": "intrus"}).status_code == 422
        assert len(c.base.tous("SELECT id FROM livre_or")) == 2 and c.base.tous("SELECT * FROM livre_or_supprimes") == []
        r = client.delete(url, headers=COMMUN, params={"cles": ",".join(reversed(m["cles"])), "auteur": "maitre"})
        assert r.status_code == 200 and r.json()["supprimes"] == 2
        assert [l["details"]["auteur"] for l in __import__("tests.journal_aide", fromlist=["x"]).lignes(c, "registre", 5)][0] == "maitre"
        # sans `cles` : comportement d'avant
        _mot(c, "Paul MARTIN", message="Autre")
        cle = _sans(client)[0]["cle"]
        assert client.delete(f"/registre/livre-or/{cle}", headers=COMMUN).status_code == 200
        # auteur de DELETE …/sejour au journal
        _mot(c, "Paul MARTIN", message="Un troisième")
        cle = _sans(client)[0]["cle"]
        assert client.delete(f"/registre/livre-or/{cle}/sejour", headers=COMMUN, params={"auteur": "hote"}).status_code == 200
        assert __import__("tests.journal_aide", fromlist=["x"]).lignes(c, "registre", 1)[0]["details"]["auteur"] == "hote"
        assert client.delete(f"/registre/livre-or/{cle}/sejour", headers=COMMUN, params={"auteur": "x"}).status_code == 422


def test_314_ancienne_cle_vise_une_seule_ligne_meme_sans_fiche(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Inconnu Un & Inconnu Deux & Paul MARTIN")
    with _client(c, monkeypatch) as client:
        m = _sans(client)[0]
        assert all(set(s) == {"personne_id", "nom", "cle"} for s in m["signataires"])
        sans_fiche = [s for s in m["signataires"] if not s["personne_id"]]
        assert len(sans_fiche) == 2
        url = f"/registre/livre-or/{m['cle']}/signataire"
        corps = {"personne_id": ids["claire"], "auteur": "hote"}
        # ni clé ni identifiant : rien (jamais « toutes les lignes sans fiche »)
        assert client.put(url, headers=COMMUN, json=corps).status_code == 422
        assert client.put(url, headers=COMMUN, json={**corps, "ancien_personne_id": ""}).status_code == 422
        # une clé qui n'est pas dans le groupe : 409
        assert client.put(url, headers=COMMUN, json={**corps, "ancienne_cle": "0" * 20}).status_code == 409
        r = client.put(url, headers=COMMUN, json={**corps, "ancienne_cle": sans_fiche[1]["cle"]})
        assert r.status_code == 200 and r.json()["fusionne"] is False
        lignes = {l["cle"]: l["personne"] for l in c.base.tous("SELECT cle, personne FROM livre_or")}
        assert lignes[sans_fiche[1]["cle"]] == ids["claire"] and lignes[sans_fiche[0]["cle"]] == ""
        # la clé n'est plus un signataire sans fiche mais reste dans le groupe ; la même personne visée deux fois : sans effet
        assert client.put(url, headers=COMMUN, json={**corps, "ancienne_cle": sans_fiche[1]["cle"]}).json()["fusionne"] is False


def test_314_mot_inconnu_detail_exact(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    with _client(c, monkeypatch) as client:
        for r in (client.delete("/registre/livre-or/inconnue", headers=COMMUN),
                  client.delete("/registre/livre-or/inconnue/sejour", headers=COMMUN),
                  client.put("/registre/livre-or/inconnue/sejour", headers=COMMUN, json={"sejour_id": None, "auteur": "hote"}),
                  client.put("/registre/livre-or/inconnue/signataire", headers=COMMUN,
                             json={"ancienne_cle": "x", "personne_id": ids["paul"], "auteur": "hote"})):
            assert r.status_code == 404 and r.json() == {"detail": "mot inconnu"}


def test_314_liste_kv_des_suppressions_tenue_a_jour(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN & Claire MARTIN")
    _mot(c, "Paul MARTIN & Quelqu'un d'Inconnu", message="Autre mot")
    with _client(c, monkeypatch) as client:
        cles = _sans(client)
        client.delete(f"/registre/livre-or/{cles[0]['cle']}", headers=COMMUN)
        assert sorted(c.base.lire("livre_or_supprimes")) == sorted(cles[0]["cles"])      # lisible par la 3.13
        inconnu = cles[1]["signataires"]
        # fusion : la ligne en double passe aussi dans la liste kv
        r = client.put(f"/registre/livre-or/{cles[1]['cle']}/signataire", headers=COMMUN, json={
            "ancienne_cle": next(s["cle"] for s in inconnu if not s["personne_id"]), "personne_id": ids["paul"], "auteur": "hote"})
        assert r.json()["fusionne"] is True and len(c.base.lire("livre_or_supprimes")) == 3
        assert set(c.base.lire("livre_or_supprimes")) == {l["cle"] for l in c.base.tous("SELECT cle FROM livre_or_supprimes")}


def test_314_sejour_connu_sans_dates_n_est_pas_annule(c, monkeypatch):  # noqa: F811
    ids = _ids(c)
    _mot(c, "Paul MARTIN")
    with _client(c, monkeypatch) as client:
        _poser(client, c, "01A", ids["paul"], arrivee="2026-10-01", depart="2026-10-03")
        cle = _sans(client)[0]["cle"]
        assert _put(client, cle, sejour_id="01A", auteur="maitre").status_code == 200
        v = c.base.lire("registre_versions")
        v["01a"] = {"version": v["01a"]["version"], "etat": "reserve"}        # reçu avant la 3.13 : sans dates
        c.base.ecrire("registre_versions", v)
        assert [m for m in _sans(client) if m["motif"] == "sejour_annule"] == []
        v["01a"]["etat"] = "annule"
        c.base.ecrire("registre_versions", v)
        assert [m["motif"] for m in _sans(client)] == ["sejour_annule"]
