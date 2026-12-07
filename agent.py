from conversation_state import ConversationState
from context_manager import ContextManager
from tools.availability import check_room_availability
from tools.booking import book_room, cancel_booking
from tools.maintenance import create_maintenance_ticket, update_ticket_status, cancel_ticket
from tools.memory_tools import get_employee_memory, update_memory, forget_memory
import json

class ServiceMateAgent:
    def __init__(self, llm_client, system_prompt):
        self.client = llm_client
        self.system_prompt = system_prompt
        self.state = ConversationState()
        self.context_mgr = ContextManager()
        self.max_steps = 6
        self.tool_map = {
            "check_room_availability": check_room_availability,
            "book_room": book_room,
            "cancel_booking": cancel_booking,
            "create_maintenance_ticket": create_maintenance_ticket,
            "update_ticket_status": update_ticket_status,
            "cancel_ticket": cancel_ticket,
            "get_employee_memory": get_employee_memory,
            "update_memory": update_memory,
            "forget_memory": forget_memory,
        }

    def handle_confirmation(self, user_response: str) -> str:
        if not self.state.pending_action:
            return "There is no pending action to confirm."

        answer = user_response.strip().upper()
        if answer not in ["YES", "NO"]:
            return "Please reply YES to confirm or NO to cancel."

        if answer == "NO":
            self.state.clear_pending()
            return "Your request has been cancelled."

        action = self.state.pending_action
        result = "Unknown action."

        try:
            if action["type"] == "booking":
                result = book_room(**{k: action[k] for k in ["employee_id", "room_name", "booking_date", "start_time", "end_time"]})
            elif action["type"] == "cancel_booking":
                result = cancel_booking(action["booking_id"], action["employee_id"])
            elif action["type"] == "maintenance":
                result = create_maintenance_ticket(**{k: action[k] for k in ["employee_id", "customer_id", "issue_description"] if k in action}, room_name=action.get("room_name"))
            elif action["type"] == "update_ticket":
                result = update_ticket_status(action["ticket_id"], action["new_status"], action["employee_id"])
            # add more as needed
        except Exception as e:
            result = f"Error while executing action: {str(e)}"

        if "successfully" in result.lower():
            self.state.clear_pending()
        return result

    def run(self, user_message: str) -> str:
        # Confirmation handling first
        if self.state.pending_action and user_message.strip().upper() in ["YES", "NO"]:
            return self.handle_confirmation(user_message)

        # Simple ReAct-style loop (for multi-step)
        # In practice with Gemini function calling you can let the model drive most of it
        # and keep this as orchestration + safety layer

        # For brevity in this guide, the full Gemini tool-calling version
        # is connected in app.py. The important part is the confirmation
        # and missing-detail rules enforced by the system prompt + this state.

        return "Agent orchestration ready. Connect Gemini tool calling in app.py."