from evidently import Report
from evidently.presets import DataSummaryPreset

from src.data_monitoring.common import load_processed, publish_report
from src.monitoring.logger import logger


def run_waqi_quality():
    """
    Rapport de qualité (Data Quality) des données WAQI :
    valeurs manquantes, corrélations, statistiques descriptives.
    """
    df = load_processed("waqi_cleaned.csv")
    if df is None:
        return

    logger.info("Analyse de la qualité des données WAQI en cours...")
    report_result = Report(metrics=[DataSummaryPreset()]).run(reference_data=None, current_data=df)
    publish_report(report_result, "WAQI Monitoring", "waqi_quality_report.html")


if __name__ == "__main__":
    run_waqi_quality()
