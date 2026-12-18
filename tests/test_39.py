"""3.9 : lieux des fiches (géocodage Nominatim) et « Ma fiche » pour l'ouverture de Douze points 1.21.
Faux Nominatim, aucun réseau. Personnes, adresses et points d'essai inventés."""
from __future__ import annotations

import json

import httpx

from app import lieux, reglages

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401

JETON = {"Authorization": "Bearer jeton-commun-essai"}
RUE_A = {"type": "domicile", "rue": "3 chemin Inventé", "cp": "99001", "ville": "Villessai", "pays": "France"}
RUE_B = {"type": "travail", "rue": "9 avenue Fictive", "cp": "99002", "ville": "Bourgessai", "pays": "France"}


def _vider(c):
    """La fixture porte déjà des fiches d'essai : on repart d'un carnet vide pour compter juste."""
    c.base.executer("DELETE FROM fiches")
    c.base.executer("DELETE FROM lieux")
    c.oublier()


def _poser(c, uid, fiche):
    c.base.executer("INSERT OR REPLACE INTO fiches (uid, href, etag, texte, fiche, photo, lu_le) VALUES (?, ?, 'e', 'x', ?, 0, '2026-12-11')",
                    (uid, f"/{uid}.vcf", json.dumps(fiche)))
    c.oublier()


class FauxNominatim:
    """Répond d'après la rue : « Inventé » au numéro (rang 30), « Fictive » à la rue seulement (rang 26), « Nulle part »
    rien ; sans rue, la commune (rang 16). Compte les appels et peut tomber en panne."""

    def __init__(self):
        self.appels: list[dict] = []
        self.panne = False

    def __call__(self, params: dict) -> list:
        self.appels.append(dict(params))
        if self.panne:
            raise httpx.ConnectError("panne")
        rue = params.get("street", "")
        if "Inventé" in rue:
            return [{"lat": "44.123456789", "lon": "0.654321987", "place_rank": 30}]
        if "Fictive" in rue:
            return [{"lat": "45.0", "lon": "1.0", "place_rank": 26}]
        if "Nulle part" in rue or params.get("city") == "Introuvable":
            return []
        return [{"lat": "46.5", "lon": "2.5", "place_rank": 16}]


def _horloge():
    t = {"v": 0.0, "attentes": []}

    def attendre(s):
        t["attentes"].append(s)
        t["v"] += s
    return t, attendre, lambda: t["v"]


def test_39_maison_ville_introuvable_et_cadence(c):  # noqa: F811
    _vider(c)
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_B, RUE_A]})      # domicile choisi, pas travail
    _poser(c, "L-2", {"prenom": "Bob", "nom": "ESSAI", "adresses": [RUE_B]})             # rue seule → point de la commune
    _poser(c, "L-3", {"prenom": "Cléo", "nom": "ESSAI", "adresses": [{"rue": "1 Nulle part", "ville": "Introuvable"}]})
    _poser(c, "L-4", {"prenom": "Dan", "nom": "ESSAI", "adresses": [{"rue": "seule"}]})  # ni ville ni code postal
    _poser(c, "L-5", {"prenom": "Eva", "nom": "ESSAI"})
    faux = FauxNominatim()
    t, attendre, horloge = _horloge()
    b = lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert (b["calcules"], b["maison"], b["ville"], b["introuvables"], b["erreurs"]) == (2, 1, 1, 1, 0)
    p = lieux.points(c)
    assert p["L-1"] == {"lat": 44.12346, "lon": 0.65432, "precision": "maison"}
    assert p["L-2"] == {"lat": 46.5, "lon": 2.5, "precision": "ville"}                 # rang 26 : pas la maison
    assert "L-3" not in p and "L-4" not in p and "L-5" not in p
    # une demande par seconde au plus : chaque appel après le premier a attendu
    # 3.23.1 : rue sans numéro trouvé → texte libre, puis commune (L-2 et L-3 : trois demandes chacune)
    assert len(faux.appels) == 7 and len(t["attentes"]) == 6 and all(a >= 1.0 for a in t["attentes"])
    assert faux.appels[0]["street"] == "3 chemin Inventé"                               # domicile d'abord


def test_39_refait_seulement_si_l_adresse_change_et_retire(c):  # noqa: F811
    _vider(c)
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_A]})
    faux = FauxNominatim()
    _, attendre, horloge = _horloge()
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    n = len(faux.appels)
    b = lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert len(faux.appels) == n and b["inchanges"] == 1                                # rien redemandé
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [{**RUE_A, "rue": "4 chemin Inventé"}]})
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert len(faux.appels) == n + 1                                                    # adresse changée : refait
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI"})                                  # adresse retirée
    b = lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert b["retires"] == 1 and lieux.points(c) == {}


