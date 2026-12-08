from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Dict, Any

@dataclass
class ConversationState:
    current_customer_id: Optional[str] = None
    current_employee_id: Optional[int] = None
    pending_action: Optional[Dict[str, Any]] = None
    session_date: str = field(default_factory=lambda: date.today().isoformat())
    messages: list = field(default_factory=list)
    last_tool_result: Optional[str] = None

    def set_pending(self, action_type: str, **kwargs):
        self.pending_action = {"type": action_type, **kwargs}

    def clear_pending(self):
        self.pending_action = None

    def to_dict(self):
        return {
            "current_customer_id": self.current_customer_id,
            "current_employee_id": self.current_employee_id,
            "pending_action": self.pending_action,
            "session_date": self.session_date
        }