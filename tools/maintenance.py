from database.db import get_connection

def create_maintenance_ticket(employee_id: int, customer_id: str, issue_description: str, room_name: str = None) -> str:
    """Create a maintenance ticket. Called only after confirmation."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT employee_id FROM employees WHERE employee_id = ?", (employee_id,))
        if not cur.fetchone():
            return "Employee not found."

        room_id = None
        if room_name:
            cur.execute("SELECT room_id FROM rooms WHERE room_name = ?", (room_name,))
            room = cur.fetchone()
            if not room:
                return "Room not found."
            room_id = room["room_id"]

        cur.execute("""
            INSERT INTO maintenance_tickets
            (employee_id, customer_id, room_id, issue_description, status)
            VALUES (?, ?, ?, ?, 'open')
        """, (employee_id, customer_id, room_id, issue_description))
        return f"Maintenance ticket created successfully! Ticket ID: {cur.lastrowid}"

def update_ticket_status(ticket_id: int, new_status: str, employee_id: int) -> str:
    """Update status of a ticket. Allowed statuses: open, in_progress, resolved, cancelled."""
    allowed = {"open", "in_progress", "resolved", "cancelled"}
    if new_status not in allowed:
        return f"Invalid status. Allowed: {allowed}"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT ticket_id FROM maintenance_tickets
            WHERE ticket_id = ? AND employee_id = ?
        """, (ticket_id, employee_id))
        if not cur.fetchone():
            return "Ticket not found or you are not authorized."

        cur.execute("""
            UPDATE maintenance_tickets
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE ticket_id = ?
        """, (new_status, ticket_id))
        return f"Ticket {ticket_id} status updated to '{new_status}'."

def cancel_ticket(ticket_id: int, employee_id: int) -> str:
    return update_ticket_status(ticket_id, "cancelled", employee_id)