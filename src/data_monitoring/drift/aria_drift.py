import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset

from src.data_monitoring.common import (
    load_processed,
    publish_report,
    sample_if_large,
    split_reference_current,
)
from src.monitoring.logger import logger


def run_aria_drift():
    """
    Rapport de dérive (Data Drift) des données ARIA (accidents) :
    changements de distribution des types d'accidents, localisations, etc.
    """
    df = load_processed("aria_cleaned.csv")
    if df is None:
        return

    # Échantillonnage pour limiter la taille du payload, puis tri chronologique
    df = sample_if_large(df)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"]).sort_values(by="date")

    reference_data, current_data = split_reference_current(df)
    if reference_data.empty or current_data.empty:
        logger.warning("⚠️ Pas assez de données pour l'analyse de dérive ARIA.")
        return

    logger.info("Analyse de la dérive ARIA en cours...")
    report_result = Report(metrics=[DataDriftPreset()]).run(
        reference_data=reference_data, current_data=current_data
    )
    publish_report(report_result, "ARIA Monitoring", "aria_drift_report.html")


if __name__ == "__main__":
    run_aria_drift()
