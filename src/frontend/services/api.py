"""Client HTTP commun vers l'API backend."""
from typing import Optional

import requests

from src.frontend.utils.session import API_URL, get_api_headers
from src.monitoring.logger import logger

# Timeout par défaut (connexion, lecture) en secondes, pour ne jamais bloquer l'UI
DEFAULT_TIMEOUT = (5, 30)


def api_request(method: str, path: str, auth: bool = True, **kwargs) -> Optional[requests.Response]:
    """
    Envoie une requête à l'API et retourne la réponse brute,
    ou None en cas d'erreur réseau (API injoignable, timeout...).
    """
    if auth:
        kwargs.setdefault("headers", get_api_headers())
    kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
    try:
        return requests.request(method, f"{API_URL}{path}", **kwargs)
    except requests.exceptions.RequestException as e:
        logger.error(f"Erreur réseau API ({method} {path}) : {e}")
        return None
