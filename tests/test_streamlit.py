"""Exercise Streamlit chat submission with a scripted Gemini API."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from google.genai import errors
from streamlit.testing.v1 import AppTest

from database import db

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class StreamlitTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(db, "DB_PATH", str(Path(directory) / "test.db")))
        self.enterContext(patch("utils.logger.LOG_DIR", directory))
        self.enterContext(patch.dict(os.environ, {
            "GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "gemini-3.1-flash-lite",
            "SERVICEMATE_SESSION_DATE": "2026-12-09",
        }))

    def test_chat_books_only_after_yes(self):
        with patch("llm_handler.genai.Client") as transport:
            models = transport.return_value.models
            models.count_tokens.return_value = SimpleNamespace(total_tokens=700)
            models.generate_content.return_value = SimpleNamespace(
                usage_metadata=SimpleNamespace(prompt_token_count=700, candidates_token_count=30),
                text=json.dumps({
                    "tool": "book_room",
                    "args": {
                        "room_name": "Conference A", "booking_date": "2026-12-15",
                        "start_time": "15:00", "end_time": "16:00",
                    },
                }),
            )
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
            self.assertFalse(app.exception)
            app.chat_input[0].set_value("Book Conference A on December 15, 3–4 pm").run()
            self.assertFalse(app.exception)
            self.assertIn("Reply YES", app.chat_message[-1].markdown[0].value)
            app.chat_input[0].set_value("YES").run()
            self.assertFalse(app.exception)
            reply = app.chat_message[-1].markdown[0].value
            self.assertIn("Conference A has been booked successfully", reply)
            self.assertIn("December 15, 15:00–16:00", reply)
            self.assertRegex(reply, r"Your booking ID is \d+\.")
            models.generate_content.assert_called_once()
            request = models.generate_content.call_args.kwargs
            self.assertEqual(request["config"].max_output_tokens, 400)
            self.assertEqual(request["contents"], models.count_tokens.call_args.kwargs["contents"])

    def test_accepting_an_availability_offer_stages_a_booking_before_confirmation(self):
        def booking_count():
            with db.get_connection() as connection:
                return connection.execute("""
                    SELECT count(*) FROM bookings JOIN rooms USING (room_id)
                    WHERE employee_id = 1 AND room_name = 'Conference A'
                      AND booking_date = '2026-12-10' AND start_time = '15:00' AND end_time = '16:00'
                """).fetchone()[0]

        with patch("llm_handler.genai.Client") as transport:
            models = transport.return_value.models
            models.count_tokens.return_value = SimpleNamespace(total_tokens=700)
            models.generate_content.side_effect = [
                SimpleNamespace(usage_metadata=None, text=json.dumps({
                    "tool": "check_room_availability",
                    "args": {"room_name": "Conference A", "booking_date": "2026-12-10",
                             "start_time": "15:00", "end_time": "16:00"},
                })),
                SimpleNamespace(usage_metadata=None,
                                text=json.dumps({"reply": "Would you like me to book it?"})),
            ]
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
            for message, expected, count in [
                ("Could you tell me if Conference A is free on 2026-12-10 from 15:00 to 16:00?",
                 "prepare a booking for that slot", 0),
                ("yes", "Reply YES", 0),
                ("yes", "booked successfully", 1),
            ]:
                app.chat_input[0].set_value(message).run()
                self.assertFalse(app.exception)
                self.assertIn(expected, app.chat_message[-1].markdown[0].value)
                self.assertEqual(booking_count(), count)
            self.assertEqual(models.generate_content.call_count, 2)

    def test_availability_uses_the_new_slot_in_the_same_chat(self):
        with patch("llm_handler.genai.Client") as transport:
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
            for message, expected in [
                ("Is Conference A available on 2026-12-10 from 15:00 to 16:00?", "15:00–16:00"),
                ("Check Conference A on 2026-12-10 from 10:00 to 11:00", "is unavailable"),
                ("yes", "no pending request"),
            ]:
                app.chat_input[0].set_value(message).run()
                self.assertFalse(app.exception)
                reply = app.chat_message[-1].markdown[0].value
                self.assertIn(expected, reply)
                if expected == "is unavailable":
                    self.assertIn("10:00–11:00", reply)
                    self.assertNotIn("15:00–16:00", reply)
            transport.return_value.models.generate_content.assert_not_called()

    def test_missing_key_displays_setup_message(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "your_gemini_api_key_here"}):
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertIn("Set GEMINI_API_KEY", app.info[0].value)

    def test_maintenance_waits_for_room_across_chat_turns(self):
        with patch("llm_handler.genai.Client") as transport:
            models = transport.return_value.models
            models.count_tokens.return_value = SimpleNamespace(total_tokens=700)
            models.generate_content.return_value = SimpleNamespace(
                usage_metadata=None,
                text=json.dumps({"tool": "create_maintenance_ticket",
                                 "args": {"issue_description": "AC is not working"}}),
            )
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
            for message, expected in [
                ("AC is not working", "Which room"),
                ("YES", "Which room"),
                ("What room is booked on my name", "Booking 1 · Conference A"),
                ("Meeting Room I", "Reply YES"),
                ("YES", "Maintenance ticket created successfully"),
            ]:
                app.chat_input[0].set_value(message).run()
                self.assertFalse(app.exception)
                self.assertIn(expected, app.chat_message[-1].markdown[0].value)
            models.generate_content.assert_called_once()
        with db.get_connection() as connection:
            room = connection.execute("""
                SELECT room_name FROM maintenance_tickets JOIN rooms USING (room_id)
                ORDER BY ticket_id DESC LIMIT 1
            """).fetchone()
        self.assertEqual(room["room_name"], "Meeting Room I")

    def test_saved_preference_survives_fresh_chats_and_can_be_forgotten(self):
        def fresh_chat(day):
            with patch.dict(os.environ, {"SERVICEMATE_SESSION_DATE": day,
                                         "SERVICEMATE_MEMORY_ROUTE": "1"}):
                return AppTest.from_file(str(APP_PATH), default_timeout=30).run()

        def send(app, message):
            app.chat_input[0].set_value(message).run()
            self.assertFalse(app.exception)
            return app.chat_message[-1].markdown[0].value

        with patch("llm_handler.genai.Client") as transport:
            first = fresh_chat("2026-12-09")
            self.assertIn("Reply YES", send(first, "Remember that I prefer Meeting Room I"))
            self.assertIn("updated", send(first, "YES"))
            self.assertEqual(len(first.chat_message), 4)

            second = fresh_chat("2026-12-10")
            self.assertEqual(len(second.chat_message), 0)
            self.assertIn("Prefers Meeting Room I", send(second, "What do you remember about me?"))
            send(second, "Remember that I prefer Conference B")
            send(second, "YES")

            third = fresh_chat("2026-12-11")
            memory = send(third, "What do you remember about me?")
            self.assertIn("Prefers Conference B", memory)
            self.assertNotIn("Prefers Meeting Room I", memory)
            send(third, "Forget my room preference")
            self.assertIn("Memory forgotten", send(third, "YES"))

            fourth = fresh_chat("2026-12-12")
            memory = send(fourth, "What do you remember about me?")
            self.assertNotIn("preference:", memory)
            self.assertIn("Previously reported AC issue", memory)
            transport.return_value.models.generate_content.assert_not_called()

    def test_room_draft_survives_streamlit_reruns(self):
        with patch("llm_handler.genai.Client") as transport:
            models = transport.return_value.models
            models.count_tokens.return_value = SimpleNamespace(total_tokens=700)
            models.generate_content.return_value = SimpleNamespace(
                usage_metadata=None, text='{"room_request":{"attendees":5}}',
            )
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
            for message, expected in [
                ("i need a meeting room for 5 people", "date, start time, and end time"),
                ("tomorrow 10AM", "end time"),
                ("Yes", "still collecting"),
                ("10:00 AM to 12:00PM", "10:00–12:00 for 5 people"),
                ("YES", "booked successfully"),
            ]:
                app.chat_input[0].set_value(message).run()
                self.assertFalse(app.exception)
                self.assertIn(expected, app.chat_message[-1].markdown[0].value)
            models.generate_content.assert_called_once()

    def test_provider_error_is_actionable_and_sanitized(self):
        with patch("llm_handler.genai.Client") as transport:
            transport.return_value.models.count_tokens.side_effect = errors.ClientError(
                429, {"error": {"message": "private provider details"}},
            )
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
            app.chat_input[0].set_value("Is Conference A available tomorrow?").run()
        self.assertFalse(app.exception)
        reply = app.chat_message[-1].markdown[0].value
        self.assertIn("quota", reply)
        self.assertNotIn("private provider details", reply)

    def test_gemini_retries_a_transient_count_failure(self):
        from llm_handler import LLMHandler

        with patch("llm_handler.genai.Client") as transport, patch("llm_handler.sleep"):
            count = transport.return_value.models.count_tokens
            count.side_effect = [
                errors.ServerError(503, {"error": {"message": "temporarily unavailable"}}),
                SimpleNamespace(total_tokens=12),
            ]
            with LLMHandler() as handler:
                self.assertEqual(handler.count_tokens("synthetic prompt"), 12)
            self.assertEqual(count.call_count, 2)

    def test_switch_room_without_reentering_the_slot(self):
        with patch("llm_handler.genai.Client") as transport:
            models = transport.return_value.models
            models.count_tokens.return_value = SimpleNamespace(total_tokens=700)
            models.generate_content.return_value = SimpleNamespace(
                usage_metadata=None,
                text=json.dumps({"room_request": {
                    "room_name": "Meeting Room F", "booking_date": "2026-12-10",
                    "start_time": "10:00", "end_time": "12:00", "attendees": 4,
                }}),
            )
            app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
            for message, expected in [
                ("I need Meeting Room F for 4 members tomorrow 10AM to 12PM", "Meeting Room F is available"),
                ("Can i book meeting room I ?", "Meeting Room I is available"),
                ("NO", "kept your date"),
                ("I want to book meeting room I", "10:00–12:00 for 4 people"),
                ("YES", "booked successfully"),
            ]:
                app.chat_input[0].set_value(message).run()
                self.assertFalse(app.exception)
                self.assertIn(expected, app.chat_message[-1].markdown[0].value)
            models.generate_content.assert_called_once()
            with db.get_connection() as connection:
                room = connection.execute("""
                    SELECT room_name FROM bookings JOIN rooms USING (room_id)
                    ORDER BY booking_id DESC LIMIT 1
                """).fetchone()
            self.assertEqual(room["room_name"], "Meeting Room I")
