from core.retrieval import search
from core.config import TEAM_COUNTRIES


def test_india_retrieval():
    results = search("Indian Antarctic Act", "India", k=3)

    assert results
    assert all(item["meta"]["country"] in TEAM_COUNTRIES["India"] for item in results)
    assert any(item["meta"]["country"] == "India" for item in results)


def test_uk_retrieval():
    results = search("Antarctic Act 1994", "UK", k=3)

    assert results
    assert all(item["meta"]["country"] in TEAM_COUNTRIES["UK"] for item in results)
    assert any(item["meta"]["country"] == "UK" for item in results)


def test_both_retrieval():
    results = search("Antarctic Treaty", "Both", k=6)

    assert results
    assert all(item["meta"]["country"] in TEAM_COUNTRIES["Both"] for item in results)
    assert any(item["meta"]["country"] == "International" for item in results)
