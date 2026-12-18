"""Faux Immich, Gramps Web (l'arbre, en lecture) et Synology pour les tests (aucun accès réseau)."""
from __future__ import annotations

import io
import json

import httpx
from PIL import Image


def jpeg(largeur=1200, hauteur=1600, couleur=(180, 120, 90)) -> bytes:
    sortie = io.BytesIO()
    Image.new("RGB", (largeur, hauteur), couleur).save(sortie, "JPEG", quality=80)
    return sortie.getvalue()


class FauxImmich:
    def __init__(self):
        self.personnes = [
            {"id": "im-claire", "name": "Claire MARTIN", "birthDate": "1985-03-14", "isHidden": False},
            {"id": "im-jp", "name": "Jean-Pierre Duboiss", "birthDate": "1970-07-02", "isHidden": False},
            {"id": "im-paul", "name": "Paul MARTIN", "birthDate": "1983-01-09", "isHidden": False},
        ]
        self.photos = {"im-claire": ["a1", "a2"], "im-paul": ["p1"], "im-jp": []}
        self.ecrits: list[tuple[str, str, object]] = []
        self.envoyees: list[str] = []
        self.recherches: list[dict] = []       # corps reçus par /search/metadata
        self.envois: list[bytes] = []          # corps bruts reçus par POST /assets
        self.disparues: set[str] = set()      # 3.6.1 : photos supprimées d'Immich (400 comme le vrai)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def __call__(self, r: httpx.Request) -> httpx.Response:
        chemin = r.url.path
        if r.headers.get("x-api-key") != "cle":
            return httpx.Response(401)
        if chemin == "/api/people" and r.method == "GET":
            return httpx.Response(200, json={"people": self.personnes, "hasNextPage": False})
        if chemin.startswith("/api/people/") and r.method == "PUT":
            corps = json.loads(r.content)
            self.ecrits.append(("PUT", chemin, corps))
            pid = chemin.split("/")[3]
            for p in self.personnes:
                if p["id"] == pid:
                    if "name" in corps:
                        p["name"] = corps["name"]
                    if "birthDate" in corps:
                        p["birthDate"] = corps["birthDate"]
            return httpx.Response(200, json={})
        if chemin == "/api/search/metadata":
            # Comme Immich 3.2+ et 4 : forme structurée ; un champ à plat à côté de filter/orderBy/cursor = 400.
            corps = json.loads(r.content)
            self.recherches.append(corps)
            permis = {"filter", "orderBy", "cursor", "size", "withExif", "withPeople", "withStacked"}
            if set(corps) - permis:
                champ = sorted(set(corps) - permis)[0]
                return httpx.Response(400, json={"message": f"Deprecated field {champ} cannot be combined with filter/orderBy/cursor"})
            filtre = corps.get("filter") or {}
            pid = filtre["personIds"]["all"][0]
            tous = self.photos.get(pid, [])
            debut = int(corps["cursor"]) if corps.get("cursor") else 0
            taille = corps.get("size", 250)
            lot = tous[debut:debut + taille]
            items = [{"id": a, "width": 1200, "height": 1600, "originalMimeType": "image/jpeg",
                      "fileCreatedAt": "2024-05-01T10:00:00Z"} for a in lot]
            suite = str(debut + taille) if debut + taille < len(tous) else None
            return httpx.Response(200, json={"assets": {"count": len(items), "items": items, "nextPage": None,
                                                        "nextCursor": suite}})
        if chemin == "/api/faces":
            asset = r.url.params["id"]
            pid = next(p for p, a in self.photos.items() if asset in a)
            taille = 400 if asset.endswith("1") else 300
            return httpx.Response(200, json=[{"person": {"id": pid}, "imageWidth": 1200, "imageHeight": 1600,
                                              "boundingBoxX1": 400, "boundingBoxY1": 500,
                                              "boundingBoxX2": 400 + taille, "boundingBoxY2": 500 + taille}])
        if chemin.startswith("/api/assets/") and r.method == "GET":
            asset = chemin.split("/")[3]
            if asset in self.disparues:
                return httpx.Response(400, json={"message": "Not found or no asset.read access"})
            if chemin.count("/") == 3:                     # informations de la photo
                return httpx.Response(200, json={"id": asset, "isTrashed": False})
            return httpx.Response(200, content=jpeg(), headers={"content-type": "image/jpeg"})
        if chemin == "/api/assets" and r.method == "POST":
            self.envois.append(r.content)
            ident = f"aff-{len(self.envoyees) + 1}"
            self.envoyees.append(ident)
            return httpx.Response(201, json={"id": ident})
        if chemin == "/api/assets" and r.method == "DELETE":
            self.ecrits.append(("DELETE", chemin, json.loads(r.content)))
            return httpx.Response(204)
        if chemin == "/api/albums" and r.method == "GET":
            return httpx.Response(200, json=[])
        if chemin == "/api/albums" and r.method == "POST":
            return httpx.Response(201, json={"id": "album-1"})
        if chemin.startswith("/api/albums/"):
            return httpx.Response(200, json={})
        return httpx.Response(404)


