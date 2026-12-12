"""Tests de carnet 2 : d'abord tous les scénarios de perte de données, puis les modules."""
from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
import pytest

from app import actions, icloud, liaisons, linkedin, nuit, photos, sorties, traiter
from app.carnet import Carnet, ErreurCarnet, Occupe
from app.config import Config
from tests.faux_icloud import CARNET, FauxICloud
from tests.faux_services import FauxImmich, FauxTreemich

DONNEES = Path(__file__).parent / "donnees"

PAUL = ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:MARTIN;Paul;;;\r\nFN:Paul MARTIN\r\n"
        "TEL;type=CELL;type=VOICE:+33 6 98 76 54 32\r\nBDAY;value=date:1983-01-09\r\nX-PERSO:garder\r\n"
        "UID:DDDD-4444\r\nEND:VCARD\r\n")


def carte_simple(uid: str, nom: str, extra: str = "") -> str:
    prenom, _, famille = nom.partition(" ")
    return (f"BEGIN:VCARD\r\nVERSION:3.0\r\nN:{famille};{prenom};;;\r\nFN:{nom}\r\n{extra}"
            f"UID:{uid}\r\nEND:VCARD\r\n")


@pytest.fixture
def services():
    vcf = (DONNEES / "icloud.vcf").read_text(encoding="utf-8") + PAUL
    return {"icloud": FauxICloud(vcf), "immich": FauxImmich(), "treemich": FauxTreemich(),
            "synology": FauxICloud("", utilisateur="carnet", mot_de_passe="syno")}


def _config(tmp_path: Path, **kw) -> Config:
    (tmp_path / "kit").mkdir(exist_ok=True)
    base = dict(data=tmp_path / "data", state=tmp_path / "state", password="secret", static=tmp_path / "static",
                icloud_user="moi@icloud.com", icloud_password="abcd-efgh-ijkl-mnop", immich_cle="cle",
                immich_url="http://immich:2283", treemich_email="moi@x.fr", treemich_password="tm",
                treemich_url="http://treemich:4000", synology_url="https://nas:4001/carddav/carnet/",
                synology_password="syno", ha_token="jeton-ha", kit_config=tmp_path / "kit",
                emoji_groupes="🔧:Artisans et services",
                arbre_ecriture=True)   # 3.15 : ces tests gardent l'ancienne écriture de l'arbre (retour arrière)
    base.update(kw)
    return Config(**base)


@pytest.fixture
def c(tmp_path, services) -> Carnet:
    transports = {k: v.transport() for k, v in services.items()}
    cn = Carnet(_config(tmp_path), transports)
    cn.treemich().facteur_attente = 0
    with cn.ecriture():
        icloud.relire(cn, "test")   # première lecture : la référence
    return cn


def points(c, motif=None):
    return [p for p in traiter.liste(c) if motif is None or p["motif"] == motif]


# ================================================================ référence et veille

def test_premiere_lecture_sert_de_reference(c, services):
    assert c.base.lire("reference")["contacts"] == 4
    assert not points(c, "iphone_nouvelle") and not points(c, "iphone_modifiee")
    assert services["icloud"].ecritures == []          # rien n'est écrit en lisant
    f = c.fiches()["AAAA-1111"]
    assert f["prenom"] == "Claire" and f["nom"] == "MARTIN" and f["groupes"] == ["Urgence"] and f["a_photo"]


def test_modification_iphone_va_dans_a_traiter_puis_garder(c, services):
    ic = services["icloud"]
    texte = ic.texte("DDDD-4444").replace("+33 6 98 76 54 32", "+33 6 11 11 11 11")
    ic.modifier_sur_iphone("DDDD-4444", texte)
    with c.ecriture():
        bilan = icloud.relire(c)
    assert bilan["modifies"] == 1
    [p] = points(c, "iphone_modifiee")
    assert [d["champ"] for d in p["donnees"]["champs"]] == ["telephones"]
    assert c.fiches()["DDDD-4444"]["telephones"][0]["valeur"] == "+33611111111"   # iCloud est maître
    actions.repondre(c, p["id"], "garder")
    assert not points(c, "iphone_modifiee")
    assert ic.ecritures == []


def test_modification_iphone_revenir_remet_la_carte_exacte(c, services):
    ic = services["icloud"]
    avant = ic.texte("DDDD-4444")
    ic.modifier_sur_iphone("DDDD-4444", avant.replace("Paul", "Pol"))
    with c.ecriture():
        icloud.relire(c)
    [p] = points(c, "iphone_modifiee")
    actions.repondre(c, p["id"], "revenir")
    assert ic.texte("DDDD-4444") == avant
    assert c.fiches()["DDDD-4444"]["prenom"] == "Paul"
    with c.ecriture():
        assert icloud.relire(c)["modifies"] == 0          # notre propre écriture n'est pas signalée


def test_nouvelle_fiche_iphone(c, services):
    services["icloud"].modifier_sur_iphone("EEEE-5555", carte_simple("EEEE-5555", "Léa Martin"))
    with c.ecriture():
        icloud.relire(c)
    [p] = points(c, "iphone_nouvelle")
    assert p["uid"] == "EEEE-5555" and p["nom"] == "Léa MARTIN"


def test_suppression_iphone_jamais_recreee_seule(c, services):
    ic = services["icloud"]
    del ic.cartes[f"{CARNET}BBBB-2222.vcf"]
    with c.ecriture():
        icloud.relire(c)
    [p] = points(c, "iphone_supprimee")
    assert "BBBB-2222" not in c.fiches()
    nuit.passer(c, "test")
    assert ic.texte("BBBB-2222") is None                 # la nuit ne recrée rien
    actions.repondre(c, p["id"], "recreer")
    assert ic.texte("BBBB-2222") is not None and "BBBB-2222" in c.fiches()
    assert not points(c, "iphone_supprimee")


def test_suppression_confirmee_oublie_les_liaisons(c, services):
    liaisons.lier(c, "BBBB-2222", "immich", "im-jp")
    del services["icloud"].cartes[f"{CARNET}BBBB-2222.vcf"]
    with c.ecriture():
        icloud.relire(c)
    [p] = points(c, "iphone_supprimee")
    actions.repondre(c, p["id"], "confirmer")
    assert not c.base.tous("SELECT * FROM liaisons WHERE uid = 'BBBB-2222'")


def test_coupe_circuit_trop_de_disparitions(tmp_path, services):
    ic = services["icloud"]
    for i in range(40):
        ic.modifier_sur_iphone(f"X-{i}", carte_simple(f"X-{i}", f"Personne Numero{i}"))
    cn = Carnet(_config(tmp_path), {k: v.transport() for k, v in services.items()})
    with cn.ecriture():
        icloud.relire(cn)
    for i in range(10):
        del ic.cartes[f"{CARNET}X-{i}.vcf"]
    with cn.ecriture(), pytest.raises(ErreurCarnet, match="5 %"):
        icloud.relire(cn)
    assert len(cn.fiches()) == 44 and not points(cn, "iphone_supprimee")
    with cn.ecriture():
        icloud.relire_quand_meme(cn)
    assert len(points(cn, "iphone_supprimee")) == 10


def test_lecture_incomplete_ne_change_rien(c, services):
    ic = services["icloud"]
    for i in range(5):
        ic.modifier_sur_iphone(f"Y-{i}", carte_simple(f"Y-{i}", f"Autre Numero{i}"))
    vrai = ic.__call__

    def amputee(r):
        rep = vrai(r)
        if r.method == "REPORT":
            corps = re.sub(r"<d:response><d:href>[^<]*Y-[0-4][^<]*</d:href>.*?</d:response>", "", rep.content.decode(), flags=re.S)
            return httpx.Response(207, content=corps.encode())
        return rep
    c.transports["icloud"] = httpx.MockTransport(amputee)
    with c.ecriture(), pytest.raises(Exception, match="incomplète"):
        icloud.relire(c)
    assert len(c.fiches()) == 4


# ================================================================ écriture

def test_valider_ecrit_garde_le_reste_et_prepare_annuler(c, services):
    ic = services["icloud"]
    f = c.fiche("DDDD-4444")
    f["societe"] = "Cave du Coteau"
    ap = actions.apercu(c, "DDDD-4444", f)
    assert [d["champ"] for d in ap["champs"]] == ["societe"]
    res = actions.valider(c, "DDDD-4444", f)
    texte = ic.texte("DDDD-4444")
    assert "ORG:Cave du Coteau;" in texte and "X-PERSO:garder" in texte      # ligne non gérée gardée
    assert any(Path(c.cfg.sauvegardes).glob("icloud-*-jour.vcf"))            # sauvegarde avant écriture
    actions.annuler(c, res["jeton"])
    assert "ORG:" not in ic.texte("DDDD-4444")
    with pytest.raises(ErreurCarnet):
        actions.annuler(c, res["jeton"])


