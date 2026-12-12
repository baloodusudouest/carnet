"""3.15 (Racines, décision du 12/12/2026) : carnet ne fait plus que LIRE l'arbre.

Par défaut (CARNET_ARBRE_ECRITURE absente) : aucune écriture dans Treemich, ni de nuit ni par un geste ; les
propositions des invités de Sillage restent en file ; les désaccords qu'on ne tranchait qu'en écrivant dans l'arbre
ne sont plus montrés. CARNET_ARBRE_ECRITURE=oui rallume l'ancien comportement (retour arrière : test_carnet.py).
"""
from __future__ import annotations

import pytest

from app import actions, arbre, config, famille, genres, liaisons, photos, traiter
from app.carnet import Carnet, ErreurCarnet
from app.liens import ArbreFerme

from .test_36 import _famille, _prop, _relier
from .test_carnet import _config, services  # noqa: F401
from app import icloud


@pytest.fixture()
def c(tmp_path, services):  # noqa: F811
    (tmp_path / "coffre" / "Personnes").mkdir(parents=True)
    transports = {k: v.transport() for k, v in services.items()}
    cn = Carnet(_config(tmp_path, contacts=tmp_path / "coffre", arbre_ecriture=False), transports)
    cn.treemich().facteur_attente = 0
    with cn.ecriture():
        icloud.relire(cn, "test")
    return cn


def ecritures_arbre(tm):
    return [e for e in tm.ecrits]


def test_315_variable_absente_arbre_en_lecture(monkeypatch):
    monkeypatch.delenv("CARNET_ARBRE_ECRITURE", raising=False)
    assert config.Config.__dataclass_fields__["arbre_ecriture"].default is False
    monkeypatch.setenv("CARNET_ARBRE_ECRITURE", "oui")
    assert config._env("CARNET_ARBRE_ECRITURE").lower() == "oui"


def test_315_le_client_refuse_toute_ecriture(c, services):  # noqa: F811
    tm = c.treemich()
    with pytest.raises(ArbreFerme, match="Racines"):
        tm.maj_naissance("t-claire", "1980-01-01")
    assert ecritures_arbre(services["treemich"]) == []
    assert tm.personnes() is not None                          # la lecture continue


def test_315_proposition_d_invite_reste_en_file(c, services):  # noqa: F811
    tm = services["treemich"]
    _famille(tm)
    _relier(c)
    arbre.recevoir(c, _prop())
    p = next(x for x in traiter.liste(c) if x["motif"] == "proposition_invite")
    with pytest.raises(ErreurCarnet, match="Racines"):
        actions.repondre(c, p["id"], "accepter", "1931-07-04")
    assert [x for x in traiter.liste(c) if x["motif"] == "proposition_invite"]       # gardée pour Racines
    assert ecritures_arbre(tm) == []


def test_315_gestes_qui_ecriraient_dans_l_arbre_refuses(c, services):  # noqa: F811
    _famille(services["treemich"])
    _relier(c)
    uid = next(u for u, l in c.liaisons().items() if l.get("treemich"))
    with pytest.raises(ErreurCarnet, match="Racines"):
        liaisons.renommer(c, uid, "treemich")
    with pytest.raises(ErreurCarnet, match="Racines"):
        genres.garder(c, uid, "carnet")
    autre = next(u for u in c.fiches() if u != uid)
    with pytest.raises(ErreurCarnet, match="Racines"):
        famille.creer_couple(c, uid, autre)
    assert ecritures_arbre(services["treemich"]) == []


def test_315_rien_d_ecrit_par_les_synchronisations(c, services):  # noqa: F811
    tm = services["treemich"]
    _famille(tm)
    _relier(c)
    uid = next(u for u, l in c.liaisons().items() if l.get("treemich"))
    faits = liaisons.ecrire_partout(c, uid, "1980-01-01")
    assert "Treemich" not in faits
    assert photos.vignette_treemich(c, uid, attendre=False) == "arbre en lecture"
    famille.accorder_maintenant(c, forcer=True)
    d = liaisons.donnees(c, rafraichir=True)
    genres.synchroniser(c, d, {"details": []})
    assert ecritures_arbre(tm) == []


def test_315_desaccords_avec_l_arbre_caches(c, services):  # noqa: F811
    assert traiter.ARBRE_SEUL == {"mariage_different", "deces_different", "genre_treemich", "conjoint_treemich"}
    _famille(services["treemich"])
    _relier(c)
    assert not [p for p in traiter.liste(c) if p["motif"] in traiter.ARBRE_SEUL]
