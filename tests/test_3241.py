"""3.24.1 : prêt pour Immich 4 — recherche de photos par curseur (forme structurée, aucun champ à plat) et envoi
d'image sans identifiant d'appareil. Faux Immich qui refuse (400) tout mélange comme le vrai."""
from __future__ import annotations

from .test_228 import c  # noqa: F401 — fixture réutilisée
from .test_carnet import services  # noqa: F401

A_PLAT = {"page", "personIds", "tagIds", "albumIds", "libraryId", "type", "withDeleted", "takenAfter",
          "takenBefore", "createdAfter", "order", "isNotInAlbum"}


def test_3241_recherche_par_curseur_sans_champ_a_plat(c, services):  # noqa: F811
    faux = services["immich"]
    faux.photos["im-claire"] = [f"p{i}" for i in range(600)]
    photos = c.immich().photos_de("im-claire", 600)
    assert [p["id"] for p in photos] == [f"p{i}" for i in range(600)]
    assert len(faux.recherches) == 3                        # 250 + 250 + 100 : suite par curseur
    assert "cursor" not in faux.recherches[0]
    assert faux.recherches[1]["cursor"] == "250" and faux.recherches[2]["cursor"] == "500"
    for corps in faux.recherches:
        assert not (set(corps) & A_PLAT)
        assert corps["filter"]["personIds"] == {"all": ["im-claire"]}
        assert corps["filter"]["type"] == {"eq": "IMAGE"}
        assert corps["filter"]["trashedAt"] == {"eq": None}  # corbeille exclue, écrit explicitement
        assert "page" not in corps


def test_3241_limite_et_curseur_nul(c, services):  # noqa: F811
    faux = services["immich"]
    assert [p["id"] for p in c.immich().photos_de("im-claire", 1)] == ["a1"]
    assert len(faux.recherches) == 1
    assert c.immich().photos_de("im-jp", 5) == []           # nextCursor nul : on s'arrête


def test_3241_faux_immich_refuse_le_melange(services):
    import httpx
    t = services["immich"].transport()
    with httpx.Client(transport=t, headers={"x-api-key": "cle"}) as cl:
        r = cl.post("http://x/api/search/metadata", json={"filter": {"personIds": {"all": ["a"]}}, "page": 1})
    assert r.status_code == 400 and "Deprecated field page" in r.text


def test_3241_envoi_sans_identifiant_d_appareil(c, services):  # noqa: F811
    assert c.immich().envoyer_image(b"x", "a.jpg", "2026-01-01T00:00:00Z") == "aff-1"
    corps = services["immich"].envois[0]
    assert b"deviceAssetId" not in corps and b"deviceId" not in corps
    assert b'name="assetData"' in corps and b'name="fileCreatedAt"' in corps
