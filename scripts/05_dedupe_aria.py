"""
Nettoyage ponctuel : supprime les accidents ARIA en double (même URL) déjà présents en base.
À lancer une fois après la mise à jour du chargement ARIA :  python scripts/05_dedupe_aria.py
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from src.etl.load import DataLoader  # noqa: E402

if __name__ == "__main__":
    with DataLoader() as loader:
        loader.remove_aria_duplicates()
