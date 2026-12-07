from database.db import get_connection

def check_room_availability(room_name: str, booking_date: str, start_time: str, end_time: str) -> str:
    """Check whether a meeting room is available for the given date and time."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT room_id FROM rooms WHERE room_name = ?", (room_name,))
        room = cur.fetchone()
        if not room:
            return "Room not found."

        room_id = room["room_id"]
        cur.execute("""
            SELECT booking_id FROM bookings
            WHERE room_id = ? AND booking_date = ? AND status = 'confirmed'
              AND start_time < ? AND end_time > ?
        """, (room_id, booking_date, end_time, start_time))

        if cur.fetchone():
            return "Room is NOT available."
        return "Room is available!"