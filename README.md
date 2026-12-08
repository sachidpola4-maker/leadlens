# LeadLens

Clean a messy sales lead list, then search it by meaning instead of keywords.

I run outbound email campaigns, and every lead list I get has the same
problems: duplicate people, broken email addresses, and no good way to find
"the companies like this one" without scrolling a spreadsheet. LeadLens fixes
the list on import and adds semantic search on top of it.

**Stack:** Python, FastAPI, SQLite, NumPy, sentence-transformers, JavaScript, CSS, pytest

## Screenshot

![LeadLens after importing the sample file and searching for heating and air conditioning repair](docs/search.png)

Shown running in keyword fallback mode. With the sentence-transformers model
the ranking is by meaning, so the scores differ.

## What it does

1. **Import.** Upload a CSV. Names and emails are normalized, broken emails
   are dropped, and duplicates are removed, including the same person listed
   under two different email addresses.
2. **Search.** Type what you're looking for in plain English, like
   "companies that fix air conditioners". Leads are ranked by how close their
   meaning is to the query, so an HVAC company matches even though the words
   are different.
3. **Export.** Download the cleaned list as a CSV for a spreadsheet or an
   outreach tool.

## Run it

```bash
pip install -r requirements.txt
python run.py
```

Open http://127.0.0.1:8000 and import `sample_leads.csv` (20 made-up leads
with duplicates and bad emails planted in it).

The first start downloads a small AI model (about 90 MB). To skip the model
and use plain keyword matching instead:

```bash
LEADLENS_EMBEDDER=hashing python run.py        # Mac / Linux
set LEADLENS_EMBEDDER=hashing && python run.py  # Windows
```

Run the tests:

```bash
python -m pytest
```

## How search works

Each lead is turned into one sentence ("Owner at Brightside HVAC. Home
Services. Residential heating and air conditioning repair") and passed
through a sentence-transformers model, which returns 384 numbers that
represent its meaning. That list of numbers is called an embedding and is
stored in SQLite next to the lead.

A search embeds the query the same way, then compares it with every stored
embedding using cosine similarity (a dot product, since the vectors are
normalized). The highest scores are the closest meanings.

## How it is put together

```
app/cleaning.py     rules for fixing and de-duplicating leads (no database)
app/embeddings.py   text to vectors, and ranking by similarity
app/db.py           SQLite tables and queries
app/main.py         API routes
static/             the web page: index.html, style.css, app.js
tests/              33 tests
sample_leads.csv    fake data to try it with
```

A good order to read the code: `cleaning.py`, then `tests/test_cleaning.py`,
then `embeddings.py`, `db.py`, `main.py`, and last `static/app.js`.

## Design decisions

**Duplicates are checked two ways.** By email, and by person name plus
company name. Company names are compared with suffixes and punctuation
stripped, so "Acme, Inc." and "ACME" count as the same company. Two people
with the same name and no company listed are kept as separate people, since
there's no evidence they are the same person.

**A test caught a real bug here.** Importing the same file twice was supposed
to add nothing, but one lead slipped through: a person already in the
database who showed up again under a new email. The duplicate check only
knew about people in the current file. The fix was to load the people already
saved and check against those too.

**The embedder is swappable.** `embeddings.py` has two classes with the same
`embed()` method: the real sentence-transformers model, and a simple
word-hashing one. The tests use the hashing one so they run in under a second
with no downloads.

**Switching models re-embeds everything.** Vectors from different models
can't be compared. The database stores which embedder made its vectors, and
if the app starts with a different one it rebuilds them all.

**Vectors live in SQLite as raw bytes.** Search loads them into one NumPy
matrix and does a single matrix multiply. That is fast up to tens of
thousands of leads and keeps the project to one database file.

**The page uses textContent, never innerHTML.** A lead named
`<script>...` is displayed as text instead of running.

## What I would improve next

- Fuzzy name matching ("Jon Smith" vs "John Smith").
- Real email verification through a verification API.
- A vector index (FAISS or sqlite-vec) for lists over 100,000 leads.
- Filters that combine with search, like industry or title.
- Pull lead lists straight from Google Sheets.

## Note on tooling

Built with an AI-assisted workflow (Claude) for scaffolding and code review.
