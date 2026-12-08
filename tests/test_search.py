import numpy as np

from app.embeddings import HashingEmbedder, lead_text, normalize, top_matches


def make_lead(**fields):
    base = {"title": "", "company": "", "industry": "", "description": ""}
    return base | fields


def test_vectors_are_unit_length():
    vectors = HashingEmbedder().embed(["emergency plumbing repair", "solar panels"])
    assert vectors.dtype == np.float32
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)


def test_embedding_is_deterministic():
    embedder = HashingEmbedder()
    assert np.array_equal(embedder.embed(["roof repair"]), embedder.embed(["roof repair"]))


def test_empty_text_does_not_divide_by_zero():
    vectors = HashingEmbedder().embed([""])
    assert not np.isnan(vectors).any()
    assert np.allclose(vectors, 0)


def test_normalize_leaves_zero_rows_alone():
    result = normalize(np.array([[3.0, 4.0], [0.0, 0.0]], dtype=np.float32))
    assert np.allclose(result, [[0.6, 0.8], [0.0, 0.0]])


def test_lead_text_skips_empty_parts():
    assert lead_text(make_lead(title="Owner", company="Acme", industry="Retail")) == "Owner at Acme. Retail"
    assert lead_text(make_lead(company="Acme")) == "Acme"


def test_closest_lead_ranks_first():
    embedder = HashingEmbedder()
    texts = [
        "Owner at Clarke Plumbing. Emergency plumbing and water heater replacement",
        "Founder at Northpeak HR. Fractional HR and payroll support",
        "Owner at Morrison Solar. Rooftop solar panel installation",
    ]
    vectors = embedder.embed(texts)
    query = embedder.embed(["solar panel installation"])[0]

    matches = top_matches(query, vectors, limit=3)
    assert matches[0][0] == 2                          # the solar company
    assert matches[0][1] > matches[1][1]               # scores are sorted
    assert [index for index, _ in matches] != [0, 1, 2]


def test_limit_and_empty_database():
    embedder = HashingEmbedder()
    vectors = embedder.embed(["a b", "b c", "c d"])
    query = embedder.embed(["b"])[0]
    assert len(top_matches(query, vectors, limit=2)) == 2
    assert top_matches(query, np.zeros((0, 0), dtype=np.float32), limit=5) == []
