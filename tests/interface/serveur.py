"""Lance carnet pour les tests d'interface : contacts fictifs, faux iCloud, Immich et Gramps (l'arbre).
Usage : python -m tests.interface.serveur <dossier> <port>"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import httpx
import uvicorn

from app import icloud, liaisons, main, reseaux
from app.carnet import Carnet
from tests.faux_icloud import FauxICloud
from tests.faux_services import FauxImmich, FauxGramps
from tests.test_328 import FauxRacines
from tests.test_carnet import CARTE_IPHONE, DONNEES, PAUL, _config, carte_simple

PRENOMS = ["Agnès Roux", "Bruno Lefèvre", "Camille Garnier", "Denis Fabre", "Élodie Chevalier", "François Muller",
           "Gaëlle Perrin", "Hugo Bonnet", "Inès Lambert", "Jules Moreau", "Karine Faure", "Louis Girard",
           "Manon Andre", "Nicolas Mercier", "Océane Blanc", "Pierre Guerin", "Quentin Boyer", "Romane Garcia",
           "Sophie Clement", "Thomas Robin", "Valérie Gauthier", "Yves Masson"]


def preparer(dossier: Path) -> tuple[Carnet, FauxICloud]:
    vcf = (DONNEES / "icloud.vcf").read_text(encoding="utf-8") + PAUL
    for i, nom in enumerate(PRENOMS):
        # 2.8.2 : deux fiches de la même société, écrite de deux façons
        societe = {20: "ORG:Atelier Dupont;\r\n", 21: "ORG:ATELIER DUPONT;\r\n"}.get(i, "")
        # 2.18.1 : deux portables sur une fiche (Mise en forme : lequel est travail, lequel mobile)
        second = "TEL;type=CELL:+33 7 81 20 30 40\r\n" if i == 15 else ""
        # 2.22 : deux personnes notées « frère » sans genre connu (À traiter › Liens et genre)
        proche = {1: "Camille Garnier", 4: "Gaëlle Perrin"}.get(i)
        frere = f"item9.X-ABRELATEDNAMES:{proche}\r\nitem9.X-ABLabel:_$!<Brother>!$_\r\n" if proche else ""
        # 3.24 : trois adresses placées au centre de leur commune (tuile « Lieux à préciser »)
        adr = (f"ADR;type=HOME:;;{i} avenue Fictive Le Hameau d'une longueur assez grande;Bourgessai;;99002;France\r\n"
               if i in (5, 6, 7) else "")
        vcf += carte_simple(f"F-{i:02d}", nom, f"TEL;type=CELL:+33 6 {10 + i} 20 30 40\r\n" + second + societe + frere + adr)
    # 2.8 : des groupes, pour que les attentes produisent des manques (photo, naissance, Immich…)
    def groupe(uid, nom, membres):
        return ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:" + nom + "\r\nFN:" + nom + "\r\nX-ADDRESSBOOKSERVER-KIND:group\r\n"
                + "".join(f"X-ADDRESSBOOKSERVER-MEMBER:urn:uuid:{m}\r\n" for m in membres) + f"UID:{uid}\r\nEND:VCARD\r\n")
    vcf += CARTE_IPHONE          # 2.24 : une fiche qui porte tous les champs de l'iPhone
    vcf += groupe("GGGG-AMIS", "Amis", [f"F-{i:02d}" for i in range(0, 12)])
    vcf += groupe("GGGG-CLIENTS", "Clients", ["CCCC-3333", "F-20", "F-21"])
    ic = FauxICloud(vcf)
    # 3.28 : noms différents dans l'arbre (Racines simulé), une fiche par taille d'écran
    gramps = FauxGramps()
    gramps.autres = [{"id": "t-17", "name": "Romann", "gender": "FEMALE"}, {"id": "t-19", "name": "Thomass", "gender": "MALE"},
                     {"id": "t-16", "name": "Quentin LEROY", "gender": "MALE"}, {"id": "t-18", "name": "Sophie LEROY", "gender": "FEMALE"}]
    services = {"icloud": ic, "immich": FauxImmich(), "arbre": gramps,
                "synology": FauxICloud("", utilisateur="carnet", mot_de_passe="syno")}
    cfg = _config(dossier, password="essai", static=Path(__file__).resolve().parents[2] / "app" / "static",
                  millesime_jeton="demo", racines_jeton="jeton-racines")
    c = Carnet(cfg, {k: v.transport() for k, v in services.items()} | {"millesime": faux_millesime(), "racines": httpx.MockTransport(FauxRacines(gramps))})
    with c.ecriture():
        icloud.relire(c, "démo")
    # Quelques points à traiter : une modification faite sur l'iPhone et une fiche nouvelle
    ic.modifier_sur_iphone("F-03", carte_simple("F-03", "Denis Fabre", "TEL;type=CELL:+33 6 99 88 77 66\r\n"))
    ic.modifier_sur_iphone("N-01", carte_simple("N-01", "Zoé Durand", "TEL;type=CELL:+33 6 55 44 33 22\r\n"))
    with c.ecriture():
        icloud.relire(c, "démo")
    for n in (16, 17, 18, 19):
        liaisons.lier(c, f"F-{n}", "arbre", f"t-{n}")
    liaisons.donnees(c)
    # 2.11 : un contact relié à une personne d'Immich qui a deux photos, pour l'onglet Photos
    services["immich"].personnes.append({"id": "im-demo", "name": PRENOMS[10], "birthDate": None, "isHidden": False})
    services["immich"].photos["im-demo"] = ["d1", "d2"]
    liaisons.lier(c, "F-10", "immich", "im-demo")
    # Réseaux : un contact Telegram au même numéro qu'Agnès, deux comptes Instagram au pseudo prénom+nom
    reseaux.enregistrer(c, "telegram", [{"ext_id": "tg-1", "nom": "Agnès R.", "telephone": "+33610203040", "pseudo": "agnes"},
                                        {"ext_id": "tg-2", "nom": "Hugo B.", "telephone": "", "pseudo": "hugob"}])
    reseaux.enregistrer(c, "instagram", [{"ext_id": "brunolefevre", "nom": "", "pseudo": "brunolefevre"},
                                         {"ext_id": "camille.garnier", "nom": "", "pseudo": "camille.garnier"}])
    reseaux.proposer(c)
    # 3.5 : un mot du livre d'or à supprimer, une fiche par taille d'écran (PC : Inès, iPhone : le propriétaire)
    from app import journaux
    for nom in ("Inès Lambert", "Jules Moreau"):
        journaux.recevoir_livre(c, {"invites": nom, "message": "Mot d'essai à supprimer", "chambre": "Chambre d'Ami",
                                    "le": "2026-11-20"})
    # 3.6 : propositions d'invités venues de l'arbre de Sillage (une par taille d'écran, plus un lien)
    from app import arbre
    for i in (1, 2):
        arbre.recevoir(c, {"id": f"demo-prop-date-{i}", "personne": "t-claire", "nom": "Claire MARTIN", "type": "date",
                           "champ": "naissance", "valeur": "1985-03-15", "invites": ["Marc"],
                           "sejour": {"du": "2026-12-01", "au": "2026-12-03"}})
    arbre.recevoir(c, {"id": "demo-prop-lien-1", "personne": "t-paul", "nom": "Paul MARTIN", "type": "lien",
                       "lien": "enfant", "mot": "Il manque Hugo, son fils né en 1990", "invites": ["Léa"]})
    # 3.24 : lieux « ville » (centre de la commune d'essai), sans Nominatim
    from app import lieux
    for uid in ("F-05", "F-06", "F-07"):
        a = lieux.adresse_de(c.fiches()[uid])
        lieux._ecrire(c, uid, lieux.empreinte(a), (46.5, 2.5, "ville"), "ville")
    c.transports["logos"] = faux_logos()
    main.LIRE_ANNEAU = faux_anneau()          # 2.26 : sauvegardes simulées pour « Restaurer les réglages »
    return c, ic


def faux_anneau():
    """2.26 : l'Anneau simulé (GET /externe/sauvegardes/carnet) : deux sauvegardes."""
    sauvegardes = {"2026-11-15": {"veille_heure": "05:45", "synology_verifier_tls": False, "nuit_kit": False},
                   "2026-11-14": {"veille_heure": "03:00"}}

    def lire(adresse, jeton):
        if "?le=" not in adresse:
            return {"dates": sorted(sauvegardes, reverse=True)}
        le = adresse.rsplit("=", 1)[1]
        return {"le": le, "version": "2.26.0", "reglages": sauvegardes[le]}
    return lire


