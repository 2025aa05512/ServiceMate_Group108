from datetime import date, time
import re

from database.db import get_connection


def check_room_availability(room_name: str, booking_date: str, start_time: str,
                            end_time: str, attendees: int = 1) -> str:
    """Check a syntactically valid slot and room capacity."""
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", booking_date):
            raise ValueError
        date.fromisoformat(booking_date)
        if any(not re.fullmatch(r"\d{2}:\d{2}", value) for value in (start_time, end_time)):
            raise ValueError
        if time.fromisoformat(start_time) >= time.fromisoformat(end_time):
            return "The end time must be after the start time."
    except (TypeError, ValueError):
        return "Use a valid date (YYYY-MM-DD) and 24-hour times (HH:MM)."
    if type(attendees) is not int or attendees < 1:
        return "Attendees must be a positive integer."

    with get_connection() as connection:
        room = connection.execute(
            "SELECT room_id, capacity FROM rooms WHERE room_name = ? COLLATE NOCASE", (room_name,)
        ).fetchone()
        if not room:
            return "Room not found."
        if attendees > room["capacity"]:
            return f"This room seats up to {room['capacity']} people."
        conflict = connection.execute("""
            SELECT 1 FROM bookings WHERE room_id = ? AND booking_date = ?
            AND status = 'confirmed' AND start_time < ? AND end_time > ?
        """, (room["room_id"], booking_date, end_time, start_time)).fetchone()
        return "Room is NOT available." if conflict else "Room is available!"


def find_rooms(attendees: int) -> str:
    """List the smallest rooms that meet the requested seating capacity."""
    if type(attendees) is not int or attendees < 1:
        return "Attendees must be a positive integer."
    with get_connection() as connection:
        rooms = connection.execute("""
            SELECT room_name, capacity FROM rooms WHERE capacity >= ?
            ORDER BY capacity, room_name LIMIT 5
        """, (attendees,)).fetchall()
    if not rooms:
        return f"No meeting room seats {attendees} people."
    return "Rooms by seating capacity: " + ", ".join(
        f"{room['room_name']} ({room['capacity']})" for room in rooms
    )
