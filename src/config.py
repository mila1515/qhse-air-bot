from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "your-secret-key-should-be-in-env"


class Settings(BaseSettings):
    # App
    APP_NAME: str = "QHSE Chatbot API"
    DEBUG: bool = True

    # Scraper
    SCRAPER_USER_AGENT: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    )
    SCRAPER_TIMEOUT: int = 10
    SCRAPER_DELAY: int = 2

    # Sources publiques
    CDTN_BASE_URL: str = "https://code.travail.gouv.fr/code-du-travail"
    INRS_BASE_URL: str = "https://www.inrs.fr"
    WAQI_BASE_URL: str = "https://api.waqi.info"

    # Clés API
    WAQI_API_TOKEN: str

    # Base de données
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: str = "5432"
    # URL complète optionnelle (prioritaire sur les variables POSTGRES_*)
    database_url_override: str | None = Field(default=None, validation_alias="DATABASE_URL")

    # Sécurité
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 heures

    # Compte administrateur créé au démarrage s'il n'existe pas
    ADMIN_EMAIL: str = "admin@gmail.com"
    ADMIN_PASSWORD: str = "admin"

    # OpenAI
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL_NAME: str = "gpt-4o"

    # DeepSeek (compatible OpenAI)
    DEEPSEEK_API_KEY: str | None = None
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL_NAME: str = "deepseek-chat"

    # RAG : "local" force les embeddings HuggingFace même si une clé OpenAI est présente
    RAG_EMBEDDING_PROVIDER: str = ""

    # Chemins
    BASE_DIR: Path = Path(__file__).resolve().parent.parent
    DATA_DIR: Path = BASE_DIR / "data"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def DATABASE_URL(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache
def get_settings() -> Settings:
    """Retourne une instance unique des paramètres (lue une seule fois)."""
    return Settings()
