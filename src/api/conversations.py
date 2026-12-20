from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from src.api import models as schemas
from src.api.auth import get_current_user
from src.db.models import Conversation, Message, User
from src.db.session import get_db
from src.monitoring.logger import logger
from src.rag.pipeline.rag_chain import rag_pipeline

router = APIRouter(prefix="/conversations", tags=["Conversations"])

DEFAULT_TITLES = {"Nouvelle conversation", "Nouvelle discussion"}
MAX_TITLE_LENGTH = 50
RAG_ERROR_MESSAGE = "Désolé, je n'ai pas pu traiter votre demande. Veuillez réessayer plus tard."


def get_owned_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Conversation:
    """Dépendance : retourne la conversation si elle appartient à l'utilisateur, sinon 404."""
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


def _make_title(question: str) -> str:
    if len(question) <= MAX_TITLE_LENGTH:
        return question
    return question[: MAX_TITLE_LENGTH - 3] + "..."


@router.get("/", response_model=List[schemas.ConversationRead])
def get_conversations(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Récupère toutes les conversations de l'utilisateur connecté"""
    return (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )


@router.get("/{conversation_id}", response_model=schemas.ConversationRead)
def get_conversation(conv: Conversation = Depends(get_owned_conversation)):
    """Récupère les détails d'une conversation"""
    return conv


@router.post("/", response_model=schemas.ConversationRead)
def create_conversation(
    conversation: schemas.ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Crée une nouvelle conversation"""
    new_conv = Conversation(title=conversation.title, user_id=current_user.id)
    db.add(new_conv)
    db.commit()
    db.refresh(new_conv)
    return new_conv


@router.delete("/{conversation_id}")
def delete_conversation(
    conv: Conversation = Depends(get_owned_conversation),
    db: Session = Depends(get_db),
):
    """Supprime une conversation"""
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted"}


@router.patch("/{conversation_id}", response_model=schemas.ConversationRead)
def update_conversation(
    conversation_update: schemas.ConversationUpdate,
    conv: Conversation = Depends(get_owned_conversation),
    db: Session = Depends(get_db),
):
    """Met à jour une conversation (titre ou statut)"""
    if conversation_update.title is not None:
        conv.title = conversation_update.title
    if conversation_update.status is not None:
        conv.status = conversation_update.status

    conv.updated_at = func.now()
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/{conversation_id}/history", response_model=List[schemas.MessageRead])
def get_conversation_history(
    conv: Conversation = Depends(get_owned_conversation),
    db: Session = Depends(get_db),
):
    """Récupère l'historique des messages d'une conversation"""
    return (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )


@router.post("/{conversation_id}/messages", response_model=schemas.MessageRead)
def add_message(
    message: schemas.MessageCreate,
    conv: Conversation = Depends(get_owned_conversation),
    db: Session = Depends(get_db),
):
    """Ajoute un message à une conversation (usage interne, pour l'historique)"""
    new_msg = Message(content=message.content, sender=message.sender, conversation_id=conv.id)
    db.add(new_msg)
    conv.updated_at = func.now()
    db.commit()
    db.refresh(new_msg)
    return new_msg


@router.post("/{conversation_id}/chat", response_model=schemas.MessageRead)
def chat_conversation(
    query: schemas.ChatQuery,
    conv: Conversation = Depends(get_owned_conversation),
    db: Session = Depends(get_db),
):
    """Envoie un message, obtient la réponse RAG et sauvegarde les deux messages."""
    db.add(Message(content=query.question, sender="user", conversation_id=conv.id))

    try:
        rag_response = rag_pipeline.query(query.question)
    except Exception as e:
        logger.error(f"❌ Erreur RAG (conversation {conv.id}) : {e}")
        rag_response = RAG_ERROR_MESSAGE

    bot_msg = Message(content=rag_response, sender="assistant", conversation_id=conv.id)
    db.add(bot_msg)

    if conv.title in DEFAULT_TITLES:
        conv.title = _make_title(query.question)
    conv.updated_at = func.now()

    db.commit()
    db.refresh(bot_msg)
    return bot_msg
