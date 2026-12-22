"""Ce que carnet donne aux autres : kit d'urgence, copie Synology Contacts, Home Assistant.

Home Assistant : `/ha/contacts` (nouvelle adresse unique) et les adresses de la 1.3
(`/ha/personnes`, `/ha/anniversaires`, `/ha/invite`, `/ha/portraits/candidats`, `/ha/portrait`),
gardées à l'identique pour que rien ne casse. Aucun nom ni aucune date dans les journaux.
"""
from __future__ import annotations

import json
import logging
import re

import httpx

from . import anniversaires, export, foyers, images, synchro
from .carddav import Conflit, ErreurICloud
from .carnet import Carnet, ErreurCarnet
from .liaisons import DUREE_CACHE
from .modele import GROUPE_URGENCE, nom_affiche
from .normalisation import GROUPES_PROCHES, cle_texte
from .temps import iso, maintenant

log = logging.getLogger("carnet")
KIT_VCF = "contacts-urgence.vcf"
SEUIL_SYNOLOGY = 0.05


# ================================================================ kit d'urgence

def envoyer_kit(c: Carnet) -> dict:
    """Groupe « Urgence » → contacts-urgence.vcf dans le dossier du kit, puis régénération."""
    c.exiger_ecriture("le kit d'urgence")
    dossier = c.cfg.kit_config
    if not dossier or not dossier.is_dir():
        raise ErreurCarnet("Dossier du kit introuvable : vérifie le volume ${KIT_DATA_DIR}/config dans la stack.")
    lignes = [l for l in c.base.tous("SELECT uid, texte, fiche FROM fiches")
              if GROUPE_URGENCE in json.loads(l["fiche"]).get("groupes", [])]
    if not lignes:
        raise ErreurCarnet("Aucun contact dans le groupe Urgence.")
    # Cartes nettoyées (sans données internes d'iCloud), photos réduites pour la liseuse
    textes = []
    for l in lignes:
        f = json.loads(l["fiche"])
        textes.append(export.vcard(f, l["uid"], None))
    export.ecrire_atomique(dossier / KIT_VCF, "".join(textes))
    res = {"nb": len(lignes), "fichier": KIT_VCF, "regeneration": None, "le": iso(maintenant())}
    if c.cfg.kit_token:
        try:
            with c.http("kit") as client:
                r = client.post(f"{c.cfg.kit_url}/generer", timeout=300,
                                headers={"Authorization": f"Bearer {c.cfg.kit_token}"})
            res["regeneration"] = "ok" if r.status_code < 300 else f"erreur HTTP {r.status_code}"
        except httpx.HTTPError as exc:
            res["regeneration"] = f"kit injoignable ({exc.__class__.__name__})"
    else:
        res["regeneration"] = "non demandée (MAISON_JETON absent)"
    c.base.ecrire("dernier_envoi_kit", res)
    c.base.noter("kit", f"Kit d'urgence : {res['nb']} contact(s) envoyés, régénération {res['regeneration']}")
    return res


# ================================================================ Synology Contacts (miroir d'iCloud)

