from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from src.api import auth, conversations, endpoints, notes
from src.db.init_db import init_db
from src.db.models import Base
from src.db.session import SessionLocal, engine
from src.monitoring.api_metrics import DB_CONNECTION_STATUS
from src.monitoring.logger import logger


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("🚀 Démarrage de l'API : initialisation de la base...")
    try:
        Base.metadata.create_all(bind=engine)
        init_db()
    except Exception as e:
        # Ne bloque pas le démarrage (tests sans DB, DB pas encore prête...)
        logger.warning(f"⚠️ Initialisation de la DB impossible (DB inaccessible ?) : {e}")
    yield


app = FastAPI(
    title="QHSE Air Bot API",
    description="API REST pour consulter les données QHSE (Qualité Air, Réglementation, Accidents)",
    version="1.0.0",
    lifespan=lifespan,
)

# Instrumentation Prometheus (métriques API)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=True)

app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(notes.router)
app.include_router(endpoints.router)


@app.get("/")
def read_root():
    return {"message": "Bienvenue sur l'API QHSE Air Bot. Consultez /docs pour la documentation."}


@app.get("/health")
def health_check():
    """Vérifie l'état de l'API et de la connexion BDD"""
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        DB_CONNECTION_STATUS.set(1)
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        DB_CONNECTION_STATUS.set(0)
        logger.warning(f"⚠️ Health check : DB inaccessible ({e})")
        return {"status": "degraded", "db": "disconnected"}
    finally:
        db.close()
