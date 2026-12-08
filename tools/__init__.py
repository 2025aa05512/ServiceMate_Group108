"""
tools/__init__.py
-----------------
Makes the tools package easy to import from.
"""

from .availability import check_room_availability
from .booking import book_room, cancel_booking
from .maintenance import (
    create_maintenance_ticket,
    update_ticket_status,
    cancel_ticket,
)
from .memory_tools import (
    get_employee_memory,
    update_memory,
    forget_memory,
)

# List of all tools that can be registered with Gemini
ALL_TOOLS = [
    check_room_availability,
    book_room,
    cancel_booking,
    create_maintenance_ticket,
    update_ticket_status,
    cancel_ticket,
    get_employee_memory,
    update_memory,
    forget_memory,
]

__all__ = [
    "check_room_availability",
    "book_room",
    "cancel_booking",
    "create_maintenance_ticket",
    "update_ticket_status",
    "cancel_ticket",
    "get_employee_memory",
    "update_memory",
    "forget_memory",
    "ALL_TOOLS",
]