def test_39_meme_adresse_un_seul_point_une_seule_demande(c):  # noqa: F811
    """11/12/2026 : plusieurs personnes à la même adresse → même point (un seul faisceau dans Douze points)."""
    _vider(c)
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_A]})
    _poser(c, "L-2", {"prenom": "Bob", "nom": "ESSAI", "adresses": [{**RUE_A, "ville": "VILLESSAI "}]})   # casse, espaces
    faux = FauxNominatim()
    _, attendre, horloge = _horloge()
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert len(faux.appels) == 1
    p = lieux.points(c)
    assert p["L-1"] == p["L-2"]
    _poser(c, "L-3", {"prenom": "Cléo", "nom": "ESSAI", "adresses": [RUE_A]})            # arrivée plus tard
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert len(faux.appels) == 1 and lieux.points(c)["L-3"] == p["L-1"]


def test_39_panne_puis_reessai_differe(c):  # noqa: F811
    _vider(c)
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_A]})
    faux = FauxNominatim()
    faux.panne = True
    _, attendre, horloge = _horloge()
    b = lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert b["erreurs"] == 1 and lieux.points(c) == {}
    faux.panne = False
    n = len(faux.appels)
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert len(faux.appels) == n                                                        # pas avant six heures
    c.base.executer("UPDATE lieux SET le = '2026-01-01T00:00:00+01:00'")
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert lieux.points(c)["L-1"]["precision"] == "maison"


def test_39_douze_points_lieu_moi_et_jamais_l_adresse(c, monkeypatch):  # noqa: F811
    _vider(c)
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setenv("MAISON_JETON", "jeton-commun-essai")
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_A]})
    _poser(c, "L-2", {"prenom": "Bob", "nom": "ESSAI", "adresses": [RUE_B]})
    _poser(c, "L-9", {"prenom": "Sans", "nom": "LIEU"})
    _, attendre, horloge = _horloge()
    lieux.calculer(c, appeler=FauxNominatim(), attendre=attendre, horloge=horloge)
    reglages.changer(c, {"ma_fiche": "L-2"})
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        r = client.get("/douze-points/personnes", headers=JETON)
        assert r.status_code == 200
        dp = {x["carnet_id"]: x for x in r.json()["personnes"]}
        assert dp["L-1"]["lieu"] == {"lat": 44.12346, "lon": 0.65432, "precision": "maison"} and dp["L-1"]["moi"] is False
        assert dp["L-2"]["moi"] is True and dp["L-2"]["lieu"]["precision"] == "ville"
        assert dp["L-9"]["lieu"] is None and dp["L-9"]["moi"] is False
        for interdit in ("Inventé", "Fictive", "99001", "99002", "Villessai", "Bourgessai", "adresse"):
            assert interdit not in r.text
        assert client.get("/douze-points/personnes").status_code == 401
    # le journal ne garde ni adresse ni point
    texte = json.dumps([dict(l) for l in c.base.tous("SELECT * FROM journal")], ensure_ascii=False)
    for interdit in ("Inventé", "Villessai", "44.12"):
        assert interdit not in texte


def test_39_reglage_ma_fiche(c):  # noqa: F811
    _vider(c)
    assert reglages.tout(c)["ma_fiche"] == ""
    assert reglages.changer(c, {"ma_fiche": "  L-1 "})["ma_fiche"] == "L-1"
    assert c.cfg.ma_fiche == "L-1"
    assert reglages.changer(c, {"ma_fiche": ""})["ma_fiche"] == ""
    import pytest
    from app.garde import ErreurCarnet
    with pytest.raises(ErreurCarnet):
        reglages.changer(c, {"ma_fiche": 3})


def test_39_essai_sans_reseau_et_nombres(c):  # noqa: F811
    _vider(c)
    from app import connexion
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_A]})
    _poser(c, "L-2", {"prenom": "Bob", "nom": "ESSAI"})
    _, attendre, horloge = _horloge()
    lieux.calculer(c, appeler=FauxNominatim(), attendre=attendre, horloge=horloge)
    ok, texte = connexion.essai_lieux(c)
    assert ok and texte.startswith("1 fiche(s) placée(s)")
    assert lieux.compte(c)["sans_adresse"] == 1
