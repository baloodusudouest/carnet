"""3.26.0 : charte commune 0.17.0 — secrets, Journal commun (reprise, annulation), même origine, fiches fusionnées,
réglage « Émojis → groupes » retiré. Fiches d'essai inventées."""
from __future__ import annotations

import json

from app import historique, reglages, normalisation

from .test_228 import c  # noqa: F401
from .test_carnet import services  # noqa: F401


def _client(c, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setenv("MAISON_JETON", "jeton-commun-essai")
    main.ETAT["carnet"] = c
    main.ETAT["reprise_synchrone"] = True
    return TestClient(main.app)


def _entrer(client):
    assert client.post("/api/connexion", json={"mot_de_passe": "secret"}).status_code == 200


def test_326_aucun_secret_dans_les_reponses_get(c, monkeypatch):  # noqa: F811
    """§ 3.9 : aucune valeur de secret (mot de passe d'application, jetons, clés) dans une réponse GET."""
    import dataclasses
    secrets = ["abcd-efgh-ijkl-mnop", "jeton-commun-essai", "jeton-ha", "mdp-synology-essai", "mdp-gramps-essai",
               "cle-immich-essai", "jeton-racines-essai", "jeton-bastide-essai"]
    c.cfg = dataclasses.replace(c.cfg, synology_password="mdp-synology-essai", arbre_password="mdp-gramps-essai",
                                immich_cle="cle-immich-essai", racines_jeton="jeton-racines-essai",
                                bastide_jeton="jeton-bastide-essai")
    with _client(c, monkeypatch) as client:
        _entrer(client)
        chemins = ["/health", "/api/etat", "/api/accueil", "/api/connexion", "/api/maison/services", "/api/maison/a-traiter",
                   "/api/reglages", "/api/journal", "/api/changelog", "/api/exceptions", "/api/groupes", "/api/a-traiter",
                   "/api/a-traiter-tuiles", "/api/attentes", "/api/session", "/api/restaurer"]
        for chemin in chemins:
            r = client.get(chemin)
            texte = r.text
            for s in secrets:
                assert s not in texte, (chemin, s)
            if chemin in ("/api/maison/services", "/api/connexion", "/api/reglages"):
                for adresse in ("immich:2283", "nas:4001", "gramps:5000", "moi@icloud.com"):
                    assert adresse not in texte, (chemin, adresse)


def test_326_fiches_fusionnees_et_nouvelles(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:
        _entrer(client)
        ids = [s["id"] for s in client.get("/api/maison/services").json()["services"]]
    assert "racines" in ids and "arbre" not in ids
    assert {"linkedin", "telegram", "facebook", "instagram"} <= set(ids)
    assert len(ids) == len(set(ids))


def test_326_emoji_groupes_ignore_sans_erreur(c):  # noqa: F811
    assert "emoji_groupes" not in reglages.tout(c)
    assert reglages.verifier({"emoji_groupes": "🍕:Amis"}) == {}
    assert not hasattr(normalisation, "configurer_emojis")


def test_326_reglage_annulable_au_journal(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:
        _entrer(client)
        avant = client.get("/api/reglages").json()["reglages"]["synology_carnet"]
        assert client.put("/api/reglages", json={"synology_carnet": "Autre"}).status_code == 200
        lignes = client.get("/api/journal").json()["lignes"]
        ligne = next(l for l in lignes if l["annulable"] and "Synology" in l["phrase"])
        # un autre changement entre-temps : refus
        client.put("/api/reglages", json={"synology_carnet": "Encore"})
        r = client.post(f"/api/journal/{ligne['id']}/annuler", json={"le": ligne["le"], "phrase": ligne["phrase"]})
        assert r.status_code in (409, 400)
        assert client.get("/api/reglages").json()["reglages"]["synology_carnet"] == "Encore"
        # sinon : annulation
        derniere = next(l for l in client.get("/api/journal").json()["lignes"] if l["annulable"] and not l.get("annulee"))
        r = client.post(f"/api/journal/{derniere['id']}/annuler", json={"le": derniere["le"], "phrase": derniere["phrase"]})
        assert r.status_code == 200
        assert client.get("/api/reglages").json()["reglages"]["synology_carnet"] == "Autre"
        assert avant != "Autre"


def test_326_reprise_sans_perte_et_sans_doublon(c, monkeypatch):  # noqa: F811
    c.base.noter("reglages", "Un ancien réglage a changé")
    c.base.noter("ecriture", "Une ancienne écriture")
    with _client(c, monkeypatch) as client:
        _entrer(client)
        lignes = client.get("/api/journal").json()["lignes"]
        n = len([l for l in lignes if "ancien" in l["phrase"].lower()])
        assert n >= 2 and all(not l["annulable"] for l in lignes if "ancien" in l["phrase"].lower())
    with _client(c, monkeypatch) as client:       # redémarrage : rien n'est repris deux fois
        _entrer(client)
        lignes2 = client.get("/api/journal").json()["lignes"]
        assert len([l for l in lignes2 if "ancien" in l["phrase"].lower()]) == n


def test_326_meme_origine_sur_les_ecritures(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:
        _entrer(client)
        r = client.put("/api/reglages", json={"synology_carnet": "X"}, headers={"Sec-Fetch-Site": "cross-site"})
        assert r.status_code == 403
        r = client.post("/api/maison/services/icloud/verifier", headers={"Sec-Fetch-Site": "cross-site"})
        assert r.status_code == 403
        r = client.post("/api/maison/services/icloud/verifier", headers={"Sec-Fetch-Site": "same-origin"})
        assert r.status_code != 403


def test_326_changelog_et_etat_donnees(c, monkeypatch):  # noqa: F811
    with _client(c, monkeypatch) as client:
        _entrer(client)
        r = client.get("/api/changelog").json()
        assert r["versions"] and "version" in r["versions"][0]
        e = client.get("/api/etat").json()
        assert "donnees_ecriture" in e and "journal" not in e


def test_326_cles_de_l_ecran_et_des_fiches(c):  # noqa: F811
    from app import main
    assert main.FICHE_DE_CLE["arbre"] == "racines"
    assert set(main.FICHE_DE_CLE.values()) <= set(main.SERVICES.ids())


def test_326_phrase_francaise_de_la_reprise():
    assert historique.phrase_de("lecture faite") == "Lecture faite."
    assert historique.phrase_de("") == "Ligne sans texte."


# ================================================================ corrections après la revue (3.26.0)

import pytest  # noqa: E402

from app import famille, icloud, liaisons, sorties  # noqa: E402
from app import journal as j_commun  # noqa: E402
from app.garde import ErreurCarnet  # noqa: E402
from . import journal_aide  # noqa: E402

CLAIRE, PAUL = "AAAA-1111", "DDDD-4444"


def _journal(c, tmp_path, horloge=None):
    j = historique.JournalCarnet(tmp_path / "journal-essai.db", horloge=horloge)
    historique.installer(c, j)
    return j


def test_326_c1_status_garde_la_derniere_sauvegarde(c):  # noqa: F811
    """/status lit la date dans `kv`, plus dans l'ancien journal ; forme JSON inchangée."""
    icloud.sauvegarder(c, "essai")
    c.base.executer("DELETE FROM journal")                         # l'ancien journal ne sert plus
    le = c.base.lire("derniere_sauvegarde")["le"]
    s = sorties.statut(c)["sauvegarde"]
    assert s["le"] == le and set(s) == {"le", "ok", "erreur", "contacts", "synology"}


def test_326_c1_reprise_de_l_ancienne_table_au_premier_demarrage(c):  # noqa: F811
    """Mise à jour : la date vient de l'ancienne table `journal`, puis est gardée dans `kv` (HA ne voit rien disparaître)."""
    assert c.base.lire("derniere_sauvegarde") is None
    c.base.executer("INSERT INTO journal(le, type, message) VALUES ('2026-12-01T03:00:00+01:00', 'sauvegarde', 'Sauvegarde')")
    assert sorties.statut(c)["sauvegarde"]["le"] == "2026-12-01T03:00:00+01:00"
    c.base.executer("DELETE FROM journal")
    assert sorties.statut(c)["sauvegarde"]["le"] == "2026-12-01T03:00:00+01:00"


def _naissance(c, apres="1983-01-09"):
    return c.base.noter_automatique("2026-12-01T03:00:00+01:00", "immich", "naissance", "im-paul", None, apres)


def test_326_c2_annuler_une_naissance_relit_immich(c, services):  # noqa: F811
    ident = _naissance(c)
    services["immich"].personnes[2]["birthDate"] = "1990-02-02"           # changée dans Immich depuis
    with pytest.raises(ErreurCarnet):
        famille.defaire(c, ident)
    assert services["immich"].ecrits == []
    assert c.base.un("SELECT defaite FROM automatiques WHERE id = ?", (ident,))["defaite"] is None
    services["immich"].personnes[2]["birthDate"] = "1983-01-09"           # toujours celle écrite : l'annulation passe
    assert famille.defaire(c, ident) == {"ok": True}
    assert ("PUT", "/api/people/im-paul", {"birthDate": None}) in services["immich"].ecrits


def test_326_c4_delier_ecrit_une_ligne_et_s_annule(c, tmp_path):  # noqa: F811
    j = _journal(c, tmp_path)
    liaisons.lier(c, PAUL, "immich", "im-paul")
    liaisons.delier(c, PAUL, "immich")
    [ligne] = [l for l in j.lister()["lignes"] if l["phrase"].startswith("Liaison avec Immich retirée")]
    assert ligne["annulable"] and "im-paul" not in ligne["phrase"] and PAUL not in ligne["phrase"]
    assert c.base.un("SELECT 1 FROM refus WHERE uid = ?", (PAUL,))
    j.annuler(ligne["id"])
    assert c.liaisons()[PAUL]["immich"] == "im-paul"
    assert not c.base.un("SELECT 1 FROM refus WHERE uid = ?", (PAUL,))


def test_326_c4_annulation_refusee_si_une_liaison_existe(c, tmp_path):  # noqa: F811
    j = _journal(c, tmp_path)
    liaisons.lier(c, PAUL, "immich", "im-paul")
    liaisons.delier(c, PAUL, "immich")
    liaisons.lier(c, PAUL, "immich", "im-paul")                              # relié à la main entre-temps
    [ligne] = [l for l in j.lister()["lignes"] if l["phrase"].startswith("Liaison avec Immich retirée")]
    with pytest.raises(j_commun.PlusAnnulable):
        j.annuler(ligne["id"])


def test_326_c4_delier_un_reseau_ou_linkedin_ecrit_une_ligne_non_annulable(c, tmp_path):  # noqa: F811
    j = _journal(c, tmp_path)
    c.base.executer("INSERT INTO linkedin(url, uid, detachee, donnees, le) VALUES ('https://exemple.test/in/x', ?, 0, '{}', '2026-12-01')", (CLAIRE,))
    from app import linkedin
    linkedin.rattacher(c, "https://exemple.test/in/x", None)
    lignes = [l for l in j.lister()["lignes"] if "LinkedIn retirée" in l["phrase"]]
    assert len(lignes) == 1 and not lignes[0]["annulable"] and lignes[0]["service"] == "linkedin"


def test_326_c6_annuler_une_fete_coupe_l_interrupteur_avant_d_ecrire(c, services, monkeypatch):  # noqa: F811
    from app import attentes
    attentes.regler(c, "Urgence", "fete", True)
    famille.regler(c, "fetes", True)
    nuit_ = __import__("app.nuit", fromlist=["passer"])
    nuit_.passer(c, "test")
    [a] = journal_aide.automatiques(c)
    vu = {}
    vrai = icloud.ecrire

    def espion(*args, **kw):
        vu["fetes"] = famille.actif(c, "fetes")                              # l'état AU MOMENT de l'écriture
        return vrai(*args, **kw)
    monkeypatch.setattr(icloud, "ecrire", espion)
    famille.defaire(c, a["id"])
    assert vu["fetes"] is False and not famille.actif(c, "fetes")
    # écriture refusée : l'interrupteur revient comme il était
    famille.regler(c, "fetes", True)
    nuit_.passer(c, "test")
    [b] = [x for x in journal_aide.automatiques(c) if not x["defaite"]]

    def refus(*args, **kw):
        raise ErreurCarnet("iCloud refuse.")
    monkeypatch.setattr(icloud, "ecrire", refus)
    with pytest.raises(ErreurCarnet):
        famille.defaire(c, b["id"])
    assert famille.actif(c, "fetes")


def test_326_c6_la_phrase_de_la_ligne_dit_que_l_annulation_coupe_l_ecriture(c, tmp_path):  # noqa: F811
    j = _journal(c, tmp_path)
    c.base.noter_automatique("2026-12-01T03:00:00+01:00", "icloud", "fete", CLAIRE, None, "--08-11")
    [l] = [x for x in j.lister()["lignes"] if x["origine"] == "automatique"]
    assert "coupe aussi l'écriture automatique des fêtes" in l["phrase"]


def test_326_c7_lignes_dont_l_ecriture_a_disparu_ne_s_annulent_plus(c, tmp_path):  # noqa: F811
    j = _journal(c, tmp_path)
    i1 = c.base.noter_automatique("2026-12-01T03:00:00+01:00", "icloud", "fete", CLAIRE, None, "--08-11")
    i2 = c.base.noter_automatique("2026-12-01T03:00:01+01:00", "icloud", "fete", PAUL, None, "--03-19")
    i3 = c.base.noter_automatique("2026-12-01T03:00:02+01:00", "icloud", "deces", PAUL, None, "2020-01-01")
    assert all(l["annulable"] for l in j.lister()["lignes"])
    c.base.executer("DELETE FROM automatiques WHERE id = ?", (i1,))          # base restaurée en arrière
    c.base.executer("UPDATE automatiques SET apres = '--03-20' WHERE id = ?", (i2,))     # autre écriture sous ce numéro
    assert historique.verifier_lignes(c, j) == 2
    ok = [l for l in j.lister()["lignes"] if l["annulable"]]
    assert len(ok) == 1 and "Décès" in ok[0]["phrase"] and i3


def test_326_c8_les_lignes_anciennes_sont_purgees(tmp_path):
    from datetime import datetime, timedelta, timezone
    maintenant = [datetime(2026, 12, 21, tzinfo=timezone.utc)]
    j = historique.JournalCarnet(tmp_path / "j.db", horloge=lambda: maintenant[0])
    j.migrer([{"phrase": "Une très ancienne ligne.", "le": "2025-01-05T10:00:00+00:00"}], "carnet-essai-1")
    j.ecrire("autre", "Une ligne récente.", "ecran")
    assert j.conserver() == 1                                                # plus de 400 jours : purgée
    assert [l["phrase"] for l in j.lister()["lignes"]] == ["Une ligne récente."]
    maintenant[0] += timedelta(days=500)
    assert j.conserver() == 1 and j.lister()["lignes"] == []


def test_326_c9_annulation_refusee_par_icloud_ne_cree_pas_de_conflit(c, services, monkeypatch):  # noqa: F811
    from app import traiter
    from app.carddav import CardDAV, Conflit
    from app import attentes
    attentes.regler(c, "Urgence", "fete", True)
    famille.regler(c, "fetes", True)
    __import__("app.nuit", fromlist=["passer"]).passer(c, "test")
    [a] = journal_aide.automatiques(c)

    def refus(self, href, texte, etag):
        raise Conflit("412")
    monkeypatch.setattr(CardDAV, "ecrire", refus)
    avant = len(traiter.liste(c))
    with pytest.raises(ErreurCarnet) as e:
        famille.defaire(c, a["id"])
    assert "Le contact a changé dans iCloud depuis" in str(e.value)
    assert len(traiter.liste(c)) == avant and not [x for x in traiter.liste(c) if x["motif"] == "conflit"]


def test_326_c10_noter_respecte_la_date_donnee(c, tmp_path):  # noqa: F811
    j = _journal(c, tmp_path)
    c.base.noter("ecriture", "une écriture d'hier", None, le="2026-01-05T10:00:00+01:00")
    [l] = j.lister()["lignes"]
    assert l["le"] == "2026-01-05T10:00:00+01:00"


def test_326_c12_emoji_groupes_d_une_ancienne_sauvegarde_n_est_pas_compte(c):  # noqa: F811
    anciennes = {"emoji_groupes": "🍕:Amis"}
    assert reglages.differences(c, anciennes) == []
    r = reglages.restaurer(c, {"le": "2026-11-01", "reglages": anciennes})
    assert r["changes"] == []


def test_326_c13_plus_de_famille_journal():
    assert not hasattr(famille, "journal") and "journal" not in famille.__all__


def _luminance(oklch: str) -> float:
    import math
    import re
    L, C, h = (float(x) for x in re.findall(r"[\d.]+", oklch)[:3])
    a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    l_, m_, s_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, \
        (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
           -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
           -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)
    r, g, bl = (min(1.0, max(0.0, x)) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl


def _luminance_hex(h: str) -> float:
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def test_326_c5_alerte_est_le_rouge_destructif_et_lisible():
    import re
    from pathlib import Path
    css = (Path(__file__).resolve().parent.parent / "frontend" / "src" / "app.css").read_text(encoding="utf-8")
    assert re.search(r"--color-alerte:\s*var\(--destructive\)", css)
    destructif = re.search(r"--destructive:\s*(oklch\([^)]*\))", css).group(1)
    relancer = re.search(r"--relancer:\s*(oklch\([^)]*\))", css).group(1)
    for fond in (re.search(r"--background:\s*(#\w+)", css).group(1), re.search(r"--card:\s*(#\w+)", css).group(1)):
        lf = _luminance_hex(fond)
        for couleur in (destructif, relancer):
            lt = _luminance(couleur)
            assert (max(lt, lf) + 0.05) / (min(lt, lf) + 0.05) >= 4.5, (couleur, fond)
