"""The processing chain for one ticket: classify, route, retrieve, generate, validate.

Week-two day-one skeleton. Only ingest exists, so every ticket escalates with a reason that says
so. Later stages replace the body of process() without changing its contract: one Ticket in,
exactly one Result out.
"""

from src.models import Result, Ticket


def process(ticket: Ticket) -> Result:
    reason = "Escalated: automated answering is not built yet, so a person should handle this ticket."
    if ticket.parse_warnings:
        reason += f" Ingest repaired this ticket: {', '.join(ticket.parse_warnings)}."
    return Result(ticket_id=ticket.ticket_id, channel=ticket.channel, action="escalate", reason=reason)
