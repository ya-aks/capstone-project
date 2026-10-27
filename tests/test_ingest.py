"""Ingest normalises every channel and never fails on a bad record (A2, A11)."""

import json

import pytest

from src.ingest import load_tickets, normalise, read_records

BASE = {
    "ticket_id": "T-1",
    "subject": "Cannot log in",
    "body": "Login fails with invalid credentials.",
    "received_at": "2026-03-14T09:22:00Z",
    "customer_id": "CUST-1",
    "customer_name": "Priya Sharma",
    "customer_tier": "business",
    "customer_region": "europe",
    "language_fluency": "fluent",
    "labels": {"intent": "authentication_failure"},
    "history": {"escalated": False},
}


@pytest.mark.parametrize("channel", ["email", "chat", "docs_comment", "forum"])
def test_each_channel_normalises_to_the_same_shape(channel):
    ticket = normalise({**BASE, "channel": channel, "subject": "" if channel == "chat" else BASE["subject"]})
    assert ticket.channel == channel
    assert ticket.ticket_id == "T-1"
    assert "invalid credentials" in ticket.text
    assert ticket.received_at.year == 2026
    assert ticket.parse_warnings == []
    assert ticket.original["channel"] == channel


@pytest.mark.parametrize("alias, expected", [("Live Chat", "chat"), ("E-mail", "email"),
                                             ("documentation comment", "docs_comment"), ("community", "forum")])
def test_channel_aliases(alias, expected):
    assert normalise({**BASE, "channel": alias}).channel == expected


def test_email_drops_quoted_history_and_signature():
    body = "My deploy fails.\n> earlier message\nOn Mon, Ana wrote:\nold thread\n--\nAna"
    ticket = normalise({**BASE, "channel": "email", "body": body})
    assert ticket.body == "My deploy fails."
    assert "old thread" in ticket.original["body"]


def test_email_that_is_only_a_quote_keeps_its_text():
    ticket = normalise({**BASE, "channel": "email", "body": "> please help with billing"})
    assert "billing" in ticket.body


def test_forum_drops_leading_quote():
    body = "[quote=bob]Has anyone seen this?[/quote] Same here, webhooks stopped firing."
    assert normalise({**BASE, "channel": "forum", "body": body}).body == "Same here, webhooks stopped firing."


def test_control_characters_and_odd_unicode_are_cleaned():
    ticket = normalise({**BASE, "channel": "chat", "body": "rate\x00 limit hit\x1b   again İ"})
    assert ticket.body == "rate limit hit again İ"


@pytest.mark.parametrize("raw, warning", [
    ({**BASE, "channel": "email", "body": ""}, "empty_body"),
    ({**BASE, "channel": "email", "body": None}, "empty_body"),
    ({**BASE, "channel": "fax"}, "unknown_channel:'fax'"),
    ({**BASE, "channel": "email", "ticket_id": None}, "missing_ticket_id"),
    ({**BASE, "channel": "email", "received_at": "yesterday"}, "unparseable_received_at"),
    ({**BASE, "channel": "email", "body": 12345}, "body_not_text"),
    ({**BASE, "channel": "email", "body": "x" * 20000}, "text_truncated"),
])
def test_malformed_fields_are_repaired_with_a_warning(raw, warning):
    ticket = normalise(raw)
    assert warning in ticket.parse_warnings
    assert ticket.ticket_id


@pytest.mark.parametrize("raw", [None, "just a string", 42, ["a", "list"]])
def test_non_object_records_become_unknown_tickets(raw):
    ticket = normalise(raw, position=3)
    assert ticket.channel == "unknown"
    assert ticket.ticket_id.startswith("UNKNOWN-0003-")
    assert ticket.parse_warnings[0].startswith("record_not_object")


def test_minimal_record():
    ticket = normalise({"body": "help"})
    assert ticket.text == "help"
    assert ticket.customer_tier is None


def test_read_records_accepts_array_wrapper_and_jsonl(tmp_path):
    array = tmp_path / "a.json"
    array.write_text(json.dumps([BASE, BASE]))
    wrapped = tmp_path / "w.json"
    wrapped.write_text(json.dumps({"tickets": [BASE]}))
    jsonl = tmp_path / "l.jsonl"
    jsonl.write_text(json.dumps(BASE) + "\nnot json\n\n" + json.dumps(BASE) + "\n")
    assert len(read_records(array)) == 2
    assert len(read_records(wrapped)) == 1
    assert len(load_tickets(jsonl)) == 3  # the bad line is kept as a malformed record


def test_unreadable_file_raises(tmp_path):
    empty = tmp_path / "empty.json"
    empty.write_text("   ")
    with pytest.raises(ValueError):
        read_records(empty)