class FauxGramps:
    """3.23 : l'arbre lu dans Gramps Web (gramps-web-api : /api/token/, /api/people/, /api/families/, /api/events/),
    en LECTURE SEULE, avec le même petit monde que l'ancien faux arbre : Claire et Paul MARTIN (ancien identifiant
    t-claire / t-paul en attribut de Gramps posé par la bascule de Racines, Immich im-claire / im-paul), leurs genres, naissances, leur
    couple (mariage, divorce), les décès, et des personnes et liens en plus pour l'arbre de Sillage. Personnes inventées.

    Les tests règlent l'arbre comme avant : `mariages`, `divorces` (clé = paire triée), `deces`, `genres`, `naissances`,
    `type_lien` (SPOUSE_OF ou SIBLING_OF pour Claire et Paul), `couple`, `muet`, `autres` [{id, name, gender, immich}],
    `autres_liens` [{fromPersonId, toPersonId, type, divorceDate?}]. Toute requête qui n'est pas une lecture (hors
    demande de jeton) est notée dans `ecrits` : carnet ne doit jamais en faire."""

    GENRES = {"FEMALE": 0, "MALE": 1, "UNKNOWN": 2}

    def __init__(self):
        self.ecrits: list[tuple[str, str]] = []
        self.mariages: dict[tuple[str, str], str] = {}     # (a, b) triés → date ; rangé sur le couple
        self.divorces: dict[tuple[str, str], str] = {}
        self.deces: dict[str, str] = {}
        self.genres: dict[str, str] = {"t-claire": "FEMALE", "t-paul": "MALE"}
        self.type_lien = "SPOUSE_OF"                       # SIBLING_OF pour des essais de fratrie
        self.muet = False                                  # vrai : ne répond plus (503)
        self.couple = True                                 # faux : Claire et Paul ne sont pas liés dans l'arbre
        self.autres: list[dict] = []
        self.autres_liens: list[dict] = []
        self.naissances: dict[str, str] = {"t-claire": "1985-03-14", "t-paul": "1983-01-09"}
        self.jetons = 0

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    # ------------------------------------------------------------ l'arbre, rangé comme Gramps

    @staticmethod
    def _dateval(date: str) -> list:
        morceaux = [int(x) for x in (date or "").split("-") if x]
        a, m, j = (morceaux + [0, 0, 0])[:3]
        return [j, m, a, False]

    def _monde(self) -> tuple[list, list, list]:
        gens = [{"id": "t-claire", "name": "Claire MARTIN", "gender": self.genres.get("t-claire", "UNKNOWN"),
                 "immich": "im-claire"},
                {"id": "t-paul", "name": "Paul MARTIN", "gender": self.genres.get("t-paul", "UNKNOWN"), "immich": "im-paul"}]
        gens += [{**a, "gender": self.genres.get(a["id"], a.get("gender", "UNKNOWN"))} for a in self.autres]
        genre_de = {g["id"]: g["gender"] for g in gens}
        evenements, personnes = [], []
        for g in gens:
            pid = g["id"]
            prenom, _, nom = g["name"].partition(" ")
            attributs = [{"_class": "Attribute", "type": "treemich", "value": pid}]
            if g.get("immich"):
                attributs.append({"_class": "Attribute", "type": "Immich", "value": g["immich"]})
            code = self.GENRES.get(g["gender"], 3)
            if code == 3:
                attributs.append({"_class": "Attribute", "type": "genre treemich", "value": g["gender"]})
            refs, p = [], {"handle": f"h-{pid}", "gender": code, "birth_ref_index": -1, "death_ref_index": -1,
                           "primary_name": {"first_name": prenom, "surname_list": [{"surname": nom}]},
                           "attribute_list": attributs}
            if self.naissances.get(pid):
                p["birth_ref_index"] = len(refs)
                refs.append({"ref": f"n-{pid}"})
                evenements.append({"handle": f"n-{pid}", "type": "Birth", "date": {"dateval": self._dateval(self.naissances[pid])}})
            if pid in self.deces:
                p["death_ref_index"] = len(refs)
                refs.append({"ref": f"d-{pid}"})
                evenements.append({"handle": f"d-{pid}", "type": "Death", "date": {"dateval": self._dateval(self.deces[pid])}})
            p["event_ref_list"] = refs
            personnes.append(p)
        familles: dict = {}

        def famille(parents: tuple, married: bool = False) -> dict:
            cle = tuple(sorted(parents))
            if cle not in familles:
                peres = [x for x in cle if genre_de.get(x) != "FEMALE"]
                meres = [x for x in cle if genre_de.get(x) == "FEMALE"]
                ordre = (peres + meres) if len(cle) == 2 else list(cle)
                pere = ordre[0] if ordre and (len(cle) == 2 or genre_de.get(ordre[0]) != "FEMALE") else None
                mere = ordre[1] if len(cle) == 2 else (ordre[0] if ordre and pere is None else None)
                familles[cle] = {"handle": f"f-{len(familles) + 1}", "father_handle": f"h-{pere}" if pere else None,
                                 "mother_handle": f"h-{mere}" if mere else None, "type": "Unknown",
                                 "child_ref_list": [], "event_ref_list": []}
            if married:
                familles[cle]["type"] = "Married"
            return familles[cle]

        def couple(a: str, b: str, divorce: str = "") -> None:
            f = famille((a, b), married=True)
            cle = tuple(sorted((a, b)))
            if self.mariages.get(cle):
                evenements.append({"handle": f"m-{f['handle']}", "type": "Marriage", "date": {"dateval": self._dateval(self.mariages[cle])}})
                f["event_ref_list"].append({"ref": f"m-{f['handle']}"})
            divorce = self.divorces.get(cle) or divorce
            if divorce:
                evenements.append({"handle": f"v-{f['handle']}", "type": "Divorce", "date": {"dateval": self._dateval(divorce)}})
                f["event_ref_list"].append({"ref": f"v-{f['handle']}"})

        if self.couple and self.type_lien == "SPOUSE_OF":
            couple("t-claire", "t-paul")
        elif self.couple:
            f = {"handle": "f-fratrie", "father_handle": None, "mother_handle": None, "type": "Unknown",
                 "child_ref_list": [{"ref": "h-t-claire"}, {"ref": "h-t-paul"}], "event_ref_list": []}
            familles[("fratrie",)] = f
        parents_de: dict[str, set] = {}
        for l in self.autres_liens:
            de, vers, t = l["fromPersonId"], l["toPersonId"], l["type"]
            if t == "SPOUSE_OF":
                couple(de, vers, (l.get("divorceDate") or "")[:10])
            elif t in ("PARENT_OF", "CHILD_OF"):
                parent, enfant = (de, vers) if t == "PARENT_OF" else (vers, de)
                parents_de.setdefault(enfant, set()).add(parent)
            elif t == "SIBLING_OF":
                familles[("fratrie", de, vers)] = {"handle": f"f-s-{de}-{vers}", "father_handle": None, "mother_handle": None,
                                                   "type": "Unknown", "child_ref_list": [{"ref": f"h-{de}"}, {"ref": f"h-{vers}"}],
                                                   "event_ref_list": []}
        for enfant, parents in parents_de.items():
            famille(tuple(parents))["child_ref_list"].append({"ref": f"h-{enfant}"})
        return personnes, list(familles.values()), evenements

    def __call__(self, r: httpx.Request) -> httpx.Response:
        chemin = r.url.path
        if chemin == "/api/token/" and r.method == "POST":
            self.jetons += 1
            return httpx.Response(200, json={"access_token": f"j{self.jetons}"})
        if r.method != "GET":
            self.ecrits.append((r.method, chemin))
            return httpx.Response(405)
        if r.headers.get("authorization") != f"Bearer j{self.jetons}":
            return httpx.Response(401)
        if self.muet:
            return httpx.Response(503)
        personnes, familles, evenements = self._monde()
        donnees = {"/api/people/": personnes, "/api/families/": familles, "/api/events/": evenements}
        if chemin in donnees:
            return httpx.Response(200, json=donnees[chemin])
        return httpx.Response(404)
