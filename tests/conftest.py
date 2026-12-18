"""Réglages communs aux tests."""
import pytest

import httpx

from app import carddav, lieux


@pytest.fixture(autouse=True)
def sans_pauses(monkeypatch):
    # Les nouveaux essais CardDAV après un raté du serveur se font sans attendre dans les tests
    monkeypatch.setattr(carddav.CardDAV, "PAUSES", (0, 0, 0))


@pytest.fixture(autouse=True)
def sans_pause_de_refus():
    # Chaque test repart sans pause après refus ni découverte retenue
    carddav._refus.clear()
    carddav._decouverts.clear()
    yield




@pytest.fixture(autouse=True)
def sans_nominatim(monkeypatch):
    """3.24 : jamais de vrai Nominatim dans les tests. Jusqu'en 3.23.0 le User-Agent accentué faisait échouer chaque
    demande avant l'envoi, ce qui cachait que la passe de nuit des tests l'appelait vraiment ; depuis la 3.23.1 elle
    partait sur Internet. Les tests qui veulent la vraie fonction la prennent avant (`lieux._appel_reel` à l'import)."""
    def coupe(base):
        def appeler(params):
            raise httpx.ConnectError("réseau coupé dans les tests")
        return appeler
    monkeypatch.setattr(lieux, "_appel_reel", coupe)
