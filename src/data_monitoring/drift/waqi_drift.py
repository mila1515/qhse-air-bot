import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset

from src.data_monitoring.common import load_processed, publish_report, split_reference_current
from src.monitoring.logger import logger


def run_waqi_drift():
    """
    Rapport de dérive (Data Drift) des données WAQI.
    Simulation : la première moitié (chronologique) sert de référence, la seconde de données courantes.
    """
    df = load_processed("waqi_cleaned.csv")
    if df is None:
        return

    if "date_collecte" in df.columns:
        df["date_collecte"] = pd.to_datetime(df["date_collecte"], errors="coerce")
        df = df.sort_values(by="date_collecte")

    reference_data, current_data = split_reference_current(df)
    if reference_data.empty or current_data.empty:
        logger.warning("⚠️ Pas assez de données pour l'analyse de dérive WAQI.")
        return

    logger.info("Analyse de la dérive WAQI en cours...")
    report_result = Report(metrics=[DataDriftPreset()]).run(
        reference_data=reference_data, current_data=current_data
    )
    publish_report(report_result, "WAQI Monitoring", "waqi_drift_report.html")


if __name__ == "__main__":
    run_waqi_drift()
