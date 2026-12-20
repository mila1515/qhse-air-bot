import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.db.models import AccidentARIA, Base
from src.etl.load import DataLoader, clean_text


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def write_aria_csv(directory, rows):
    pd.DataFrame(rows).to_csv(directory / "aria_cleaned.csv", index=False)


def aria_row(num, **overrides):
    row = {
        "url": f"https://www.aria.developpement-durable.gouv.fr/accident/{num}/",
        "date_event": "2025-11-06",
        "commune": "LILLE",
        "departement": "59",
        "type_accident": "Fuite",
        "matieres": "Ammoniac",
        "contenu": "Résumé",
        "causes_profondes": "Défaut",
        "processed_at": "2025-12-01 10:00:00",
    }
    row.update(overrides)
    return row


@pytest.mark.parametrize("value, expected", [
    (float("nan"), None), (None, None), ("", None), ("nan", None), ("  texte ", "texte"), (59, "59"),
])
def test_clean_text(value, expected):
    assert clean_text(value) == expected


def test_load_aria_is_idempotent(db, tmp_path):
    write_aria_csv(tmp_path, [aria_row(1), aria_row(2), aria_row(2)])
    loader = DataLoader(db=db, processed_dir=tmp_path)

    loader.load_aria()
    loader.load_aria()  # 2e exécution (ex : ETL du lendemain) : aucune nouvelle ligne

    assert db.query(AccidentARIA).count() == 2


def test_load_aria_stores_null_instead_of_nan(db, tmp_path):
    write_aria_csv(tmp_path, [aria_row(1, matieres=None, causes_profondes=None)])
    DataLoader(db=db, processed_dir=tmp_path).load_aria()

    accident = db.query(AccidentARIA).one()
    assert accident.matieres is None
    assert accident.causes is None
    assert str(accident.date_event) == "2025-11-06"


def test_remove_aria_duplicates_keeps_oldest(db, tmp_path):
    url = "https://www.aria.developpement-durable.gouv.fr/accident/1/"
    db.add_all([AccidentARIA(url=url, contenu="a"), AccidentARIA(url=url, contenu="b"),
                AccidentARIA(url="https://autre/", contenu="c")])
    db.commit()

    deleted = DataLoader(db=db, processed_dir=tmp_path).remove_aria_duplicates()

    assert deleted == 1
    assert sorted(a.contenu for a in db.query(AccidentARIA)) == ["a", "c"]
