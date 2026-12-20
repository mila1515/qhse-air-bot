"""Fonctions partagées par les rapports Evidently (qualité & dérive)."""
import os
from pathlib import Path
from typing import Optional

import pandas as pd
from evidently.ui.workspace import RemoteWorkspace

from src.monitoring.logger import logger

BASE_DIR = Path(__file__).resolve().parents[2]
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORT_DIR = BASE_DIR / "src" / "data_monitoring" / "reports"

# Taille max envoyée à l'UI Evidently (au-delà : erreur 413 "payload too large")
MAX_ROWS = 2000


def load_processed(filename: str) -> Optional[pd.DataFrame]:
    """Charge un CSV de data/processed, ou None s'il n'existe pas."""
    path = PROCESSED_DIR / filename
    if not path.exists():
        logger.warning(f"⚠️ [Evidently] Fichier de données introuvable : {path}")
        return None
    return pd.read_csv(path)


def sample_if_large(df: pd.DataFrame, max_rows: int = MAX_ROWS) -> pd.DataFrame:
    """Échantillonne le DataFrame pour limiter la taille du rapport."""
    if len(df) <= max_rows:
        return df
    logger.info(f"[Evidently] Dataset volumineux ({len(df)} lignes) : échantillonnage à {max_rows}.")
    return df.sample(n=max_rows, random_state=42)


def split_reference_current(df: pd.DataFrame, ratio: float = 0.5):
    """Coupe le dataset (supposé trié dans le temps) en référence / courant."""
    split_index = int(len(df) * ratio)
    return df.iloc[:split_index], df.iloc[split_index:]


def publish_report(report_result, project_name: str, fallback_filename: str) -> None:
    """
    Envoie le rapport au service Evidently UI (EVIDENTLY_SERVICE_URL).
    En cas d'échec (service absent, payload refusé...), sauvegarde le rapport en HTML local.
    """
    service_url = os.getenv("EVIDENTLY_SERVICE_URL", "http://localhost:8102")
    try:
        ws = RemoteWorkspace(service_url)
        existing = ws.search_project(project_name)
        project = existing[0] if existing else ws.create_project(project_name)
        ws.add_run(project.id, report_result)
        logger.info(f"📤 [Evidently] Rapport envoyé (projet '{project_name}') sur {service_url}")
    except Exception as e:
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        report_path = REPORT_DIR / fallback_filename
        report_result.save_html(str(report_path))
        logger.warning(f"⚠️ [Evidently] Envoi impossible ({e}). Rapport sauvegardé : {report_path}")