def copier_synology(c: Carnet, forcer: bool = False, avancer=None) -> dict:
    """Synology Contacts à l'identique d'iCloud (cartes et groupes). Arrêt sans rien écrire si plus
    de 5 % des fiches déjà copiées changeraient d'un coup — sauf la première fois après la 1.3,
    dont la copie portait des identifiants « carnet-… » : elle est remplacée entièrement.
    avancer(progression 0…1, message) : suivi de la copie (bouton à anneau)."""
    avancer = avancer or (lambda *_: None)
    if not c.cfg.synology_url:
        return {"desactivee": True}
    c.exiger_ecriture("Synology Contacts")
    dav = c.synology()
    bilan = {"le": iso(maintenant()), "crees": 0, "modifies": 0, "supprimes": 0, "erreurs": [], "ok": True}
    try:
        avancer(0.02, "Lecture de Synology Contacts…")
        distantes = {x.uid: x for x in (synchro.analyser(b.href, b.etag, b.texte) for b in dav.lister())}
        voulues = {l["uid"]: l["texte"] for l in c.base.tous("SELECT uid, texte FROM fiches")}
        voulues.update({l["uid"]: l["texte"] for l in c.base.tous("SELECT uid, texte FROM groupes")})
        actions = []
        for uid, texte in voulues.items():
            d = distantes.get(uid)
            if d is None:
                actions.append(("creer", uid, texte, None, dav.href_nouveau(uid)))
            elif synchro.empreinte_synology(d.texte) != synchro.empreinte_synology(texte):
                actions.append(("modifier", uid, texte, d.etag, d.href))
        for uid, d in distantes.items():
            if uid not in voulues:
                actions.append(("supprimer", uid, None, d.etag, d.href))
        ancienne_copie = distantes and all(u.startswith("carnet-") for u in distantes)
        touches = sum(1 for a in actions if a[0] != "creer")
        if distantes and not (forcer or ancienne_copie) and touches > max(5, SEUIL_SYNOLOGY * len(distantes)):
            raise ErreurCarnet(f"Copie Synology bloquée : {touches} fiches sur {len(distantes)} changeraient d'un coup "
                               "(plus de 5 %). Vérifie, puis « Forcer la copie » si c'est voulu.")
        total = len(actions)
        avancer(0.08, f"{total} fiche(s) à copier…" if total else "Déjà à jour.")
        for n, (action, uid, texte, etag, href) in enumerate(actions, 1):
            if n % 5 == 0 or n == total:
                avancer(0.08 + 0.92 * n / total, f"{n} / {total} fiche(s) copiée(s)")
            try:
                if action == "supprimer":
                    dav.supprimer(href, etag)
                    bilan["supprimes"] += 1
                else:
                    dav.ecrire(href, texte, etag)
                    bilan["crees" if action == "creer" else "modifies"] += 1
            except (Conflit, ErreurICloud) as exc:
                bilan["erreurs"].append(str(exc))
                if "refuse la connexion" in str(exc):
                    break
    except (ErreurICloud, ErreurCarnet) as exc:
        bilan.update(ok=False, erreur=str(exc))
    finally:
        dav.fermer()
    c.base.ecrire("synology", bilan)
    c.base.noter("synology", f"Synology Contacts : {bilan['crees']} créée(s), {bilan['modifies']} mise(s) à jour, "
                 f"{bilan['supprimes']} retirée(s)" + (f" — {bilan.get('erreur')}" if bilan.get("erreur") else ""),
                 {k: bilan[k] for k in ("crees", "modifies", "supprimes")})
    return bilan


def _proprietes(texte: str) -> set[str]:
    """Les lignes d'une carte comme la comparaison avec Synology les voit (synchro.ligne_comme_synology)."""
    return {x for x in (synchro.ligne_comme_synology(l) for l in synchro.deplier(texte)) if x is not None}


def _nom_ligne(l: str) -> str:
    return synchro._decouper(l)[1] or l.split(":", 1)[0].split(";", 1)[0].upper()


def _masquer(l: str) -> str:
    """La forme d'une ligne sans ses données : paramètres gardés, chiffres → 9, lettres → a (« tel;type=cell:+99 9 99… »)."""
    tete, _, valeur = l.partition(":")
    return tete + ":" + "".join("9" if ch.isdigit() else "a" if ch.isalpha() else ch for ch in valeur[:60])


def apercu_synology(c: Carnet) -> dict:
    """2.17 : ce que la copie vers Synology changerait, sans rien écrire. Pour chaque fiche à modifier, les
    propriétés de la carte qui diffèrent (PHOTO, NOTE, X-…) ; aucun nom ni valeur dans le rapport."""
    if not c.cfg.synology_url:
        raise ErreurCarnet("Synology Contacts n'est pas configuré.")
    dav = c.synology()
    try:
        distantes = {x.uid: x for x in (synchro.analyser(b.href, b.etag, b.texte) for b in dav.lister())}
    except ErreurICloud as exc:
        return {"ok": False, "raison": str(exc)}
    finally:
        dav.fermer()
    voulues = {l["uid"]: l["texte"] for l in c.base.tous("SELECT uid, texte FROM fiches")}
    voulues.update({l["uid"]: l["texte"] for l in c.base.tous("SELECT uid, texte FROM groupes")})
    creer = [u for u in voulues if u not in distantes]
    retirer = [u for u in distantes if u not in voulues]
    par_propriete: dict[str, int] = {}
    seule: dict[str, int] = {}
    formes: dict[str, list] = {}                     # 2.17.1 : la forme des lignes qui diffèrent, valeurs masquées
    modifier = 0
    for uid, texte in voulues.items():
        d = distantes.get(uid)
        if d is None or synchro.empreinte_synology(d.texte) == synchro.empreinte_synology(texte):
            continue
        modifier += 1
        ecart = _proprietes(texte) ^ _proprietes(d.texte)
        noms = sorted({_nom_ligne(l) for l in ecart})
        for n in noms:
            par_propriete[n] = par_propriete.get(n, 0) + 1
            if len(formes.setdefault(n, [])) < 3:
                ici = sorted(_masquer(l) for l in _proprietes(texte) - _proprietes(d.texte) if _nom_ligne(l) == n)
                la = sorted(_masquer(l) for l in _proprietes(d.texte) - _proprietes(texte) if _nom_ligne(l) == n)
                if (ici, la) not in formes[n]:
                    formes[n].append((ici[:2], la[:2]))
        if len(noms) == 1:
            seule[noms[0]] = seule.get(noms[0], 0) + 1
    touches = modifier + len(retirer)
    bloquee = bool(distantes) and touches > max(5, SEUIL_SYNOLOGY * len(distantes))
    tri = sorted(par_propriete.items(), key=lambda x: -x[1])
    notes = [f"Synology relu : {len(distantes)} carte(s). La copie créerait {len(creer)} carte(s), en modifierait {modifier}, "
             f"en retirerait {len(retirer)}." + (" Elle est bloquée (plus de 5 % d'un coup)." if bloquee else "")]
    if tri:
        notes.append("Ce qui diffère, par propriété de la carte : "
                     + ", ".join(f"{n} sur {k} fiche(s)" + (f" (seule différence pour {seule[n]})" if seule.get(n) else "")
                                 for n, k in tri[:8]) + ".")
    if tri and formes.get(tri[0][0]):
        f = formes[tri[0][0]][0]
        notes.append(f"Exemple de {tri[0][0]} (valeurs masquées) — dans carnet : {' / '.join(f[0]) or 'absente'} ; "
                     f"dans Synology : {' / '.join(f[1]) or 'absente'}.")
    return {"ok": True, "le": iso(maintenant()), "lignes": [], "ecarts": [], "notes": notes,
            "synology": {"creer": len(creer), "modifier": modifier, "retirer": len(retirer), "bloquee": bloquee,
                         "proprietes": dict(tri), "seule": seule,
                         "formes": {n: [{"carnet": a, "synology": b} for a, b in f] for n, f in formes.items()}}}


