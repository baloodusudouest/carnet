"""3.6.2 (audit du 29/11/2026) : carnet reprend app/auth.py du socle, comme les autres applis maison.

Le cookie garde son nom (carnet_session). La clé de signature change (« carnet2-session| » → « carnet-session| ») :
les cookies propres à carnet émis avant la 3.6.2 ne valent plus, une seule fois (choix du propriétaire du 29/11/2026).
Le cookie commun posé par l'Anneau n'est pas touché : ouvert depuis l'Anneau, carnet reste ouvert."""
import hashlib
import hmac
import time
from pathlib import Path

from app.auth import COMMUN, Sessions

MDP = "essai-essai-essai"
SOCLE = Path(__file__).resolve().parents[1] / "app" / "auth.py"


def _signe(sel: bytes, corps: str) -> str:
    cle = hashlib.pbkdf2_hmac("sha256", MDP.encode(), sel, 200_000)
    return f"{corps}.{hmac.new(cle, corps.encode(), hashlib.sha256).hexdigest()}"


def test_nom_du_cookie_inchange():
    assert Sessions("carnet", MDP).cookie == "carnet_session"


def test_cookie_emis_et_relu():
    s = Sessions("carnet", MDP)
    assert s.connecte({s.cookie: s.creer()})
    assert not s.connecte({s.cookie: "0.1.abc"})


def test_ancien_cookie_de_carnet_refuse_une_fois():
    s = Sessions("carnet", MDP)
    ancien = _signe(b"carnet2-session|", f"0.{int(time.time()) + 3600}")
    assert not s.connecte({s.cookie: ancien})


def test_cookie_commun_de_l_anneau_toujours_accepte():
    s = Sessions("carnet", MDP)
    commun = _signe(b"maison-session|", f"0.{int(time.time()) + 3600}")
    assert s.connecte({COMMUN: commun})


def test_auth_identique_au_socle():
    """La copie ne doit pas être retouchée : toute évolution passe par le socle."""
    texte = SOCLE.read_text(encoding="utf-8")
    assert 'COOKIE = "carnet_session"' not in texte and "def __init__(self, appli: str, mot_de_passe: str" in texte
