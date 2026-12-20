from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api import models as schemas
from src.api.auth import get_current_user
from src.db.models import AccidentARIA, ArticleCodeTravail, GuideINRS, MesureWAQI
from src.db.session import get_db
from src.monitoring.logger import logger
from src.rag.pipeline.rag_chain import rag_pipeline

router = APIRouter(dependencies=[Depends(get_current_user)])

# Pagination commune à toutes les routes de lecture
Skip = Query(0, ge=0)
Limit = Query(100, ge=1, le=1000)

MAINTENANCE_MESSAGE = (
    "⚠️ **Maintenance en cours** : Mon assistant est en train d'être mis à jour "
    "pour intégrer les dernières données réglementaires et environnementales. "
    "Cette opération garantit la précision de mes réponses. "
    "Veuillez réessayer dans environ 10 à 20 minutes."
)


# --- Endpoints métier (C5 : API REST) ---

@router.get("/articles/", response_model=List[schemas.ArticleRead], tags=["Code du Travail"])
def read_articles(skip: int = Skip, limit: int = Limit, db: Session = Depends(get_db)):
    """Récupère la liste des articles de loi (Code du Travail)"""
    return db.query(ArticleCodeTravail).offset(skip).limit(limit).all()


@router.get("/guides/", response_model=List[schemas.GuideRead], tags=["Guides INRS"])
def read_guides(skip: int = Skip, limit: int = Limit, db: Session = Depends(get_db)):
    """Récupère les guides INRS"""
    return db.query(GuideINRS).offset(skip).limit(limit).all()


@router.get("/accidents/", response_model=List[schemas.AccidentRead], tags=["Accidents ARIA"])
def read_accidents(skip: int = Skip, limit: int = Limit, db: Session = Depends(get_db)):
    """Récupère les accidents industriels (ARIA)"""
    return db.query(AccidentARIA).offset(skip).limit(limit).all()


@router.get("/waqi/", response_model=List[schemas.WaqiRead], tags=["Qualité de l'Air (WAQI)"])
def read_waqi(skip: int = Skip, limit: int = Limit, db: Session = Depends(get_db)):
    """Récupère les mesures de qualité de l'air"""
    return db.query(MesureWAQI).offset(skip).limit(limit).all()


# --- Endpoint SQL d'agrégation (C2 : extraction SQL avancée) ---

@router.get("/stats/risks", response_model=List[schemas.RiskStats], tags=["Statistiques"])
def get_risk_stats(db: Session = Depends(get_db)):
    """
    Compte le nombre de mesures par niveau de risque.
    Équivalent SQL : SELECT niveau_risque, COUNT(*) FROM mesures_waqi GROUP BY niveau_risque;
    """
    results = (
        db.query(MesureWAQI.niveau_risque, func.count(MesureWAQI.id))
        .group_by(MesureWAQI.niveau_risque)
        .all()
    )
    return [{"niveau_risque": niveau, "count": count} for niveau, count in results]


# --- Endpoint RAG (chatbot) ---

@router.post("/rag/chat", response_model=schemas.ChatResponse, tags=["Chatbot RAG 🤖"])
def chat_with_rag(query: schemas.ChatQuery):
    """
    Pose une question au module RAG (Retrieval-Augmented Generation).
    Sources : données BDD (WAQI, ARIA, Code du Travail) et documents PDF/TXT ingérés,
    avec bascule automatique vers un LLM de secours.
    """
    try:
        answer = rag_pipeline.query(query.question)
    except FileNotFoundError:
        # Index FAISS absent : ingestion pas encore effectuée
        raise HTTPException(status_code=503, detail=MAINTENANCE_MESSAGE)
    except Exception as e:
        logger.error(f"❌ Erreur RAG (/rag/chat) : {e}")
        raise HTTPException(status_code=500, detail="Erreur interne du service RAG.")

    return {"question": query.question, "answer": answer, "timestamp": datetime.now()}
