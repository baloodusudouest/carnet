"""3.16 (Racines) : l'arbre lu dans Gramps Web, sous la même forme que Treemich, en lecture seule.

Faux Gramps écrit d'après les vraies formes (Racines app/bascule, gramps-web-api 3.27) : types en texte, dates en
`dateval`, attribut « treemich » posé par la bascule. Arbre INVENTÉ (dépôt public).
"""
from __future__ import annotations

import httpx
import pytest

from app import config
from app.liens import ArbreFerme, GrampsArbre


def personne(handle, prenom, nom, genre=2, treemich=None, immich=None, naissance=None, deces=None, autre=None):
    attributs = []
    if treemich:
        attributs.append({"_class": "Attribute", "type": "treemich", "value": treemich})
    if immich:
        attributs.append({"_class": "Attribute", "type": "Immich", "value": immich})
    if autre:
        attributs.append({"_class": "Attribute", "type": "genre treemich", "value": autre})
    refs, p = [], {"handle": handle, "gender": genre, "birth_ref_index": -1, "death_ref_index": -1,
                   "primary_name": {"first_name": prenom, "surname_list": [{"surname": nom}]},
                   "attribute_list": attributs}
    if naissance:
        p["birth_ref_index"] = len(refs)
        refs.append({"ref": naissance})
    if deces:
        p["death_ref_index"] = len(refs)
        refs.append({"ref": deces})
    p["event_ref_list"] = refs
    return p


def ev(handle, type_, dateval=(0, 0, 0)):
    return {"handle": handle, "type": type_, "date": {"dateval": [*dateval, False]}}


PERSONNES = [
    personne("h1", "Armand", "ORME", 1, treemich="t-armand", immich="im-1", naissance="n1"),
    personne("h2", "Berthe", "ORME", 0, treemich="t-berthe", deces="d2"),
    personne("h3", "Camille", "ORME", 0, treemich="t-camille", naissance="n3"),
    personne("h4", "Denis", "ORME", 1, treemich="t-denis"),
    personne("h10", "Sam", "IF", 2, treemich="t-sam"),
    personne("h5", "Noé", "ORME", 3, treemich="t-noe", autre="OTHER"),
    personne("h6", "Inès", "TILLEUL", 0, treemich="t-ines"),
    personne("h7", "Jules", "CHARME", 1, treemich="t-jules"),
    personne("h8", "Karim", "TILLEUL", 1, treemich="t-karim"),
    personne("h9", "Lou", "ORME", 0),                       # ajoutée dans Gramps après la bascule : pas d'attribut
]
EVENEMENTS = [ev("n1", "Birth", (2, 5, 1940)), ev("d2", "Death"), ev("n3", "Birth", (0, 9, 1966)),
              ev("m1", "Marriage", (20, 6, 1964)), ev("v1", "Divorce", (10, 10, 1990))]
FAMILLES = [
    {"handle": "f1", "father_handle": "h1", "mother_handle": "h2", "type": "Married",
     "child_ref_list": [{"ref": "h3"}, {"ref": "h4"}, {"ref": "h9"}], "event_ref_list": [{"ref": "m1"}, {"ref": "v1"}]},
    {"handle": "f2", "father_handle": "h7", "mother_handle": "h6", "type": "Unknown",
     "child_ref_list": [{"ref": "h8"}], "event_ref_list": []},
    {"handle": "f3", "father_handle": None, "mother_handle": None, "type": "Unknown",
     "child_ref_list": [{"ref": "h3"}, {"ref": "h5"}], "event_ref_list": []},
]


class FauxGramps:
    def __init__(self):
        self.jetons, self.appels = 0, []

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.appels.append((requete.method, requete.url.path))
        if requete.url.path == "/api/token/":
            self.jetons += 1
            return httpx.Response(200, json={"access_token": f"j{self.jetons}"})
        if requete.headers.get("authorization") != f"Bearer j{self.jetons}":
            return httpx.Response(401)
        donnees = {"/api/people/": PERSONNES, "/api/families/": FAMILLES, "/api/events/": EVENEMENTS}
        if requete.method == "GET" and requete.url.path in donnees:
            return httpx.Response(200, json=donnees[requete.url.path])
        return httpx.Response(405)


@pytest.fixture()
def g():
    faux = FauxGramps()
    return GrampsArbre("http://gramps", "carnet", "x", transport=httpx.MockTransport(faux)), faux


