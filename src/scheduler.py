import os
import sys
import time

import schedule

# Permet de lancer `python src/scheduler.py` depuis la racine du projet
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.etl.pipeline import run_pipeline
from src.rag.pipeline.rag_chain import rag_pipeline
from src.monitoring.logger import logger

def etl_job():
    logger.info("⏰ [SCHEDULER] Déclenchement automatique du pipeline ETL (Collect & Load)...")
    try:
        run_pipeline()
    except Exception as e:
        logger.error(f"❌ [SCHEDULER] Erreur lors de l'exécution du pipeline ETL : {e}")

def ingestion_job():
    logger.info("⏰ [SCHEDULER] Déclenchement automatique de l'ingestion RAG (Vectorisation)...")
    try:
        rag_pipeline.ingest_data()
    except Exception as e:
        logger.error(f"❌ [SCHEDULER] Erreur lors de l'exécution de l'ingestion RAG : {e}")

ETL_TIME = "10:00"
INGESTION_TIME = "10:30"  # après l'ETL, pour indexer les données fraîches


def main():
    schedule.every().day.at(ETL_TIME).do(etl_job)
    schedule.every().day.at(INGESTION_TIME).do(ingestion_job)

    logger.info("⏳ Scheduler démarré.")
    logger.info(f"   - Pipeline ETL : tous les jours à {ETL_TIME}")
    logger.info(f"   - Ingestion RAG : tous les jours à {INGESTION_TIME}")

    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    main()