# ================================================================ Home Assistant

def _noms_immich(c: Carnet) -> dict[str, str]:
    d = c.memo_present("liens", DUREE_CACHE)
    return {p["id"]: p["nom"] for p in (d or {}).get("immich", [])}


def contacts_ha(c: Carnet) -> list[dict]:
    """Toutes les fiches, avec le nom donné à HA : celui d'Immich quand la fiche est liée."""
    from . import personnes
    noms = _noms_immich(c)
    liens = c.liaisons()
    ids = personnes.ids(c)
    res = []
    for uid, f in c.fiches().items():
        lien = liens.get(uid, {})
        # 3.27 : un foyer n'est pas une personne : ni naissance ni « proche » ; les consommateurs le filtrent
        foyer = foyers.pour_api(c, uid, ids)
        naissance = "" if foyer["foyer"] else f.get("anniversaire")
        lue = anniversaires.analyser(naissance)
        res.append({"carnet_id": uid, "personne_id": ids.get(uid, ""),
                    "nom": noms.get(lien.get("immich")) or nom_affiche(f), "nom_carnet": nom_affiche(f),
                    "prenom": f.get("prenom", ""), "immich_id": lien.get("immich"), "arbre_id": lien.get("arbre"),
                    "groupes": f.get("groupes", []), **foyer,
                    "proche": not foyer["foyer"] and bool(set(f.get("groupes", [])) & GROUPES_PROCHES),
                    "naissance": naissance or None,
                    "jour": lue[0] if lue else None, "mois": lue[1] if lue else None, "annee": lue[2] if lue else None})
    return sorted(res, key=lambda p: p["nom"].casefold())


def personnes_ha(c: Carnet) -> list[dict]:
    """3.27 : les fiches qui sont des personnes (sans les foyers)."""
    return [p for p in contacts_ha(c) if not p["foyer"]]


def ha_contacts(c: Carnet, avec_foyers: bool = False) -> dict:
    """3.27 : des personnes seulement ; `?foyers=1` ajoute les foyers, avec `foyer` et `membres` sur eux seuls."""
    liste = contacts_ha(c) if avec_foyers else personnes_ha(c)
    log.info("HA contacts : %d fiche(s) renvoyée(s)", len(liste))
    return {"genere_le": iso(maintenant()), "nombre": len(liste),
            "contacts": [{k: p[k] for k in ("carnet_id", "personne_id", "nom", "prenom", "immich_id", "arbre_id",
                                            "groupes", "proche", "naissance", "jour", "mois", "annee",
                                            *(("foyer", "membres") if p["foyer"] else ()))} for p in liste]}