def faux_millesime():
    """2.21 : Millésime simulé (GET /api/etat) : une personne des scans reliée (im-demo), une sans fiche."""
    import httpx

    def repondre(requete):
        if requete.url.path != "/api/etat":
            return httpx.Response(404)
        return httpx.Response(200, json={
            "a_analyser": 24, "a_dater": 12, "a_trancher": 2, "a_nommer": 5, "validees": 80, "pc_connecte": False,
            "message": "Millésime : 24 visage(s) à analyser — allume le PC et ouvre Docker Desktop",
            "sans_naissance": [{"person_id": "im-demo", "nom": "Personne de démo", "scans": 7},
                               {"person_id": "im-seul", "nom": "Gaston Lemaire", "scans": 3}]})
    return httpx.MockTransport(repondre)


def faux_logos():
    """Sites des réseaux simulés : une icône unie par site (pas d'accès à Internet dans la démo)."""
    import io
    import httpx
    from PIL import Image
    teintes = {"facebook": "#7f95e0", "instagram": "#e08fb3", "linkedin": "#6fa3d8", "whatsapp": "#7fcf98",
               "telegram": "#76c0e6", "icloud": "#8fa9c7", "x.com": "#d6d0c8"}

    def repondre(requete):
        hote = requete.url.host
        teinte = next((t for k, t in teintes.items() if k in hote), None)
        if not teinte or not requete.url.path.endswith(".png"):
            return httpx.Response(404)
        tampon = io.BytesIO()
        Image.new("RGBA", (128, 128), teinte).save(tampon, "PNG")
        return httpx.Response(200, content=tampon.getvalue(), headers={"content-type": "image/png"})
    return httpx.MockTransport(repondre)


if __name__ == "__main__":
    dossier, port = Path(sys.argv[1]), int(sys.argv[2])
    dossier.mkdir(parents=True, exist_ok=True)
    c, _ = preparer(dossier)
    main.ETAT["carnet"] = c
    threading.excepthook = lambda a: None
    uvicorn.run(main.app, host="127.0.0.1", port=port, log_level="warning")
