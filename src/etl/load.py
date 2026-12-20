from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.db.models import AccidentARIA, ArticleCodeTravail, GuideINRS, MesureWAQI
from src.db.session import Base, SessionLocal, engine
from src.monitoring.logger import logger
from src.monitoring.metrics import record_processed_rows, record_etl_success, update_aqi_gauge

# Nombre d'accidents ARIA chargés (les plus récents : le CSV est trié par date décroissante)
ARIA_MAX_ROWS = 1000


def clean_text(value, max_len: Optional[int] = None) -> Optional[str]:
    """Convertit une cellule pandas en texte : NaN/vide -> None (et non la chaîne "nan")."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    return text[:max_len] if max_len else text


class DataLoader:
    """Charge les données transformées en base de données"""

    def __init__(self, db: Optional[Session] = None, processed_dir: Path = Path("data/processed")):
        self.processed_dir = processed_dir
        if db is None:
            # Création des tables si elles n'existent pas
            Base.metadata.create_all(bind=engine)
            db = SessionLocal()
        self.db: Session = db

    def load_code_travail(self):
        """Charge les articles Code du Travail"""
        input_file = self.processed_dir / "code_travail_cleaned.csv"
        if not input_file.exists():
            return

        logger.info("💾 Chargement Code du Travail en BDD...")
        df = pd.read_csv(input_file)
        
        count = 0
        for _, row in df.iterrows():
            # Upsert (Insert ou Update si existe déjà)
            existing = self.db.query(ArticleCodeTravail).filter_by(article_ref=row['article_ref']).first()
            
            data = {
                "article_ref": row['article_ref'],
                "titre": row['titre'],
                "contenu": row['contenu'],
                "url": row['url'],
                "source": row['source'],
                "processed_at": pd.to_datetime(row['processed_at'])
            }
            
            if existing:
                for key, value in data.items():
                    setattr(existing, key, value)
            else:
                article = ArticleCodeTravail(**data)
                self.db.add(article)
                count += 1
        
        self.db.commit()
        logger.info(f"✅ Code du Travail: {count} nouveaux articles insérés (Total traité: {len(df)})")
        record_processed_rows('cdtn', 'load', count)

    def load_inrs(self):
        """Charge les guides INRS"""
        input_file = self.processed_dir / "inrs_cleaned.csv"
        if not input_file.exists():
            return

        logger.info("💾 Chargement INRS en BDD...")
        df = pd.read_csv(input_file)
        
        count = 0
        for _, row in df.iterrows():
            existing = self.db.query(GuideINRS).filter_by(url=row['url']).first()
            
            data = {
                "titre": row['titre'],
                "url": row['url'],
                "source": row['source'],
                "processed_at": pd.to_datetime(row['processed_at'])
            }
            
            if existing:
                for key, value in data.items():
                    setattr(existing, key, value)
            else:
                guide = GuideINRS(**data)
                self.db.add(guide)
                count += 1
                
        self.db.commit()
        logger.info(f"✅ INRS: {count} nouveaux guides insérés")
        record_processed_rows('inrs', 'load', count)

    def load_aria(self):
        """
        Charge les accidents ARIA les plus récents.
        Dédoublonnage sur l'URL de la fiche ARIA (unique par accident) : seuls les
        accidents absents de la base sont insérés, l'ETL peut donc tourner tous les jours.
        """
        input_file = self.processed_dir / "aria_cleaned.csv"
        if not input_file.exists():
            return

        logger.info("💾 Chargement ARIA en BDD...")
        df = pd.read_csv(input_file, nrows=ARIA_MAX_ROWS, low_memory=False)

        urls = {u for u in (clean_text(v) for v in df.get("url", [])) if u}
        existing_urls = {
            url for (url,) in self.db.query(AccidentARIA.url).filter(AccidentARIA.url.in_(urls))
        } if urls else set()

        objects = []
        skipped_no_url = 0
        for _, row in df.iterrows():
            url = clean_text(row.get("url"))
            if url is None:
                skipped_no_url += 1
                continue
            if url in existing_urls:
                continue
            existing_urls.add(url)  # évite aussi les doublons à l'intérieur du fichier

            date_evt = pd.to_datetime(row.get("date_event"), errors="coerce")
            objects.append(AccidentARIA(
                date_event=None if pd.isna(date_evt) else date_evt.date(),
                commune=clean_text(row.get("commune"), 255),
                departement=clean_text(row.get("departement"), 50),
                type_accident=clean_text(row.get("type_accident"), 255),
                matieres=clean_text(row.get("matieres")),
                contenu=clean_text(row.get("contenu")) or "",
                causes=clean_text(row.get("causes_profondes")),
                url=url,
                processed_at=pd.to_datetime(row["processed_at"]),
            ))

        if skipped_no_url:
            logger.warning(f"⚠️ ARIA: {skipped_no_url} lignes ignorées (URL manquante, dédoublonnage impossible)")

        self.db.add_all(objects)
        self.db.commit()
        logger.info(f"✅ ARIA: {len(objects)} nouveaux accidents insérés ({len(df) - len(objects)} déjà présents ou ignorés)")
        record_processed_rows('aria', 'load', len(objects))

    def remove_aria_duplicates(self) -> int:
        """
        Supprime les doublons ARIA déjà en base (même URL), en gardant la ligne la plus ancienne.
        Corrige les données insérées avant le dédoublonnage. Retourne le nombre de lignes supprimées.
        """
        keep_ids = select(func.min(AccidentARIA.id)).group_by(AccidentARIA.url).scalar_subquery()
        deleted = (
            self.db.query(AccidentARIA)
            .filter(AccidentARIA.url.isnot(None), AccidentARIA.id.not_in(keep_ids))
            .delete(synchronize_session=False)
        )
        self.db.commit()
        logger.info(f"🧹 ARIA: {deleted} doublons supprimés")
        return deleted

    def load_waqi(self):
        """Charge les données WAQI"""
        input_file = self.processed_dir / "waqi_cleaned.csv"
        if not input_file.exists():
            return

        logger.info("💾 Chargement WAQI en BDD...")
        df = pd.read_csv(input_file)
        df = df.replace({"aqi": {"-": None, "": None}})

        def safe_aqi(value):
            if value is None or (isinstance(value, float) and pd.isna(value)):
                return None
            try:
                aqi_int = int(float(value))
            except Exception:
                return None
            if aqi_int < 0 or aqi_int > 500:
                return None
            return aqi_int
        
        objects = []
        for _, row in df.iterrows():
            aqi_value = safe_aqi(row.get('aqi'))
            objects.append(MesureWAQI(
                ville=row['ville_recherchee'],
                station=row['station_nom'],
                aqi=aqi_value,
                niveau_risque=row['niveau_risque'],
                conseil_qhse=row['conseil_qhse'],
                pm25=row['pm25'] if pd.notna(row['pm25']) else None,
                pm10=row['pm10'] if pd.notna(row['pm10']) else None,
                no2=row['no2'] if pd.notna(row['no2']) else None,
                o3=row['o3'] if pd.notna(row['o3']) else None,
                processed_at=pd.to_datetime(row['processed_at'])
            ))
            
            # Mise à jour métrique AQI temps réel
            if aqi_value is not None:
                update_aqi_gauge(row['ville_recherchee'], aqi_value)
            
        self.db.add_all(objects)
        self.db.commit()
        logger.info(f"✅ WAQI: {len(objects)} relevés insérés")
        record_processed_rows('waqi', 'load', len(objects))

    def load_all(self):
        """Charge toutes les sources."""
        self.load_code_travail()
        self.load_inrs()
        self.load_waqi()
        self.load_aria()

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

if __name__ == "__main__":
    with DataLoader() as loader:
        loader.load_all()
    record_etl_success()