def ha_personnes(c: Carnet) -> dict:
    """1.3 : fiches liées à Immich et proches (liste de la carte de réservation).
    3.1 : `personne_id` (identifiant maison) et `immich_id` (vide si non liée) : la carte les écrit dans la
    description de l'événement du calendrier, pour que Gazette et carnet relient le séjour sans passer par le nom."""
    return {"personnes": [{"nom": p["nom"], "immich": bool(p["immich_id"]), "personne_id": p["personne_id"],
                           "immich_id": p["immich_id"] or ""} for p in personnes_ha(c)
                          if p["immich_id"] or p["proche"]]}


def sillage_personnes(c: Carnet) -> dict:
    """2.15 : les fiches liées à une personne d'Immich, pour la liste d'ouverture de Sillage.
    Le nom est celui de la fiche ; la date de naissance n'est pas donnée (celle d'Immich fait foi dans Sillage).
    2.24.1 : `deces`, la date de décès connue de carnet (« AAAA-MM-JJ », partielle ou vide) : Sillage y arrête le chemin."""
    from . import attentes
    morts = attentes.decedes(c)
    return {"personnes": [{"carnet_id": p["carnet_id"], "personne_id": p["personne_id"], "nom": p["nom_carnet"],
                           "immich_id": p["immich_id"],
                           "groupes": p["groupes"], "proche": p["proche"], "decede": p["carnet_id"] in morts,
                           "deces": morts.get(p["carnet_id"], "")}
                          for p in personnes_ha(c) if p["immich_id"]]}


def gazette_personnes(c: Carnet) -> dict:
    """2.20 : noms et dates de naissance pour Gazette (livret « le monde le jour de votre naissance »).
    `nom` : le nom donné à Home Assistant (celui d'Immich quand la fiche est liée), celui que HA annonce
    pour un séjour ; `nom_carnet` : le nom de la fiche. `naissance` : AAAA-MM-JJ seulement si jour, mois et
    année sont connus, sinon null. `genre` (2.27) : « femme », « homme », « autre » ou vide si inconnu,
    pour accorder le titre du journal à scandale de Gazette ; `immich_id` (2.27) : la personne d'Immich liée
    à la fiche (vide sinon), pour chercher ses photos entre deux séjours. `journaux` (2.29) : « Pour les journaux »,
    ce que le propriétaire sait de la personne (vide sinon). `parus` (2.30) : les 10 derniers numéros parus (événement,
    descriptions, textes imprimés). `livre_or` (2.31) : les 10 derniers mots laissés dans le livre d'or. Les personnes décédées ne sont pas données. Lecture seule."""
    from . import attentes, genres, journaux
    morts = attentes.decedes(c)
    res = []
    for p in personnes_ha(c):
        if p["carnet_id"] in morts:
            continue
        complete = f"{p['annee']:04d}-{p['mois']:02d}-{p['jour']:02d}" if p["jour"] and p["mois"] and p["annee"] else None
        res.append({"carnet_id": p["carnet_id"], "personne_id": p["personne_id"], "nom": p["nom"],
                    "nom_carnet": p["nom_carnet"], "prenom": p["prenom"],
                    "naissance": complete, "jour": p["jour"], "mois": p["mois"], "annee": p["annee"],
                    "genre": genres.de(c, p["carnet_id"]), "immich_id": p["immich_id"] or "",
                    "journaux": journaux.de_personne(c, p["personne_id"]),
                    "parus": journaux.parus(c, p["personne_id"])[:journaux.PARUS_LISTE],
                    "livre_or": [{"le": x["le"], "message": x["message"]}
                                 for x in journaux.livre_or(c, p["personne_id"])[:journaux.LIVRE_LISTE]]})
    log.info("Gazette : %d personne(s) renvoyée(s)", len(res))
    return {"genere_le": iso(maintenant()), "personnes": res}


def registre_personnes(c: Carnet) -> dict:
    """3.10 : les personnes que Registre propose dans « Nouveau séjour » (même liste que la carte de réservation de
    Home Assistant : fiches liées à Immich et proches), sans les personnes décédées. Seulement `personne_id`, `nom`
    (celui donné à HA), `prenom`, `immich_id` (vide si non liée). Ni date, ni téléphone, ni adresse. Lecture seule."""
    from . import attentes
    morts = attentes.decedes(c)
    res = [{"personne_id": p["personne_id"], "nom": p["nom"], "prenom": p["prenom"], "immich_id": p["immich_id"] or ""}
           for p in personnes_ha(c) if (p["immich_id"] or p["proche"]) and p["carnet_id"] not in morts
           and p["personne_id"]]
    log.info("Registre : %d personne(s) renvoyée(s)", len(res))
    return {"genere_le": iso(maintenant()), "personnes": sorted(res, key=lambda x: x["nom"].casefold())}


