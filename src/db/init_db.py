from src.api.security import get_password_hash
from src.config import get_settings
from src.db.models import User
from src.db.session import SessionLocal
from src.monitoring.logger import logger


def init_db() -> None:
    """Crée le compte administrateur (ADMIN_EMAIL / ADMIN_PASSWORD) s'il n'existe pas."""
    settings = get_settings()
    admin_email = settings.ADMIN_EMAIL

    if settings.ADMIN_PASSWORD == "admin":
        logger.warning("⚠️ Mot de passe admin par défaut : définissez ADMIN_PASSWORD dans le .env.")

    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == admin_email).first():
            logger.info(f"✅ L'utilisateur admin {admin_email} existe déjà.")
            return

        logger.info(f"👤 Création de l'utilisateur admin par défaut : {admin_email}")
        db.add(User(email=admin_email, hashed_password=get_password_hash(settings.ADMIN_PASSWORD)))
        db.commit()
        logger.info("✅ Utilisateur admin créé avec succès.")
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Erreur lors de l'initialisation de la DB : {e}")
    finally:
        db.close()
