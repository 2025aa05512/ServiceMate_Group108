"""Task 3 evidence tests for ServiceMate (Group 108, V01).

Run from the project root:
    python -m unittest tests.test_task3_evidence -v

These tests use a temporary SQLite database and a scripted model. They do not
need an API key and do not modify the normal servicemate.db file.
"""
import json
import os
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agent import ServiceMateAgent
from database import db
from database.seed_data import seed
from tools.booking import book_room


class ScriptedModel:
    """Returns pre-arranged model actions so tests are repeatable/offline."""
    def __init__(self, *actions):
        self.actions = iter(actions)

    def count_tokens(self, prompt):
        return len(prompt.split())

    def generate(self, prompt, *, cut_log):
        action = next(self.actions)
        return action if isinstance(action, str) else json.dumps(action)


def tool(name, **args):
    return {"tool": name, "args": args}


class Task3EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = str(Path(self.temp_dir.name) / "task3_test.db")
        self.db_patch = patch.object(db, "DB_PATH", self.db_path)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.log_patch = patch("utils.logger.LOG_DIR", self.temp_dir.name)
        self.log_patch.start()
        self.addCleanup(self.log_patch.stop)
        self.env_patch = patch.dict(os.environ, {"SERVICEMATE_MEMORY_ROUTE": "1"})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        seed()

    def make_agent(self, *actions, employee_id=1, session_date="2026-12-09"):
        return ServiceMateAgent(
            ScriptedModel(*actions),
            "You are ServiceMate, an office facilities assistant.",
            employee_id,
            f"EMP{employee_id:03d}",
            session_date=session_date,
        )

    def scalar(self, sql, params=()):
        with db.get_connection() as connection:
            return connection.execute(sql, params).fetchone()[0]

    def test_tool_input_validation_accepts_valid_and_rejects_invalid(self):
        agent = self.make_agent()
        valid = json.dumps(tool(
            "check_room_availability",
            room_name="Conference A",
            booking_date="2026-12-12",
            start_time="09:00",
            end_time="10:00",
            attendees=4,
        ))
        self.assertEqual(agent._parse(valid)["tool"], "check_room_availability")

        invalid_cases = [
            # Unknown tool
            json.dumps(tool("delete_everything")),
            # Wrong type: attendees must be an int, not a string
            json.dumps(tool(
                "check_room_availability", room_name="Conference A",
                booking_date="2026-12-12", start_time="09:00",
                end_time="10:00", attendees="4",
            )),
            # The model must not choose another employee's identity
            json.dumps(tool("list_my_bookings", employee_id=2)),
            # Missing required field
            json.dumps(tool("check_room_availability", room_name="Conference A")),
        ]
        for raw in invalid_cases:
            with self.subTest(raw=raw):
                with self.assertRaises((ValueError, TypeError, KeyError)):
                    agent._parse(raw)

    def test_booking_requires_confirmation_before_database_change(self):
        agent = self.make_agent(tool(
            "book_room", room_name="Conference A", booking_date="2026-12-12",
            start_time="09:00", end_time="10:00", attendees=4,
        ))
        before = self.scalar("SELECT COUNT(*) FROM bookings")
        proposal = agent.run("Book Conference A on December 12 from 9 to 10 for 4 people")
        self.assertIn("Reply YES", proposal)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM bookings"), before)
        self.assertIsNotNone(agent.pending_confirmation())

    def test_duplicate_booking_is_prevented_by_tool(self):
        first = book_room(1, "Conference A", "2026-12-12", "09:00", "10:00", 4)
        second = book_room(1, "Conference A", "2026-12-12", "09:00", "10:00", 4)
        self.assertIn("booked successfully", first)
        self.assertIn("Room is NOT available", second)
        # The availability guard stops the repeated overlapping booking first;
        # the later exact-duplicate guard remains a second layer of protection.
        self.assertEqual(
            self.scalar("""SELECT COUNT(*) FROM bookings b JOIN rooms r USING(room_id)
                         WHERE b.employee_id=1 AND r.room_name='Conference A'
                         AND b.booking_date='2026-12-12' AND b.start_time='09:00'
                         AND b.end_time='10:00' AND b.status='confirmed'"""),
            1,
        )

    def test_employee_cannot_stage_cancellation_for_another_employee(self):
        # Seed data contains booking 1 owned by employee 1. Employee 2 attempts it.
        agent = self.make_agent(employee_id=2)
        reply = agent._stage_action(tool("cancel_booking", booking_id=1))
        self.assertIn("not found under your account", reply)
        self.assertIsNone(agent.pending_confirmation())
        self.assertEqual(
            self.scalar("SELECT status FROM bookings WHERE booking_id=1"),
            "confirmed",
        )

    def test_simulated_tool_failure_does_not_create_booking_or_claim_success(self):
        agent = self.make_agent()

        def failing_tool(**kwargs):
            raise sqlite3.OperationalError("Simulated database outage")

        agent.tool_map["check_room_availability"] = failing_tool
        with self.assertRaises(sqlite3.OperationalError):
            agent._call("check_room_availability", {
                "room_name": "Conference A",
                "booking_date": "2026-12-12",
                "start_time": "09:00",
                "end_time": "10:00",
                "attendees": 4,
            })

        # Since availability could not be verified, no booking is inserted.
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM bookings"), 3)
        self.assertIsNone(agent.pending_confirmation())

    def test_pending_confirmation_survives_agent_restart(self):
        action = tool(
            "book_room", room_name="Conference A", booking_date="2026-12-12",
            start_time="09:00", end_time="10:00", attendees=4,
        )
        first_agent = self.make_agent(action)
        proposal = first_agent.run("Book Conference A on December 12 from 9 to 10")
        self.assertIn("Reply YES", proposal)
        pending_before_restart = first_agent.pending_confirmation()
        self.assertIsNotNone(pending_before_restart)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM bookings"), 3)

        # A new agent object represents a fresh application process/session.
        restarted_agent = self.make_agent(session_date="2026-12-10")
        pending_after_restart = restarted_agent.pending_confirmation()
        self.assertEqual(pending_after_restart, pending_before_restart)

        result = restarted_agent.run("YES")
        self.assertIn("booked successfully", result)
        self.assertIsNone(restarted_agent.pending_confirmation())
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM bookings"), 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
