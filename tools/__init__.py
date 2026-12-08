"""
tools/__init__.py
-----------------
Makes the tools package easy to import from.
"""

from .availability import check_room_availability, find_rooms
from .booking import book_room, cancel_booking, list_my_bookings
from .maintenance import (
    create_maintenance_ticket,
    update_ticket_status,
    cancel_ticket,
    list_my_tickets,
)
from .memory_tools import (
    get_employee_memory,
    update_memory,
    forget_memory,
)

# Tools available to the agent after argument validation.
ALL_TOOLS = [
    check_room_availability,
    find_rooms,
    book_room,
    cancel_booking,
    list_my_bookings,
    create_maintenance_ticket,
    update_ticket_status,
    cancel_ticket,
    list_my_tickets,
    get_employee_memory,
    update_memory,
    forget_memory,
]

__all__ = [
    "check_room_availability",
    "find_rooms",
    "book_room",
    "cancel_booking",
    "list_my_bookings",
    "create_maintenance_ticket",
    "update_ticket_status",
    "cancel_ticket",
    "list_my_tickets",
    "get_employee_memory",
    "update_memory",
    "forget_memory",
    "ALL_TOOLS",
]
