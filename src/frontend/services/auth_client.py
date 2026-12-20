import streamlit as st

from src.frontend.services.api import api_request


def login_user(email, password):
    """Authentifie l'utilisateur et récupère le token JWT (OAuth2 : form-urlencoded, 'username' = email)."""
    response = api_request("POST", "/auth/login", auth=False, data={"username": email, "password": password})
    if response is None:
        st.error("Erreur de connexion à l'API (login).")
    return response


def register_user(email, password, username=None):
    """Crée un nouveau compte utilisateur. `username` n'est pas encore stocké par l'API."""
    response = api_request("POST", "/auth/register", auth=False, json={"email": email, "password": password})
    if response is None:
        st.error("Erreur de connexion à l'API (inscription).")
    return response


def get_current_user():
    """Récupère les informations de l'utilisateur connecté."""
    return api_request("GET", "/auth/me")
