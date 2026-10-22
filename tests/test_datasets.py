"""Smoke tests that the supplied datasets load and match the schema the pipeline will rely on."""

import json
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).resolve().parent.parent / "Capstone_Pack" / "05_Datasets"


def load(name):
    with open(DATA_DIR / f"{name}.json", encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.parametrize("name", ["development_tickets", "validation_tickets"])
def test_tickets_have_required_fields(name):
    tickets = load(name)
    assert tickets
    for ticket in tickets:
        assert {"ticket_id", "channel", "body", "labels"} <= ticket.keys()
        assert ticket["channel"] in {"email", "chat", "docs_comment", "forum"}


def test_expected_doc_ids_resolve_to_corpus():
    doc_ids = {doc["doc_id"] for doc in load("documentation")}
    for ticket in load("development_tickets"):
        assert set(ticket["labels"]["expected_doc_ids"]) <= doc_ids, ticket["ticket_id"]