def douze_points_personnes(c: Carnet) -> dict:
    """2.22.1 : prénoms et noms pour Douze points (choisir les invités d'une soirée en tapant leur nom).
    3.8 : `immich_id` (la personne d'Immich liée à la fiche, vide sinon), pour que Douze points montre le portrait
    de l'invité sur sa carte d'arrivée ; Douze points lit le portrait chez Immich avec sa propre clé.
    3.9 : `lieu` ({lat, lon, precision} : « maison » ou « ville », ou null) pour l'ouverture de Douze points 1.21,
    et `moi` (vrai sur la seule fiche choisie dans Réglages › Ma fiche). Jamais l'adresse écrite.
    Rien d'autre n'est donné : ni date, ni téléphone, ni adresse, ni groupe. Les fiches sans prénom
    (entreprises) et les personnes décédées ne sont pas données. Lecture seule."""
    from . import attentes, lieux
    morts = attentes.decedes(c)
    places = lieux.points(c)
    moi = (getattr(c.cfg, "ma_fiche", "") or "").strip()
    res = [{"carnet_id": p["carnet_id"], "personne_id": p["personne_id"], "prenom": p["prenom"], "nom": p["nom_carnet"],
            "immich_id": p["immich_id"] or "", "lieu": places.get(p["carnet_id"]), "moi": bool(moi) and p["carnet_id"] == moi}
           for p in personnes_ha(c) if (p["prenom"] or p["carnet_id"] == moi) and p["carnet_id"] not in morts]
    log.info("Douze points : %d personne(s) renvoyée(s)", len(res))
    return {"genere_le": iso(maintenant()), "personnes": res}


def bastide_contacts(c: Carnet, groupe: str = "Bastide", avec_foyers: bool = False) -> dict:
    """3.7 : contacts du groupe iCloud demandé (défaut « Bastide ») pour Bastide (intervenants des biens : agence,
    syndic, assureurs, artisans, locataire). Seulement : `uid`, `nom` (nom affiché), `entreprise`, `emails`,
    `telephones`. Ni date de naissance, ni adresse postale, ni note, ni photo. Les personnes décédées ne sont pas
    données. Le groupe se compare sans tenir compte de la casse. Lecture seule. 3.27 : sans les foyers, sauf `?foyers=1`."""
    from . import attentes
    cherche = (groupe or "").strip().casefold() or "bastide"
    morts = attentes.decedes(c)
    from . import personnes
    ids = personnes.ids(c)
    res = []
    for uid, f in c.fiches().items():
        if uid in morts or (f.get("foyer") and not avec_foyers) or cherche not in {str(g).strip().casefold() for g in f.get("groupes", [])}:
            continue
        res.append({"uid": uid, "nom": nom_affiche(f), "entreprise": f.get("societe", "") or "",
                    "emails": [e["valeur"] for e in f.get("courriels", []) if e.get("valeur")],
                    "telephones": [t.get("affichage") or t["valeur"] for t in f.get("telephones", []) if t.get("valeur")],
                    # 3.27 : clés présentes seulement sur un foyer (la forme d'une personne ne change pas)
                    **(foyers.pour_api(c, uid, ids) if f.get("foyer") else {})})
    res.sort(key=lambda x: (x["nom"].casefold(), x["uid"]))
    log.info("Bastide : %d contact(s) renvoyé(s)", len(res))
    return {"genere_le": iso(maintenant()), "groupe": (groupe or "").strip() or "Bastide", "nombre": len(res), "contacts": res}


def ha_anniversaires(c: Carnet) -> dict:
    """Naissances, et depuis la 2.8 les mariages (clé « mariages »). Une personne décédée n'est
    plus annoncée ; un couple divorcé non plus."""
    from . import attentes, famille
    morts, divorces = attentes.decedes(c), famille.divorces(c)
    personnes = [p for p in personnes_ha(c) if p["carnet_id"] not in morts]
    entrees = [{"nom": p["nom"], "jour": p["jour"], "mois": p["mois"], "annee": p["annee"], "immich": bool(p["immich_id"])}
               for p in personnes if p["jour"]]
    liste = anniversaires.assembler(entrees)
    fiches = c.fiches()
    # 2.9.2 : une entrée par couple (« A et B ») quand le conjoint est connu par l'arbre et a une
    # fiche ; sinon une entrée au nom de la personne. Un couple dont l'un est décédé n'est plus annoncé.
    conjoints = famille.conjoints(c)
    noms = {p["carnet_id"]: p["nom"] for p in personnes_ha(c)}
    mariages, vus = [], set()
    for p in personnes:
        uid = p["carnet_id"]
        lue = anniversaires.analyser(fiches[uid].get("mariage"))
        if not lue or uid in divorces:
            continue
        autre = conjoints.get(uid)
        if autre in morts:
            continue
        if autre:
            paire = tuple(sorted((uid, autre)))
            if paire in vus:
                continue
            vus.add(paire)
            deux = sorted((noms[uid], noms[autre]), key=str.casefold)
            mariages.append({"nom": " et ".join(deux), "noms": deux, "couple": True, "jour": lue[0], "mois": lue[1],
                             "annee": lue[2], "immich": bool(p["immich_id"])})
        else:
            mariages.append({"nom": p["nom"], "noms": [p["nom"]], "couple": False, "jour": lue[0], "mois": lue[1],
                             "annee": lue[2], "immich": bool(p["immich_id"])})
    mariages = anniversaires.assembler(mariages)
    log.info("HA anniversaires : %d naissance(s), %d mariage(s)", len(liste), len(mariages))
    return {"genere_le": iso(maintenant()), "nombre": len(liste), "anniversaires": liste, "mariages": mariages}


