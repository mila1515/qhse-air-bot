from src.frontend.services.api import api_request


def get_notes():
    """Récupère la liste des notes."""
    return api_request("GET", "/notes/")


def create_note(title, content):
    """Crée une nouvelle note."""
    return api_request("POST", "/notes/", json={"title": title, "content": content})


def delete_note(note_id):
    """Supprime une note."""
    return api_request("DELETE", f"/notes/{note_id}")
