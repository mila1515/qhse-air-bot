import httpx
from src.frontend.utils.session import API_URL, get_api_headers
from src.monitoring.logger import logger

# Timeout étendu pour les réponses RAG (120s)
TIMEOUT = 120.0

def send_chat_message(conversation_id: int, message: str) -> httpx.Response:
    """
    Envoie un message au backend pour une conversation donnée.
    Retourne l'objet Response brut (httpx) pour que l'appelant gère le status_code et le json().
    """
    url = f"{API_URL}/conversations/{conversation_id}/chat"
    try:
        return httpx.post(url, json={"question": message}, headers=get_api_headers(), timeout=TIMEOUT)
    except httpx.RequestError as e:
        # On logge puis on relance : la vue affiche l'erreur réseau
        logger.error(f"Erreur lors de l'envoi du message chat: {e}")
        raise
