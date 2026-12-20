from src.frontend.services.api import api_request


def get_conversations():
    """Récupère la liste des conversations de l'utilisateur."""
    return api_request("GET", "/conversations/")


def get_conversation(conversation_id):
    """Récupère les détails d'une conversation."""
    return api_request("GET", f"/conversations/{conversation_id}")


def create_conversation(title="Nouvelle conversation"):
    """Crée une nouvelle conversation."""
    return api_request("POST", "/conversations/", json={"title": title})


def get_conversation_history(conversation_id):
    """Récupère l'historique des messages d'une conversation."""
    return api_request("GET", f"/conversations/{conversation_id}/history")


def delete_conversation(conversation_id):
    """Supprime une conversation."""
    return api_request("DELETE", f"/conversations/{conversation_id}")


def update_conversation(conversation_id, title=None, status=None):
    """Met à jour une conversation (titre ou statut)."""
    payload = {}
    if title:
        payload["title"] = title
    if status:
        payload["status"] = status
    return api_request("PATCH", f"/conversations/{conversation_id}", json=payload)