def ha_fetes(c: Carnet) -> dict:
    """Fêtes des contacts dont un groupe attend la fête (case du tableau des attentes). La date
    est celle de la carte, sinon celle du calendrier : l'annonce n'attend pas l'écriture dans iCloud."""
    from . import attentes
    morts, tableau, fiches = attentes.decedes(c), attentes.par_groupe(c), c.fiches()
    entrees = []
    for p in personnes_ha(c):
        f = fiches[p["carnet_id"]]
        if p["carnet_id"] in morts or "fete" not in attentes.attendues(f, tableau):
            continue
        lue = anniversaires.analyser(attentes.fete_de(f)[0])
        if lue:
            entrees.append({"nom": p["nom"], "prenom": p["prenom"], "jour": lue[0], "mois": lue[1], "annee": None,
                            "immich": bool(p["immich_id"])})
    liste = anniversaires.assembler(entrees)
    log.info("HA fêtes : %d entrée(s)", len(liste))
    return {"genere_le": iso(maintenant()), "nombre": len(liste), "fetes": liste}


def ha_invite(c: Carnet, nom: str) -> dict:
    """Nom (ou identifiant Immich) → fiche de l'invité. 404 inconnu, 409 plusieurs."""
    brut = re.sub(r"\s*\(\d{4}-\d{2}-\d{2}\s*(?:→|->)\s*\d{4}-\d{2}-\d{2}\)\s*$", "", (nom or "").strip())
    personnes = [p for p in personnes_ha(c) if p["immich_id"] or p["proche"]]
    uuid_ = re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", brut.lower())
    if uuid_:
        trouves = [p for p in personnes if p["immich_id"] == uuid_.group(0)]
    else:
        cle = cle_texte(brut)
        trouves = [p for p in personnes if cle in (cle_texte(p["nom"]), cle_texte(p["nom_carnet"]))]
    if not trouves:
        raise LookupError(f"« {brut} » n'est ni un proche ni un contact lié à Immich dans carnet.")
    if len(trouves) > 1:
        raise ValueError(f"Plusieurs personnes s'appellent « {brut} » : mets l'identifiant Immich dans le champ.")
    p = trouves[0]
    annif = p["naissance"] or ""
    from . import alimentation
    # 2.28 : identifiant maison et indicateur d'allergies (statut seulement, jamais le contenu)
    return {"nom": p["nom"], "prenom": p["prenom"], "naissance": annif or None, "annee_connue": len(annif) == 10,
            "immich_id": p["immich_id"], "arbre_id": p["arbre_id"], "groupes": p["groupes"], "carnet_id": p["carnet_id"],
            "personne_id": p["personne_id"], **alimentation.indicateur(c, p["personne_id"])}


def _invite_ou_foyer(c: Carnet, nom: str) -> dict:
    """3.27 : pour les seules demandes d'alimentation par nom : la personne (comme /ha/invite), sinon le foyer qui porte
    exactement ce nom (ses membres sont alors réunis) ; une réservation au nom du foyer garde ses allergies."""
    try:
        return ha_invite(c, nom)
    except LookupError:
        brut = re.sub(r"\s*\(\d{4}-\d{2}-\d{2}\s*(?:→|->)\s*\d{4}-\d{2}-\d{2}\)\s*$", "", (nom or "").strip())
        foyers_ = [p for p in contacts_ha(c) if p["foyer"] and cle_texte(brut) in (cle_texte(p["nom"]), cle_texte(p["nom_carnet"]))]
        if len(foyers_) != 1:
            raise
        return foyers_[0]


