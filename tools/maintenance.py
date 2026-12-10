import re

from database.db import get_connection
from room_request import room_mention_pattern

TICKET_STATUSES = {"open", "in_progress", "resolved", "cancelled"}


def _issue_key(description, room_name):
    normalized = " ".join(description.casefold().split()).rstrip(".!?")
    without_room = re.sub(r"(?:\bin\s+)?" + room_mention_pattern(room_name), "", normalized)
    if re.fullmatch(
        r"(?:the )?(?:ac|a/c|air conditioning|air conditioner) (?:is )?not working",
        " ".join(without_room.split()),
    ):
        return "ac not working"
    return normalized


def list_my_tickets(employee_id: int, ticket_id: int = 0, status: str = "") -> list[dict]:
    """Return recent maintenance tickets for the active employee."""
    query = """
        SELECT ticket_id, room_name, issue_description, status
        FROM maintenance_tickets LEFT JOIN rooms USING (room_id)
        WHERE employee_id = ?
    """
    params = [employee_id]
    if ticket_id:
        query += " AND ticket_id = ?"
        params.append(ticket_id)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY ticket_id DESC LIMIT 6"
    with get_connection() as connection:
        return [dict(row) for row in connection.execute(query, params)]


def create_maintenance_ticket(employee_id: int, customer_id: str, issue_description: str, room_name: str = None) -> str:
    """Create a maintenance ticket. Called only after confirmation."""
    if not room_name or not room_name.strip():
        return "Which room is the maintenance issue in?"
    with get_connection(write=True) as conn:
        cur = conn.cursor()
        cur.execute("SELECT employee_id FROM employees WHERE employee_id = ? AND customer_id = ?", (employee_id, customer_id))
        if not cur.fetchone():
            return "Employee not found."

        cur.execute("SELECT room_id FROM rooms WHERE room_name = ? COLLATE NOCASE", (room_name.strip(),))
        room = cur.fetchone()
        if not room:
            return "Room not found."
        room_id = room["room_id"]

        active_tickets = cur.execute("""
            SELECT ticket_id, issue_description FROM maintenance_tickets WHERE employee_id = ?
            AND room_id = ?
            AND status IN ('open', 'in_progress')
            ORDER BY ticket_id
        """, (employee_id, room_id))
        issue_key = _issue_key(issue_description, room_name)
        for ticket in active_tickets:
            if _issue_key(ticket["issue_description"], room_name) == issue_key:
                return f"An active ticket already exists. Ticket ID: {ticket['ticket_id']}"
        cur.execute("""
            INSERT INTO maintenance_tickets
            (employee_id, customer_id, room_id, issue_description, status)
            VALUES (?, ?, ?, ?, 'open')
        """, (employee_id, customer_id, room_id, issue_description.strip()))
        return f"Maintenance ticket created successfully! Ticket ID: {cur.lastrowid}"

def update_ticket_status(ticket_id: int, new_status: str, employee_id: int) -> str:
    """Update status of a ticket. Allowed statuses: open, in_progress, resolved, cancelled."""
    if new_status not in TICKET_STATUSES:
        return f"Invalid status. Allowed: {', '.join(sorted(TICKET_STATUSES))}"

    with get_connection(write=True) as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT status FROM maintenance_tickets
            WHERE ticket_id = ? AND employee_id = ?
        """, (ticket_id, employee_id))
        ticket = cur.fetchone()
        if not ticket:
            return "Ticket not found or you are not authorized."
        if ticket["status"] == new_status:
            return f"Ticket {ticket_id} is already {new_status}."

        cur.execute("""
            UPDATE maintenance_tickets
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE ticket_id = ?
        """, (new_status, ticket_id))
        return f"Ticket {ticket_id} status updated to '{new_status}'."

def cancel_ticket(ticket_id: int, employee_id: int) -> str:
    return update_ticket_status(ticket_id, "cancelled", employee_id)
