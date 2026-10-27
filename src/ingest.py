"""Normalise tickets from all four channels into one Ticket representation (A2).

Ingest never raises on a bad record. Anything it had to repair is listed in
Ticket.parse_warnings so later stages, and the decision log, can see it.

    python -m src.ingest --input Capstone_Pack/05_Datasets/validation_tickets.json
"""

import argparse
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from src.models import Channel, Ticket

MAX_TEXT_CHARS = 8000

CHANNEL_ALIASES: dict[str, Channel] = {
    "email": "email",
    "e_mail": "email",
    "mail": "email",
    "chat": "chat",
    "live_chat": "chat",
    "livechat": "chat",
    "docs_comment": "docs_comment",
    "doc_comment": "docs_comment",
    "docs": "docs_comment",
    "documentation": "docs_comment",
    "documentation_comment": "docs_comment",
    "forum": "forum",
    "community": "forum",
    "community_forum": "forum",
}

OPTIONAL_FIELDS = ("customer_id", "customer_name", "customer_tier", "customer_region", "language_fluency")

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_EMAIL_REPLY_HEADER = re.compile(r"^\s*On .+wrote:\s*$", re.IGNORECASE)
_EMAIL_SIGNATURE = re.compile(r"^\s*(--\s*|sent from my .+)$", re.IGNORECASE)
_FORUM_QUOTE = re.compile(r"^\s*\[quote[^\]]*\].*?\[/quote\]\s*", re.IGNORECASE | re.DOTALL)


def clean_text(value: str) -> str:
    """Unicode-normalise, drop control characters and collapse whitespace."""
    value = unicodedata.normalize("NFKC", value)
    value = _CONTROL.sub(" ", value)
    return re.sub(r"\s+", " ", value).strip()


def _strip_email(body: str) -> str:
    """Drop quoted history and signatures so a reply thread is read as its newest message."""
    kept = []
    for line in body.splitlines():
        if _EMAIL_REPLY_HEADER.match(line) or _EMAIL_SIGNATURE.match(line):
            break
        if not line.lstrip().startswith(">"):
            kept.append(line)
    return "\n".join(kept)


def _strip_forum(body: str) -> str:
    """Forum posts often open by quoting an earlier post; the customer's question follows it."""
    return _FORUM_QUOTE.sub("", body)


CHANNEL_CLEANERS = {"email": _strip_email, "forum": _strip_forum}


def _as_text(value: Any, field: str, warnings: list[str]) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        warnings.append(f"{field}_not_text")
        return json.dumps(value) if isinstance(value, (dict, list)) else str(value)
    return value


def _channel(value: Any, warnings: list[str]) -> Channel:
    key = re.sub(r"[\s-]+", "_", str(value or "").strip().lower())
    if key in CHANNEL_ALIASES:
        return CHANNEL_ALIASES[key]
    warnings.append(f"unknown_channel:{value!r}")
    return "unknown"


def _received_at(value: Any, warnings: list[str]) -> datetime | None:
    if not value:
        warnings.append("missing_received_at")
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        warnings.append("unparseable_received_at")
        return None


def _fallback_id(raw: Any, position: int) -> str:
    digest = hashlib.sha1(json.dumps(raw, sort_keys=True, default=str).encode()).hexdigest()[:10]
    return f"UNKNOWN-{position:04d}-{digest}"


def normalise(raw: Any, position: int = 0) -> Ticket:
    """Turn one raw record from any channel into a Ticket. Never raises."""
    warnings: list[str] = []
    if not isinstance(raw, dict):
        warnings.append(f"record_not_object:{type(raw).__name__}")
        body = clean_text(_as_text(raw, "record", []))[:MAX_TEXT_CHARS]
        return Ticket(ticket_id=_fallback_id(raw, position), channel="unknown", body=body, text=body,
                      original=raw, parse_warnings=warnings)

    ticket_id = clean_text(_as_text(raw.get("ticket_id"), "ticket_id", warnings))
    if not ticket_id:
        warnings.append("missing_ticket_id")
        ticket_id = _fallback_id(raw, position)

    channel = _channel(raw.get("channel"), warnings)
    subject = _as_text(raw.get("subject"), "subject", warnings)
    body = _as_text(raw.get("body"), "body", warnings)
    if channel in CHANNEL_CLEANERS:
        stripped = CHANNEL_CLEANERS[channel](body)
        if clean_text(stripped):  # a message that is nothing but quotes keeps its quotes
            body = stripped
    subject, body = clean_text(subject), clean_text(body)

    if not body:
        warnings.append("empty_body")
    text = ". ".join(part for part in (subject, body) if part)
    if len(text) > MAX_TEXT_CHARS:
        warnings.append("text_truncated")
        text = text[:MAX_TEXT_CHARS]

    optional = {}
    for field in OPTIONAL_FIELDS:
        value = clean_text(_as_text(raw.get(field), field, warnings))
        optional[field] = value or None

    return Ticket(
        ticket_id=ticket_id,
        channel=channel,
        subject=subject,
        body=body,
        text=text,
        received_at=_received_at(raw.get("received_at"), warnings),
        labels=raw.get("labels") if isinstance(raw.get("labels"), dict) else None,
        history=raw.get("history") if isinstance(raw.get("history"), dict) else None,
        original=raw,
        parse_warnings=warnings,
        **optional,
    )


def read_records(path: str | Path) -> list[Any]:
    """Read raw records from a JSON array, a {"tickets": [...]} object, or JSON Lines.

    A file that cannot be read at all raises, because there is nothing to process. A single bad
    line in a JSON Lines file is kept as a malformed record rather than stopping the run.
    """
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        records = []
        for line in text.splitlines():
            if line.strip():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    records.append(line)
        if not records:
            raise ValueError(f"{path} contains no JSON records")
        return records
    if isinstance(data, dict):
        data = data.get("tickets", [data])
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a list of tickets, found {type(data).__name__}")
    return data


def load_tickets(path: str | Path) -> list[Ticket]:
    return [normalise(raw, position) for position, raw in enumerate(read_records(path))]


def main() -> None:
    parser = argparse.ArgumentParser(description="Print one normalised ticket per channel.")
    parser.add_argument("--input", required=True, help="path to a tickets file")
    args = parser.parse_args()

    shown: set[str] = set()
    for ticket in load_tickets(args.input):
        if ticket.channel not in shown:
            shown.add(ticket.channel)
            print(ticket.model_dump_json(indent=2, exclude={"original", "labels", "history"}))


if __name__ == "__main__":
    main()