def ha_allergies(c: Carnet, personne_id: str = "", nom: str = "") -> dict:
    """2.28 : indicateur d'allergies d'une personne pour Home Assistant, par identifiant maison (suivi des
    fusions) ou par nom (même recherche que /ha/invite). Statut « inconnu », « aucune » ou « a_connaitre »,
    et la date de vérification ; jamais la liste. Identifiant inconnu : statut « inconnu »."""
    from . import alimentation, personnes
    if personne_id:
        uid = personnes.uid_de(c, personne_id.strip())
        ident = personnes.ids(c).get(uid) if uid else None
        log.info("HA allergies : demande par identifiant")
        return {"personne_id": ident or personne_id.strip(), "connue": bool(ident), **alimentation.indicateur(c, ident)}
    fiche = _invite_ou_foyer(c, nom)
    log.info("HA allergies : demande par nom")
    return {"personne_id": fiche["personne_id"], "connue": True, **alimentation.indicateur(c, fiche["personne_id"])}


def ha_aliments(c: Carnet, personne_id: str = "", nom: str = "") -> dict:
    """3.5 : listes d'alimentation et note d'hôte d'une personne pour les champs aliments d'une chambre de Home
    Assistant (plan du 17/11/2026, étape 3). Par identifiant maison (fusions suivies) ou par nom (même recherche que
    /ha/invite, « Nom (dates) » accepté). 404 inconnue, 409 plusieurs personnes du même nom."""
    from . import alimentation, personnes
    if personne_id:
        uid = personnes.uid_de(c, personne_id.strip())
        ident = personnes.ids(c).get(uid) if uid else None
        if not ident:
            raise LookupError("Identifiant maison inconnu de carnet.")
        f = c.fiches().get(uid) or {}
        nom_ = next((p["nom"] for p in personnes_ha(c) if p["personne_id"] == ident), nom_affiche(f))
    else:
        fiche = _invite_ou_foyer(c, nom)
        ident, nom_ = fiche["personne_id"], fiche["nom"]
    log.info("HA aliments : fiche demandée par %s", "identifiant" if personne_id else "nom")
    res = {"personne_id": ident, "nom": nom_, "connue": True, **alimentation.pour_ha(c, ident)}
    membres = alimentation.membres_du_foyer(c, ident)
    if membres is not None:       # 3.27.1 : sur un foyer seulement, pour que l'appli lectrice n'offre pas de le modifier
        res.update(foyer=True, membres=membres)
    return res


def ha_aliments_annuaire(c: Carnet) -> dict:
    """3.5 : annuaire de l'alimentation (carte « Fiches invités » de Home Assistant)."""
    from . import alimentation
    liste = alimentation.annuaire(c)
    log.info("HA aliments : annuaire de %d personne(s)", len(liste))
    return {"genere_le": iso(maintenant()), "personnes": liste}


def _uid_immich(c: Carnet, immich_id: str) -> str | None:
    return next((u for u, v in c.liaisons().items() if v.get("immich") == immich_id), None)


def _sans_disparues(c: Carnet, uid: str, cands: list[dict]) -> list[dict]:
    """3.6.1 : les candidats dont la photo n'est plus dans Immich (supprimée, doublon fusionné) sont retirés, et la
    ligne de la base est corrigée (ils ne reviennent pas). Vérification gardée une heure par photo ; Immich muet :
    on garde tout."""
    if not cands:
        return cands
    im = c.immich()
    try:
        gardes = [x for x in cands if c.memo(f"existe:{x['asset']}", lambda a=x["asset"]: im.existe(a), duree=3600)]
    except Exception as exc:                                # Immich muet : rien n'est retiré
        log.info("Candidats de portrait non vérifiés : %s", exc)
        return cands
    finally:
        im.fermer()
    if len(gardes) != len(cands):
        log.info("Portraits : %d photo(s) disparue(s) d'Immich retirée(s) des candidats", len(cands) - len(gardes))
        c.base.executer("UPDATE portraits SET candidats = ? WHERE uid = ?", (json.dumps(gardes), uid))
    return gardes


def ha_candidats(c: Carnet, immich_id: str, nombre: int = 3) -> dict:
    uid = _uid_immich(c, (immich_id or "").strip().lower())
    if not uid:
        return {"candidats": [], "actuel": None}
    ligne = c.base.un("SELECT candidats, asset FROM portraits WHERE uid = ?", (uid,))
    cands = _sans_disparues(c, uid, json.loads(ligne["candidats"]) if ligne else [])
    actuel = ligne["asset"] if ligne and any(x["asset"] == ligne["asset"] for x in cands) else None
    return {"candidats": [{"asset": x["asset"], "score": x["taille"], "le": x.get("le")} for x in cands[:max(1, min(nombre, 6))]],
            "actuel": actuel}


