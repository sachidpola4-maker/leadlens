"""LeadLens API: import a lead list, clean it, and search it by meaning."""

import csv
import io
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import db
from .cleaning import FIELDS, clean_leads
from .embeddings import get_embedder, lead_text, top_matches

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024   # 5 MB is tens of thousands of leads


def create_app(db_path: str | None = None, embedder=None) -> FastAPI:
    db_path = db_path or os.environ.get("LEADLENS_DB", "leadlens.db")
    embedder = embedder or get_embedder()
    db.init(db_path)
    reembed_if_embedder_changed(db_path, embedder)

    app = FastAPI(title="LeadLens")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.post("/import")
    async def import_csv(request: Request):
        """Body is the raw text of a CSV file with a header row."""
        raw = await request.body()
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File is larger than 5 MB.")
        try:
            text = raw.decode("utf-8-sig")   # utf-8-sig drops Excel's hidden BOM
        except UnicodeDecodeError:
            raise HTTPException(400, "File must be UTF-8 text.")

        reader = csv.DictReader(io.StringIO(text))
        headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
        if not {"name", "email"} <= headers:
            raise HTTPException(400, "CSV needs at least 'name' and 'email' columns.")

        conn = db.connect(db_path)
        try:
            report = clean_leads(
                list(reader),
                already_seen_emails=db.existing_emails(conn),
                already_seen_people=db.existing_people(conn),
            )
            if report.leads:
                vectors = embedder.embed([lead_text(lead) for lead in report.leads])
                with conn:   # all the new leads save together or not at all
                    db.insert_leads(conn, report.leads, vectors)
            total = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        finally:
            conn.close()
        return report.summary() | {"total_in_database": total}

    @app.get("/leads")
    def leads(limit: int = 100):
        conn = db.connect(db_path)
        try:
            rows = db.all_leads(conn)
        finally:
            conn.close()
        return [db.to_public(lead) for lead in rows[: max(1, min(limit, 1000))]]

    @app.get("/search")
    def search(q: str, limit: int = 10):
        query = q.strip()
        if not query:
            raise HTTPException(400, "Search text is empty.")
        conn = db.connect(db_path)
        try:
            rows = db.all_leads(conn)
        finally:
            conn.close()

        query_vector = embedder.embed([query])[0]
        matches = top_matches(query_vector, db.vectors_of(rows), max(1, min(limit, 50)))
        return [db.to_public(rows[index]) | {"score": round(score, 4)} for index, score in matches]

    @app.get("/export.csv")
    def export():
        """The cleaned list as a CSV, ready for a spreadsheet or outreach tool."""
        conn = db.connect(db_path)
        try:
            rows = db.all_leads(conn)
        finally:
            conn.close()
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        return Response(
            out.getvalue(), media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="clean_leads.csv"'},
        )

    @app.delete("/leads")
    def clear():
        conn = db.connect(db_path)
        try:
            with conn:
                conn.execute("DELETE FROM leads")
        finally:
            conn.close()
        return {"deleted": True}

    @app.get("/info")
    def info():
        return {"embedder": embedder.name}

    @app.get("/")
    def home():
        return FileResponse(STATIC_DIR / "index.html")

    return app


def reembed_if_embedder_changed(db_path: str, embedder) -> None:
    """Vectors from two different models can't be compared with each other.

    The database remembers which embedder made its vectors. If the app starts
    with a different one, every lead is embedded again so search stays correct.
    """
    conn = db.connect(db_path)
    try:
        if db.get_meta(conn, "embedder") != embedder.name:
            rows = db.all_leads(conn)
            with conn:
                if rows:
                    vectors = embedder.embed([lead_text(lead) for lead in rows])
                    conn.executemany(
                        "UPDATE leads SET embedding = ? WHERE id = ?",
                        [(vector.tobytes(), lead["id"]) for lead, vector in zip(rows, vectors)],
                    )
                db.set_meta(conn, "embedder", embedder.name)
    finally:
        conn.close()
