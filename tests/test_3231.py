"""3.23.1 : lieux — User-Agent en ASCII (le « é » faisait échouer chaque demande avant de partir), texte libre avant
le repli sur la commune, réessai immédiat au geste « Calculer les lieux », cause de l'erreur dans le bilan.
Aucun réseau : transport httpx simulé. Adresses d'essai inventées."""
from __future__ import annotations

import httpx

from app import connexion, lieux

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401
from .test_39 import RUE_A, FauxNominatim, _horloge, _poser, _vider

VRAI_APPEL = lieux._appel_reel      # pris à l'import, avant la coupure du réseau des tests (conftest)


def test_3231_user_agent_ascii_et_vraie_demande_construite(monkeypatch):
    """La vraie fonction d'appel (celle de la vraie installation) doit pouvoir construire et envoyer sa demande."""
    lieux.USER_AGENT.encode("ascii")
    vues = []

    def repondre(req: httpx.Request) -> httpx.Response:
        vues.append(req)
        return httpx.Response(200, json=[{"lat": "44.1", "lon": "0.6", "place_rank": 30}])

    vrai_client = httpx.Client
    monkeypatch.setattr(lieux.httpx, "Client", lambda **kw: vrai_client(transport=httpx.MockTransport(repondre), **kw))
    r = VRAI_APPEL("https://nominatim.essai")({"street": "3 chemin Inventé", "city": "Villessai"})
    assert r[0]["place_rank"] == 30
    assert vues[0].headers["User-Agent"] == lieux.USER_AGENT
    assert vues[0].url.params["format"] == "jsonv2"


def test_3231_texte_libre_retrouve_le_numero(c):  # noqa: F811
    """Un lieu-dit écrit dans la ligne de la rue : la recherche structurée échoue, le texte libre trouve la maison."""
    _vider(c)
    _poser(c, "T-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [
        {"type": "domicile", "rue": "12 route Essai Le Hameau", "cp": "99003", "ville": "Bourgessai", "pays": "France"}]})

    class Faux(FauxNominatim):
        def __call__(self, params):
            self.appels.append(dict(params))
            if "q" in params:
                return [{"lat": "44.5", "lon": "0.5", "place_rank": 30}]
            return [{"lat": "44.0", "lon": "0.0", "place_rank": 26}]

    faux = Faux()
    _, attendre, horloge = _horloge()
    b = lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)
    assert b["maison"] == 1 and lieux.points(c)["T-1"]["precision"] == "maison"
    assert faux.appels[1] == {"q": "12 route Essai Le Hameau, 99003 Bourgessai, France"}


def test_3231_geste_reessaie_tout_de_suite_et_dit_la_cause(c):  # noqa: F811
    _vider(c)
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_A]})
    _, attendre, horloge = _horloge()

    def en_panne(params):
        raise UnicodeEncodeError("ascii", "é", 0, 1, "essai")

    b = lieux.calculer(c, appeler=en_panne, attendre=attendre, horloge=horloge)
    assert b["erreurs"] == 1 and b["cause"] == "UnicodeEncodeError"
    assert "(UnicodeEncodeError)" in lieux.message(b) and "chemin" not in lieux.message(b)
    faux = FauxNominatim()
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge)               # la nuit : attend six heures
    assert faux.appels == []
    lieux.calculer(c, appeler=faux, attendre=attendre, horloge=horloge, reessayer=True)
    assert lieux.points(c)["L-1"]["precision"] == "maison"


def test_3231_cause_http(c):  # noqa: F811
    _vider(c)
    _poser(c, "L-1", {"prenom": "Ana", "nom": "ESSAI", "adresses": [RUE_A]})
    _, attendre, horloge = _horloge()
    req = httpx.Request("GET", "https://nominatim.essai/search")

    def refuse(params):
        raise httpx.HTTPStatusError("refus", request=req, response=httpx.Response(403, request=req))

    b = lieux.calculer(c, appeler=refuse, attendre=attendre, horloge=horloge)
    assert b["cause"] == "HTTP 403"


def test_3231_le_geste_de_connexion_reessaie(c, monkeypatch):  # noqa: F811
    vus = {}

    def calculer(cc, **kw):
        vus.update(kw)
        return {"calcules": 0, "maison": 0, "ville": 0, "introuvables": 0, "erreurs": 0, "inchanges": 0,
                "retires": 0, "reportes": 0, "cause": ""}

    monkeypatch.setattr(lieux, "calculer", calculer)
    connexion.synchroniser(c, "lieux")
    assert vus.get("reessayer") is True
