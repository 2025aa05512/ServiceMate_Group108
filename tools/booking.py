from database.db import get_connection
from room_request import describe_slot
from tools.availability import check_room_availability

def list_my_bookings(employee_id: int, booking_id: int = 0) -> list[dict]:
    """Return up to six confirmed bookings owned by the active employee."""
    query = """
        SELECT booking_id, room_name, booking_date, start_time, end_time
        FROM bookings JOIN rooms USING (room_id)
        WHERE employee_id = ? AND status = 'confirmed'
    """
    params = [employee_id]
    if booking_id:
        query += " AND booking_id = ?"
        params.append(booking_id)
    query += " ORDER BY booking_date DESC, start_time DESC, booking_id DESC LIMIT 6"
    with get_connection() as connection:
        return [dict(row) for row in connection.execute(query, params)]

def book_room(employee_id: int, room_name: str, booking_date: str, start_time: str, end_time: str, attendees: int = 1) -> str:
    """Book a room after availability check. Called only after user confirmation."""
    with get_connection(write=True) as conn:
        cur = conn.cursor()
        cur.execute("SELECT employee_id FROM employees WHERE employee_id = ?", (employee_id,))
        if not cur.fetchone():
            return "Employee not found."

        availability = check_room_availability(room_name, booking_date, start_time, end_time, attendees)
        if availability != "Room is available!":
            return availability

        cur.execute("SELECT room_id, room_name FROM rooms WHERE room_name = ? COLLATE NOCASE", (room_name,))
        room = cur.fetchone()
        room_id = room["room_id"]

        # Prevent exact duplicate
        cur.execute("""
            SELECT booking_id FROM bookings
            WHERE employee_id = ? AND room_id = ? AND booking_date = ?
              AND start_time = ? AND end_time = ? AND status = 'confirmed'
        """, (employee_id, room_id, booking_date, start_time, end_time))
        if cur.fetchone():
            return "Duplicate booking detected. Already booked."

        cur.execute("""
            INSERT INTO bookings (employee_id, room_id, booking_date, start_time, end_time, status)
            VALUES (?, ?, ?, ?, ?, 'confirmed')
        """, (employee_id, room_id, booking_date, start_time, end_time))
        slot = describe_slot({"booking_date": booking_date, "start_time": start_time, "end_time": end_time})
        return (
            f"{room['room_name']} has been booked successfully for {slot}. "
            f"Your booking ID is {cur.lastrowid}."
        )

def cancel_booking(booking_id: int, employee_id: int) -> str:
    """Cancel a booking. Only the owner can cancel."""
    with get_connection(write=True) as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT booking_id, status FROM bookings
            WHERE booking_id = ? AND employee_id = ?
        """, (booking_id, employee_id))
        row = cur.fetchone()
        if not row:
            return "Booking not found or you are not authorized to cancel it."
        if row["status"] == "cancelled":
            return "Booking is already cancelled."

        cur.execute("""
            UPDATE bookings SET status = 'cancelled'
            WHERE booking_id = ?
        """, (booking_id,))
        return f"Booking {booking_id} cancelled successfully."
