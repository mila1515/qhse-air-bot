from evidently import Report
from evidently.presets import DataSummaryPreset

from src.data_monitoring.common import load_processed, publish_report, sample_if_large
from src.monitoring.logger import logger


def run_aria_quality():
    """
    Rapport de qualité (Data Quality) des données ARIA :
    complétude des champs (ex : combien d'accidents ont une localisation ?).
    """
    df = load_processed("aria_cleaned.csv")
    if df is None:
        return

    logger.info("Analyse de la qualité des données ARIA en cours...")
    report_result = Report(metrics=[DataSummaryPreset()]).run(
        reference_data=None, current_data=sample_if_large(df)
    )
    publish_report(report_result, "ARIA Monitoring", "aria_quality_report.html")


if __name__ == "__main__":
    run_aria_quality()