def test_316_personnes_avec_les_anciens_identifiants(g):
    arbre, _ = g
    p = {x["id"]: x for x in arbre.personnes()}
    assert set(p) == {"t-armand", "t-berthe", "t-camille", "t-denis", "t-noe", "t-ines", "t-jules", "t-karim", "h9", "t-sam"}
    assert p["t-sam"]["genre"] == "UNKNOWN"
    assert p["t-armand"] == {"id": "t-armand", "nom": "Armand ORME", "genre": "MALE", "immich": "im-1"}
    assert p["t-berthe"]["genre"] == "FEMALE" and p["t-noe"]["genre"] == "OTHER" and p["h9"]["genre"] == "FEMALE"
    assert p["t-denis"]["genre"] == "MALE" and p["t-ines"]["immich"] is None


def test_316_liens_deux_a_deux_dans_les_deux_sens(g):
    arbre, _ = g
    arbre.personnes()
    r = {(x["de"], x["vers"], x["type"]): x for x in arbre.relations()}
    assert r[("t-armand", "t-berthe", "SPOUSE_OF")]["mariage"] == "1964-06-20"
    assert r[("t-berthe", "t-armand", "SPOUSE_OF")]["divorce"] == "1990-10-10"
    assert ("t-jules", "t-ines", "SPOUSE_OF") not in r                  # famille « Unknown » : pas un couple
    assert ("t-ines", "t-karim", "PARENT_OF") in r and ("t-karim", "t-jules", "CHILD_OF") in r
    assert ("t-armand", "h9", "PARENT_OF") in r                         # personne ajoutée après la bascule
    assert ("t-camille", "t-denis", "SIBLING_OF") in r and ("t-denis", "t-camille", "SIBLING_OF") in r
    assert ("t-camille", "t-noe", "SIBLING_OF") in r                    # famille « fratrie » sans parents
    assert not [k for k in r if k[0] == k[1]]


def test_316_dates(g):
    arbre, _ = g
    arbre.personnes()
    assert arbre.evenements("t-armand") == {"naissance": "1940-05-02", "deces": ""}
    assert arbre.evenements("t-berthe") == {"naissance": "", "deces": "inconnue"}
    assert arbre.naissance("t-camille") == "1966-09"
    assert arbre.evenements("inconnu") == {"naissance": "", "deces": ""}


def test_316_une_lecture_par_passage_et_jeton_renouvele(g):
    arbre, faux = g
    arbre.personnes()
    arbre.relations()
    arbre.evenements("t-armand")
    assert [c for m, c in faux.appels if c != "/api/token/"].count("/api/people/") == 1
    arbre._jeton = "perime"
    arbre.personnes()
    assert faux.jetons == 2


def test_316_jamais_d_ecriture(g):
    arbre, faux = g
    for geste in (lambda: arbre.maj_naissance("t-armand", "1940-01-01"), lambda: arbre.renommer("t-armand", "A", "B"),
                  lambda: arbre.creer_couple("t-armand", "t-ines"), lambda: arbre.maj_genre("t-noe", "MALE"),
                  lambda: arbre.maj_mariage("t-armand", "t-berthe", None), lambda: arbre.maj_deces("t-armand", None),
                  lambda: arbre.importer_vignette("t-armand")):
        with pytest.raises(ArbreFerme):
            geste()
    assert {m for m, _ in faux.appels} <= {"GET", "POST"}
    assert [c for m, c in faux.appels if m == "POST"] == []


def test_316_configuration(monkeypatch):
    monkeypatch.setenv("MAISON_PASSWORD", "mot-de-passe-assez-long")
    monkeypatch.delenv("CARNET_ARBRE", raising=False)
    assert config.charger().arbre == "treemich"
    monkeypatch.setenv("CARNET_ARBRE", "gramps")
    monkeypatch.setenv("CARNET_GRAMPS_PASSWORD", "secret")
    cfg = config.charger()
    assert (cfg.arbre, cfg.treemich_url, cfg.treemich_email, cfg.treemich_password) == \
        ("gramps", "http://grampsweb:5000", "carnet", "secret")
    monkeypatch.delenv("CARNET_GRAMPS_PASSWORD")
    assert config.charger().treemich_email == ""                       # pas de mot de passe : arbre non lu


def test_316_carnet_choisit_le_lecteur(tmp_path):
    from app.carnet import Carnet
    from .test_carnet import _config
    c = Carnet(_config(tmp_path, arbre="gramps"), {"treemich": httpx.MockTransport(FauxGramps())})
    assert isinstance(c.treemich(), GrampsArbre)
    assert {p["id"] for p in c.treemich().personnes()} >= {"t-armand", "h9"}