def ha_portrait(c: Carnet, immich_id: str, cadre: str | None, asset: str | None) -> tuple[bytes, str, tuple | None] | None:
    """Portrait centré sur le visage pour les cadres et cartes de HA (None : HA prend la vignette Immich)."""
    uid = _uid_immich(c, (immich_id or "").strip().lower())
    if not uid:
        return None
    ligne = c.base.un("SELECT candidats, asset FROM portraits WHERE uid = ?", (uid,))
    cands = json.loads(ligne["candidats"]) if ligne else []
    voulu = asset or (ligne["asset"] if ligne else None)
    cand = next((x for x in cands if x["asset"] == voulu), None)
    if not cand:
        return None

    centre = bool(asset) or cadre == "centre"

    def calcul():
        im = c.immich()
        try:
            contenu = im.image(cand["asset"], "preview")
        finally:
            im.fermer()
        if not contenu:
            return None
        boite = tuple(cand["boite"])
        if centre:
            return images.portrait_centre(contenu, boite)
        ratio = cand.get("ratio") or images.ratio_image(contenu)
        return images.portrait(contenu, boite)[0], images.visage_dans_portrait(boite, ratio)
    cle = f"portrait:{cand['asset']}:{centre}"
    trouve = c.memo(cle, calcul, duree=86400)
    if not trouve:                              # 3.6.1 : un échec n'est pas gardé un jour (nouvel essai au prochain appel)
        c._memo.pop(cle, None)
        _sans_disparues(c, uid, cands)          # photo disparue d'Immich : retirée des candidats
        return None
    return (trouve[0], "image/jpeg", trouve[1])


# ================================================================ /status (compteurs seulement)

# M14 (audit du 17/11/2026) : sans session ni jeton de Home Assistant, /status garde ses champs (lus par le
# paquet Home Assistant) mais ne dit plus le texte des erreurs d'iCloud, de Synology ou de la tâche en cours.
ERREUR_REDUITE = "Erreur : le détail est dans carnet."


def statut(c: Carnet, complet: bool = True) -> dict:
    from . import icloud, traiter

    def err(texte):
        return texte if complet or not texte else ERREUR_REDUITE
    lecture = c.base.lire("derniere_lecture") or {}
    nuit = c.base.lire("nuit") or {}
    syno = c.base.lire("synology") or {}
    compte = traiter.compte(c)
    derniere_sauvegarde = icloud.derniere_sauvegarde(c)
    total = len(c.fiches())
    par = compte["par_motif"]
    return {
        "version": __import__("app").__version__,
        "total": total, "verifies": total - compte["total"], "a_traiter": compte["total"], "par_motif": par,
        # Champs lus par le paquet Home Assistant de la 1.3 (inchangé)
        "a_reviser": compte["total"], "doublons_a_reviser": par.get("doublon", 0),
        "a_revoir": par.get("iphone_modifiee", 0) + par.get("iphone_nouvelle", 0) + par.get("iphone_supprimee", 0),
        "linkedin_sans_contact": (c.base.un("SELECT count(*) AS n FROM linkedin WHERE uid IS NULL AND detachee = 0") or {"n": 0})["n"],
        "archives_bientot": 0, "contacts_archives_bientot": 0, "prochaine_suppression": None,
        "reference": bool(c.base.lire("reference")),
        "veille": {"le": lecture.get("le"), "ok": lecture.get("ok", False) and not nuit.get("erreur_lecture"),
                   "erreur": err(nuit.get("erreur_lecture")), "revision": lecture.get("revision", 0),
                   "nouveaux": lecture.get("nouveaux", 0), "modifies": lecture.get("modifies", 0),
                   "supprimes": lecture.get("supprimes", 0)} if lecture or nuit else None,
        "synchro": {"mode": "auto" if c.cfg.nuit_active else "arret", "le": nuit.get("le"), "ok": not nuit.get("erreur"),
                    "crees": 0, "modifies": nuit.get("ecrites", 0), "groupes": 0, "suppressions_en_attente": 0,
                    "en_revision": compte["total"], "alerte": nuit.get("alerte"), "erreur": err(nuit.get("erreur"))} if nuit else None,
        "sauvegarde": {"le": derniere_sauvegarde, "ok": not (syno.get("erreur")),
                       "erreur": err(syno.get("erreur")), "contacts": total,
                       "synology": {k: syno.get(k) for k in ("crees", "modifies", "supprimes")} if syno else None},
        "dernier_envoi_kit": c.base.lire("dernier_envoi_kit"),
        "completude": __import__("app.completude", fromlist=["compteurs"]).compteurs(c),
        "tache": {k: c.tache.get(k) for k in (("nom", "etat", "message") if complet else ("nom", "etat"))},
    }