def test_conflit_iphone_jamais_ecrase(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("DDDD-4444", ic.texte("DDDD-4444").replace("Paul", "Paolo"))   # pas encore relu
    f = c.fiche("DDDD-4444")
    f["fonction"] = "Vigneron"
    with pytest.raises(ErreurCarnet, match="iPhone"):
        actions.valider(c, "DDDD-4444", f)
    assert "Paolo" in ic.texte("DDDD-4444") and "Vigneron" not in ic.texte("DDDD-4444")
    [p] = points(c, "conflit")
    assert p["donnees"]["iphone"]["prenom"] == "Paolo"
    actions.repondre(c, p["id"], "reprendre")
    assert "Vigneron" in ic.texte("DDDD-4444")


def test_groupes_cartes_icloud(c, services):
    ic = services["icloud"]
    f = c.fiche("DDDD-4444")
    f["groupes"] = ["Famille", "Urgence"]
    actions.valider(c, "DDDD-4444", f)
    urgence = ic.texte("GGGG-0001")
    assert "urn:uuid:DDDD-4444" in urgence and "urn:uuid:AAAA-1111" in urgence
    famille = [t for _, t in ic.cartes.values() if "FN:Famille" in t]
    assert famille and "urn:uuid:DDDD-4444" in famille[0]
    with c.ecriture():
        assert icloud.relire(c)["modifies"] == 0
    assert c.fiches()["DDDD-4444"]["groupes"] == ["Famille", "Urgence"]


def test_fiche_trop_lourde_refusee(c, services):
    f = c.fiche("DDDD-4444")
    f["notes"] = "x" * 120_000
    with pytest.raises(ErreurCarnet, match="trop lourde"):
        actions.valider(c, "DDDD-4444", f)
    assert services["icloud"].ecritures == []


def test_verrou_un_seul_ecrivain(c):
    with c.ecriture():
        with pytest.raises(Occupe):
            nuit.passer(c, "test")


def test_restaurer_une_fiche(c, services):
    ic = services["icloud"]
    avant = ic.texte("BBBB-2222")
    nom = icloud.sauvegarder(c, "test")
    f = c.fiche("BBBB-2222")
    f["notes"] = "changée"
    actions.valider(c, "BBBB-2222", f)
    contenu = {x["uid"]: x for x in icloud.contenu_sauvegarde(c, nom)}
    assert contenu["BBBB-2222"]["etat"] == "differente" and contenu["CCCC-3333"]["etat"] == "identique"
    with c.ecriture():
        bilan = icloud.restaurer(c, nom, ["BBBB-2222"])
    assert bilan["restaurees"] == 1
    assert ic.texte("BBBB-2222") == avant
    assert not points(c, "iphone_modifiee")


def test_purge_des_sauvegardes(c):
    dossier = c.cfg.sauvegardes
    dossier.mkdir(parents=True, exist_ok=True)
    from app.temps import maintenant
    from datetime import timedelta
    jour = maintenant().date()
    for age in (0, 10, 40, 41, 70, 400):
        d = jour - timedelta(days=age)
        (dossier / f"icloud-{d:%Y-%m-%d}_000000-nuit.vcf").write_text("x")
    icloud.purger(c)
    restants = sorted(f.name[7:17] for f in dossier.glob("icloud-*.vcf"))
    assert len(restants) == 4 and f"{jour - timedelta(days=400):%Y-%m-%d}" not in restants


# ================================================================ la nuit

def test_nuit_liaisons_sures_et_ecritures_sures(c, services):
    ic = services["icloud"]
    bilan = nuit.passer(c, "test")
    assert bilan["erreur"] is None, bilan
    lies = c.liaisons()
    assert lies["DDDD-4444"]["immich"] == "im-paul" and lies["DDDD-4444"]["immich_statut"] == "auto"
    assert lies["AAAA-1111"]["immich"] == "im-claire" and lies["AAAA-1111"]["treemich"] == "t-claire"
    assert "BBBB-2222" not in lies                          # nom approchant : seulement proposé
    assert "PHOTO" in ic.texte("DDDD-4444")                  # photo posée (Paul n'en avait pas)
    assert bilan["ecrites"] == 1
    assert not any(m == "DELETE" for m, _ in ic.ecritures)
    assert len(ic.texte("DDDD-4444").encode()) < icloud.TAILLE_MAX
    assert points(c, "liaison") and points(c, "liaison")[0]["uid"] == "BBBB-2222"
    # La photo existante de Claire n'est jamais remplacée
    assert ic.texte("AAAA-1111").count("PHOTO") == 1


def test_nuit_sans_reference_ne_fait_que_lire(tmp_path, services):
    cn = Carnet(_config(tmp_path), {k: v.transport() for k, v in services.items()})
    bilan = nuit.passer(cn, "test")
    assert cn.base.lire("reference") and bilan["ecrites"] == 0 and not cn.liaisons()
    assert services["icloud"].ecritures == []


def test_nuit_date_manquante_et_plafond(c, services, monkeypatch):
    ic = services["icloud"]
    texte = ic.texte("DDDD-4444").replace("BDAY;value=date:1983-01-09\r\n", "")
    ic.modifier_sur_iphone("DDDD-4444", texte)
    with c.ecriture():
        icloud.relire(c)
    # Tant que la modification de l'iPhone n'est pas relue, la nuit ne touche pas la fiche
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    nuit.passer(c, "test")
    assert "BDAY" not in ic.texte("DDDD-4444")
    actions.repondre(c, points(c, "iphone_modifiee")[0]["id"], "garder")
    monkeypatch.setattr(nuit, "PLAFOND", 0)
    bilan = nuit.passer(c, "test")
    assert bilan["ecrites"] == 0 and bilan["reportees"] >= 1
    monkeypatch.setattr(nuit, "PLAFOND", 20)
    nuit.passer(c, "test")
    assert "BDAY" in ic.texte("DDDD-4444") and "1983-01-09" in ic.texte("DDDD-4444")


def test_nuit_lecture_en_erreur_n_ecrit_rien(c, services):
    c.transports["icloud"] = httpx.MockTransport(lambda r: httpx.Response(401))
    bilan = nuit.passer(c, "test")
    assert bilan["erreur_lecture"] and bilan["ecrites"] == 0
    assert services["synology"].ecritures == []


# ================================================================ fusion et doublons

def test_fusion_transfere_liaisons_et_retire_la_fiche(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("EEEE-5555", carte_simple("EEEE-5555", "Paul Martin", "TEL;type=CELL:+33 6 98 76 54 32\r\n"))
    with c.ecriture():
        icloud.relire(c)
    assert any({p["donnees"]["a"], p["donnees"]["b"]} == {"DDDD-4444", "EEEE-5555"} for p in points(c, "doublon"))
    liaisons.lier(c, "EEEE-5555", "immich", "im-paul")
    prop = actions.proposition_fusion(c, "DDDD-4444", "EEEE-5555")
    actions.fusionner(c, "DDDD-4444", "EEEE-5555", prop["proposee"])
    assert ic.texte("EEEE-5555") is None and "EEEE-5555" not in c.fiches()
    assert c.liaisons()["DDDD-4444"]["immich"] == "im-paul"
    assert not points(c, "doublon")


def test_doublon_pas_la_meme_personne(c, services):
    services["icloud"].modifier_sur_iphone("EEEE-5555", carte_simple("EEEE-5555", "Paul Martin", "TEL;type=CELL:+33 6 98 76 54 32\r\n"))
    with c.ecriture():
        icloud.relire(c)
    [p] = [p for p in points(c, "doublon") if p["donnees"]["b"] in ("EEEE-5555", "DDDD-4444")]
    actions.repondre(c, p["id"], "distincts")
    assert not [p for p in points(c, "doublon") if "EEEE-5555" in (p["donnees"]["a"], p["donnees"]["b"])]


# ================================================================ forme, émoji, liaisons, dates

def test_forme_du_nom_et_des_numeros(c, services):
    forme = {p["uid"]: p for p in points(c, "forme")}
    assert "AAAA-1111" in forme and "BBBB-2222" in forme
    ecarts = {e["champ"] for e in forme["AAAA-1111"]["donnees"]["ecarts"]}
    assert ecarts == {"nom", "telephone"}
    actions.repondre(c, forme["AAAA-1111"]["id"], "appliquer")
    texte = services["icloud"].texte("AAAA-1111")
    assert "FN:Claire MARTIN" in texte and "+33 6 12 34 56 78" in texte
    assert "AAAA-1111" not in {p["uid"] for p in points(c, "forme")}


def test_emoji_groupe(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("CCCC-3333", ic.texte("CCCC-3333").replace("FN:Plomberie Garonne", "FN:Plomberie Garonne 🔧")
                           .replace("ORG:Plomberie Garonne;", "ORG:Plomberie Garonne 🔧;"))
    with c.ecriture():
        icloud.relire(c)
    [p] = points(c, "emoji")
    actions.repondre(c, p["id"], "appliquer")
    assert "Artisans et services" in c.fiches()["CCCC-3333"]["groupes"]


def test_liaison_proposee_puis_pas_lui(c):
    liaisons.donnees(c)
    [p] = [p for p in points(c, "liaison") if p["uid"] == "BBBB-2222"]
    actions.repondre(c, p["id"], "pas_lui")
    assert not [p for p in points(c, "liaison") if p["uid"] == "BBBB-2222"]
    liaisons.lier(c, "BBBB-2222", "immich", "im-jp")
    liaisons.delier(c, "BBBB-2222", "immich")
    assert not liaisons.proches(c, "BBBB-2222")      # refusée pour de bon


def test_une_personne_un_seul_contact(c):
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    with pytest.raises(ErreurCarnet, match="déjà liée"):
        liaisons.lier(c, "BBBB-2222", "immich", "im-paul")


def test_date_tranchee_ecrite_partout(c, services):
    services["immich"].personnes[2]["birthDate"] = "1983-01-10"
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    liaisons.donnees(c, rafraichir=True)
    [p] = [p for p in points(c, "date") if p["uid"] == "DDDD-4444"]
    assert p["donnees"]["valeurs"] == {"carnet": "1983-01-09", "immich": "1983-01-10", "treemich": "1983-01-09"}
    actions.repondre(c, p["id"], "choisir", "1983-01-09")
    assert ("PUT", "/api/people/im-paul", {"birthDate": "1983-01-09"}) in services["immich"].ecrits
    assert services["treemich"].ecrits[-1] == ("/people/t-paul", {"birthDate": "1983-01-09"})


def test_renommage_et_relations(c, services):
    services["immich"].personnes[2]["name"] = "Paul Martin"
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")
    liaisons.donnees(c, rafraichir=True)
    [n] = [p for p in points(c, "nom") if p["uid"] == "DDDD-4444" and p["donnees"]["service"] == "immich"]
    actions.repondre(c, n["id"], "renommer")
    assert ("PUT", "/api/people/im-paul", {"name": "Paul MARTIN"}) in services["immich"].ecrits
    rel = [p for p in points(c, "relations") if p["uid"] == "DDDD-4444"]
    assert rel and rel[0]["donnees"]["ajouts"] == [{"valeur": "Claire MARTIN", "type": "conjoint"}]
    actions.repondre(c, rel[0]["id"], "ajouter")
    assert "Claire MARTIN" in services["icloud"].texte("DDDD-4444")


# ================================================================ photos

def test_portrait_choisi_et_affiche(c, services):
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    cands = photos.candidats(c, "DDDD-4444")
    assert [x["asset"] for x in cands] == ["p1"]
    photos.poser(c, "DDDD-4444", "p1")
    assert "PHOTO" in services["icloud"].texte("DDDD-4444")
    assert photos.vignette(c, "DDDD-4444") is not None
    a = photos.preparer_affiche(c, "DDDD-4444")
    assert a["immich"] == "aff-1"
    photos.marquer_posee(c, "DDDD-4444", True)
    assert photos.affiches(c)[0]["posee"]


def test_portraits_photo_disparue_d_immich(c, services):
    """3.6.1 (constaté le 27/11/2026) : un candidat dont la photo a été supprimée d'Immich n'est plus proposé à Home
    Assistant (simulations du cadre de porte cassées) et sort de la base ; un échec de portrait n'est pas gardé."""
    from app import sorties
    liaisons.lier(c, "BBBB-2222", "immich", "im-claire")
    assert [x["asset"] for x in photos.candidats(c, "BBBB-2222")] == ["a1", "a2"]
    assert [x["asset"] for x in sorties.ha_candidats(c, "im-claire", 3)["candidats"]] == ["a1", "a2"]
    services["immich"].disparues.add("a1")
    c.oublier("existe:")
    assert sorties.ha_portrait(c, "im-claire", "centre", "a1") is None
    assert [x["asset"] for x in sorties.ha_candidats(c, "im-claire", 3)["candidats"]] == ["a2"]
    assert [x["asset"] for x in json.loads(c.base.un("SELECT candidats FROM portraits WHERE uid = 'BBBB-2222'")["candidats"])] == ["a2"]
    assert sorties.ha_portrait(c, "im-claire", "centre", "a2") is not None


# ================================================================ LinkedIn

CSV = ("Notes:\nx\n\nFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
       "Paul,Martin,https://www.linkedin.com/in/paul-martin,,Cave Martin,Caviste,01 Jan 2020\n"
       "Inconnu,Total,https://www.linkedin.com/in/inconnu,,Acme,Chef,01 Jan 2020\n")


def test_linkedin_incremental(c, services):
    b = linkedin.importer(c, CSV)
    assert b["rattachees"] == 1 and b["sans_contact"] == 1 and b["proposees"] == 1
    [p] = points(c, "linkedin")
    actions.repondre(c, p["id"], "appliquer")
    assert "ORG:Cave Martin;" in services["icloud"].texte("DDDD-4444")
    # Réimport identique : rien de nouveau
    assert linkedin.importer(c, CSV)["proposees"] == 0
    # Nouveau poste, la fiche portait l'ancien : écrit seul la nuit
    linkedin.importer(c, CSV.replace("Caviste", "Gérant"))
    assert not points(c, "linkedin")
    nuit.passer(c, "test")
    assert "TITLE:Gérant" in services["icloud"].texte("DDDD-4444")


def test_linkedin_detachee_reste_detachee(c):
    linkedin.importer(c, CSV)
    linkedin.rattacher(c, "linkedin.com/in/paul-martin", None)
    traiter.ignorer(c, "linkedin", points(c, "linkedin")[0]["cle"]) if points(c, "linkedin") else None
    b = linkedin.importer(c, CSV.replace("Caviste", "Autre"))
    assert b["rattachees"] == 0
    assert c.base.un("SELECT uid FROM linkedin WHERE url = 'linkedin.com/in/paul-martin'")["uid"] is None


def test_linkedin_api_portabilite(c):
    def repondre(r):
        if "accessToken" in r.url.path:
            return httpx.Response(200, json={"access_token": "jeton"})
        start = int(r.url.params.get("start", 0))
        if start:
            return httpx.Response(404, text="No data found")
        return httpx.Response(200, json={"elements": [{"snapshotDomain": "CONNECTIONS", "snapshotData": [
            {"First Name": "Paul", "Last Name": "Martin", "URL": "https://www.linkedin.com/in/paul-martin",
             "Company": "Cave Martin", "Position": "Caviste"}]}]})
    c.transports["linkedin"] = httpx.MockTransport(repondre)
    object.__setattr__(c, "cfg", _config(Path(c.cfg.state).parent, linkedin_client_id="id", linkedin_client_secret="s"))
    url = linkedin.autorisation(c)["url"]
    etat = re.search(r"state=([^&]+)", url).group(1)
    b = linkedin.code(c, f"https://localhost/carnet-linkedin?code=abc&state={etat}")
    assert b["rattachees"] == 1


# ================================================================ sorties

def test_synology_miroir_et_coupe_circuit(c, services):
    syno = services["synology"]
    b = sorties.copier_synology(c)
    assert b["crees"] == 5 and syno.texte("DDDD-4444") is not None
    for i in range(30):
        syno.modifier_sur_iphone(f"Z-{i}", carte_simple(f"Z-{i}", f"Etrange Numero{i}"))
    b = sorties.copier_synology(c)
    assert not b["ok"] and syno.texte("Z-0") is not None
    assert sorties.copier_synology(c, forcer=True)["supprimes"] == 30


def test_synology_apercu_sans_rien_ecrire(c, services):
    """2.17 : « Vérifier » dit ce que la copie changerait, propriété par propriété, sans écrire."""
    syno = services["synology"]
    sorties.copier_synology(c)
    uid = "AAAA-1111"
    texte = syno.texte(uid)
    syno.modifier_sur_iphone(uid, texte.replace("END:VCARD", "NOTE:changée sur le NAS\r\nEND:VCARD"))
    avant = {u: syno.texte(u) for u in ("AAAA-1111", "DDDD-4444")}
    r = sorties.apercu_synology(c)
    assert r["ok"] and r["synology"]["modifier"] == 1 and r["synology"]["proprietes"] == {"NOTE": 1}
    assert r["synology"]["seule"] == {"NOTE": 1} and not r["synology"]["bloquee"]
    assert "NOTE sur 1 fiche(s)" in r["notes"][1]
    assert {u: syno.texte(u) for u in avant} == avant                                       # rien n'est écrit


def test_synology_ce_qu_il_reecrit_ne_compte_pas(c, services):
    """2.17.2 : Synology réunit les TYPE, retire le « ; » vide de fin d'ORG et ne garde pas les X-AB… :
    ce n'est pas une différence (vu le 13/11 : 504 fiches « TEL » bloquaient la copie)."""
    from app import synchro
    ici = ("BEGIN:VCARD\r\nVERSION:3.0\r\nUID:X\r\nFN:A\r\nORG:Société;\r\n"
           "item1.TEL;type=CELL;type=VOICE;type=pref:+33 6 00 00 00 00\r\n"
           "item2.X-ABDATE;type=pref:2001-01-01\r\nitem2.X-ABLABEL:_$!<Anniversary>!$_\r\nEND:VCARD\r\n")
    la = ("BEGIN:VCARD\r\nVERSION:3.0\r\nUID:X\r\nFN:A\r\nORG:Société\r\n"
          "TEL;TYPE=CELL,VOICE,PREF:+33 6 00 00 00 00\r\nEND:VCARD\r\n")
    assert synchro.empreinte_synology(ici) == synchro.empreinte_synology(la)
    lien = "PHOTO;VALUE=uri;TYPE=JPEG:https://p01-contacts.icloud.com/123/wt/ab12cd\r\n"
    assert synchro.empreinte_synology(ici.replace("END:VCARD", lien + "END:VCARD")) == \
        synchro.empreinte_synology(la.replace("END:VCARD", lien.replace("ab12cd", "zz99yy") + "END:VCARD"))   # lien signé
    autre = la.replace("+33 6 00 00 00 00", "+33 6 00 00 00 01")
    assert synchro.empreinte_synology(ici) != synchro.empreinte_synology(autre)                # un vrai changement compte
    syno = services["synology"]
    sorties.copier_synology(c)
    uid = "AAAA-1111"
    texte = syno.texte(uid)
    def fusion(l):                                   # comme Synology : « TEL;type=A;type=B:… » → « TEL;TYPE=A,B:… »
        tete, _, val = l.partition(":")
        nom, *params = tete.split(";")
        types = [p.split("=", 1)[1] for p in params if p.lower().startswith("type=")]
        return f"{nom};TYPE={','.join(types)}:{val}" if types else l
    reecrit = "\r\n".join(fusion(l) if l.upper().startswith("TEL;") else l for l in texte.split("\r\n"))
    assert reecrit != texte
    syno.modifier_sur_iphone(uid, reecrit)
    assert sorties.apercu_synology(c)["synology"]["modifier"] == 0


def test_synology_ancienne_copie_remplacee(c, services):
    syno = services["synology"]
    for i in range(10):
        syno.modifier_sur_iphone(f"carnet-{i}", carte_simple(f"carnet-{i}", f"Ancien Numero{i}"))
    b = sorties.copier_synology(c)
    assert b["ok"] and b["supprimes"] == 10 and b["crees"] == 5


def test_kit_urgence(c):
    res = sorties.envoyer_kit(c)
    texte = (c.cfg.kit_config / "contacts-urgence.vcf").read_text()
    assert res["nb"] == 1 and "UID:AAAA-1111" in texte and "UID:DDDD-4444" not in texte


def test_home_assistant_adresses(c):
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        assert client.get("/ha/contacts").status_code == 401
        h = {"Authorization": "Bearer jeton-ha"}
        contacts = client.get("/ha/contacts", headers=h).json()["contacts"]
        assert {x["carnet_id"] for x in contacts} == {"AAAA-1111", "BBBB-2222", "CCCC-3333", "DDDD-4444"}
        ann = client.get("/ha/anniversaires", headers=h).json()["anniversaires"]
        assert [(a["jour"], a["mois"], a["annee"]) for a in ann][:2] == [(9, 1, 1983), (14, 3, 1985)]
        assert any(a["annee"] is None for a in ann)          # sans année : null
        liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
        pers = client.get("/ha/personnes", headers=h).json()["personnes"]          # 3.1 : identifiants pour la carte
        assert [{k: x[k] for k in ("nom", "immich", "immich_id")} for x in pers] == [{"nom": "Paul MARTIN", "immich": True, "immich_id": "im-paul"}]
        assert pers[0]["personne_id"].startswith("p-")
        # 2.26 : Sillage, Gazette et Douze points passent par le jeton commun MAISON_JETON seul
        import os
        from app import maison
        for v in ("MAISON_JETON", "MAISON_JETON_ANCIEN"):
            os.environ.pop(v, None)
        portes = ("/sillage/personnes", "/gazette/personnes", "/douze-points/personnes")
        for chemin in portes:                                                # MAISON_JETON vide : portes fermées
            assert client.get(chemin).status_code == 401
            assert client.get(chemin, headers={"Authorization": "Bearer "}).status_code == 401
            assert client.get(chemin, headers=h).status_code == 401
        anciens = {"CARNET_JETON_SILLAGE": "jeton-sillage", "CARNET_JETON_GAZETTE": "jeton-gazette",
                   "CARNET_JETON_DOUZE_POINTS": "jeton-douze-points"}
        os.environ.update(anciens)
        os.environ["MAISON_JETON"] = "jeton-commun-essai"
        commun = {"Authorization": "Bearer jeton-commun-essai"}
        try:
            for chemin, (nom, ancien) in zip(portes, anciens.items()):
                assert client.get(chemin, headers=commun).status_code == 200
                assert client.get(chemin, headers={"Authorization": f"Bearer {ancien}"}).status_code == 401   # ancien jeton : fermé
            assert client.get("/ha/contacts", headers=commun).status_code == 401      # Home Assistant garde son jeton
            liste = client.get("/sillage/personnes", headers=commun).json()["personnes"]
            assert [(p["carnet_id"], p["immich_id"], p["decede"]) for p in liste] == [("DDDD-4444", "im-paul", False)]
            assert set(liste[0]) == {"carnet_id", "personne_id", "nom", "immich_id", "groupes", "proche", "decede", "deces"}
            assert liste[0]["deces"] == ""                                       # 2.24.1 : vivant, pas de date
            c.base.executer("INSERT INTO deces (uid, date, origine, le) VALUES (?, ?, 'main', '2026-11-15')", ("DDDD-4444", "2020-02-29"))
            c.oublier()
            mort = client.get("/sillage/personnes", headers=commun).json()["personnes"][0]
            assert (mort["decede"], mort["deces"]) == (True, "2020-02-29")
            c.base.executer("DELETE FROM deces WHERE uid = ?", ("DDDD-4444",))
            c.oublier()
            # 2.20 : la liste pour Gazette (noms et dates)
            gz = client.get("/gazette/personnes", headers=commun).json()["personnes"]
            assert {x["carnet_id"] for x in gz} == {"AAAA-1111", "BBBB-2222", "CCCC-3333", "DDDD-4444"}
            paul = next(x for x in gz if x["carnet_id"] == "DDDD-4444")
            assert paul["nom"] == "Paul MARTIN" and paul["naissance"] == "1983-01-09"
            assert any(x["naissance"] is None and x["jour"] for x in gz)      # sans année : pas de date complète
            assert set(paul) == {"carnet_id", "personne_id", "nom", "nom_carnet", "prenom", "naissance", "jour", "mois", "annee",
                                 "genre", "immich_id", "journaux", "parus", "livre_or"}
            assert paul["genre"] == ""                                          # 2.27 : genre inconnu → vide
            assert paul["immich_id"] == "im-paul"                               # 2.27 : personne d'Immich liée
            from app import genres as G
            G.definir(c, "DDDD-4444", "homme")
            c.oublier()
            gz = client.get("/gazette/personnes", headers=commun).json()["personnes"]
            assert next(x for x in gz if x["carnet_id"] == "DDDD-4444")["genre"] == "homme"
            G.definir(c, "DDDD-4444", "")
            c.oublier()
            # 2.29 : « Pour les journaux », écrit par Gazette, relu dans la liste et sur la fiche
            assert paul["journaux"] == ""
            r = client.put(f"/gazette/personnes/{paul['personne_id']}/journaux", headers=commun, json={"texte": "fan de pétanque"})
            assert r.status_code == 200 and r.json()["texte"] == "fan de pétanque"
            assert client.put(f"/gazette/personnes/{paul['personne_id']}/journaux", json={"texte": "x"}).status_code == 401
            assert client.put("/gazette/personnes/p-inconnue00/journaux", headers=commun, json={"texte": "x"}).status_code in (400, 404, 409, 422)
            gz = client.get("/gazette/personnes", headers=commun).json()["personnes"]
            assert next(x for x in gz if x["carnet_id"] == "DDDD-4444")["journaux"] == "fan de pétanque"
            from app import journaux as J
            assert J.fiche(c, "DDDD-4444")["par"] == "gazette"
            assert __import__("app.coffre", fromlist=["bloc"])._contenu_index(          # 3.0 : note d'index
                c, "pepites", paul["personne_id"], "Paul MARTIN", []) is not None
            # 2.30 : un numéro de La Récidive approuvé dans Gazette, rangé sur la fiche, relu par Gazette, recopié au coffre
            corps = {"journal": "recidive", "numero": 2, "le": "2026-11-19", "titre": "Paul récidive !",
                     "evenement": "soirée Eurovision", "indices": "fan de pétanque",
                     "descriptions": ["Paul en tigre", ""], "textes": ["Paul récidive !", "Selon nos sources, Paul…"]}
            r = client.put(f"/gazette/personnes/{paul['personne_id']}/parus/recidive-2026-11-19", headers=commun, json=corps)
            assert r.status_code == 200 and r.json()["descriptions"] == ["Paul en tigre"]
            assert client.put(f"/gazette/personnes/{paul['personne_id']}/parus/n-importe", headers=commun, json=corps).status_code in (400, 409, 422)
            assert client.put(f"/gazette/personnes/{paul['personne_id']}/parus/recidive-2026-11-19", json=corps).status_code == 401
            client.put(f"/gazette/personnes/{paul['personne_id']}/parus/recidive-2026-11-19", headers=commun,
                       json={**corps, "evenement": "soirée Eurovision 2026"})                       # réapprouvé : remplacé
            gz = client.get("/gazette/personnes", headers=commun).json()["personnes"]
            pp = next(x for x in gz if x["carnet_id"] == "DDDD-4444")["parus"]
            assert len(pp) == 1 and pp[0]["evenement"] == "soirée Eurovision 2026" and pp[0]["numero"] == 2
            assert J.fiche(c, "DDDD-4444")["parus"][0]["cle"] == "recidive-2026-11-19"
            from app import coffre as CO, personnes as PE                                  # 3.0 : note d'événement partagée
            e = CO.evenements(c, PE.ids(c))["paru-recidive-2026-11-19"]
            texte = CO._bloc_evenement(e, {paul["personne_id"]: "Paul MARTIN"})
            assert "# La Récidive N° 2" in texte and "19/11/2026" in texte and "Photo : Paul en tigre" in texte
            assert "[[Paul MARTIN]]" in texte and CO._stem_evenement(e) == "2026-11-19 — La Récidive N° 2"
            # 2.31 : le livre d'or envoyé par Home Assistant, rattaché à chaque signataire reconnu
            ha = {"authorization": "Bearer " + c.cfg.ha_token}
            mot = {"invites": "Paul MARTIN & Inconnu TOTAL", "message": "Merci pour tout,\nà très vite !", "chambre": "Chambre d'Ami", "le": "2026-08-16"}
            r = client.post("/ha/livre-or", headers=ha, json=mot)
            assert r.status_code == 200 and r.json() == {"rattaches": ["Paul MARTIN"], "a_rattacher": ["Inconnu TOTAL"], "nouveaux": 2}
            assert client.post("/ha/livre-or", headers=ha, json=mot).json()["nouveaux"] == 0          # renvoyé : pas en double
            assert client.post("/ha/livre-or", json=mot).status_code == 401
            assert client.post("/ha/livre-or", headers=ha, json={"invites": "Paul MARTIN", "message": " "}).status_code == 400
            gz = client.get("/gazette/personnes", headers=commun).json()["personnes"]
            assert next(x for x in gz if x["carnet_id"] == "DDDD-4444")["livre_or"] == [{"le": "2026-08-16", "message": "Merci pour tout,\nà très vite !"}]
            fj = J.fiche(c, "DDDD-4444")
            assert fj["livre_or"][0]["chambre"] == "Chambre d'Ami" and fj["orphelins"][0]["nom"] == "Inconnu TOTAL"
            assert client.put(f"/api/livre-or/{fj['orphelins'][0]['id']}/rattacher", json={"uid": "CCCC-3333"}).status_code in (200, 401)
            J.rattacher_livre(c, fj["orphelins"][0]["id"], "CCCC-3333")
            assert J.orphelins(c) == [] and J.livre_or(c, J.fiche(c, "CCCC-3333")["personne_id"])[0]["nom"] == "Inconnu TOTAL"
            evts = CO.evenements(c, PE.ids(c))                                            # 3.0 : un événement par séjour
            e = next(x for x in evts.values() if x["nature"] == "livre_or")
            assert paul["personne_id"] in e["personnes"] and "  > à très vite !" in e["lignes"][paul["personne_id"]]
            assert e["titre"] == "Livre d'or (Chambre d'Ami)"
            J.definir(c, "DDDD-4444", {"texte": ""})
            # 2.22.1 : la liste pour Douze points (prénom et nom, rien d'autre)
            dp = client.get("/douze-points/personnes", headers=commun).json()["personnes"]
            assert dp and all(set(x) == {"carnet_id", "personne_id", "prenom", "nom", "immich_id", "lieu", "moi"} and x["prenom"] for x in dp)
            assert next(x for x in dp if x["carnet_id"] == "DDDD-4444")["prenom"] == "Paul"
            # 3.8 : la personne d'Immich liée (pour le portrait de la carte d'arrivée), vide sans lien
            assert next(x for x in dp if x["carnet_id"] == "DDDD-4444")["immich_id"] == next(
                x for x in gz if x["carnet_id"] == "DDDD-4444")["immich_id"] != ""
            assert all(isinstance(x["immich_id"], str) for x in dp)
        finally:
            for v in (*anciens, "MAISON_JETON"):
                os.environ.pop(v, None)
        connecter = client.post("/api/connexion", json={"mot_de_passe": "secret"})
        assert connecter.status_code == 200
        # 2.26 : l'adresse de Sillage vient seulement de l'annuaire de l'Anneau (plus de CARNET_SILLAGE_URL)
        os.environ["CARNET_SILLAGE_URL"] = "http://ancienne.exemple"
        ancien_annuaire = main.ANNUAIRE
        try:
            main.ANNUAIRE = maison.Annuaire(jeton="", lire=lambda: [])         # Anneau inconnu : pas de lien
            assert client.get("/api/contacts/DDDD-4444").json()["sillage"] == ""
            main.ANNUAIRE = maison.Annuaire(jeton="j", lire=lambda: [{"nom": "Sillage", "locale": "http://sillage.exemple"}])
            assert client.get("/api/contacts/DDDD-4444").json()["sillage"] == "http://sillage.exemple/#/chemin/im-paul"
            assert client.get("/api/contacts/AAAA-1111").json()["sillage"] == ""
        finally:
            main.ANNUAIRE = ancien_annuaire
            os.environ.pop("CARNET_SILLAGE_URL", None)
        assert client.get("/ha/invite", params={"nom": "Paul MARTIN (2026-08-16 → 2026-08-23)"}, headers=h).json()["naissance"] == "1983-01-09"
        assert client.get("/ha/invite", params={"nom": "Personne"}, headers=h).status_code == 404
        statut = client.get("/status").json()
        assert statut["total"] == 4 and "a_reviser" in statut and statut["reference"]
    main.ETAT.clear()


def test_api_connexion_obligatoire(c):
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        assert client.get("/api/contacts").status_code == 401
        assert client.post("/api/connexion", json={"mot_de_passe": "faux"}).status_code == 401
        assert client.post("/api/connexion", json={"mot_de_passe": "secret"}).status_code == 200
        liste = client.get("/api/contacts").json()
        assert [x["nom"] for x in liste][0] == "jean-pierre DUBOIS" or len(liste) == 4
        fiche = client.get("/api/contacts/DDDD-4444").json()["fiche"]
        fiche["fonction"] = "Vigneron"
        assert client.post("/api/contacts/DDDD-4444/apercu", json={"fiche": fiche}).json()["champs"][0]["champ"] == "fonction"
        assert client.put("/api/contacts/DDDD-4444", json={"fiche": fiche}).status_code == 400   # version exigée
        etag = client.get("/api/contacts/DDDD-4444").json()["etag"]
        r = client.put("/api/contacts/DDDD-4444", json={"fiche": fiche, "etag": etag}).json()
        assert client.post(f"/api/annuler/{r['jeton']}").json()["ok"]
        assert client.get("/api/a-traiter").status_code == 200
        assert client.get("/api/etat").json()["services"]["icloud"]
        client.post("/api/deconnexion")
        assert client.get("/api/contacts").status_code == 401
    main.ETAT.clear()


def test_import_vcf_cree_apres_validation(c, services):
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        client.post("/api/connexion", json={"mot_de_passe": "secret"})
        vcf = carte_simple("IMP-1", "Zoé Durand", "TEL;type=CELL:06 55 44 33 22\r\n")
        r = client.post("/api/import?nom=x.vcf", content=vcf.encode()).json()
        assert r["a_traiter"] == 1
        [p] = points(c, "import")
        assert services["icloud"].ecritures == []
        client.post(f"/api/a-traiter/{p['id']}", json={"action": "creer"})
        assert any("Zoé" in t for _, t in services["icloud"].cartes.values())
    main.ETAT.clear()


# ================================================================ relecture indépendante : cas ajoutés

RICHE = ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:DURAND;Marc;;Dr.;Jr\r\nFN:Marc DURAND\r\nORG:Hôpital;Cardiologie\r\n"
         "item1.TEL:+33 5 53 00 00 09\r\nitem1.X-ABLabel:Gîte\r\nTEL;type=FAX:+33 5 53 00 00 08\r\n"
         "ADR;type=WORK:BP 12;Bâtiment B;1 rue Haute;Agen;;47000;France\r\nIMPP;X-SERVICE-TYPE=Skype:skype:marc.d\r\n"
         "NOTE:Ligne 1\r\nUID:RICH-0001\r\nEND:VCARD\r\n")


def test_ecriture_garde_les_lignes_d_origine(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("RICH-0001", RICHE)
    with c.ecriture():
        icloud.relire(c)
    traiter.retirer(c, "iphone_nouvelle", "RICH-0001")
    f = c.fiche("RICH-0001")
    f["fonction"] = "Chef de service"
    actions.valider(c, "RICH-0001", f, etag_vu=actions._etag(c, "RICH-0001"))
    texte = ic.texte("RICH-0001")
    for ligne in ("N:DURAND;Marc;;Dr.;Jr", "ORG:Hôpital;Cardiologie", "X-ABLabel:Gîte", "TEL;type=FAX:",
                  "ADR;type=WORK:BP 12;Bâtiment B;1 rue Haute", "IMPP;X-SERVICE-TYPE=Skype:skype:marc.d", "NOTE:Ligne 1"):
        assert ligne in texte, ligne
    assert "TITLE:Chef de service" in texte


def test_page_restee_ouverte_n_ecrase_pas_l_iphone(c, services):
    ic = services["icloud"]
    vu = actions._etag(c, "DDDD-4444")
    ic.modifier_sur_iphone("DDDD-4444", ic.texte("DDDD-4444").replace("X-PERSO:garder\r\n", "EMAIL:paul@ici.fr\r\nX-PERSO:garder\r\n"))
    with c.ecriture():
        icloud.relire(c)                       # la nuit a relu : la base a la nouvelle version
    f = c.fiche("DDDD-4444")
    f["courriels"] = []                       # la page ouverte avant n'a pas le courriel
    f["fonction"] = "Vigneron"
    with pytest.raises(ErreurCarnet, match="depuis que tu l'as ouverte"):
        actions.valider(c, "DDDD-4444", f, etag_vu=vu, regler_revue=True)
    assert "paul@ici.fr" in ic.texte("DDDD-4444")
    assert points(c, "iphone_modifiee") and points(c, "conflit")


def test_carte_manquante_relue_une_par_une(c, services):
    ic = services["icloud"]
    vrai = ic.__call__

    def multiget_partiel(r):
        rep = vrai(r)
        if r.method == "REPORT" and r.content.decode().count("<d:href>") > 1:
            corps = re.sub(r"<d:response><d:href>[^<]*BBBB-2222[^<]*</d:href>.*?</d:response>", "", rep.content.decode(), flags=re.S)
            return httpx.Response(207, content=corps.encode())
        return rep
    c.transports["icloud"] = httpx.MockTransport(multiget_partiel)
    with c.ecriture():
        bilan = icloud.relire(c)
    assert bilan["supprimes"] == 0 and "BBBB-2222" in c.fiches()


def test_photo_par_lien_sans_identifiants_hors_icloud(c):
    vus = []

    def serveur(r):
        vus.append((r.url.host, r.headers.get("authorization")))
        return httpx.Response(200, content=b"\xff\xd8\xffimage")
    from app.carddav import CardDAV
    dav = CardDAV("https://contacts.icloud.com", "moi", "secret", transport=httpx.MockTransport(serveur))
    dav.telecharger("https://autre-site.example/photo.jpg")
    dav.telecharger("https://p42-contacts.icloud.com/photo.jpg")
    assert vus[0] == ("autre-site.example", None) and vus[1][1]


def test_erreur_de_groupe_apres_ecriture_garde_la_base_a_jour(c, services):
    ic = services["icloud"]
    vrai = ic.__call__

    def groupes_en_panne(r):
        if r.method == "PUT" and "GGGG-0001" in r.url.path:
            return httpx.Response(500)
        return vrai(r)
    c.transports["icloud"] = httpx.MockTransport(groupes_en_panne)
    f = c.fiche("DDDD-4444")
    f["fonction"] = "Vigneron"
    f["groupes"] = ["Urgence"]
    with pytest.raises(Exception):
        actions.valider(c, "DDDD-4444", f, etag_vu=actions._etag(c, "DDDD-4444"))
    c.transports["icloud"] = ic.transport()
    with c.ecriture():
        assert icloud.relire(c)["modifies"] == 0      # l'écriture n'est pas prise pour l'iPhone
    assert c.fiches()["DDDD-4444"]["fonction"] == "Vigneron"


def test_fusion_en_conflit_ne_vide_pas_les_groupes(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("EEEE-5555", carte_simple("EEEE-5555", "Paul Martin"))
    with c.ecriture():
        icloud.relire(c)
    ic.modifier_sur_iphone("AAAA-1111", ic.texte("AAAA-1111") + "")
    ic.cartes[f"{CARNET}AAAA-1111.vcf"][0] = '"change"'      # modifiée sur l'iPhone, pas encore relue
    with pytest.raises(ErreurCarnet):
        actions.fusionner(c, "EEEE-5555", "AAAA-1111", c.fiche("EEEE-5555"))
    assert "urn:uuid:AAAA-1111" in ic.texte("GGGG-0001")


def test_recreer_et_restaurer_remettent_les_groupes(c, services):
    ic = services["icloud"]
    nom = icloud.sauvegarder(c, "test")
    del ic.cartes[f"{CARNET}AAAA-1111.vcf"]
    ic.modifier_sur_iphone("GGGG-0001", ic.texte("GGGG-0001").replace("X-ADDRESSBOOKSERVER-MEMBER:urn:uuid:AAAA-1111\r\n", ""))
    with c.ecriture():
        icloud.relire(c)
    [p] = points(c, "iphone_supprimee")
    actions.repondre(c, p["id"], "recreer")
    assert "urn:uuid:AAAA-1111" in ic.texte("GGGG-0001")
    f = c.fiche("AAAA-1111")
    f["groupes"] = []
    actions.valider(c, "AAAA-1111", f, etag_vu=actions._etag(c, "AAAA-1111"))
    assert "AAAA-1111" not in ic.texte("GGGG-0001")
    with c.ecriture():
        icloud.restaurer(c, nom, ["AAAA-1111"])
    assert "urn:uuid:AAAA-1111" in ic.texte("GGGG-0001")
    assert c.fiches()["AAAA-1111"]["groupes"] == ["Urgence"]


def test_nuit_linkedin_revérifie_la_fiche(c, services):
    ic = services["icloud"]
    linkedin.importer(c, CSV)
    actions.repondre(c, points(c, "linkedin")[0]["id"], "appliquer")
    linkedin.importer(c, CSV.replace("Caviste", "Gérant"))       # en attente pour la nuit
    f = c.fiche("DDDD-4444")
    f["fonction"] = "Maître de chai"                               # changé entre-temps
    actions.valider(c, "DDDD-4444", f, etag_vu=actions._etag(c, "DDDD-4444"))
    nuit.passer(c, "test")
    assert "TITLE:Maître de chai" in ic.texte("DDDD-4444")


def test_deux_groupes_du_meme_nom(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("GGGG-0002", "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Urgence\r\nFN:Urgence\r\n"
                           "X-ADDRESSBOOKSERVER-KIND:group\r\nX-ADDRESSBOOKSERVER-MEMBER:urn:uuid:AAAA-1111\r\n"
                           "UID:GGGG-0002\r\nEND:VCARD\r\n")
    with c.ecriture():
        icloud.relire(c)
    f = c.fiche("AAAA-1111")
    f["groupes"] = []
    actions.valider(c, "AAAA-1111", f, etag_vu=actions._etag(c, "AAAA-1111"))
    assert "AAAA-1111" not in ic.texte("GGGG-0001") and "AAAA-1111" not in ic.texte("GGGG-0002")
    with c.ecriture():
        assert icloud.relire(c)["modifies"] == 0


# ================================================================ dates sans année (1900)

def test_date_en_1900_ecrite_sans_annee(c, services):
    ic = services["icloud"]
    f = c.fiche("DDDD-4444")
    f["anniversaire"] = "14/03/1900"
    actions.valider(c, "DDDD-4444", f, etag_vu=actions._etag(c, "DDDD-4444"))
    assert "BDAY;X-APPLE-OMIT-YEAR=1604;VALUE=date:1604-03-14" in ic.texte("DDDD-4444")
    assert c.fiches()["DDDD-4444"]["anniversaire"] == "--03-14"


def test_carte_icloud_en_1900_proposee_sans_annee(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("DDDD-4444", ic.texte("DDDD-4444").replace("BDAY;value=date:1983-01-09", "BDAY;value=date:1900-05-20"))
    with c.ecriture():
        icloud.relire(c)
    actions.repondre(c, points(c, "iphone_modifiee")[0]["id"], "garder")
    assert c.fiches()["DDDD-4444"]["anniversaire"] == "--05-20"
    [p] = [p for p in points(c, "forme") if p["uid"] == "DDDD-4444"]
    assert p["donnees"]["ecarts"][0]["apres"] == "20 mai (sans année)"
    actions.repondre(c, p["id"], "appliquer")
    assert "1604-05-20" in ic.texte("DDDD-4444") and "1900" not in ic.texte("DDDD-4444")


# ================================================================ carnet 2.1 : audit, réseaux

from app import completude, reseaux, telegram


def test_completude_et_validation(c, services):
    # 2.8 : ce qui manque dépend des groupes (détail dans test_28_attentes_et_manques)
    r = completude.resume(c)
    assert r["BBBB-2222"]["manques"] == [] and r["BBBB-2222"]["total"] == 0     # sans groupe : rien d'attendu
    completude.valider(c, "BBBB-2222")
    assert completude.resume(c)["BBBB-2222"]["statut"] == "valide"
    assert completude.resume(c)["BBBB-2222"]["score"] == completude.resume(c)["BBBB-2222"]["total"]
    # Une écriture de carnet sur un champ non audité garde la validation
    f = c.fiche("BBBB-2222")
    f["notes"] = "note"
    actions.valider(c, "BBBB-2222", f, etag_vu=actions._etag(c, "BBBB-2222"))
    assert completude.resume(c)["BBBB-2222"]["statut"] == "valide"
    # Une écriture de carnet sur un champ audité la garde aussi (la fiche était à jour)
    f = c.fiche("BBBB-2222")
    f["adresses"] = [{"rue": "1 rue Neuve", "cp": "47000", "ville": "Agen", "pays": "", "region": "", "type": "domicile"}]
    actions.valider(c, "BBBB-2222", f, etag_vu=actions._etag(c, "BBBB-2222"))
    assert completude.resume(c)["BBBB-2222"]["statut"] == "valide"
    # Modifiée sur l'iPhone : à revoir
    ic = services["icloud"]
    ic.modifier_sur_iphone("BBBB-2222", ic.texte("BBBB-2222").replace("+33 5 53 11 22 33", "+33 5 53 99 99 99"))
    with c.ecriture():
        icloud.relire(c)
    assert completude.resume(c)["BBBB-2222"]["statut"] == "a_revoir"
    assert completude.compteurs(c)["a_revoir"] == 1
    completude.valider(c, "BBBB-2222")
    completude.analyse_globale(c, remettre_a_zero=True)
    assert completude.resume(c)["BBBB-2222"]["statut"] is None


def test_plateformes_depuis_la_carte_et_les_liaisons(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("DDDD-4444", ic.texte("DDDD-4444").replace("X-PERSO:garder\r\n",
                           "X-PERSO:garder\r\nIMPP;X-SERVICE-TYPE=WhatsApp:x-apple:+33698765432\r\n"))
    with c.ecriture():
        icloud.relire(c)
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    assert completude.resume(c)["DDDD-4444"]["plateformes"] == ["icloud", "immich", "whatsapp"]


def test_profils_ajoutes_et_delies(c, services):
    ic = services["icloud"]
    with pytest.raises(ErreurCarnet, match="facebook.com"):
        reseaux.ajouter_profil(c, "DDDD-4444", "facebook", "Paul Martin")
    reseaux.ajouter_profil(c, "DDDD-4444", "facebook", "https://www.facebook.com/paul.martin.47")
    reseaux.ajouter_profil(c, "DDDD-4444", "whatsapp", "06 98 76 54 32")
    texte = ic.texte("DDDD-4444")
    assert "facebook.com/paul.martin.47" in texte and "wa.me/33698765432" in texte
    assert {"facebook", "whatsapp"} <= set(completude.resume(c)["DDDD-4444"]["plateformes"])
    reseaux.delier(c, "DDDD-4444", "facebook")
    assert "facebook.com" not in ic.texte("DDDD-4444") and "wa.me" in ic.texte("DDDD-4444")
    assert "X-PERSO:garder" in ic.texte("DDDD-4444")


class FauxTelegram:
    """Client Telethon simulé : code, éventuelle double authentification, contacts."""
    def __init__(self, mot_de_passe=False):
        self.mdp = mot_de_passe
        self.sorti = False

    async def connect(self):
        pass

    async def send_code_request(self, tel):
        class R:
            phone_code_hash = "h"
        return R()

    async def sign_in(self, phone=None, code=None, phone_code_hash=None, password=None):
        if self.mdp and password is None:
            from telethon.errors import SessionPasswordNeededError
            raise SessionPasswordNeededError(request=None)

    async def __call__(self, requete):
        class U:
            def __init__(self, i, p, n, tel, pseudo):
                self.id, self.first_name, self.last_name, self.phone, self.username = i, p, n, tel, pseudo
                self.bot = self.deleted = False
        class R:
            users = [U(1, "Paul", "Martin", "33698765432", "paulm"), U(2, "Inconnu", "Total", "33600000000", None),
                     U(3, "Claire", "Martin", "33611112222", "clairem")]
        return R()

    async def is_user_authorized(self):
        return True

    async def log_out(self):
        self.sorti = True

    async def disconnect(self):
        pass


def test_telegram_import_manuel_et_session_fermee(c, services):
    faux = FauxTelegram(mot_de_passe=True)
    c.transports["telegram"] = lambda: faux
    with pytest.raises(ErreurCarnet):
        telegram.importer(c, "12345")                        # pas de code demandé
    telegram.demander_code(c, "06 11 22 33 44")
    r = telegram.importer(c, "12345")
    assert r["mot_de_passe"] and not faux.sorti             # double authentification demandée
    r = telegram.importer(c, "12345", "secret")
    assert r["lues"] == 3 and faux.sorti and not telegram.etat(c)["code_demande"]
    props = {p["donnees"]["ext_id"]: p for p in points(c, "reseau")}
    assert props["1"]["uid"] == "DDDD-4444" and props["1"]["donnees"]["raison"] == "même numéro"
    assert props["3"]["uid"] == "AAAA-1111" and props["3"]["donnees"]["telephone"] == "+33611112222"
    assert "2" not in props
    actions.repondre(c, props["3"]["id"], "lier_numero")
    texte = services["icloud"].texte("AAAA-1111")
    assert "t.me/clairem" in texte and "+33 6 11 11 22 22" in texte
    actions.repondre(c, props["1"]["id"], "pas_lui")
    telegram.demander_code(c, "06 11 22 33 44")
    telegram.importer(c, "1", "secret")                     # réimport : « Pas lui » reste refusé
    assert not points(c, "reseau")


def test_instagram_export_zip(c, services):
    import io as io_
    import zipfile
    tampon = io_.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("connections/followers_and_following/following.json", json.dumps({"relationships_following": [
            {"title": "paulmartin", "string_list_data": [{"href": "https://www.instagram.com/paulmartin", "timestamp": 1}]},
            {"title": "une_marque", "string_list_data": [{"href": "https://www.instagram.com/une_marque"}]}]}))
        z.writestr("connections/followers_and_following/followers_1.json", json.dumps([
            {"string_list_data": [{"value": "claire.martin", "href": "https://www.instagram.com/claire.martin"}]}]))
        z.writestr("your_instagram_activity/messages/inbox/x/message_1.json", "{}")
    r = reseaux.importer_instagram(c, tampon.getvalue(), "instagram.zip")
    assert r["lues"] == 3
    props = {p["donnees"]["pseudo"]: p for p in points(c, "reseau")}
    assert set(props) == {"paulmartin", "claire.martin"}
    actions.repondre_lot(c, [p["id"] for p in props.values()], "lier")
    assert "instagram.com/paulmartin" in services["icloud"].texte("DDDD-4444")
    assert not c.base.un("SELECT 1 FROM personnes_externes WHERE nom LIKE '%message%'")


def test_purge_des_personnes_jamais_rattachees(c):
    from datetime import timedelta
    from app.temps import maintenant
    reseaux.enregistrer(c, "instagram", [{"ext_id": "x", "nom": "x", "pseudo": "x"}])
    c.base.executer("UPDATE personnes_externes SET vu_le = ?", ((maintenant() - timedelta(days=91)).isoformat(),))
    assert reseaux.purger(c) == 1


# ------------------------------------------------------------ 2.1 : corrections après relecture

def _carte_riche(ic, uid="DDDD-4444"):
    """Carte avec des profils que carnet ne doit pas abîmer (paramètres, étiquette perso, Flickr)."""
    texte = ic.texte(uid).replace("END:VCARD", "X-SOCIALPROFILE;type=twitter;x-user=jdupont;x-userid=123:http://twitter.com/jdupont\r\n"
                                                 "item9.URL:https://blog.exemple.fr\r\nitem9.X-ABLabel:Blog perso\r\n"
                                                 "X-SOCIALPROFILE;type=flickr:http://www.flickr.com/photos/jd\r\n"
                                                 "URL;type=WORK:https://www.facebook.com/boulangerie.martin\r\nEND:VCARD")
    ic.modifier_sur_iphone(uid, texte)
    return texte


def _relire_et_garder(c):
    with c.ecriture():
        icloud.relire(c)
    for p in points(c, "iphone_modifiee"):
        actions.repondre(c, p["id"], "garder")


def test_profil_reseau_ne_touche_pas_au_reste_de_la_carte(c, services):
    ic = services["icloud"]
    _carte_riche(ic)
    _relire_et_garder(c)
    reseaux.ajouter_profil(c, "DDDD-4444", "instagram", "@paul.martin")
    texte = ic.texte("DDDD-4444").replace("\r\n ", "")          # lignes repliées (vCard)
    for ligne in ("X-SOCIALPROFILE;type=twitter;x-user=jdupont;x-userid=123:http://twitter.com/jdupont",
                  "X-ABLabel:Blog perso", "X-SOCIALPROFILE;type=flickr:http://www.flickr.com/photos/jd",
                  "facebook.com/boulangerie.martin"):
        assert ligne in texte, ligne
    assert "instagram.com/paul.martin" in texte
    reseaux.delier(c, "DDDD-4444", "instagram")
    texte = ic.texte("DDDD-4444").replace("\r\n ", "")
    assert "instagram.com" not in texte and "x-user=jdupont" in texte and "Blog perso" in texte


def test_delier_facebook_ne_retire_que_le_profil_ecrit(c, services):
    ic = services["icloud"]
    _carte_riche(ic)
    _relire_et_garder(c)
    reseaux.ajouter_profil(c, "DDDD-4444", "facebook", "facebook.com/paul.martin.47")
    reseaux.delier(c, "DDDD-4444", "facebook")
    texte = ic.texte("DDDD-4444")
    assert "paul.martin.47" not in texte and "facebook.com/boulangerie.martin" in texte
    with pytest.raises(ErreurCarnet):
        reseaux.delier(c, "DDDD-4444", "site")                  # services autorisés seulement
    with pytest.raises(ErreurCarnet):
        reseaux.ajouter_profil(c, "DDDD-4444", "instagram", "https://www.facebook.com/paul")


def test_ecriture_reseau_garde_le_point_iphone(c, services):
    ic = services["icloud"]
    ic.modifier_sur_iphone("DDDD-4444", ic.texte("DDDD-4444").replace("Paul", "Pol"))
    with c.ecriture():
        icloud.relire(c)
    assert points(c, "iphone_modifiee")
    reseaux.ajouter_profil(c, "DDDD-4444", "facebook", "facebook.com/paul.martin.47")
    reseaux.lier(c, "DDDD-4444", "telegram", "9", "paulm")
    actions.repondre_lot(c, [], "lier")
    assert points(c, "iphone_modifiee")                         # le point iPhone est toujours là
    assert actions.en_revue(c, "DDDD-4444")
    # Une modification faite par toi dans l'éditeur, depuis la version affichée, règle le point
    f = c.fiche("DDDD-4444")
    f["fonction"] = "Vigneron"
    actions.valider(c, "DDDD-4444", f, etag_vu=actions._etag(c, "DDDD-4444"), regler_revue=True)
    assert not points(c, "iphone_modifiee")


def test_instagram_archives_abimees(c):
    import io as io_
    import zipfile
    with pytest.raises(ErreurCarnet, match="illisible"):
        reseaux.lire_instagram(b"PK\x03\x04pas un zip", "x.zip")
    with pytest.raises(ErreurCarnet):
        reseaux.lire_instagram(json.dumps(["x", 3, None, {"string_list_data": "x"}]).encode(), "x.json")
    tampon = io_.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("followers_1.json", b" " * (reseaux.TAILLE_MAX_FICHIER + 10))
    with pytest.raises(ErreurCarnet, match="trop gros"):
        reseaux.lire_instagram(tampon.getvalue(), "x.zip")


def test_purge_et_remplacement_effacent_les_propositions(c):
    from datetime import timedelta
    from app.temps import maintenant
    reseaux.enregistrer(c, "instagram", [{"ext_id": "paulmartin", "nom": "", "pseudo": "paulmartin"},
                                         {"ext_id": "clairemartin", "nom": "", "pseudo": "clairemartin"}])
    reseaux.proposer(c)
    assert len(points(c, "reseau")) == 2
    reseaux.enregistrer(c, "instagram", [{"ext_id": "paulmartin", "nom": "", "pseudo": "paulmartin"}])
    assert [p["donnees"]["pseudo"] for p in points(c, "reseau")] == ["paulmartin"]   # remplacée
    c.base.executer("UPDATE personnes_externes SET vu_le = ?", ((maintenant() - timedelta(days=91)).isoformat(),))
    assert reseaux.purger(c) == 1
    assert not points(c, "reseau")


def test_telegram_deconnecte_meme_si_la_lecture_echoue(c):
    class Casse(FauxTelegram):
        async def __call__(self, requete):
            class U:
                id = 1
                bot = deleted = False
                @property
                def phone(self):
                    raise RuntimeError("panne")
            class R:
                users = [U()]
            return R()
    faux = Casse()
    c.transports["telegram"] = lambda: faux
    telegram.demander_code(c, "06 11 22 33 44")
    with pytest.raises(RuntimeError):
        telegram.importer(c, "12345")
    assert faux.sorti and not telegram.etat(c)["code_demande"]


def test_validation_refusee_si_la_fiche_a_change(c):
    with pytest.raises(ErreurCarnet, match="changé"):
        completude.valider(c, "DDDD-4444", "ancien-etag")
    assert completude.valider(c, "DDDD-4444", actions._etag(c, "DDDD-4444"))["statut"] == "valide"


def test_type_de_site_change_dans_l_editeur(c, services):
    f = c.fiche("DDDD-4444")
    f["sites"] = list(f.get("sites", [])) + [{"valeur": "https://exemple.fr/paul", "type": "site"}]
    actions.valider(c, "DDDD-4444", f, etag_vu=actions._etag(c, "DDDD-4444"), regler_revue=True)
    f = c.fiche("DDDD-4444")
    f["sites"] = [dict(x, type="linkedin") if "exemple.fr" in x["valeur"] else x for x in f["sites"]]
    actions.valider(c, "DDDD-4444", f, etag_vu=actions._etag(c, "DDDD-4444"), regler_revue=True)
    texte = services["icloud"].texte("DDDD-4444")
    assert texte.count("exemple.fr/paul") == 1 and "linkedin" in texte.lower()


# ------------------------------------------------------------ 2.2 : téléchargements

def test_export_vcf_et_telechargement_de_sauvegarde(c):
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        assert client.get("/api/export.vcf").status_code == 401            # connexion exigée
        client.post("/api/connexion", json={"mot_de_passe": "secret"})
        r = client.get("/api/export.vcf")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/vcard")
        assert "attachment" in r.headers["content-disposition"] and int(r.headers["content-length"]) == len(r.content)
        assert r.text.count("BEGIN:VCARD") == 4 and "UID:DDDD-4444" in r.text
        nom = icloud.sauvegarder(c, "essai")
        nom = nom if isinstance(nom, str) and nom.endswith(".vcf") else icloud.liste_sauvegardes(c)[0]["nom"]
        f = client.get(f"/api/sauvegardes/{nom}/fichier")
        assert f.status_code == 200 and "BEGIN:VCARD" in f.text
        assert client.get("/api/sauvegardes/..%2Fcarnet2.db/fichier").status_code in (400, 404)
        assert client.get("/api/sauvegardes/icloud-absente.vcf/fichier").status_code == 400
    main.ETAT.clear()


# ------------------------------------------------------------ Facebook (export « Ami(e)s »)

def _export_facebook(*noms) -> bytes:
    # Format réel : UTF-8 écrit octet par octet (« Ã© ») ; seuls le nom et la date sont donnés
    amis = [{"name": n.encode("utf-8").decode("latin-1"), "timestamp": 1500000000 + i} for i, n in enumerate(noms)]
    return json.dumps({"friends_v2": amis}).encode()


def test_import_facebook_par_le_nom(c, services):
    import io as io_
    import zipfile
    tampon = io_.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("connections/friends/your_friends.json", _export_facebook("MARTIN Paul", "Inconnu Total", "Paul Martin"))
        z.writestr("messages/inbox/x/message_1.json", b'{"secret": "jamais lu"}')
    assert reseaux.source_export(tampon.getvalue(), "export.zip") == "facebook"
    r = reseaux.importer_facebook(c, tampon.getvalue(), "export.zip")
    assert r["lues"] == 3
    p = [x for x in points(c, "reseau") if x["donnees"]["service"] == "facebook"]
    assert len(p) == 1 and p[0]["uid"] == "DDDD-4444"            # une seule proposition par fiche et par réseau
    avant = services["icloud"].texte("DDDD-4444")
    actions.repondre(c, p[0]["id"], "lier")
    assert services["icloud"].texte("DDDD-4444") == avant          # rien d'écrit : pas d'adresse de profil
    assert "facebook" in completude.plateformes(c, "DDDD-4444", c.fiche("DDDD-4444"), avant)
    reseaux.delier(c, "DDDD-4444", "facebook")                    # liaison seule : retirée sans écriture
    assert "facebook" not in completude.plateformes(c, "DDDD-4444", c.fiche("DDDD-4444"), avant)


def test_accents_et_aiguillage_des_exports(c):
    import io as io_
    import zipfile
    personnes = reseaux.lire_facebook(_export_facebook("Élodie Chevalier"), "your_friends.json")
    assert personnes[0]["nom"] == "Élodie Chevalier"
    assert reseaux.source_export(_export_facebook("A B"), "your_friends.json") == "facebook"
    insta = io_.BytesIO()
    with zipfile.ZipFile(insta, "w") as z:
        z.writestr("connections/followers_and_following/followers_1.json", b'[{"string_list_data": [{"value": "paulm"}]}]')
    assert reseaux.source_export(insta.getvalue(), "instagram.zip") == "instagram"
    assert reseaux.source_export(b"BEGIN:VCARD", "x.vcf") is None
    with pytest.raises(ErreurCarnet, match="Ami"):
        reseaux.lire_facebook(b'{"autre": []}', "x.json")


def test_variantes_des_exports_instagram_et_facebook(c):
    import io as io_
    import zipfile
    from fastapi.testclient import TestClient
    from app import main
    # JSON récent : liste sous « relationships_followers », pseudo dans « title » ou dans le lien
    recent = json.dumps({"relationships_followers": [
        {"title": "paul.martin", "string_list_data": [{"href": "https://www.instagram.com/paul.martin"}]},
        {"title": "", "string_list_data": [{"href": "https://www.instagram.com/claire_m/"}]}]}).encode()
    assert {p["pseudo"] for p in reseaux.lire_instagram(recent, "followers_1.json")} == {"paul.martin", "claire_m"}
    # Export demandé en HTML
    html = (b'<!DOCTYPE html><html><body><a href="https://www.instagram.com/paul.martin">paul.martin</a>'
            b'<a href="https://www.instagram.com/accounts/">x</a></body></html>')
    tampon = io_.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("connections/followers_and_following/following.html", html)
    assert [p["pseudo"] for p in reseaux.lire_instagram(tampon.getvalue(), "instagram.zip")] == ["paul.martin"]
    assert reseaux.source_export(html, "following.html") == "instagram"
    fb = io_.BytesIO()
    with zipfile.ZipFile(fb, "w") as z:
        z.writestr("connections/friends/your_friends.html", b"<html><body>Paul Martin</body></html>")
    with pytest.raises(ErreurCarnet, match="format JSON"):
        reseaux.lire_facebook(fb.getvalue(), "facebook.zip")
    # Le bouton annonce son réseau : un JSON non reconnu va quand même au bon lecteur
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        client.post("/api/connexion", json={"mot_de_passe": "secret"})
        r = client.post("/api/import?nom=x.json&source=instagram", content=b'{"autre": 1}')
        assert r.status_code == 400 and "Instagram" in r.json()["detail"]
        r = client.post("/api/import?nom=followers_1.json&source=instagram", content=recent)
        assert r.status_code == 200 and r.json()["source"] == "instagram" and r.json()["lues"] == 2
    main.ETAT.clear()


def test_fichiers_facebook_qui_ne_sont_pas_des_amis(c):
    suggestions = json.dumps({"people_you_may_know_v2": [{"name": "Inconnu Total"}]}).encode()
    for nom in ("people_you_may_know.json", "suggested_friends.json", "removed_friends.json", "sent_friend_requests.json"):
        assert reseaux.source_export(suggestions, nom) == "facebook"
        with pytest.raises(ErreurCarnet, match="your_friends.json"):
            reseaux.lire_facebook(suggestions, nom)
    assert reseaux.source_export(_export_facebook("Paul Martin"), "your_friends.json") == "facebook"
    assert [p["nom"] for p in reseaux.lire_facebook(_export_facebook("Paul Martin"), "your_friends.json")] == ["Paul Martin"]


def test_instagram_carnet_d_adresses_synchronise(c):
    import io as io_
    import zipfile
    synchro = json.dumps({"contacts_contact_info": [{"string_map_data": {"First Name": {"value": "A"}}}]}).encode()
    with pytest.raises(ErreurCarnet, match="synced_contacts"):
        reseaux.lire_instagram(synchro, "synced_contacts.json")
    tampon = io_.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("connections/contacts/synced_contacts.json", synchro)
    with pytest.raises(ErreurCarnet, match="Abonnés et abonnements"):
        reseaux.lire_instagram(tampon.getvalue(), "instagram.zip")



# ------------------------------------------------------------ 2.4 : logos des réseaux, santé des services

def test_logo_de_reseau_garde_en_cache(c):
    from tests.interface.serveur import faux_logos
    appels = []
    faux = faux_logos()

    class Compteur(httpx.BaseTransport):
        def handle_request(self, requete):
            appels.append(str(requete.url))
            return faux.handle_request(requete)
    c.transports["logos"] = Compteur()
    png = reseaux.logo(c, "facebook")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    n = len(appels)
    assert reseaux.logo(c, "facebook") == png and len(appels) == n          # gardé en base
    assert reseaux.logo(c, "inconnu") is None
    c.transports["logos"] = httpx.MockTransport(lambda r: httpx.Response(404))
    assert reseaux.logo(c, "whatsapp") is None
    c.transports["logos"] = faux
    assert reseaux.logo(c, "whatsapp") is None                               # échec retenu pour la journée


def test_sante_des_services_et_linkedin_dans_le_bilan(c):
    from app import main
    c.base.ecrire("synology", {"erreur": "Synology injoignable"})
    s = main.sante(c)
    assert s["icloud"]["etat"] == "ok" and s["synology"] == {"etat": "erreur", "message": "Synology injoignable"}
    assert s["telegram"]["etat"] == "off"
    assert "linkedin" in reseaux.bilan(c) and list(reseaux.bilan(c))[0] == "linkedin"


def test_copie_synology_forcee_avec_avancement(c, services):
    import time
    from fastapi.testclient import TestClient
    from app import main
    syno = services["synology"]
    sorties.copier_synology(c)
    for i in range(30):
        syno.modifier_sur_iphone(f"Z-{i}", carte_simple(f"Z-{i}", f"Etrange Numero{i}"))
    vues = []
    b = sorties.copier_synology(c, forcer=True, avancer=lambda p, m: vues.append((p, m)))
    assert b["supprimes"] == 30 and vues[0][1] == "Lecture de Synology Contacts…"
    assert [p for p, _ in vues] == sorted(p for p, _ in vues) and vues[-1][0] == 1.0 and "30 / 30" in vues[-1][1]
    # Par l'API : tâche de fond, son bilan se lit dans /api/accueil
    for i in range(30):
        syno.modifier_sur_iphone(f"Y-{i}", carte_simple(f"Y-{i}", f"Autre Numero{i}"))
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        client.post("/api/connexion", json={"mot_de_passe": "secret"})
        assert client.post("/api/synology", json={}).json() == {"lance": True}
        for _ in range(100):
            t = client.get("/api/accueil").json()["tache"]
            if t["etat"] != "en_cours":
                break
            time.sleep(0.05)
        assert t["nom"] == "synology" and t["etat"] == "erreur" and "bloquée" in t["message"]   # coupe-circuit
        client.post("/api/synology", json={"forcer": True})
        for _ in range(100):
            t = client.get("/api/accueil").json()["tache"]
            if t["etat"] != "en_cours":
                break
            time.sleep(0.05)
        assert t["etat"] == "termine" and "30 retirée(s)" in t["message"]
    main.ETAT.clear()


def test_profil_x_twitter(c, services):
    ic = services["icloud"]
    with pytest.raises(ErreurCarnet, match="X"):
        reseaux.ajouter_profil(c, "DDDD-4444", "x", "https://www.instagram.com/paul")
    reseaux.ajouter_profil(c, "DDDD-4444", "x", "https://twitter.com/paulmartin47?lang=fr")
    texte = ic.texte("DDDD-4444").replace("\r\n ", "")
    assert "X-SOCIALPROFILE;type=twitter:https://x.com/paulmartin47" in texte
    assert "x" in completude.plateformes(c, "DDDD-4444", c.fiche("DDDD-4444"), texte)
    assert reseaux.bilan(c)["x"]["liees"] == 1
    reseaux.delier(c, "DDDD-4444", "x")
    assert "x.com" not in ic.texte("DDDD-4444")
    # Un profil Twitter déjà sur la carte (ajouté sur l'iPhone) est reconnu
    f = c.fiche("CCCC-3333")
    assert "x" in completude.plateformes(c, "CCCC-3333", {**f, "sites": [{"valeur": "http://twitter.com/claire", "type": "site"}]})


def test_personnes_importees_non_liees_et_rattachement(c, services):
    reseaux.enregistrer(c, "telegram", [{"ext_id": "t1", "nom": "Quelqu'un D'autre", "telephone": "+33611112222", "pseudo": "qda"},
                                        {"ext_id": "t2", "nom": "Encore Un", "telephone": "", "pseudo": ""}])
    liste = reseaux.non_lies(c, "telegram")
    assert [p["ext_id"] for p in liste] == ["t2", "t1"]                # tri par nom
    reseaux.rattacher(c, "telegram", "t1", "DDDD-4444")
    assert [p["ext_id"] for p in reseaux.non_lies(c, "telegram")] == ["t2"]
    assert "t.me/qda" in services["icloud"].texte("DDDD-4444")
    with pytest.raises(ErreurCarnet):
        reseaux.rattacher(c, "telegram", "absent", "DDDD-4444")
    with pytest.raises(ErreurCarnet):
        reseaux.non_lies(c, "site")


def test_date_sans_annee_jamais_envoyee_a_immich(c, services):
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    f = c.fiche("DDDD-4444")
    f["anniversaire"] = "--01-01"
    actions.valider(c, "DDDD-4444", f, etag_vu=actions._etag(c, "DDDD-4444"), regler_revue=True)
    d = {"immich": [{"id": "im-paul", "nom": "Paul MARTIN", "naissance": ""}], "treemich": [], "relations": [],
         "naissances_treemich": {}, "erreurs": []}
    assert not [x for x in liaisons.dates(c, d) if x["uid"] == "DDDD-4444"]      # rien à trancher
    d["immich"][0]["naissance"] = "1983-01-01"
    assert [x for x in liaisons.dates(c, d) if x["uid"] == "DDDD-4444"]          # l'année est connue dans Immich
    assert liaisons.ecrire_partout(c, "DDDD-4444", "--01-01") == []              # rien envoyé à Immich


def test_lecture_carddav_reessayee_apres_un_rate_du_serveur(c, monkeypatch):
    from app import carddav
    monkeypatch.setattr(carddav.CardDAV, "PAUSES", (0, 0, 0))
    appels = []

    def repondre(requete):
        appels.append(requete.method)
        if len(appels) <= 2:
            return httpx.Response(500, text="Internal Server Error")
        return httpx.Response(207, text='<?xml version="1.0"?><d:multistatus xmlns:d="DAV:"></d:multistatus>')
    client = carddav.CardDAV("https://contacts.icloud.com", "a", "b", transport=httpx.MockTransport(repondre))
    assert client._requete("PROPFIND", "https://contacts.icloud.com/").status_code == 207 and len(appels) == 3
    appels.clear()
    toujours = carddav.CardDAV("https://contacts.icloud.com", "a", "b",
                                     transport=httpx.MockTransport(lambda r: (appels.append(1), httpx.Response(503))[1]))
    with pytest.raises(carddav.ErreurICloud, match="passagère"):
        toujours._requete("PROPFIND", "https://contacts.icloud.com/")
    assert len(appels) == 4                                                   # 1 + 3 nouveaux essais
    appels.clear()
    with pytest.raises(carddav.ErreurICloud):
        toujours._requete("PUT", "https://contacts.icloud.com/x.vcf", content=b"")
    assert len(appels) == 1                                                   # écriture jamais rejouée


def test_decouverte_icloud_retenue_entre_deux_operations(c, services):
    import httpx as hx
    from app import carddav
    vues = []
    vrai = services["icloud"].transport()

    class Compteur(hx.BaseTransport):
        def handle_request(self, r):
            vues.append((r.method, r.url.path))
            return vrai.handle_request(r)
    t = Compteur()
    a = carddav.CardDAV("https://contacts.icloud.com", "moi@icloud.com", "abcd-efgh-ijkl-mnop", transport=t)
    a.decouvrir()
    n = len(vues)
    assert n >= 3
    b = carddav.CardDAV("https://contacts.icloud.com", "moi@icloud.com", "abcd-efgh-ijkl-mnop", transport=t)
    assert b.decouvrir() == a.carnet and len(vues) == n                # aucune requête de découverte
    b.oublier_decouverte()
    carddav.CardDAV("https://contacts.icloud.com", "moi@icloud.com", "abcd-efgh-ijkl-mnop", transport=t).decouvrir()
    assert len(vues) > n


def test_pause_apres_un_refus_d_identifiants():
    import httpx as hx
    from app import carddav
    appels = []
    t = hx.MockTransport(lambda r: (appels.append(1), hx.Response(401))[1])
    a = carddav.CardDAV("https://contacts.icloud.com", "moi@icloud.com", "mauvais", transport=t)
    with pytest.raises(carddav.ErreurICloud, match="refuse la connexion"):
        a.decouvrir()
    assert len(appels) == 1                                                   # pas de nouvel essai sur 401
    b = carddav.CardDAV("https://contacts.icloud.com", "moi@icloud.com", "mauvais", transport=t)
    with pytest.raises(carddav.ErreurICloud, match="attend encore"):
        b.decouvrir()
    assert len(appels) == 1                                                   # rien n'est envoyé pendant la pause


# ================================================================ mode lecture seule (2.6.5)

def _en_lecture_seule(c, tmp_path):
    object.__setattr__(c, "cfg", _config(tmp_path, lecture_seule=True))
    c._treemich = None
    return c


def test_lecture_seule_refuse_toute_ecriture_icloud(c, services, tmp_path):
    from app.garde import LectureSeule
    ic = services["icloud"]
    _en_lecture_seule(c, tmp_path)
    f = c.fiche("DDDD-4444")
    f["societe"] = "Cave du Coteau"
    assert [d["champ"] for d in actions.apercu(c, "DDDD-4444", f)["champs"]] == ["societe"]   # l'aperçu reste possible
    with pytest.raises(LectureSeule) as exc:
        actions.valider(c, "DDDD-4444", f)
    assert "lecture seule" in str(exc.value) and "iCloud" in str(exc.value)
    with pytest.raises(LectureSeule):
        with c.ecriture():
            icloud.supprimer(c, "DDDD-4444")
    assert ic.ecritures == [] and "ORG:" not in ic.texte("DDDD-4444")
    assert not any(Path(c.cfg.sauvegardes).glob("icloud-*-jour.vcf"))     # refusé avant tout travail


def test_lecture_seule_garde_aussi_les_acces_reseau(c, tmp_path):
    """Seconde garde, dans les clients eux-mêmes : rien ne passe par un chemin oublié."""
    from app.garde import LectureSeule
    _en_lecture_seule(c, tmp_path)
    for appel in (lambda: c.icloud().ecrire("/x.vcf", "BEGIN:VCARD", None),
                  lambda: c.icloud().supprimer("/x.vcf", "etag"),
                  lambda: c.synology().ecrire("/x.vcf", "BEGIN:VCARD", None),
                  lambda: c.immich().renommer("im-paul", "Paul DURAND"),
                  lambda: c.immich().maj_naissance("im-paul", "1980-01-01"),
                  lambda: c.immich().definir_couverture("im-paul", "asset"),
                  lambda: c.immich().envoyer_image(b"x", "a.jpg", "2026-01-01T00:00:00Z"),
                  lambda: c.treemich().renommer("t-claire", "Claire", "MARTIN"),
                  lambda: c.treemich().maj_naissance("t-claire", "1980-01-01"),
                  lambda: sorties.envoyer_kit(c),
                  lambda: sorties.copier_synology(c)):
        with pytest.raises(LectureSeule):
            appel()
    assert c.immich().personnes() and c.treemich().personnes()          # les lectures passent


def test_lecture_seule_la_nuit_relit_sans_rien_ecrire(c, services, tmp_path):
    ic = services["icloud"]
    _en_lecture_seule(c, tmp_path)
    bilan = nuit.passer(c, "test")
    assert bilan["erreur"] is None, bilan
    assert bilan["ecrites"] == 0 and bilan["liaisons"] == 0 and not c.liaisons()
    assert any("lecture seule" in d for d in bilan["details"])
    assert ic.ecritures == [] and services["synology"].ecritures == []


def test_sans_lecture_seule_rien_ne_change(c, services):
    assert c.cfg.lecture_seule is False
    f = c.fiche("DDDD-4444")
    f["societe"] = "Cave du Coteau"
    actions.valider(c, "DDDD-4444", f)
    assert "ORG:Cave du Coteau;" in services["icloud"].texte("DDDD-4444")


# ================================================================ annonce avant un traitement par lot (2.6.5)

def test_apercu_d_un_lot_dit_ce_qui_sera_ecrit(c, services):
    ids = [str(i) for i in range(1, 8)]
    a = actions.apercu_lot(c, ids, "appliquer")
    plafond = max(3, len(c.fiches()) // 20)
    assert a == {"action": "appliquer", "points": 7, "ecrit": True, "plafond": plafond,
                 "a_ecrire": plafond, "reportes": 7 - plafond, "lecture_seule": False}
    b = actions.apercu_lot(c, ids, "ignorer")
    assert (b["ecrit"], b["a_ecrire"], b["reportes"]) == (False, 0, 0)
    with pytest.raises(ErreurCarnet):
        actions.apercu_lot(c, ids, "supprimer")
    assert services["icloud"].ecritures == []            # un aperçu n'écrit rien


def test_lot_qui_ecrit_refuse_en_lecture_seule(c, tmp_path):
    from app.garde import LectureSeule
    _en_lecture_seule(c, tmp_path)
    assert actions.apercu_lot(c, ["1", "2"], "lier")["lecture_seule"] is True
    with pytest.raises(LectureSeule):
        actions.repondre_lot(c, ["1", "2"], "lier")
    assert actions.repondre_lot(c, [], "ignorer") == {"faits": 0, "erreurs": [], "reportes": 0}   # écarter reste permis


# ================================================================ sonde avant la 2.8.0

def test_sonde_28_lecture_seule_et_sans_nom(c, services, tmp_path):
    from app import sonde28
    nuit.passer(c, "test")                                   # quelques liaisons, comme en service
    avant_icloud, avant_treemich = list(services["icloud"].ecritures), list(services["treemich"].ecrits)
    base_avant = c.cfg.db_path.read_bytes()
    b = sonde28.sonder_base(c.cfg.db_path)
    t = sonde28.sonder_treemich(c.treemich())
    md = sonde28.rapport(b, t, None)
    assert b["cartes"] == len(c.fiches()) and b["par_groupe"]["Urgence"] >= 1
    assert b["cartes_avec"]["FN"] == b["cartes"]
    assert t["types_relations"]["SPOUSE_OF"] == 1 and t["couples"] == 1 and t["couples_avec_evenement"] == 0
    assert t["types_evenements"]["BIRTH"] == 2 and t["avec_date"]["BIRTH"] == 2
    # Rien n'a été écrit nulle part, et la base n'a pas bougé
    assert services["icloud"].ecritures == avant_icloud and services["treemich"].ecrits == avant_treemich
    assert c.cfg.db_path.read_bytes() == base_avant
    # Aucun nom, numéro ou courriel de contact dans le rapport
    for f in c.fiches().values():
        for mot in [f.get("prenom"), f.get("nom"), f.get("societe")] + [x["valeur"] for x in f.get("telephones", [])] \
                + [x["valeur"] for x in f.get("courriels", [])]:
            assert not mot or mot not in md, f"« {mot} » apparaît dans le rapport"


def test_sonde_28_proprietes_d_une_carte():
    from app import sonde28
    carte = ("BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Marc DURAND\r\nORG:Hôpital;Cardiologie\r\n"
             "item1.X-ABDATE:2010-06-12\r\nitem1.X-ABLabel:_$!<Anniversary>!$_\r\n"
             "item2.X-ABDATE:2001-01-01\r\nitem2.X-ABLabel:Rencontre chez Paul\r\nEND:VCARD\r\n")
    noms, dates, service = sonde28.proprietes(carte)
    assert noms["X-ABDATE"] == 2 and noms["ORG"] == 1 and service is True
    assert dates == {"Anniversary": 1, "(libellé personnel)": 1}       # le libellé saisi à la main n'est pas recopié


# ================================================================ essai avant la 2.8.0

def test_essai_28_une_seule_carte_et_rapport_sans_nom(c, services, tmp_path):
    from app import essai28
    from app.carddav import CardDAV
    faux = services["icloud"]
    dav = CardDAV(c.cfg.icloud_url, c.cfg.icloud_user, c.cfg.icloud_password, transport=faux.transport())
    avant = {k: v[1] for k, v in faux.cartes.items()}
    # 1er lancement : la carte d'essai est créée, et elle seule
    md1 = "\n".join(essai28.essai_carte(dav, tmp_path))
    nouvelles = {k: v[1] for k, v in faux.cartes.items() if k not in avant}
    assert len(nouvelles) == 1 and essai28.UID in next(iter(nouvelles))
    assert {k: v[1] for k, v in faux.cartes.items() if k in avant} == avant      # aucune carte existante touchée
    assert "créée dans iCloud" in md1 and "| Date sans année, libellé « Fête » (15 août) | oui |" in md1
    # Modification « sur l'iPhone », puis 2e lancement : rien n'est écrit, le changement est dit
    chemin, texte = next(iter(nouvelles.items()))
    faux.modifier_sur_iphone(essai28.UID, texte.replace("2011-07-13", "2012-07-13"))
    ecritures = len(faux.ecritures)
    md2 = "\n".join(essai28.essai_carte(dav, tmp_path))
    assert len(faux.ecritures) == ecritures
    assert "item2.X-ABDATE:2011-07-13" in md2 and "item2.X-ABDATE:2012-07-13" in md2
    dav.fermer()
    # Logos : nombres seulement, aucun nom de société ni de site
    fiches = [{"groupes": ["Clients"], "societe": "Maçonnerie Durand", "sites": [{"type": "site", "valeur": "durand-btp.example"}]},
              {"groupes": ["Clients"], "societe": "Sans Site SARL"},
              {"groupes": ["Artisans et services"], "societe": "Plomberie Petit", "courriels": [{"valeur": "contact@petit-plomberie.example"}]}]
    md3 = "\n".join(essai28.essai_logos(fiches, chercher=lambda d: [{"largeur": 200, "hauteur": 200}] if "durand" in d else []))
    assert "| Sociétés essayées | 2 |" in md3 and "| Logo trouvé | 1 (50 %) |" in md3
    for mot in ("Durand", "durand", "Petit", "petit", "SARL"):
        assert mot not in md3
    # Lecture de la base : sur une copie, sans la modifier
    base_avant = c.cfg.db_path.read_bytes()
    assert isinstance(essai28.fiches_sans_photo(c.cfg.db_path), list)
    assert c.cfg.db_path.read_bytes() == base_avant


# ================================================================ 2.8 : champs nouveaux de la carte

CARTE_ESSAI = """BEGIN:VCARD
VERSION:3.0
N:Essai;Carnet;;;
FN:Carnet Essai
X-PHONETIC-FIRST-NAME:Karnè
X-PHONETIC-LAST-NAME:Essè
ORG:Société d'essai;Service d'essai
item1.X-ABDATE:2010-06-12
item1.X-ABLabel:_$!<Anniversary>!$_
item2.X-ABDATE:2011-07-13
item2.X-ABLabel:Mariage
item3.X-ABDATE;X-APPLE-OMIT-YEAR=1604:1604-08-15
item3.X-ABLabel:Fête
item4.X-ABDATE:2020-01-02
item4.X-ABLabel:Décès
NOTE:Carte d'essai.
UID:carnet-essai-28
END:VCARD
"""
# La même carte après le changement d'une seule date sur l'iPhone (relevé de l'essai du 11/11/2026)
CARTE_ESSAI_IPHONE = """BEGIN:VCARD
VERSION:3.0
N:Essai;Carnet;;;
FN:Carnet Essai
X-PHONETIC-FIRST-NAME:Karnè
X-PHONETIC-LAST-NAME:Essè
ORG:Société d'essai;Service d'essai
NOTE:Carte d'essai.
item1.X-ABDATE;type=pref:2010-06-12
item1.X-ABLabel:_$!<Anniversary>!$_
item2.X-ABDATE:2011-07-16
item2.X-ABLabel:Mariage
item3.X-ABDATE:1604-08-15
item3.X-ABLabel:Fête
item4.X-ABDATE:2020-01-02
item4.X-ABLabel:Décès
UID:carnet-essai-28
END:VCARD
"""


def test_28_champs_nouveaux_lus_par_valeur():
    from app import fiches as F
    a, _ = F.lire(CARTE_ESSAI, [])
    assert (a["service"], a["prononciation_prenom"], a["prononciation_nom"]) == ("Service d'essai", "Karnè", "Essè")
    assert (a["fete"], a["mariage"], a["deces"]) == ("--08-15", "2011-07-13", "2020-01-02")
    # Le libellé natif d'Apple (affiché « fête » en français) n'est lu comme rien
    assert "2010-06-12" not in (a["fete"], a["mariage"], a["deces"], a["anniversaire"])
    # Après la retouche sur l'iPhone (ordre changé, type=pref, paramètre de l'année retiré) :
    # seule la date modifiée est vue comme un changement
    b, _ = F.lire(CARTE_ESSAI_IPHONE, [])
    assert [d["champ"] for d in F.differences(a, b)] == ["mariage"]


def test_28_ecriture_ne_touche_que_le_champ_modifie():
    from app import export, fiches as F, synchro
    avant, _ = F.lire(CARTE_ESSAI_IPHONE, [])
    apres = dict(avant, fete="--12-06", service="Atelier")
    champs = {d["champ"] for d in F.differences(avant, apres)}
    assert champs == {"fete", "service"}
    texte = synchro.remplacer_dates(
        synchro.assembler_partiel(export.vcard(apres, "carnet-essai-28"), CARTE_ESSAI_IPHONE, champs), apres, champs)
    relue, _ = F.lire(texte, [])
    assert (relue["fete"], relue["service"], relue["societe"]) == ("--12-06", "Atelier", "Société d'essai")
    assert (relue["mariage"], relue["deces"]) == ("2011-07-16", "2020-01-02")
    # La date au libellé d'Apple, que carnet ne lit pas, est restée dans la carte avec son libellé
    assert "X-ABDATE;type=pref:2010-06-12" in texte and "_$!<Anniversary>!$_" in texte
    assert texte.count("X-ABLabel:Fête") == 1 and "1604-08-15" not in texte
    # Retirer une date la retire de la carte, sans toucher aux autres
    sans = dict(relue, deces="")
    texte2 = synchro.remplacer_dates(texte, sans, {"deces"})
    assert "Décès" not in texte2 and "X-ABLabel:Mariage" in texte2
    # Une carte neuve porte les champs nouveaux
    neuve = export.vcard(apres, "X")
    assert "ORG:Société d'essai;Atelier" in neuve and "X-PHONETIC-FIRST-NAME:Karnè" in neuve
    assert F.lire(neuve, [])[0]["mariage"] == "2011-07-16"


# ================================================================ 2.8 : attentes par groupe et manques

def test_28_attentes_et_manques(c, services):
    from app import attentes
    # Tableau de départ inscrit à la première lecture ; jamais réinscrit ensuite
    t = attentes.tableau(c)
    urgence = next(g for g in t["groupes"] if g["nom"] == "Urgence")
    assert urgence["attentes"] == ["telephone"] and urgence["nombre"] == 1
    assert next(g for g in t["groupes"] if g["nom"] == "Famille")["attentes"] == \
        ["telephone", "jour", "annee", "photo", "immich", "treemich", "liens", "fete"]
    assert not next(g for g in t["groupes"] if g["nom"] == "Moi")["attentes"]
    attentes.regler(c, "Urgence", "telephone", False)
    assert not attentes.semer(c) and not attentes.par_groupe(c).get("Urgence")
    # Les attentes des groupes s'additionnent ; l'aperçu ne modifie rien
    assert attentes.tout(c)["AAAA-1111"]["attendues"] == []
    vu = attentes.apercu(c, "Urgence", "treemich", True)
    assert (vu["avant"], vu["apres"]) == (0, 1) and attentes.tout(c)["AAAA-1111"]["attendues"] == []
    attentes.regler(c, "Urgence", "treemich", True)
    attentes.regler(c, "Urgence", "immich", True)
    b = attentes.tout(c)["AAAA-1111"]
    assert b["manques"] == ["immich", "treemich"] and (b["score"], b["total"]) == (0, 2)
    assert [(l["cle"], l["nombre"]) for l in attentes.lignes(c)][:2] == [("immich", 1), ("treemich", 1)]
    assert any(l["cle"] == "sans_groupe" and l["nombre"] >= 2 for l in attentes.lignes(c))
    # « Normal pour ce contact » : le manque se tait, la jauge monte, et on peut revenir en arrière
    attentes.excepter(c, "AAAA-1111", "immich")
    b = attentes.tout(c)["AAAA-1111"]
    assert b["manques"] == ["treemich"] and b["exceptees"] == ["immich"] and b["score"] == 1
    assert [(e["uid"], e["info"]) for e in attentes.liste_exceptions(c)] == [("AAAA-1111", "immich")]
    attentes.excepter(c, "AAAA-1111", "immich", False)
    assert attentes.tout(c)["AAAA-1111"]["manques"] == ["immich", "treemich"]
    # Une fiche validée ne manque de rien
    completude.valider(c, "AAAA-1111")
    assert attentes.tout(c)["AAAA-1111"]["manques"] == [] and attentes.total(c)["incompletes"] == 0
    completude.devalider(c, "AAAA-1111")
    # Une personne décédée non plus
    c.base.executer("INSERT INTO deces(uid, date, origine, le) VALUES ('AAAA-1111', NULL, 'main', '2026-11-11')")
    c.oublier()
    assert attentes.tout(c)["AAAA-1111"]["manques"] == [] and "AAAA-1111" in attentes.decedes(c)
    # Une fiche d'entreprise n'attend ni naissance, ni fête, ni arbre
    assert attentes.attendues({"societe": "X", "groupes": ["Famille"]}, attentes.par_groupe(c)) == ["telephone", "photo"]
    # La fête : celle du calendrier tant que rien n'est écrit ; une date saisie à la main l'emporte
    assert attentes.fete_de({"prenom": "Claire"}) == ("--08-11", "calendrier")
    assert attentes.fete_de({"prenom": "Claire", "fete": "--08-11"}) == ("--08-11", "carte")
    assert attentes.fete_de({"prenom": "Claire", "fete": "--02-03"}) == ("--02-03", "main")
    assert attentes.fete_de({"prenom": "Zorglub"}) == ("", "")


def test_28_memes_nombres_que_la_sonde(c, services):
    """Le calcul de carnet et celui de la sonde (qui a mesuré les vraies données) concordent."""
    from app import attentes, sonde28
    nuit.passer(c, "test")
    for g, infos in sonde28.ATTENTES.items():           # tableau de la sonde : sans fête ni groupe personnel
        for k in attentes.INFOS:
            c.base.executer("DELETE FROM attentes WHERE groupe = ? AND info = ?", (g, k))
        for k in infos:
            c.base.executer("INSERT INTO attentes(groupe, info) VALUES (?, ?)", (g, k))
    c.base.executer("DELETE FROM attentes WHERE groupe NOT IN (%s)" % ",".join("?" * len(sonde28.ATTENTES)), tuple(sonde28.ATTENTES))
    c.oublier()
    b = sonde28.sonder_base(c.cfg.db_path)
    # La sonde ne connaît pas l'exemption des fiches d'entreprise : on compare sur les personnes
    personnes = {u for u, f in c.fiches().items() if not attentes.est_entreprise(f)}
    assert personnes
    for cle in ("telephone", "photo", "societe"):       # informations sans exemption
        assert sum(1 for x in attentes.tout(c).values() if cle in x["manques"]) == b["total_manques"].get(cle, 0)


# ================================================================ 2.8 : fêtes et dates de famille

def _relier_le_couple(c):
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    return liaisons.donnees(c, rafraichir=True)


def _ecrire_champ(c, uid, **champs):
    f = c.fiche(uid)
    f.update(champs)
    return actions.valider(c, uid, f, etag_vu=actions._etag(c, uid))


def test_28_fetes_eteintes_puis_ecrites(c, services):
    from app import attentes, famille
    attentes.regler(c, "Urgence", "fete", True)                       # Claire est dans Urgence
    prevues = famille.fetes_a_ecrire(c)
    assert [(a["uid"], a["apres"]) for a in prevues] == [("AAAA-1111", "--08-11")]
    assert famille.apercu(c)["fetes"]["actif"] is False
    # Interrupteur éteint : la nuit n'écrit aucune fête
    avant = len(services["icloud"].ecritures)
    nuit.passer(c, "test")
    assert not c.fiche("AAAA-1111").get("fete")
    assert not any("Fête" in t for _, t in services["icloud"].ecritures[avant:])
    # Home Assistant l'annonce quand même, d'après le calendrier
    assert [(e["prenom"], e["jour"], e["mois"]) for e in sorties.ha_fetes(c)["fetes"]] == [("Claire", 11, 8)]
    # Allumé : écrite avec le libellé « Fête », sans année, et inscrite au journal des écritures automatiques
    famille.regler(c, "fetes", True)
    nuit.passer(c, "test")
    assert c.fiche("AAAA-1111")["fete"] == "--08-11"
    texte = services["icloud"].texte("AAAA-1111")
    assert "X-ABLabel:Fête" in texte and "X-APPLE-OMIT-YEAR=1604:1604-08-11" in texte
    assert "X-ABRELATEDNAMES" in texte and "PHOTO" in texte             # le reste de la carte n'a pas bougé
    j = famille.journal(c)
    assert [(x["sujet"], x["service"], x["apres"]) for x in j] == [("fete", "icloud", "--08-11")]
    assert famille.fetes_a_ecrire(c) == []
    # Une fête saisie à la main n'est jamais remplacée
    _ecrire_champ(c, "AAAA-1111", fete="12/08")
    assert c.fiche("AAAA-1111")["fete"] == "--08-12" and famille.fetes_a_ecrire(c) == []
    # Défaire coupe l'interrupteur, et refuse si la valeur a changé depuis
    with pytest.raises(ErreurCarnet):
        famille.defaire(c, j[0]["id"])
    _ecrire_champ(c, "AAAA-1111", fete="11/08")
    famille.defaire(c, j[0]["id"])
    assert not c.fiche("AAAA-1111").get("fete") and not famille.actif(c, "fetes")
    assert "Fête" not in services["icloud"].texte("AAAA-1111")


def test_28_mariage_rempli_jamais_ecrase(c, services):
    from app import famille
    tm = services["treemich"]
    d = _relier_le_couple(c)
    # Aucune date nulle part : un point « date manquante », aucune écriture prévue
    assert famille.examiner(c, d)["actions"] == []
    assert [p["donnees"]["couple"] for p in points(c, "mariage")] == ["Claire MARTIN et Paul MARTIN"]
    # « Pas de mariage ni PACS » : la question n'est plus posée, et le filtre retrouve les deux fiches
    actions.repondre(c, points(c, "mariage")[0]["id"], "sans")
    assert not points(c, "mariage") and famille.sans_union_declaree(c) == {"AAAA-1111", "DDDD-4444"}
    famille.sans_union(c, "t-claire", "t-paul", False)
    # Date saisie sur une seule carte : carnet prévoit de remplir l'autre carte et Treemich
    _ecrire_champ(c, "AAAA-1111", mariage="12/06/2010")
    prevues = famille.examiner(c, d)["actions"]
    assert sorted((a["service"], a["sujet"], a["apres"]) for a in prevues) == \
        [("icloud", "mariage", "2010-06-12"), ("treemich", "mariage", "2010-06-12")]
    assert not points(c, "mariage")
    # Interrupteur éteint : rien ne part
    nuit.passer(c, "test")
    assert not tm.mariages and not c.fiche("DDDD-4444").get("mariage")
    # Allumé : l'autre carte et Treemich sont remplis, avec le libellé « Mariage »
    famille.regler(c, "famille", True)
    nuit.passer(c, "test")
    assert tm.mariages == {("t-claire", "t-paul"): "2010-06-12"}
    assert c.fiche("DDDD-4444")["mariage"] == "2010-06-12"
    assert "X-ABLabel:Mariage" in services["icloud"].texte("DDDD-4444") and "X-PERSO:garder" in services["icloud"].texte("DDDD-4444")
    assert {(x["service"], x["sujet"]) for x in famille.journal(c)} == {("icloud", "mariage"), ("treemich", "mariage")}
    # 2.9.2 : une seule entrée pour le couple, aux deux noms
    m = sorties.ha_anniversaires(c)["mariages"]
    assert len(m) == 1 and m[0]["couple"] and len(m[0]["noms"]) == 2 and m[0]["nom"] == " et ".join(m[0]["noms"])
    assert (m[0]["jour"], m[0]["mois"], m[0]["annee"]) == (12, 6, 2010)
    # Une date effacée d'un côté n'est jamais effacée de l'autre : elle est remise
    _ecrire_champ(c, "DDDD-4444", mariage="")
    d = liaisons.donnees(c, rafraichir=True)
    assert [(a["service"], a["uid"]) for a in famille.examiner(c, d)["actions"]] == [("icloud", "DDDD-4444")]
    # Deux dates différentes : un point, aucune écriture ; « Ignorer » ne repose pas la question
    _ecrire_champ(c, "DDDD-4444", mariage="13/06/2010")
    assert famille.examiner(c, d)["actions"] == []
    p = points(c, "mariage_different")
    assert len(p) == 1 and len(p[0]["donnees"]["valeurs"]) == 3
    actions.repondre(c, p[0]["id"], "ignorer")
    assert not points(c, "mariage_different")
    nuit.passer(c, "test")
    assert c.fiche("DDDD-4444")["mariage"] == "2010-06-13" and tm.mariages[("t-claire", "t-paul")] == "2010-06-12"
    # Une date change : la question revient ; la réponse écrit la date choisie partout
    _ecrire_champ(c, "DDDD-4444", mariage="14/06/2010")
    p = points(c, "mariage_different")
    actions.repondre(c, p[0]["id"], "ecrire", "12/06/2010")
    assert c.fiche("DDDD-4444")["mariage"] == c.fiche("AAAA-1111")["mariage"] == "2010-06-12"
    assert not points(c, "mariage_different")
    # Divorce lu dans Treemich : l'anniversaire de mariage n'est plus annoncé
    tm.divorces[("t-claire", "t-paul")] = "2020-01-01"
    liaisons.donnees(c, rafraichir=True)
    assert famille.divorces(c) == {"AAAA-1111", "DDDD-4444"} and sorties.ha_anniversaires(c)["mariages"] == []


def test_28_treemich_qui_ne_garde_pas_coupe_l_interrupteur(c, services):
    from app import famille
    d = _relier_le_couple(c)
    _ecrire_champ(c, "AAAA-1111", mariage="12/06/2010")
    _ecrire_champ(c, "DDDD-4444", mariage="12/06/2010")
    famille.regler(c, "famille", True)
    services["treemich"].oublie = True
    nuit.passer(c, "test")
    assert not famille.actif(c, "famille")
    assert any("coupé" in x["message"] for x in c.base.journal("automatique"))


def test_28_deces_croix_et_silence(c, services):
    from app import attentes, famille
    tm = services["treemich"]
    d = _relier_le_couple(c)
    attentes.regler(c, "Urgence", "treemich", True)
    attentes.regler(c, "Urgence", "courriel", True)
    # Date de décès saisie sur l'iPhone (libellé « Décès ») : la fiche est décédée dès la lecture
    ic = services["icloud"]
    ic.modifier_sur_iphone("DDDD-4444", ic.texte("DDDD-4444").replace(
        "UID:", "item9.X-ABDATE:2024-02-03\r\nitem9.X-ABLabel:Décès\r\nUID:"))
    with c.ecriture():
        icloud.relire(c)
    assert c.fiche("DDDD-4444")["deces"] == "2024-02-03" and "DDDD-4444" in attentes.decedes(c)
    assert completude.resume(c)["DDDD-4444"]["decede"] is True
    assert "Paul MARTIN" not in [a["nom"] for a in sorties.ha_anniversaires(c)["anniversaires"]]
    # Prévu vers Treemich ; écrit seulement interrupteur allumé, et une fiche en relecture n'est pas touchée
    assert [(a["service"], a["sujet"], a["apres"]) for a in famille.examiner(c, d)["actions"]
            if a["sujet"] == "deces"] == [("treemich", "deces", "2024-02-03")]
    famille.regler(c, "famille", True)
    nuit.passer(c, "test")
    assert tm.deces == {"t-paul": "2024-02-03"}
    # Dans l'autre sens : un décès de l'arbre rejoint la carte iCloud
    tm.deces["t-claire"] = "2025-05-06"
    nuit.passer(c, "test")
    assert c.fiche("AAAA-1111")["deces"] == "2025-05-06" and "X-ABLabel:Décès" in ic.texte("AAAA-1111")
    assert attentes.tout(c)["AAAA-1111"]["manques"] == []
    # Treemich muet : le dernier état connu est gardé
    tm.muet = True
    c.treemich().connecte = True
    liaisons.donnees(c, rafraichir=True)
    assert "AAAA-1111" in attentes.decedes(c)
    tm.muet = False
    # Case « décédé(e) » sans date, propre à carnet
    assert famille.marquer_decede(c, "BBBB-2222", True)["decede"] is True
    assert attentes.decedes(c)["BBBB-2222"] == ""
    assert famille.marquer_decede(c, "BBBB-2222", False)["decede"] is False


# ================================================================ 2.8 : Photos, logo déposé, import unique

def _png(cote=200, couleur=(200, 60, 40)):
    import io
    from PIL import Image
    s = io.BytesIO()
    Image.new("RGB", (cote, cote), couleur).save(s, "PNG")
    return s.getvalue()


def test_28_logo_depose_et_files_photos(c, services):
    import base64
    from app import galerie
    f = galerie.files(c)
    assert [x["uid"] for x in f["files"]["logos"]] == ["CCCC-3333"]            # société sans photo
    assert f["files"]["logos"][0]["domaine"] is False and "google.com/search?tbm=isch" in f["files"]["logos"][0]["google"]
    # Fichier déposé : il devient le candidat n° 0, rien n'est écrit tant qu'on ne l'a pas choisi
    avant = len(services["icloud"].ecritures)
    r = galerie.deposer_logo(c, "CCCC-3333", contenu=_png())
    assert r["n"] == 0 and r["largeur"] == 200 and len(services["icloud"].ecritures) == avant
    assert photos.apercu_logo(c, "CCCC-3333", 0)[:4] == b"\x89PNG"
    # Image glissée depuis une recherche d'images : souvent une adresse « data: »
    galerie.deposer_logo(c, "CCCC-3333", url="data:image/png;base64," + base64.b64encode(_png()).decode())
    # Refus : pas une image, trop petite, adresse du réseau local, autre protocole
    for mauvais in (dict(contenu=b"<html>pas une image</html>"), dict(contenu=_png(20)),
                    dict(url="data:text/html;base64,PGI+"), dict(url="ftp://exemple.fr/logo.png")):
        with pytest.raises(ErreurCarnet):
            galerie.deposer_logo(c, "CCCC-3333", **mauvais)
    for locale in ("http://127.0.0.1/logo.png", "http://192.168.1.10:8096/api/etat", "http://localhost/x.png"):
        with pytest.raises(ErreurCarnet):
            galerie.telecharger_image(locale)
    # Une redirection vers le réseau local est refusée elle aussi
    def repond(r):
        return httpx.Response(302, headers={"location": "http://192.168.1.1/secret.png"})
    def verifier(url):
        if "192.168" in url:
            raise ErreurCarnet("réseau local")
    with pytest.raises(ErreurCarnet):
        galerie.telecharger_image("https://exemple.fr/logo.png", transport=httpx.MockTransport(repond), verifier=verifier)
    # Lot : le logo coché est posé en photo, la fiche quitte la file
    galerie.deposer_logo(c, "CCCC-3333", contenu=_png())
    bilan = galerie.poser_logos(c, [{"uid": "CCCC-3333", "n": 0}])
    assert bilan["faits"] == 1 and c.fiches()["CCCC-3333"]["a_photo"]
    assert galerie.files(c)["files"]["logos"] == []


def test_28_lots_photos_refuses_en_lecture_seule(c, services):
    from app import galerie
    from app.garde import LectureSeule
    import dataclasses
    c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
    for lot in (lambda: galerie.poser_portraits(c, ["AAAA-1111"]), lambda: galerie.poser_logos(c, [{"uid": "CCCC-3333", "n": 0}]),
                lambda: galerie.preparer_affiches(c, ["AAAA-1111"])):
        with pytest.raises(LectureSeule):
            lot()


def test_28_passage_de_version_relit_les_cartes_en_base(c, services):
    """Une date « Mariage » posée sur l'iPhone avant la 2.8 est connue dès le démarrage, sans point
    « modifiée sur l'iPhone », et carnet ne la remplace donc jamais par une autre."""
    texte = services["icloud"].texte("DDDD-4444").replace("UID:", "item7.X-ABDATE:2009-09-19\r\nitem7.X-ABLabel:Mariage\r\nUID:")
    ancienne = {k: v for k, v in c.fiche("DDDD-4444").items() if k not in ("a_photo", "mariage", "fete", "deces", "service",
                                                                        "prononciation_prenom", "prononciation_nom")}
    c.base.executer("UPDATE fiches SET texte = ?, fiche = ? WHERE uid = 'DDDD-4444'", (texte, json.dumps(ancienne)))
    c.oublier()
    assert not c.fiche("DDDD-4444").get("mariage")
    avant = len(points(c))
    assert icloud.reanalyser(c) >= 1 and c.fiche("DDDD-4444")["mariage"] == "2009-09-19"
    assert len(points(c)) == avant and icloud.reanalyser(c) == 0            # une seule fois, rien de signalé


def test_28_supprimer_une_fiche_toujours_confirmee(c, services):
    ic = services["icloud"]
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    etag = actions._etag(c, "DDDD-4444")
    texte = ic.texte("DDDD-4444")
    # Sans confirmation, ou avec une version dépassée : rien n'est supprimé
    for confirmation, version in ((False, etag), (None, etag), ("oui", etag), (True, "ancien"), (True, None)):
        with pytest.raises(ErreurCarnet):
            actions.supprimer(c, "DDDD-4444", version, confirmation)
    assert ic.texte("DDDD-4444") == texte and "DDDD-4444" in c.fiches()
    # Confirmée : la carte quitte iCloud et carnet, ses liaisons sont oubliées
    res = actions.supprimer(c, "DDDD-4444", etag, True)
    assert res["nom"] == "Paul MARTIN" and ic.texte("DDDD-4444") is None and "DDDD-4444" not in c.fiches()
    assert not c.base.un("SELECT 1 FROM liaisons WHERE uid = 'DDDD-4444'")
    assert not services["treemich"].ecrits                                   # rien n'est supprimé dans Treemich
    # « Annuler » dans les 10 secondes : la carte revient à l'identique, avec sa liaison
    actions.annuler(c, res["jeton"])
    assert "X-PERSO:garder" in ic.texte("DDDD-4444") and c.fiche("DDDD-4444")["nom"] == "MARTIN"
    assert c.liaisons()["DDDD-4444"]["treemich"] == "t-paul"
    # En lecture seule, la suppression est refusée
    import dataclasses
    from app.garde import LectureSeule
    c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
    with pytest.raises(LectureSeule):
        actions.supprimer(c, "DDDD-4444", actions._etag(c, "DDDD-4444"), True)
    assert ic.texte("DDDD-4444")


def test_281_logo_par_societe_sans_toucher_aux_photos(c, services, tmp_path):
    """Un logo choisi une fois est posé sur toutes les fiches sans photo de la société, gardé pour
    les suivantes ; une fiche qui a déjà une photo la garde."""
    from app import galerie
    ic = services["icloud"]
    photo = re.search(r"PHOTO;[^\r\n]*(?:\r?\n [^\r\n]*)*", ic.texte("AAAA-1111")).group(0)
    for uid, nom, extra in (("S-1", "Alice Durand", ""), ("S-2", "Bob Petit", ""), ("S-3", "Chloé Roy", photo + "\r\n")):
        ic.cartes[f"{CARNET}{uid}.vcf"] = [ic._etag(), carte_simple(uid, nom, "ORG:Plomberie Garonne;\r\n" + extra)]
    with c.ecriture():
        icloud.relire(c)
    actions.repondre  # (les fiches nouvelles restent à traiter : sans effet ici)
    assert c.fiches()["S-3"]["a_photo"] and not c.fiches()["S-1"]["a_photo"]
    logos_ = galerie.files(c)["files"]["logos"]
    assert {x["uid"] for x in logos_} == {"CCCC-3333", "S-1", "S-2"} and len({x["cle"] for x in logos_}) == 1
    assert not any(x["connu"] for x in logos_)
    avant_s3 = ic.texte("S-3")
    galerie.deposer_logo(c, "S-1", contenu=_png())
    bilan = galerie.poser_logos(c, [{"uid": "S-1", "n": 0}])
    assert bilan["faits"] == 3 and all(c.fiches()[u]["a_photo"] for u in ("CCCC-3333", "S-1", "S-2"))
    assert ic.texte("S-3") == avant_s3                                         # la photo existante n'a pas bougé
    assert galerie.files(c)["files"]["logos"] == []
    # Une fiche de la même société arrive plus tard : le logo est connu, il se pose sans nouveau dépôt
    ic.cartes[f"{CARNET}S-4.vcf"] = [ic._etag(), carte_simple("S-4", "Dan Blanc", "ORG:plomberie garonne;\r\n")]
    with c.ecriture():
        icloud.relire(c)
    suite = galerie.files(c)["files"]["logos"]
    assert [(x["uid"], x["connu"]) for x in suite] == [("S-4", True)]
    assert galerie.logo_connu(c, suite[0]["cle"])
    assert galerie.poser_logos(c, [{"uid": "S-4", "n": 0}])["faits"] == 1 and c.fiches()["S-4"]["a_photo"]
    # Sans logo déposé ni gardé : refus dit, rien d'écrit
    ic.cartes[f"{CARNET}S-5.vcf"] = [ic._etag(), carte_simple("S-5", "Eve Noir", "ORG:Autre SARL;\r\n")]
    with c.ecriture():
        icloud.relire(c)
    r = galerie.poser_logos(c, [{"uid": "S-5", "n": 0}])
    assert r["faits"] == 0 and r["erreurs"] and not c.fiches()["S-5"]["a_photo"]


def test_282_societes_ecrites_de_plusieurs_facons(c, services):
    from app import societes
    assert len({societes.cle_large(x) for x in ("aquitaineenergie", "aquitaineEnergie", "aquitaineÉnergie", "AQUITAINEENERGIE", "Aquitaine Énergie",
                                                 "aquitaine-énergie SA", "Aquitaine Énergie S.A.", "AQUITAINE ENERGIE SAS")}) == 1
    assert societes.cle_large("Bio Rad") != societes.cle_large("aquitaineÉnergie") and societes.cle_large("SA") == "sa"
    ic = services["icloud"]
    ecritures = ["aquitaineenergie", "aquitaineÉnergie", "aquitaineÉnergie", "AQUITAINEENERGIE", "Aquitaine Énergie SA"]
    for i, soc in enumerate(ecritures):
        ic.cartes[f"{CARNET}B-{i}.vcf"] = [ic._etag(), carte_simple(f"B-{i}", f"Personne Numero{i}", f"ORG:{soc};Qualité\r\nX-PERSO:garder\r\n")]
    with c.ecriture():
        icloud.relire(c)
    p = points(c, "societe")
    assert len(p) == 1 and p[0]["nom"] == "aquitaineÉnergie" and p[0]["donnees"]["fiches"] == 5
    assert [(v["nom"], v["nombre"]) for v in p[0]["donnees"]["variantes"]][0] == ("aquitaineÉnergie", 2)
    assert p[0]["donnees"]["sur"] is False                       # « Aquitaine Énergie SA » diffère par plus que la casse
    # Rien n'est écrit tant qu'on n'a pas choisi ; une écriture d'une autre société est refusée
    with pytest.raises(ErreurCarnet):
        actions.repondre(c, p[0]["id"], "choisir", "Sanofi")
    avant = len(ic.ecritures)
    res = actions.repondre(c, p[0]["id"], "choisir", "aquitaineÉnergie")
    assert res["faits"] == 3 and res["restants"] == 0 and len(ic.ecritures) == avant + 3
    assert {c.fiche(f"B-{i}")["societe"] for i in range(5)} == {"aquitaineÉnergie"}
    # Le service et le reste de la carte n'ont pas bougé
    assert c.fiche("B-0")["service"] == "Qualité" and "X-PERSO:garder" in ic.texte("B-0")
    assert "ORG:aquitaineÉnergie;Qualité" in ic.texte("B-4")
    assert not points(c, "societe")
    # « Pas la même société » : plus proposé, tant que les écritures ne changent pas
    ic.cartes[f"{CARNET}B-9.vcf"] = [ic._etag(), carte_simple("B-9", "Autre Personne", "ORG:Aquitaineénergie;\r\n")]
    with c.ecriture():
        icloud.relire(c)
    p = points(c, "societe")
    assert p[0]["donnees"]["sur"] is True
    actions.repondre(c, p[0]["id"], "ignorer")
    assert not points(c, "societe") and c.fiche("B-9")["societe"] == "Aquitaineénergie"


def test_283_date_de_famille_accordee_tout_de_suite_et_raisons_dites(c, services):
    from app import famille
    tm = services["treemich"]
    # Fiche non reliée à l'arbre : rien ne peut partir, et carnet dit pourquoi
    d = liaisons.donnees(c, rafraichir=True)
    _ecrire_champ(c, "AAAA-1111", mariage="12/06/2010")
    assert any("n'est pas reliée" in x for x in famille.pourquoi_rien(c, d))
    assert "éteint" in famille.accorder_maintenant(c)["message"] and not tm.mariages     # interrupteur éteint
    famille.regler(c, "famille", True)
    assert famille.accorder_maintenant(c)["treemich"] == 0 and not tm.mariages
    # Reliée : la date part tout de suite, sans attendre la nuit
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")
    bilan = famille.accorder_maintenant(c)
    assert bilan["treemich"] == 1 and tm.mariages == {("t-claire", "t-paul"): "2010-06-12"}
    assert not famille.apercu(c)["famille"]["raisons"]
    # Une panne d'Immich ne rend pas Treemich muet
    d = liaisons.donnees(c, rafraichir=True)
    d["erreurs"].append("Immich injoignable")
    assert famille._treemich_parle(d)
    # Jamais écraser : Treemich a reçu entre-temps une autre date, carnet (qui a une vieille lecture) renonce
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    vieux = liaisons.donnees(c, rafraichir=True)
    for r in vieux["relations"]:
        r["mariage"] = ""                                        # ce que carnet croit savoir
    tm.mariages[("t-claire", "t-paul")] = "2011-01-01"           # ce que Treemich porte vraiment
    bilan = {"ecrites": 0, "reportees": 0, "details": [], "treemich": 0}
    with c.ecriture():
        famille.appliquer(c, vieux, bilan, 20, fetes_aussi=False)
    assert tm.mariages[("t-claire", "t-paul")] == "2011-01-01" and bilan["treemich"] == 0
    assert any("rien n'a été écrasé" in x for x in bilan["details"])
    # Lecture seule : dit en premier
    import dataclasses
    c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
    assert "lecture seule" in famille.pourquoi_rien(c, liaisons.donnees(c))[0]


def test_285_verification_de_l_accord_avec_treemich(c, services):
    from app import famille
    tm = services["treemich"]
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")     # née le 14/03/1985 des deux côtés
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")       # née le 09/01/1983 des deux côtés
    avant = (len(services["icloud"].ecritures), len(tm.ecrits))
    v = famille.verifier(c)
    assert v["treemich"] and v["personnes"] == 2 and v["couples"] == 1
    par = {l["sujet"]: l for l in v["bilan"]}
    assert (par["naissance"]["identiques"], par["naissance"]["ecarts"]) == (2, 0)
    assert par["deces"]["vides"] == 2 and par["mariage"]["vides"] == 1 and v["ecarts"] == []
    # Mariage sur une seule fiche, décès dans l'arbre seulement, naissance différente
    _ecrire_champ(c, "AAAA-1111", mariage="12/06/2010")
    tm.deces["t-paul"] = "2024-02-03"
    _ecrire_champ(c, "DDDD-4444", anniversaire="10/01/1983")
    ecritures = (len(services["icloud"].ecritures), len(tm.ecrits))
    v = famille.verifier(c)
    e = {(x["sujet"], x["etat"]): x for x in v["ecarts"]}
    assert set(e) == {("naissance", "different"), ("mariage", "carnet_seul"), ("deces", "treemich_seul")}
    assert "À traiter" in e[("naissance", "different")]["suite"]
    assert "éteint" in e[("mariage", "carnet_seul")]["suite"] and e[("mariage", "carnet_seul")]["carnet"] == "12/06/2010"
    assert e[("deces", "treemich_seul")]["treemich"] == "03/02/2024"
    # La vérification n'écrit rien, nulle part
    assert (len(services["icloud"].ecritures), len(tm.ecrits)) == ecritures
    # Interrupteur allumé : la suite annonce l'écriture ; après l'accord, plus d'écart sur mariage et décès
    famille.regler(c, "famille", True)
    assert "Sera écrit dans Treemich" in {(x["sujet"]): x["suite"] for x in famille.verifier(c)["ecarts"]}["mariage"]
    famille.accorder_maintenant(c)
    v = famille.verifier(c)
    assert {x["sujet"] for x in v["ecarts"]} == {"naissance"}
    # Date incomplète d'un côté : signalée, sans rien promettre
    assert famille._comparer("--03-14", "1985-03-14") == "incomplet" and famille._comparer("1985-03-14", "1985") == "incomplet"
    assert famille._comparer("1985-03-14", "1986") == "different"
    # Treemich muet : dit, sans faux « tout est accordé »
    tm.muet = True
    v = famille.verifier(c)
    assert v["treemich"] is False and v["raison"]


# ================================================================ 2.9 : groupes

def test_29_groupes_creer_renommer_supprimer_et_lots(c, services):
    from app import attentes, groupes
    ic = services["icloud"]
    noms = {g["nom"]: g for g in groupes.liste(c)}
    assert noms["Urgence"]["nombre"] == 1 and noms["Urgence"]["integre"] and noms["Urgence"]["dans_icloud"]
    # Créer : une carte de groupe vide dans iCloud ; pas deux groupes du même nom
    groupes.creer(c, "  Club  de lecture ")
    assert any("FN:Club de lecture" in t for _, t in [(k, v[1]) for k, v in ic.cartes.items()])
    with pytest.raises(ErreurCarnet):
        groupes.creer(c, "club de LECTURE")
    # Ajouter par lot, puis retirer
    r = groupes.changer_membres(c, "Club de lecture", ["AAAA-1111", "BBBB-2222"], "ajouter")
    assert r["faits"] == 2 and [m["uid"] for m in groupes.membres(c, "Club de lecture")] == ["AAAA-1111", "BBBB-2222"]
    assert groupes.changer_membres(c, "Club de lecture", ["BBBB-2222"], "retirer")["faits"] == 1
    carte = next(v[1] for v in ic.cartes.values() if "FN:Club de lecture" in v[1])
    assert "urn:uuid:AAAA-1111" in carte and "BBBB-2222" not in carte
    # Renommer : la carte de groupe, les fiches et les attentes suivent
    attentes.regler(c, "Club de lecture", "courriel", True)
    r = groupes.renommer(c, "Club de lecture", "Lecteurs")
    assert r["fiches"] == 1 and "Lecteurs" in c.fiche("AAAA-1111")["groupes"]
    assert attentes.par_groupe(c).get("Lecteurs") == {"courriel"} and "Club de lecture" not in attentes.par_groupe(c)
    assert any("FN:Lecteurs" in v[1] and "urn:uuid:AAAA-1111" in v[1] for v in ic.cartes.values())
    # Les groupes d'origine ne se renomment pas et ne se suppriment pas
    for interdit in (lambda: groupes.renommer(c, "Urgence", "Secours"), lambda: groupes.supprimer(c, "Urgence", True)):
        with pytest.raises(ErreurCarnet):
            interdit()
    # Supprimer : toujours confirmé ; aucune fiche n'est supprimée ; « Annuler » le remet avec ses membres
    with pytest.raises(ErreurCarnet):
        groupes.supprimer(c, "Lecteurs", False)
    nb = len(c.fiches())
    res = groupes.supprimer(c, "Lecteurs", True)
    assert len(c.fiches()) == nb and "Lecteurs" not in c.fiche("AAAA-1111")["groupes"]
    assert not any("FN:Lecteurs" in v[1] for v in ic.cartes.values()) and ic.texte("AAAA-1111")
    actions.annuler(c, res["jeton"])
    assert "Lecteurs" in c.fiche("AAAA-1111")["groupes"] and attentes.par_groupe(c).get("Lecteurs") == {"courriel"}
    assert any("FN:Lecteurs" in v[1] for v in ic.cartes.values())
    # Une relecture d'iCloud retrouve le même état
    with c.ecriture():
        icloud.relire(c)
    assert "Lecteurs" in c.fiche("AAAA-1111")["groupes"]


# ================================================================ 2.9 : tuiles et Connexion

def test_29_tuiles_d_a_traiter(c, services):
    from app import attentes
    liaisons.donnees(c, rafraichir=True)
    t = {x["cle"]: x for x in traiter.tuiles(c)}
    assert t["sans_groupe"]["nombre"] >= 2 and t["sans_groupe"]["compte"] is True
    assert t["incomplet"]["compte"] is False
    # « Pas de groupe » compte dans le chiffre de l'onglet ; « Contact incomplet » non
    attentes.regler(c, "Urgence", "courriel", True)
    attentes.regler(c, "Urgence", "treemich", True)
    compte = traiter.compte(c)
    assert compte["total"] == compte["points"] + compte["sans_groupe"] and compte["sans_groupe"] == t["sans_groupe"]["nombre"]
    assert {x["cle"]: x for x in traiter.tuiles(c)}["incomplet"]["nombre"] == 1
    # Chaque point a sa tuile ; un nom ou une date à trancher va au service concerné
    assert all(p["tuile"] in dict((k, 1) for k, _, _ in traiter.TUILES) for p in traiter.liste(c))
    assert traiter.tuile_de({"motif": "nom", "donnees": {"service": "treemich"}}) == "treemich"
    assert traiter.tuile_de({"motif": "date", "donnees": {"valeurs": {"carnet": "", "immich": "1990-01-01"}}}) == "immich"
    assert traiter.tuile_de({"motif": "mariage_different", "donnees": {}}) == "treemich"


def test_29_connexion_verifier_n_ecrit_rien_synchroniser_ecrit_le_sur(c, services):
    from app import connexion, famille
    from app.main import sante
    from app import reseaux
    tm, im = services["treemich"], services["immich"]
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")
    liaisons.lier(c, "AAAA-1111", "immich", "im-claire")
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    _ecrire_champ(c, "AAAA-1111", mariage="12/06/2010")
    etat = {s["cle"]: s for s in connexion.etat(c, sante(c), reseaux.bilan(c))}
    assert list(etat) == list(connexion.SERVICES) and etat["treemich"]["nuit"]["actif"] is False
    assert etat["immich"]["nuit"]["actif"] is True and etat["sauvegardes"]["nuit"] is None
    # Vérifier : un rapport par service, aucune écriture
    avant = (len(services["icloud"].ecritures), len(tm.ecrits), len(im.ecrits))
    r = connexion.verifier(c, "treemich")
    assert r["ok"] and [l["libelle"] for l in r["lignes"]] == ["Nom", "Naissance", "Mariage", "Décès", "Liens familiaux"]
    assert any(e["libelle"] == "Mariage" and e["carnet"] == "12/06/2010" for e in r["ecarts"])
    # 2.9.1 : chaque couple avec la date des deux côtés, et où la trouver dans Treemich
    assert [(x["carnet"], x["treemich"], x["etat"]) for x in r["couples"]] == [("12/06/2010", "", "Dans carnet seulement")]
    assert any("Marriage anniversary" in n for n in r["notes"])
    r = connexion.verifier(c, "immich")
    assert r["ok"] and [l["libelle"] for l in r["lignes"]] == ["Nom", "Naissance", "Photo"]
    assert connexion.verifier(c, "icloud")["ok"]
    assert (len(services["icloud"].ecritures), len(tm.ecrits), len(im.ecrits)) == avant
    # Synchroniser Treemich : la date de mariage part, même interrupteur de nuit éteint
    b = connexion.synchroniser(c, "treemich")
    assert tm.mariages == {("t-claire", "t-paul"): "2010-06-12"} and "Treemich" in b["message"]
    assert c.fiche("DDDD-4444")["mariage"] == "2010-06-12"
    r = connexion.verifier(c, "treemich")
    assert not any(e["libelle"] == "Mariage" for e in r["ecarts"])
    assert [(x["carnet"], x["treemich"], x["etat"]) for x in r["couples"]] == [("12/06/2010", "12/06/2010", "Identiques")]
    # Interrupteur de nuit par service ; Immich éteint : la nuit ne lie plus rien
    connexion.regler_nuit(c, "immich", False)
    assert not connexion.nuit_active(c, "immich")
    connexion.regler_nuit(c, "treemich", True)
    assert famille.actif(c, "famille")
    with pytest.raises(ErreurCarnet):
        connexion.regler_nuit(c, "sauvegardes", True)
    b = nuit.passer(c, "test")
    assert any("Immich : synchronisation de nuit éteinte" in x for x in b["details"])
    # Lecture seule : synchroniser est refusé
    import dataclasses
    from app.garde import LectureSeule
    c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
    for s in ("icloud", "immich", "treemich"):
        with pytest.raises(LectureSeule):
            connexion.synchroniser(c, s)


def test_29_routes_par_l_api(c):
    """Les routes de la 2.9 répondent par l'API (une route nommée comme un module le masquerait)."""
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        assert client.get("/api/connexion").status_code == 401
        assert client.post("/api/connexion", json={"mot_de_passe": "secret"}).status_code == 200
        cx = client.get("/api/connexion").json()
        assert {"icloud", "immich", "treemich", "ha", "kit"} <= {s["cle"] for s in cx["services"]}
        assert client.post("/api/connexion/immich/verifier").status_code == 200
        assert client.post("/api/connexion/immich/nuit", json={"actif": False}).status_code == 200
        assert not next(s for s in client.get("/api/connexion").json()["services"] if s["cle"] == "immich")["nuit"]["actif"]
        tuiles = client.get("/api/a-traiter-tuiles").json()
        assert [t["cle"] for t in tuiles][0] == "icloud" and not next(t for t in tuiles if t["cle"] == "incomplet")["compte"]
        assert client.get("/api/groupes-detail").status_code == 200
        assert client.post("/api/groupes/Amis/supprimer", json={}).status_code == 400      # confirmation exigée
    main.ETAT.clear()


def test_210_propositions_de_photo_et_d_affiche(c, services):
    """Fenêtre ouverte en touchant la photo : visages d'Immich pour une personne reliée, logo et
    couleurs de la société sinon ; l'affiche du logo porte la couleur choisie."""
    import io
    from PIL import Image
    from app import galerie, logos
    # Personne reliée à Immich : ses visages, en photo et en affiche
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    p = photos.propositions(c, "DDDD-4444")
    assert p["mode"] == "immich" and [x["cle"] for x in p["photos"]] == ["p1"] and len(p["affiches"]) <= 5
    assert Image.open(io.BytesIO(photos.apercu_proposition(c, "DDDD-4444", "photo", "p1"))).size[0] > 0
    # Contact de société, non relié : rien tant qu'il n'y a pas de logo, puis logo et 5 couleurs
    p = photos.propositions(c, "CCCC-3333")
    assert p["mode"] == "logo" and p["photos"] == [] and p["affiches"] == []
    logo = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    for x in range(60, 240):
        for y in range(60, 240):
            logo.putpixel((x, y), (20, 90, 170, 255))
    tampon = io.BytesIO()
    logo.save(tampon, "PNG")
    galerie.deposer_logo(c, "CCCC-3333", contenu=tampon.getvalue())
    p = photos.propositions(c, "CCCC-3333")
    assert [x["origine"] for x in p["photos"]] == ["déposé"] and len(p["affiches"]) == 5
    assert len({x["couleur"] for x in p["affiches"]}) == 5
    teintes = logos.couleurs(tampon.getvalue())
    assert teintes[0][2] > teintes[0][0] + 60                                   # la couleur de la société : le bleu du logo
    apercu = Image.open(io.BytesIO(photos.apercu_proposition(c, "CCCC-3333", "affiche", "0")))
    assert apercu.size == (354, 768) and apercu.getpixel((10, 700))[2] > apercu.getpixel((10, 700))[0] + 60
    assert Image.open(io.BytesIO(photos.apercu_proposition(c, "CCCC-3333", "photo", "0"))).size == (320, 320)
    # Affiche préparée depuis le logo, sur la couleur n° 3 (blanc cassé) ; le logo devient celui de la société
    im = services["immich"]
    avant = len(im.envoyees) if hasattr(im, "envoyees") else None
    a = photos.preparer_affiche(c, "CCCC-3333", couleur=3)
    assert a["immich"] and photos.affiches(c)[-1]["source"] == "logo"
    assert galerie.logo_connu(c, galerie.cle_societe(c.fiche("CCCC-3333"))) == tampon.getvalue()
    # La file des affiches compte les contacts de société qui ont un logo gardé (2.11 : file « affiches »)
    c.base.executer("DELETE FROM affiches WHERE uid = ?", ("CCCC-3333",))
    assert any(x["uid"] == "CCCC-3333" and x["mode"] == "logo" and x["affiche"] is None
               for x in galerie.files(c)["files"]["affiches"])
    assert galerie.preparer_affiches(c, ["CCCC-3333"])["faits"] == 1


def test_211_le_choix_de_carnet_prefere_la_personne_seule_et_centree():
    """Visage entier (déjà exigé), grand, personne seule si possible, plutôt au centre."""
    centre, coin = [0.4, 0.35, 0.6, 0.55], [0.05, 0.05, 0.25, 0.25]
    seule = {"asset": "a", "boite": centre, "taille": 400, "visages": 1, "ratio": 0.75}
    groupe = {"asset": "b", "boite": centre, "taille": 500, "visages": 4, "ratio": 0.75}
    excentree = {"asset": "c", "boite": coin, "taille": 400, "visages": 1, "ratio": 0.75}
    ancienne = {"asset": "d", "boite": centre, "taille": 400, "ratio": 0.75}            # trouvée avant la 2.11
    notes = {x["asset"]: photos.note_portrait(x) for x in (seule, groupe, excentree, ancienne)}
    assert notes["a"] > notes["b"] and notes["a"] > notes["c"] and notes["a"] > notes["d"] > 0
    assert photos.a_jour([seule, groupe]) and not photos.a_jour([seule, ancienne])


def test_211_propositions_pour_tous_et_pose_des_choix(c, services):
    """Portraits et Affiches portent sur tous les contacts reliés, même ceux qui ont déjà une photo ;
    rien n'est posé sans choix ; la photo posée devient le visage de la personne dans Immich."""
    from app import galerie
    im = services["immich"]
    im.photos["im-paul"] = ["p1", "p2"]
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    ligne = next(x for x in galerie.files(c)["files"]["portraits"] if x["uid"] == "DDDD-4444")
    assert ligne["mode"] == "immich" and ligne["cherche"] is False                     # pas encore relu dans Immich
    avant = len(im.ecrits)
    r = galerie.chercher_propositions(c, ["DDDD-4444", "CCCC-3333"])                   # la seconde n'est pas reliée
    assert r["faits"] == 1 and len(im.ecrits) == avant                                 # chercher n'écrit rien
    f = galerie.files(c)
    ligne = next(x for x in f["files"]["portraits"] if x["uid"] == "DDDD-4444")
    assert ligne["cherche"] is True and not ligne["aucune"]
    assert f["nombres"]["portraits"] == sum(1 for x in f["files"]["portraits"] if not x["a_photo"])
    assert f["totaux"]["portraits"] == len(f["files"]["portraits"])
    p = photos.propositions(c, "DDDD-4444")
    assert p["a_jour"] and [x["cle"] for x in p["photos"]] == ["p1", "p2"] and p["photos"][0]["seul"]
    # On choisit la seconde proposition, pas celle de carnet
    r = galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": "p2"}])
    assert r["faits"] == 1 and not r["erreurs"]
    assert ("PUT", "/api/people/im-paul", {"featureFaceAssetId": "p2"}) in im.ecrits   # Immich suit
    assert c.fiche("DDDD-4444").get("a_photo")
    ligne = next(x for x in galerie.files(c)["files"]["portraits"] if x["uid"] == "DDDD-4444")
    assert ligne["a_photo"] is True                                                    # toujours dans la liste, pour en changer
    # Une proposition qui n'existe pas est refusée, sans rien écrire
    avant = len(im.ecrits)
    r = galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": "inconnue"}])
    assert r["faits"] == 0 and r["erreurs"] and len(im.ecrits) == avant
    # Affiche : la photo choisie
    r = galerie.preparer_choix(c, [{"uid": "DDDD-4444", "cle": "p1"}])
    assert r["faits"] == 1 and next(a for a in photos.affiches(c) if a["uid"] == "DDDD-4444")["source"] == "p1"
    ligne = next(x for x in galerie.files(c)["files"]["affiches"] if x["uid"] == "DDDD-4444")
    assert ligne["affiche"] == "prête"


def test_211_immich_qui_refuse_n_annule_pas_la_photo(c, services, monkeypatch):
    from app import galerie, liens
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    galerie.chercher_propositions(c, ["DDDD-4444"])

    def refus(self, pid, asset):
        raise liens.ErreurLien("Immich a refusé la photo de la personne (403).")
    monkeypatch.setattr(liens.Immich, "definir_couverture", refus)
    r = galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": "p1"}])
    assert r["faits"] == 1 and c.fiche("DDDD-4444").get("a_photo")                     # la fiche est écrite
    assert any("Immich" in e for e in r["erreurs"])                                    # et le refus est dit


def test_211_lecture_seule_et_routes(c, services):
    import dataclasses
    from fastapi.testclient import TestClient
    from app import galerie, main
    from app.garde import LectureSeule
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    galerie.chercher_propositions(c, ["DDDD-4444"])
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        for chemin in ("/api/photos/propositions", "/api/photos/portraits/choix", "/api/photos/affiches/choix"):
            assert client.post(chemin, json={}).status_code == 401, chemin
        assert client.post("/api/connexion", json={"mot_de_passe": "secret"}).status_code == 200
        f = client.get("/api/photos").json()
        assert {"portraits", "affiches", "logos", "a_poser"} == set(f["files"]) == set(f["nombres"])
        assert client.get("/api/contacts/DDDD-4444/propositions/photo/p1").status_code == 200
        arbre = client.get("/api/logo-reseau/treemich")                                 # 2.11.3 : un arbre, plus « Tr »
        assert arbre.status_code == 200 and arbre.headers["content-type"].startswith("image/svg") and b"<svg" in arbre.content
        c.cfg = dataclasses.replace(c.cfg, lecture_seule=True)
        avant = len(services["immich"].ecrits)
        for chemin in ("/api/photos/portraits/choix", "/api/photos/affiches/choix"):
            assert client.post(chemin, json={"choix": [{"uid": "DDDD-4444", "cle": "p1"}]}).status_code == 400, chemin
    with pytest.raises(LectureSeule):
        galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": "p1"}])
    with pytest.raises(LectureSeule):
        galerie.preparer_choix(c, [{"uid": "DDDD-4444", "cle": "p1"}])
    assert photos.vignette_immich(c, "DDDD-4444", "p1") != "ok"                        # refusé au plus près d'Immich
    assert len(services["immich"].ecrits) == avant and not c.fiche("DDDD-4444").get("a_photo")
    main.ETAT.clear()


def test_212_relancer_la_recherche_pour_tous(c, services):
    from app import galerie
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    avant_ecrits, avant_lus = len(services["immich"].ecrits), None
    r = galerie.chercher_toutes(c)
    assert r["faits"] >= 1 and r["restants"] == 0 and not r["erreurs"]
    assert photos.candidats(c, "DDDD-4444")                                            # les propositions sont là
    assert len(services["immich"].ecrits) == avant_ecrits                              # rien n'est écrit dans Immich
    assert not c.fiche("DDDD-4444").get("a_photo")                                     # ni posé dans iCloud
    # Le choix fait replie la ligne dans Photos ; une nouvelle recherche la remontre
    ligne = lambda: next(x for x in galerie.files(c)["files"]["portraits"] if x["uid"] == "DDDD-4444")
    assert not ligne()["choisi"]
    galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": photos.candidats(c, "DDDD-4444")[0]["asset"]}])
    assert ligne()["choisi"] and ligne()["a_photo"]
    galerie.chercher_propositions(c, ["DDDD-4444"])
    assert not ligne()["choisi"]
    galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": photos.candidats(c, "DDDD-4444")[0]["asset"]}])
    galerie.chercher_toutes(c)
    assert not ligne()["choisi"] and ligne()["a_photo"]                                # la photo posée, elle, reste


def test_2111_treemich_reprend_le_visage_apres_immich(c, services, monkeypatch):
    """La photo posée change le visage dans Immich, puis Treemich le reprend. Si Immich refuse,
    Treemich n'est pas appelé (il reprendrait l'ancien visage)."""
    from app import galerie, liens
    tm = services["treemich"]
    pid = tm.personnes[0]["id"] if hasattr(tm, "personnes") and tm.personnes else "tm-1"
    liaisons.lier(c, "DDDD-4444", "immich", "im-paul")
    liaisons.lier(c, "DDDD-4444", "treemich", pid)
    galerie.chercher_propositions(c, ["DDDD-4444"])
    r = galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": "p1"}])
    assert r["faits"] == 1 and not r["erreurs"]
    assert (f"/people/{pid}/thumbnail/import/immich", None) in tm.ecrits
    # Depuis la fiche : même suite
    tm.ecrits.clear()
    res = photos.poser(c, "DDDD-4444", "p1")
    assert res["immich"] == "ok" and res["treemich"] == "ok" and len(tm.ecrits) == 1
    # Immich refuse : Treemich n'est pas sollicité
    tm.ecrits.clear()

    def refus(self, pid_, asset):
        raise liens.ErreurLien("Immich a refusé la photo de la personne (403).")
    monkeypatch.setattr(liens.Immich, "definir_couverture", refus)
    galerie.poser_choix(c, [{"uid": "DDDD-4444", "cle": "p1"}])
    assert tm.ecrits == []


def test_apercu_voit_un_numero_et_un_courriel_changes(c, services):
    import copy
    for uid in ("AAAA-1111", "DDDD-4444"):
        f = copy.deepcopy(c.fiche(uid))
        if f["telephones"]:
            f["telephones"][0] = {"valeur": "06 99 88 77 66", "type": "mobile"}
            assert "telephones" in [d["champ"] for d in actions.apercu(c, uid, f)["champs"]], uid
        f = copy.deepcopy(c.fiche(uid))
        f["courriels"] = (f["courriels"] or []) + [{"valeur": "nouvelle@exemple.fr", "type": "travail"}]
        assert "courriels" in [d["champ"] for d in actions.apercu(c, uid, f)["champs"]], uid


def test_apercu_explique_un_courriel_ecarte(c, services):
    import copy
    f = copy.deepcopy(c.fiche("DDDD-4444"))
    f["courriels"] = (f["courriels"] or []) + [{"valeur": "pas-une-adresse", "type": "travail"}]
    ap = actions.apercu(c, "DDDD-4444", f)
    assert ap["champs"] == [] and any("pas-une-adresse" in n for n in ap["notes"]) and any("revient au même" in n for n in ap["notes"])


def test_type_de_telephone_choisi_a_la_main_l_emporte_sur_le_groupe(c, services):
    """2.17.5 : dans un groupe « travail », un portable passé à la main en « mobile » le reste (la règle du groupe
    le remettait en « travail » sans un mot : « Aucun changement »)."""
    import copy
    from app import normalisation
    f = copy.deepcopy(c.fiche("DDDD-4444"))
    f["groupes"] = ["Collègues"]
    f["telephones"] = [{"valeur": "+33 6 12 34 56 78", "type": "mobile"}]
    actions.valider(c, "DDDD-4444", f)
    assert [t["type"] for t in c.fiche("DDDD-4444")["telephones"]] == ["travail"]           # la règle s'applique
    f = copy.deepcopy(c.fiche("DDDD-4444"))
    f["telephones"][0]["type"] = "mobile"                                                   # choix à la main
    ap = actions.apercu(c, "DDDD-4444", f)
    assert [d["champ"] for d in ap["champs"]] == ["telephones"]
    actions.valider(c, "DDDD-4444", ap["fiche"])
    assert [t["type"] for t in c.fiche("DDDD-4444")["telephones"]] == ["mobile"]
    f = copy.deepcopy(c.fiche("DDDD-4444"))                                                  # plus tard, une autre modification
    f["societe"] = "Ailleurs"
    actions.valider(c, "DDDD-4444", actions.apercu(c, "DDDD-4444", f)["fiche"])
    assert [t["type"] for t in c.fiche("DDDD-4444")["telephones"]] == ["mobile"]           # le choix tient
    assert normalisation.regle_proches({"groupes": ["Collègues"], "telephones": [{"valeur": "+33612345678", "type": "mobile"}]})["telephones"][0]["type"] == "travail"


def test_plusieurs_portables_pro_ou_perso(c, services):
    """2.18 : deux portables sans « travail » et « mobile » parmi eux → à traiter ; le choix est écrit et tient."""
    import copy
    from app import traiter
    f = copy.deepcopy(c.fiche("DDDD-4444"))
    f["groupes"] = ["Famille"]
    f["telephones"] = [{"valeur": "+33 6 12 34 56 78", "type": "mobile"}, {"valeur": "+33 6 98 76 54 32", "type": "mobile"}]
    actions.valider(c, "DDDD-4444", f)
    c.oublier()
    p = next(x for x in traiter.liste(c) if x["motif"] == "portables" and x["uid"] == "DDDD-4444")
    assert p["tuile"] == "forme" and len(p["donnees"]["numeros"]) == 2
    a, b = (n["valeur"] for n in p["donnees"]["numeros"])
    actions.repondre(c, p["id"], "choisir", {a: "perso", b: "pro"})
    types = {t["valeur"]: t["type"] for t in c.fiche("DDDD-4444")["telephones"]}
    assert types == {a: "mobile", b: "travail"}
    c.oublier()
    assert not any(x["motif"] == "portables" and x["uid"] == "DDDD-4444" for x in traiter.liste(c))


def test_2_19_noms_associes_relies_a_leur_fiche(c):
    """Un conjoint, un parent, un frère… porté par une seule fiche devient un lien vers elle ; sinon il reste du texte."""
    from app import main
    fiches = dict(c.fiches())
    moi = dict(fiches["AAAA-1111"])
    moi["noms_associes"] = [{"valeur": "paul martin", "type": "frère"},        # casse et accents ignorés
                            {"valeur": "Quelqu'un d'inconnu", "type": "ami"},
                            {"valeur": moi.get("prenom", "") + " " + moi.get("nom", ""), "type": "autre"}]   # soi-même : jamais
    fiches["AAAA-1111"] = moi
    c.fiches = lambda: fiches
    assert main._associes(c, "AAAA-1111", moi) == ["DDDD-4444", None, None]
    fiches["EEEE-5555"] = {**fiches["DDDD-4444"]}                             # deux Paul MARTIN : pas de lien deviné
    assert main._associes(c, "AAAA-1111", moi)[0] is None


def test_221_millesime_sans_anniversaire(tmp_path, services):
    """2.21 : carnet lit l'état de Millésime (jeton), montre le service dans Connexion et la tuile
    « Sans anniversaire » (hors compteur), avec la fiche reliée par l'identifiant Immich."""
    import httpx
    from app import connexion, millesime
    vus = []

    def faux_millesime(req: httpx.Request):
        vus.append(req.headers.get("authorization"))
        if req.headers.get("authorization") != "Bearer jeton-mil":
            return httpx.Response(401)
        return httpx.Response(200, json={
            "a_analyser": 30, "a_dater": 12, "a_trancher": 1, "a_nommer": 4, "validees": 50,
            "pc_connecte": False, "message": "Millésime : 30 visage(s) à analyser — allume le PC et ouvre Docker Desktop",
            "sans_naissance": [{"person_id": "p-relie", "nom": "Lucie Marchand", "scans": 9},
                               {"person_id": "p-inconnu", "nom": "Inconnu Dupuis", "scans": 2}]})
    transports = {k: v.transport() for k, v in services.items()}
    transports["millesime"] = httpx.MockTransport(faux_millesime)
    cn = Carnet(_config(tmp_path, millesime_url="http://millesime:8098", millesime_jeton="jeton-mil"), transports)
    with cn.ecriture():
        icloud.relire(cn, "test")
    uid = next(iter(cn.fiches()))
    cn.base.executer("INSERT INTO liaisons (uid, service, ext_id, statut, le) VALUES (?, 'immich', 'p-relie', 'confirmee', '2026-11-15')", (uid,))
    cn.oublier("liaisons")

    sa = millesime.sans_anniversaire(cn)
    assert [p["person_id"] for p in sa] == ["p-relie", "p-inconnu"]
    assert sa[0]["uid"] == uid and sa[0]["fiche"] and sa[1]["uid"] is None
    t = {x["cle"]: x for x in traiter.tuiles(cn)}
    assert t["sans_anniversaire"]["nombre"] == 2 and t["sans_anniversaire"]["compte"] is False
    ligne = next(s for s in connexion.etat(cn, {}, {}) if s["cle"] == "millesime")
    assert ligne["resume"] == "30 visage(s) à analyser sur le PC" and ligne["millesime"]["a_dater"] == 12
    assert ligne["nuit"] is None and not ligne["synchronisable"]
    millesime.sans_anniversaire(cn)
    assert len(vus) == 1                      # gardé 10 minutes : une seule lecture

    # mauvais jeton : rien dans la tuile, erreur claire
    (tmp_path / "b").mkdir(); (tmp_path / "c").mkdir()
    cn2 = Carnet(_config(tmp_path / "b", millesime_jeton="faux"), transports)
    assert millesime.sans_anniversaire(cn2) == [] and "refuse le jeton" in millesime.lire(cn2)["erreur"]
    # pas de jeton : rien n'est lu
    cn3 = Carnet(_config(tmp_path / "c"), transports)
    n = len(vus)
    assert millesime.sans_anniversaire(cn3) == [] and len(vus) == n


# ================================================================ 2.22 : genre, « frère ou sœur »

def test_222_fratrie_sans_genre_connu_donne_frere_ou_soeur():
    """Avant la 2.22, une sœur dont l'arbre ne connaît pas le genre était notée « frère »."""
    from app.liens import relations_de
    rel = [{"de": "a", "vers": "b", "type": "SIBLING_OF"}, {"de": "c", "vers": "a", "type": "PARENT_OF"}]
    assert relations_de("a", rel, {}) == [("b", "frère ou sœur"), ("c", "parent")]
    assert relations_de("a", rel, {"b": "UNKNOWN", "c": "UNKNOWN"}) == [("b", "frère ou sœur"), ("c", "parent")]
    assert relations_de("a", rel, {"b": "FEMALE", "c": "MALE"}) == [("b", "sœur"), ("c", "père")]
    assert relations_de("a", rel, {"b": "homme", "c": "femme"}) == [("b", "frère"), ("c", "mère")]     # mots de carnet
    assert relations_de("a", rel, {"b": "autre", "c": "autre"}) == [("b", "frère ou sœur"), ("c", "parent")]


def test_222_genre_lu_dans_treemich_et_lien_propose(c, services):
    """Le genre des personnes reliées vient de l'arbre ; une fratrie y devient sœur, frère, ou « frère ou sœur »."""
    from app import genres
    services["treemich"].type_lien = "SIBLING_OF"
    services["treemich"].genres["t-claire"] = "UNKNOWN"
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")
    liaisons.donnees(c, rafraichir=True)
    assert genres.tous(c) == {"DDDD-4444": {"genre": "homme", "origine": "treemich"}}
    rel = {p["uid"]: p["donnees"]["ajouts"] for p in points(c, "relations")}
    assert rel["DDDD-4444"] == [{"valeur": "Claire MARTIN", "type": "frère ou sœur"}]      # genre inconnu : neutre
    assert "AAAA-1111" not in rel                       # la carte de Claire porte déjà « Paul MARTIN »
    # Le genre choisi dans carnet passe avant : la proposition devient « sœur »
    genres.definir(c, "AAAA-1111", "femme")
    rel = {p["uid"]: p["donnees"]["ajouts"] for p in points(c, "relations")}
    assert rel["DDDD-4444"] == [{"valeur": "Claire MARTIN", "type": "sœur"}]


def test_222_genre_choisi_dans_carnet_ecrit_dans_treemich_seulement_s_il_y_manque(c, services):
    from app import genres
    tm = services["treemich"]
    tm.genres["t-paul"] = "UNKNOWN"
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")
    liaisons.donnees(c, rafraichir=True)
    assert genres.de(c, "DDDD-4444") == "" and genres.de(c, "AAAA-1111") == "femme"
    # Inconnu dans l'arbre : écrit, puis relu
    r = genres.definir(c, "DDDD-4444", "homme")
    assert ("/people/t-paul", {"gender": "MALE"}) in tm.ecrits and "Écrit aussi dans Treemich" in r["message"]
    assert r["genre"] == {"valeur": "homme", "origine": "main", "treemich": "", "choix": genres.GENRES}
    # Déjà connu dans l'arbre, et différent : rien n'est écrasé, carnet garde son choix et le dit
    n = len(tm.ecrits)
    r = genres.definir(c, "AAAA-1111", "homme")
    assert len(tm.ecrits) == n and "rien n'y a été écrasé" in r["message"]
    liaisons.donnees(c, rafraichir=True)
    assert genres.tous(c)["AAAA-1111"] == {"genre": "homme", "origine": "main"}       # une relecture ne l'écrase pas
    assert genres.fiche(c, "AAAA-1111")["treemich"] == "femme"
    # 2.24.2 : « Autre » s'écrit aussi dans l'arbre (OTHER) ; retirer son choix rend la main à l'arbre
    tm.genres["t-paul"] = "UNKNOWN"
    liaisons.donnees(c, rafraichir=True)
    genres.definir(c, "DDDD-4444", "autre")
    assert tm.ecrits[-1] == ("/people/t-paul", {"gender": "OTHER"})
    genres.definir(c, "AAAA-1111", "")
    assert genres.tous(c)["AAAA-1111"] == {"genre": "femme", "origine": "treemich"}
    with pytest.raises(ErreurCarnet):
        genres.definir(c, "AAAA-1111", "licorne")


def test_222_treemich_qui_ne_garde_pas_le_genre_coupe_l_ecriture(c, services):
    """La forme de l'écriture n'a jamais été vue sur la vraie installation : si le genre ne revient pas, carnet arrête."""
    from app import genres
    tm = services["treemich"]
    tm.genres["t-paul"] = "UNKNOWN"
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    tm.oublie = True
    r = genres.definir(c, "DDDD-4444", "homme")
    assert c.base.lire(genres.COUPE) is True and "n'a pas gardé" in r["message"]
    assert genres.de(c, "DDDD-4444") == "homme"                                       # le choix reste dans carnet
    n = len(tm.ecrits)
    tm.oublie = False
    bilan = {"treemich": 0, "details": []}
    genres.synchroniser(c, liaisons.donnees(c, rafraichir=True), bilan)
    assert len(tm.ecrits) == n and bilan["treemich"] == 0                             # plus aucune écriture de genre


def test_222_genre_en_attente_part_a_la_synchronisation_et_jamais_en_lecture_seule(c, services, tmp_path):
    from app import connexion, genres
    tm = services["treemich"]
    tm.genres["t-paul"] = "UNKNOWN"
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    _en_lecture_seule(c, tmp_path)
    r = genres.definir(c, "DDDD-4444", "homme")
    assert not tm.ecrits and "lecture seule" in r["message"] and genres.de(c, "DDDD-4444") == "homme"
    d = liaisons.donnees(c, rafraichir=True)
    genres.synchroniser(c, d, {"treemich": 0})
    assert not tm.ecrits
    object.__setattr__(c, "cfg", _config(tmp_path))
    assert genres.en_attente(c, d) == ["DDDD-4444"]
    connexion.synchroniser(c, "treemich")
    assert ("/people/t-paul", {"gender": "MALE"}) in tm.ecrits
    assert genres.en_attente(c, liaisons.donnees(c, rafraichir=True)) == []


def test_222_liens_deja_ecrits_corriges_depuis_a_traiter(c, services):
    """« frère » écrit pour une femme : d'abord la question du genre, puis une ligne par lien à corriger."""
    from app import genres
    f = c.fiche("DDDD-4444")
    f["noms_associes"] = [{"valeur": "Claire MARTIN", "type": "frère"}, {"valeur": "Quelqu'un", "type": "frère"}]
    actions.valider(c, "DDDD-4444", f)
    c.oublier()
    assert "_$!<Brother>!$_" in services["icloud"].texte("DDDD-4444")
    # Genre inconnu : une seule question, posée sur la personne ; un nom sans fiche ne demande rien
    q = next(p for p in points(c, "genre") if p["uid"] == "AAAA-1111")
    assert q["tuile"] == "genre" and q["donnees"]["notes"] == [{"fiche": "Paul MARTIN", "type": "frère"}]
    assert not points(c, "lien_genre")
    actions.repondre(c, q["id"], "choisir", "femme")
    assert not any(p["uid"] == "AAAA-1111" for p in points(c, "genre"))
    [p] = points(c, "lien_genre")
    assert p["uid"] == "DDDD-4444" and (p["donnees"]["de"], p["donnees"]["vers"]) == ("frère", "sœur")
    # Rien n'est corrigé tout seul ; « Appliquer » écrit la carte, y compris par lot
    assert "_$!<Brother>!$_" in services["icloud"].texte("DDDD-4444")
    assert actions.repondre_lot(c, [p["id"]], "appliquer")["faits"] == 1
    carte = services["icloud"].texte("DDDD-4444")
    assert "_$!<Sister>!$_" in carte and carte.count("_$!<Brother>!$_") == 1         # l'autre « frère » n'a pas bougé
    assert not points(c, "lien_genre")
    # « Autre » : libellé neutre, écrit comme libellé personnalisé et relu tel quel depuis iCloud
    genres.definir(c, "AAAA-1111", "autre")
    [p] = points(c, "lien_genre")
    assert p["donnees"]["vers"] == "frère ou sœur"
    actions.repondre(c, p["id"], "appliquer")
    assert "X-ABLabel:frère ou sœur" in services["icloud"].texte("DDDD-4444")
    with c.ecriture():
        icloud.relire(c, "test")
    assert {"valeur": "Claire MARTIN", "type": "frère ou sœur"} in c.fiche("DDDD-4444")["noms_associes"]
    assert not points(c, "lien_genre")
    # Un lien de famille neutre compte toujours comme lien familial
    from app import attentes
    assert "frère ou sœur" in attentes.FAMILIAUX


def test_222_genre_par_l_api_et_a_la_suppression(c, services):
    from fastapi.testclient import TestClient
    from app import genres, main
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        client.post("/api/connexion", json={"mot_de_passe": "secret"})
        assert client.get("/api/contacts/DDDD-4444").json()["genre"]["valeur"] == ""
        r = client.post("/api/contacts/DDDD-4444/genre", json={"genre": "homme"}).json()
        assert r["genre"]["valeur"] == "homme" and r["genre"]["origine"] == "main"
        assert client.get("/api/contacts/DDDD-4444").json()["genre"]["valeur"] == "homme"
        assert client.post("/api/contacts/DDDD-4444/genre", json={"genre": "x"}).status_code == 400
        etag = client.get("/api/contacts/DDDD-4444").json()["etag"]
        client.post("/api/contacts/DDDD-4444/supprimer", json={"etag": etag, "confirmation": True})
        assert "DDDD-4444" not in genres.tous(c)                                       # le genre part avec la fiche
    main.ETAT.clear()


# ================================================================ 2.22.3 : le genre pour tous les contacts

def test_2223_question_de_genre_pour_toute_personne_hors_compteur(c, services):
    """Chaque fiche avec un prénom ou un nom et sans genre a sa question ; une entreprise seule n'en a pas.
    La tuile ne compte pas dans le chiffre de l'onglet."""
    from app import genres
    fiches = c.fiches()
    personnes = {u for u, f in fiches.items() if f.get("prenom") or f.get("nom")}
    entreprises = set(fiches) - personnes
    assert personnes and entreprises                                    # le jeu de test a les deux
    q = {p["uid"]: p for p in points(c, "genre")}
    assert set(q) == personnes
    assert q["AAAA-1111"]["donnees"] == {"notes": []} and "propose" not in q["DDDD-4444"]["donnees"]   # 2.31.5 : plus de proposition
    t = {x["cle"]: x for x in traiter.tuiles(c)}
    assert t["genre"]["nombre"] == len(personnes) and t["genre"]["compte"] is False
    avant = traiter.compte(c)
    assert avant["total"] == sum(1 for p in traiter.liste(c) if p["tuile"] != "genre") + avant["sans_groupe"]
    # La question n'est pas répétée en tête de fiche
    from fastapi.testclient import TestClient
    from app import main
    main.ETAT["carnet"] = c
    with TestClient(main.app) as client:
        client.post("/api/connexion", json={"mot_de_passe": "secret"})
        assert not any(p["motif"] == "genre" for p in client.get("/api/contacts/AAAA-1111").json()["a_traiter"])
        # 2.31.5 : le lot « proposer » (genre d'après le prénom) n'existe plus
        ids = [p["id"] for p in q.values()]
        assert client.post("/api/a-traiter-lot/apercu", json={"ids": ids, "action": "proposer"}).status_code == 400
    main.ETAT.clear()
    assert traiter.compte(c)["total"] == avant["total"]                 # le chiffre de l'onglet n'a pas bougé
    # « proposer » est refusé ; « Ignorer » ne repose plus la question
    reste = points(c, "genre")
    if reste:
        with pytest.raises(ErreurCarnet):
            actions.repondre(c, reste[0]["id"], "proposer")
        actions.repondre(c, reste[0]["id"], "ignorer")
        assert reste[0]["uid"] not in {p["uid"] for p in points(c, "genre")}


# ================================================================ sonde des champs de la fiche iPhone

def test_sonde_champs_sans_valeur_et_fiche_d_essai_seule(c, services, tmp_path, monkeypatch, capsys):
    """La sonde ne montre aucune valeur ni aucun nom, sauf la carte d'essai demandée ; elle n'écrit que son rapport."""
    from app import sonde_champs
    essai = ("BEGIN:VCARD\r\nVERSION:3.0\r\nN:Champs;Essai;Second;Dr;Jr\r\nFN:Dr Essai Second Champs Jr\r\n"
             "X-MAIDENNAME:Avant\r\nX-PHONETIC-MIDDLE-NAME:Segon\r\nX-ADDRESSING-GRAMMAR:abc\r\n"
             "item1.IMPP;X-SERVICE-TYPE=Skype;X-USER=secret.pseudo:skype:essai\r\nitem1.X-ABLabel:Perso à moi\r\n"
             "PHOTO;ENCODING=b;TYPE=JPEG:AAAA\r\n BBBB\r\nUID:ESSAI-1\r\nEND:VCARD\r\n")
    services["icloud"].modifier_sur_iphone("ESSAI-1", essai)
    with c.ecriture():
        icloud.relire(c, "test")
    monkeypatch.setattr(sonde_champs, "charger", lambda: c.cfg)
    ecritures = len(services["icloud"].ecritures)
    assert sonde_champs.main(["essai", "champs"]) == 0
    md = capsys.readouterr().out
    a, b = md.split("## B.")
    assert "`X-MAIDENNAME` | 1 | **non**" in a and "`X-PHONETIC-MIDDLE-NAME`" in a and "`TEL`" in a
    assert "second prénom 1" in a and "titre 1" in a and "suffixe 1" in a
    assert "X-SERVICE-TYPE=Skype" in a and "secret.pseudo" not in a and "Perso à moi" not in a
    for nom in ("Claire", "MARTIN", "Paul", "+33"):
        assert nom not in a, nom                                         # aucune valeur dans l'inventaire
    assert "X-MAIDENNAME:Avant" in b and "(photo retirée)" in b and "BBBB" not in b and "Claire" not in b
    assert (c.cfg.data / "rapport-sonde-champs.md").is_file() and len(services["icloud"].ecritures) == ecritures
    # Sans nom, nom inconnu ou nom porté par plusieurs cartes : aucune carte n'est montrée
    for args in ([], ["Inconnu"], ["MARTIN"]):
        sonde_champs.main(args)
        assert "```" not in capsys.readouterr().out


# ================================================================ 2.24 : tous les champs de la fiche de l'iPhone

# Carte bâtie comme celle que la sonde 2.22.4 a montrée (iOS 27), avec des valeurs inventées
CARTE_IPHONE = "\r\n".join([
    "BEGIN:VCARD", "VERSION:3.0", "PRODID:-//Apple Inc.//iOS 27.2.1//EN",
    "N:Lemoine;Anne;Louise;Dr;Jr", "FN:Dr Anne Louise Lemoine Jr", "NICKNAME:Nanou", "X-MAIDENNAME:Vasseur",
    "X-PHONETIC-FIRST-NAME:ane", "X-PRONUNCIATION-FIRST-NAME:ann", "X-PHONETIC-MIDDLE-NAME:louiz",
    "X-PHONETIC-LAST-NAME:lemoane", "X-PRONUNCIATION-LAST-NAME:leu-moine",
    "item1.X-ADDRESSING-GRAMMAR:jOTSMqd2U6eRJZSpuymmVH7v1B7hCj9W", "ORG:Atelier Vert;Dessin", "X-PHONETIC-ORG:atelié vèr",
    "TITLE:Architecte",
    "EMAIL;type=INTERNET;type=HOME;type=pref:anne@exemple.fr", "item2.EMAIL;type=INTERNET:anne@ecole.exemple",
    "item2.X-ABLabel:_$!<School>!$_", "item3.EMAIL;type=INTERNET:anne@nuage.exemple", "item3.X-ABLabel:iCloud",
    "TEL;type=CELL;type=VOICE;type=pref:+33 6 12 00 00 01", "item5.TEL:+33 5 53 00 00 02", "item5.X-ABLabel:_$!<School>!$_",
    "TEL;type=APPLEWATCH;type=CELL;type=VOICE:+33 6 12 00 00 03", "TEL;type=HOME;type=FAX:+33 5 53 00 00 04",
    "TEL;type=WORK;type=FAX:+33 5 53 00 00 05", "TEL;type=PAGER:+33 5 53 00 00 06",
    "item6.ADR;type=HOME;type=pref:;;1 rue des Essais;Agen;;47000;France", "item6.X-ABADR:fr",
    "item8.ADR;type=HOME:;;2 rue de l'École;Agen;;47000;France", "item8.X-ABLabel:_$!<School>!$_", "item8.X-ABADR:fr",
    "item10.URL;type=pref:https://anne.exemple", "item10.X-ABLabel:_$!<HomePage>!$_", "URL;type=WORK:https://atelier.exemple",
    "item11.URL:https://ecole.exemple", "item11.X-ABLabel:_$!<School>!$_",
    "BDAY;value=date:1980-04-02",
    "item13.X-MSN:anne.msn", "item13.X-ABLabel:MSN",
    "item18.IMPP;X-SERVICE-TYPE=Skype;type=pref:skype:anne.sky", "item18.X-ABLabel:Skype",
    "item19.IMPP;X-SERVICE-TYPE=MSN:msnim:anne.msn", "item19.X-ABLabel:MSN",
    "item20.IMPP;X-SERVICE-TYPE=GoogleTalk:xmpp:anne%E2%80%99g", "item20.X-ABLabel:GoogleTalk",
    "item26.IMPP;X-SERVICE-TYPE=QQ:x-apple:anneqq", "item26.X-ABLabel:QQ",
    "X-SOCIALPROFILE;type=flickr;x-user=annef:http://www.flickr.com/photos/annef",
    "X-SOCIALPROFILE;type=sinaweibo;x-user=annew:http://weibo.com/n/annew",
    "item29.X-ABDATE;type=pref:1604-11-15", "item29.X-ABLabel:_$!<Anniversary>!$_",
    "item30.X-ABDATE:2001-09-01", "item30.X-ABLabel:_$!<Other>!$_",
    "item31.X-ABDATE:2010-06-12", "item31.X-ABLabel:Mariage",
    "item34.X-ABDATE:2015-05-20", "item34.X-ABLabel:Diplôme",
    "item40.X-ABRELATEDNAMES:Luc Lemoine", "item40.X-ABLabel:_$!<Son>!$_",
    "item48.X-ABRELATEDNAMES:Marc Lemoine", "item48.X-ABLabel:_$!<Husband>!$_",
    "REV:2026-11-15T15:24:48Z", "UID:IPHONE-224",
    "X-ACTIVITY-ALERT:type=text\\,snd=texttone:Cheers", "X-ACTIVITY-ALERT:type=call\\,snd=system:Shelter",
    "END:VCARD", ""])


@pytest.fixture
def anne(c, services):
    services["icloud"].modifier_sur_iphone("IPHONE-224", CARTE_IPHONE)
    with c.ecriture():
        icloud.relire(c, "test")
    for p in points(c, "iphone_nouvelle"):
        actions.repondre(c, p["id"], "garder")
    return c


def _lignes(texte):
    from app import synchro
    return set(l.split(".", 1)[1] if re.match(r"item\d+\.", l) else l for l in synchro.deplier(texte))


def test_224_tous_les_champs_de_l_iphone_sont_lus(anne):
    f = anne.fiche("IPHONE-224")
    assert (f["titre"], f["prenom"], f["second_prenom"], f["nom"], f["suffixe"]) == ("Dr", "Anne", "Louise", "LEMOINE", "Jr")
    assert f["nom_naissance"] == "Vasseur" and f["surnom"] == "Nanou"
    assert (f["prononciation_prenom"], f["phonetique_second_prenom"], f["prononciation_nom"]) == ("ane", "louiz", "lemoane")
    assert (f["dire_prenom"], f["dire_nom"], f["phonetique_societe"]) == ("ann", "leu-moine", "atelié vèr")
    assert (f["societe"], f["service"], f["fonction"]) == ("Atelier Vert", "Dessin", "Architecte")
    assert [c_["type"] for c_ in f["courriels"]] == ["domicile", "école", "iCloud"]
    assert [t["type"] for t in f["telephones"]] == ["mobile", "école", "apple watch", "fax domicile", "fax travail", "pager"]
    assert [a["type"] for a in f["adresses"]] == ["domicile", "école"]
    assert {s["type"] for s in f["sites"]} == {"site", "travail", "école", "flickr", "sina weibo"}
    assert f["dates_autres"] == [{"valeur": "--11-15", "type": "anniversaire (Apple)"}, {"valeur": "2001-09-01", "type": "autre"},
                                 {"valeur": "2015-05-20", "type": "Diplôme"}]
    assert f["mariage"] == "2010-06-12"
    assert f["messageries"] == [{"valeur": "anne.sky", "type": "Skype"}, {"valeur": "anne.msn", "type": "MSN"},
                                {"valeur": "anne’g", "type": "GoogleTalk"}]                    # QQ (x-apple:) reste dans la carte
    assert [(n["valeur"], n["type"]) for n in f["noms_associes"]] == [("Luc Lemoine", "fils"), ("Marc Lemoine", "mari")]
    assert (f["sonnerie"], f["son_sms"]) == ("Shelter", "Cheers")
    from app.modele import nom_affiche
    assert nom_affiche(f) == "Anne LEMOINE"                                                    # le nom affiché ne change pas


def test_224_un_champ_modifie_laisse_le_reste_de_la_carte_tel_quel(anne, services):
    """Seules les lignes du champ modifié changent : rien de ce que l'iPhone a écrit n'est perdu."""
    avant = _lignes(services["icloud"].texte("IPHONE-224"))
    f = anne.fiche("IPHONE-224")
    f["fonction"] = "Urbaniste"
    actions.valider(anne, "IPHONE-224", f)
    apres = _lignes(services["icloud"].texte("IPHONE-224"))
    ignore = lambda s: {l for l in s if not l.startswith(("REV", "PRODID"))}
    assert ignore(avant) - ignore(apres) == {"TITLE:Architecte"} and ignore(apres) - ignore(avant) == {"TITLE:Urbaniste"}
    # Le titre : seule la ligne N change, avec ses cinq cases
    f = anne.fiche("IPHONE-224")
    f["titre"], f["nom_naissance"], f["dire_prenom"] = "Pr", "Vasseur-Roy", ""
    actions.valider(anne, "IPHONE-224", f)
    fin = _lignes(services["icloud"].texte("IPHONE-224"))
    assert "N:LEMOINE;Anne;Louise;Pr;Jr" in fin and "X-MAIDENNAME:Vasseur-Roy" in fin
    assert not any(l.startswith("X-PRONUNCIATION-FIRST-NAME") for l in fin)
    for gardee in ("X-PRONUNCIATION-LAST-NAME:leu-moine", "X-PHONETIC-MIDDLE-NAME:louiz", "X-PHONETIC-ORG:atelié vèr",
                   "X-ADDRESSING-GRAMMAR:jOTSMqd2U6eRJZSpuymmVH7v1B7hCj9W", "X-ACTIVITY-ALERT:type=call\\,snd=system:Shelter",
                   "IMPP;X-SERVICE-TYPE=QQ:x-apple:anneqq", "X-MSN:anne.msn", "TEL;type=HOME;type=FAX:+33 5 53 00 00 04"):
        assert gardee in fin, gardee
    with anne.ecriture():
        icloud.relire(anne, "test")
    relue = anne.fiche("IPHONE-224")
    assert (relue["titre"], relue["nom_naissance"], relue["dire_prenom"], relue["second_prenom"]) == ("Pr", "Vasseur-Roy", "", "Louise")


def test_224_dates_libres_et_messageries_reecrites_sans_toucher_au_reste(anne, services):
    f = anne.fiche("IPHONE-224")
    f["dates_autres"] = [{"valeur": "15/11", "type": "anniversaire (Apple)"}, {"valeur": "03/02/2020", "type": "Emménagement"}]
    f["messageries"] = [{"valeur": "anne.sky", "type": "Skype"}, {"valeur": "anne@jab.exemple", "type": "Jabber"}]
    actions.valider(anne, "IPHONE-224", f)
    carte = services["icloud"].texte("IPHONE-224")
    lignes = _lignes(carte)
    # Dates : Mariage n'a pas bougé ; « autre » et « Diplôme » sont partis ; la nouvelle porte son libellé
    assert "X-ABDATE:2010-06-12" in lignes and "X-ABLabel:Mariage" in lignes
    assert "X-ABDATE:2001-09-01" not in lignes and "X-ABLabel:Diplôme" not in lignes
    assert "X-ABDATE;X-APPLE-OMIT-YEAR=1604:1604-11-15" in lignes and "X-ABDATE:2020-02-03" in lignes and "X-ABLabel:Emménagement" in lignes
    # Messageries : MSN et GoogleTalk retirés (avec l'ancienne ligne X-MSN), Jabber écrit comme l'iPhone, QQ intact
    assert not any("MSN" in l or "GoogleTalk" in l for l in lignes)
    assert "IMPP;X-SERVICE-TYPE=Jabber:xmpp:anne@jab.exemple" in lignes and "X-JABBER:anne@jab.exemple" in lignes
    assert "IMPP;X-SERVICE-TYPE=Skype:skype:anne.sky" in lignes and "IMPP;X-SERVICE-TYPE=QQ:x-apple:anneqq" in lignes
    with anne.ecriture():
        icloud.relire(anne, "test")
    relue = anne.fiche("IPHONE-224")
    assert relue["dates_autres"] == [{"valeur": "--11-15", "type": "anniversaire (Apple)"}, {"valeur": "2020-02-03", "type": "Emménagement"}]
    assert relue["messageries"] == f["messageries"] and relue["mariage"] == "2010-06-12"
    assert not points(anne, "iphone_modifiee")                         # carnet relit ce qu'il a écrit sans s'étonner
    with pytest.raises(ErreurCarnet):
        g = anne.fiche("IPHONE-224")
        g["dates_autres"] = [{"valeur": "bientôt", "type": "autre"}]
        actions.valider(anne, "IPHONE-224", g)


def test_224_types_et_libelles_gardes_a_la_reecriture(anne, services):
    """Changer un numéro, un courriel, une adresse, une URL ou un nom associé réécrit ces lignes : fax, pager,
    Apple Watch, école, libellé écrit à la main, fils et mari restent ce qu'ils étaient."""
    f = anne.fiche("IPHONE-224")
    f["telephones"] = f["telephones"] + [{"valeur": "+33 6 12 00 00 09", "type": "travail"}]
    f["courriels"] = f["courriels"] + [{"valeur": "pro@atelier.exemple", "type": "travail"}]
    f["adresses"] = f["adresses"] + [{"rue": "3 quai Neuf", "cp": "47000", "ville": "Agen", "pays": "France", "type": "autre"}]
    f["sites"] = [dict(s, type="domicile") if s["type"] == "travail" else s for s in f["sites"]]
    f["noms_associes"] = f["noms_associes"] + [{"valeur": "Rose Lemoine", "type": "fille"}, {"valeur": "Eve Roy", "type": "épouse"}]
    actions.valider(anne, "IPHONE-224", f)
    lignes = _lignes(services["icloud"].texte("IPHONE-224"))
    for attendue in ("TEL;type=HOME;type=FAX:+33 5 53 00 00 04", "TEL;type=WORK;type=FAX:+33 5 53 00 00 05",
                     "TEL;type=PAGER:+33 5 53 00 00 06", "TEL;type=APPLEWATCH;type=CELL;type=VOICE:+33 6 12 00 00 03",
                     "TEL:+33 5 53 00 00 02", "EMAIL;type=INTERNET:anne@nuage.exemple", "X-ABLabel:iCloud",
                     "URL;type=HOME:https://atelier.exemple", "X-ABRELATEDNAMES:Rose Lemoine",
                     "X-ABLabel:_$!<Daughter>!$_", "X-ABLabel:_$!<Wife>!$_", "X-ABLabel:_$!<Son>!$_", "X-ABLabel:_$!<Husband>!$_"):
        assert attendue in lignes, attendue
    with anne.ecriture():
        icloud.relire(anne, "test")
    relue = anne.fiche("IPHONE-224")
    assert [t["type"] for t in relue["telephones"]] == ["mobile", "école", "apple watch", "fax domicile", "fax travail", "pager", "travail"]
    assert [x["type"] for x in relue["courriels"]] == ["domicile", "école", "iCloud", "travail"]
    assert [a["type"] for a in relue["adresses"]] == ["domicile", "école", "autre"]
    assert {s["type"] for s in relue["sites"]} == {"site", "domicile", "école", "flickr", "sina weibo"}
    assert [n["type"] for n in relue["noms_associes"]] == ["fils", "mari", "fille", "épouse"]


def test_224_reanalyse_une_fois_et_creation_d_une_fiche_complete(c, services):
    """Les cartes déjà en base sont relues une fois avec la lecture d'aujourd'hui, sans rien signaler ni écrire ;
    une fiche créée dans carnet porte tous les champs dans iCloud."""
    services["icloud"].modifier_sur_iphone("IPHONE-224", CARTE_IPHONE)
    with c.ecriture():
        icloud.relire(c, "test")
    ancienne = dict(c.fiche("IPHONE-224"), titre="", second_prenom="", dates_autres=[], messageries=[])
    c.base.executer("UPDATE fiches SET fiche = ? WHERE uid = ?", (json.dumps(ancienne, ensure_ascii=False), "IPHONE-224"))
    c.base.executer("DELETE FROM kv WHERE cle = 'analyse_224'")
    c.oublier()
    ecrits, avant = len(services["icloud"].ecritures), len(points(c))
    assert icloud.reanalyser(c) >= 1 and icloud.reanalyser(c) == 0
    assert c.fiche("IPHONE-224")["titre"] == "Dr" and len(c.fiche("IPHONE-224")["messageries"]) == 3
    assert len(services["icloud"].ecritures) == ecrits and len(points(c)) == avant
    from app import fiches as F
    neuve = F.preparer({"prenom": "léa", "nom": "roy", "titre": "Me", "second_prenom": "marie", "suffixe": "fils",
                        "nom_naissance": "Blanc", "dire_prenom": "lé-a", "phonetique_societe": "roa",
                        "dates_autres": [{"valeur": "01/09/2001", "type": "autre"}],
                        "messageries": [{"valeur": "lea.icq", "type": "ICQ"}]})
    with c.ecriture():
        uid = icloud.creer(c, neuve)["uid"]
    carte = services["icloud"].texte(uid)
    for attendue in ("N:ROY;Léa;Marie;Me;fils", "X-MAIDENNAME:Blanc", "X-PRONUNCIATION-FIRST-NAME:lé-a", "X-PHONETIC-ORG:roa",
                     "X-ABDATE:2001-09-01", "X-ICQ:lea.icq", "IMPP;X-SERVICE-TYPE=ICQ:aim:lea.icq"):
        assert attendue in carte, attendue



# ------------------------------------------------------------ 2.24.2 : genre synchronisé avec Treemich

def test_2242_desaccord_de_genre_avec_treemich_devient_un_point(c, services):
    from app import genres
    tm = services["treemich"]
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")            # l'arbre dit FEMALE
    liaisons.donnees(c, rafraichir=True)
    genres.definir(c, "AAAA-1111", "homme")                          # choisi dans carnet : rien n'est écrasé
    liaisons.donnees(c, rafraichir=True)
    p = [x for x in traiter.liste(c) if x["motif"] == "genre_treemich"]
    assert len(p) == 1 and p[0]["donnees"] == {"carnet": "homme", "treemich": "femme"}
    assert any(t["cle"] == "liens" and t["nombre"] >= 1 for t in traiter.tuiles(c))
    # Garder celui de carnet : écrit dans l'arbre (seul cas où carnet écrase)
    r = actions.repondre(c, p[0]["id"], "garder_carnet")
    assert tm.genres["t-claire"] == "MALE" and "Écrit aussi dans Treemich" in r["message"]
    liaisons.donnees(c, rafraichir=True)
    assert not [x for x in traiter.liste(c) if x["motif"] == "genre_treemich"]
    # Nouveau désaccord, cette fois on prend celui de l'arbre
    tm.genres["t-claire"] = "FEMALE"
    liaisons.donnees(c, rafraichir=True)
    p = [x for x in traiter.liste(c) if x["motif"] == "genre_treemich"]
    actions.repondre(c, p[0]["id"], "prendre_treemich")
    assert genres.tous(c)["AAAA-1111"] == {"genre": "femme", "origine": "treemich"}
    assert not [x for x in traiter.liste(c) if x["motif"] == "genre_treemich"]


def test_2242_genres_valides_par_lot_ecrits_tout_de_suite_dans_treemich(c, services):
    from app import genres
    tm = services["treemich"]
    tm.genres["t-paul"] = "UNKNOWN"
    tm.genres["t-claire"] = "MALE"                                   # déjà connu dans l'arbre : jamais écrasé
    liaisons.lier(c, "DDDD-4444", "treemich", "t-paul")
    liaisons.lier(c, "AAAA-1111", "treemich", "t-claire")
    liaisons.donnees(c, rafraichir=True)
    c.base.executer("DELETE FROM genres")
    c.oublier()
    genres.definir_lot(c, {"DDDD-4444": "homme", "AAAA-1111": "femme"})
    n = len(tm.ecrits)
    b = genres.vers_treemich_maintenant(c)
    assert b.get("treemich") == 1 and tm.genres["t-paul"] == "MALE" and tm.genres["t-claire"] == "MALE"
    assert len(tm.ecrits) == n + 1


def test_module_commun_maison(monkeypatch, tmp_path):
    """2.26 : copie non retouchée du module du socle ; MAISON_PASSWORD seul (CARNET_PASSWORD n'est plus lu),
    MAISON_JETON seul pour le kit et Millésime, CARNET_LECTURE_SEULE garde le forçage."""
    from app import config as config_mod, maison
    assert maison.empreinte_calculee() == maison.empreinte_ecrite()
    for v in ("MAISON_PASSWORD", "MAISON_LECTURE_SEULE", "CARNET_LECTURE_SEULE", "MAISON_JETON", "MAISON_JETON_ANCIEN",
              "KIT_API_TOKEN", "CARNET_MILLESIME_JETON", "CARNET_PASSWORD"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("CARNET_STATE", str(tmp_path))
    monkeypatch.setenv("CARNET_DATA", str(tmp_path))
    monkeypatch.setenv("CARNET_PASSWORD", "ancien-mot-de-passe")       # l'ancien nom seul ne suffit plus
    with pytest.raises(RuntimeError, match="MAISON_PASSWORD est absent ou trop court"):
        config_mod.charger()
    monkeypatch.setenv("MAISON_PASSWORD", "court")                     # trop court : refusé
    with pytest.raises(RuntimeError, match="MAISON_PASSWORD"):
        config_mod.charger()
    monkeypatch.setenv("MAISON_PASSWORD", "mot-de-passe-commun")
    monkeypatch.setenv("MAISON_LECTURE_SEULE", "oui")
    monkeypatch.setenv("KIT_API_TOKEN", "jeton-du-kit")                 # n'est plus lu par carnet
    monkeypatch.setenv("CARNET_MILLESIME_JETON", "jeton-millesime")     # n'est plus lu par carnet
    cfg = config_mod.charger()
    assert cfg.password == "mot-de-passe-commun" and cfg.lecture_seule
    assert cfg.kit_token == "" and cfg.millesime_jeton == ""
    monkeypatch.setenv("MAISON_JETON", "jeton-commun")
    cfg = config_mod.charger()
    assert cfg.kit_token == "jeton-commun" and cfg.millesime_jeton == "jeton-commun"
    monkeypatch.setenv("CARNET_LECTURE_SEULE", "non")                   # carnet écrit malgré la maison
    assert not config_mod.charger().lecture_seule


def test_312_erreur_de_date_nomme_son_champ():
    """3.12.0 (socle 0.13.0) : la date illisible nomme le champ en cause, pour l'écrire sous lui."""
    import pytest

    from app.normalisation import ValeurInvalide, normaliser_fiche
    with pytest.raises(ValeurInvalide) as e:
        normaliser_fiche({"anniversaire": "15 mrs 1985"})
    assert e.value.champ == "anniversaire"
    with pytest.raises(ValeurInvalide) as e:
        normaliser_fiche({"dates_autres": [{"valeur": "15/03/1985", "type": "autre"}, {"valeur": "jamais", "type": "autre"}]})
    assert e.value.champ == "dates_autres.1"
    with pytest.raises(ValeurInvalide) as e:
        normaliser_fiche({"mariage": "bientôt"})
    assert e.value.champ == "mariage"
