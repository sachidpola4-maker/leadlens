from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.embeddings import HashingEmbedder
from app.main import create_app

SAMPLE = (Path(__file__).resolve().parent.parent / "sample_leads.csv").read_text()

SMALL = """name,email,company,title,industry,description
Devon Clarke,devon@clarke.example,Clarke Plumbing,Owner,Home Services,Emergency plumbing and water heaters
Jake Morrison,jake@morrison.example,Morrison Solar,Sales,Energy,Rooftop solar panel installation
Priya Nair,priya@northpeak.example,Northpeak HR,Founder,Human Resources,Fractional HR and payroll
"""


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture
def client(db_path):
    # Tests use the keyword embedder so they run in a second with no downloads.
    return TestClient(create_app(db_path, embedder=HashingEmbedder()))


def upload(client, text):
    return client.post("/import", content=text, headers={"Content-Type": "text/csv"})


def test_import_reports_what_was_cleaned(client):
    response = upload(client, SAMPLE)
    assert response.status_code == 200
    # 20 rows: 2 duplicates (Maria by email, Priya by name + company),
    # 2 bad emails (no domain ending, double @), 1 row with no name.
    assert response.json() == {
        "kept": 15, "invalid_email": 2, "duplicates": 2, "missing_name": 1,
        "total_in_database": 15,
    }


def test_importing_the_same_file_twice_adds_nothing(client):
    upload(client, SAMPLE)
    again = upload(client, SAMPLE).json()
    assert again["kept"] == 0
    assert again["total_in_database"] == 15


def test_leads_are_cleaned_and_have_no_raw_vectors(client):
    upload(client, "name,email\n  jANE doe , Jane@ACME.com \n")
    leads = client.get("/leads").json()
    assert leads[0]["name"] == "Jane Doe"
    assert leads[0]["email"] == "jane@acme.com"
    assert "embedding" not in leads[0]


def test_search_ranks_the_relevant_lead_first(client):
    upload(client, SMALL)
    results = client.get("/search", params={"q": "solar panel installation"}).json()
    assert results[0]["company"] == "Morrison Solar"
    assert results[0]["score"] >= results[1]["score"]
    assert "embedding" not in results[0]

    results = client.get("/search", params={"q": "payroll and HR"}).json()
    assert results[0]["company"] == "Northpeak HR"


def test_search_limit(client):
    upload(client, SMALL)
    assert len(client.get("/search", params={"q": "home", "limit": 2}).json()) == 2


def test_search_with_no_leads_or_no_text(client):
    assert client.get("/search", params={"q": "anything"}).json() == []
    assert client.get("/search", params={"q": "   "}).status_code == 400


def test_bad_uploads_are_rejected(client):
    assert upload(client, "company,title\nAcme,Owner\n").status_code == 400     # no name/email
    assert upload(client, "").status_code == 400
    assert upload(client, b"\xff\xfe\x00bad bytes").status_code == 400          # not UTF-8
    assert client.get("/leads").json() == []


def test_excel_style_csv_with_bom_and_caps_headers(client):
    response = upload(client, "﻿Name,Email,Company\nJane Doe,jane@acme.com,Acme\n")
    assert response.json()["kept"] == 1


def test_export_round_trips(client):
    upload(client, SAMPLE)
    exported = client.get("/export.csv")
    assert exported.headers["content-type"].startswith("text/csv")
    assert exported.text.splitlines()[0] == "name,email,company,title,industry,description"
    assert len(exported.text.splitlines()) == 16            # header + 15 leads

    # A cleaned export has nothing left to clean.
    client.delete("/leads")
    assert upload(client, exported.text).json() == {
        "kept": 15, "invalid_email": 0, "duplicates": 0, "missing_name": 0,
        "total_in_database": 15,
    }


def test_clear(client):
    upload(client, SMALL)
    assert client.delete("/leads").json() == {"deleted": True}
    assert client.get("/leads").json() == []


class OtherEmbedder(HashingEmbedder):
    """Stands in for 'the user switched to a different model'."""
    name = "hashing-64"

    def __init__(self):
        super().__init__(dim=64)


def test_switching_embedders_reembeds_existing_leads(db_path):
    first = TestClient(create_app(db_path, embedder=HashingEmbedder()))
    upload(first, SMALL)

    # Restart the app on the same database with a different embedder. Old
    # 256-number vectors can't be compared with new 64-number ones, so the
    # app must rebuild them or search would crash.
    second = TestClient(create_app(db_path, embedder=OtherEmbedder()))
    assert second.get("/info").json() == {"embedder": "hashing-64"}
    results = second.get("/search", params={"q": "emergency plumbing"}).json()
    assert results[0]["company"] == "Clarke Plumbing"


def test_pages_and_static_files_are_served(client):
    assert "LeadLens" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200
