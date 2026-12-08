import os
import streamlit as st
from google import genai
from google.genai import types
from dotenv import load_dotenv
import json

# Local imports
from database.db import init_db
from tools.availability import check_room_availability
from tools.booking import book_room, cancel_booking
from tools.maintenance import (
    create_maintenance_ticket,
    update_ticket_status,
    cancel_ticket
)
from tools.memory_tools import (
    get_employee_memory,
    update_memory,
    forget_memory
)
from context_manager import ContextManager
from conversation_state import ConversationState
from utils.logger import log_event

# -------------------------------------------------
# Setup
# -------------------------------------------------
load_dotenv()
init_db()

st.set_page_config(
    page_title="ServiceMate",
    page_icon="🏢",
    layout="centered"
)

st.title("🏢 ServiceMate")
st.subheader("Office Facilities Assistant – Group 108 (V01)")

# -------------------------------------------------
# Load system prompt
# -------------------------------------------------
PROMPT_PATH = os.path.join("prompts", "system_prompt.txt")
with open(PROMPT_PATH, "r", encoding="utf-8") as f:
    SYSTEM_PROMPT = f.read()

# -------------------------------------------------
# Gemini Client
# -------------------------------------------------
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    st.error("GEMINI_API_KEY not found. Please set it in .env or Streamlit secrets.")
    st.stop()

client = genai.Client(api_key=api_key)
MODEL_NAME = "gemini-2.0-flash"   # or the model you have access to

# -------------------------------------------------
# Session State
# -------------------------------------------------
if "messages" not in st.session_state:
    st.session_state.messages = []

if "state" not in st.session_state:
    st.session_state.state = ConversationState()

if "chat" not in st.session_state:
    # Register tools for Gemini
    tools = [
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

    st.session_state.chat = client.chats.create(
        model=MODEL_NAME,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=tools,
            temperature=0.2,
            max_output_tokens=400,
        )
    )

# -------------------------------------------------
# Sidebar – for easy testing
# -------------------------------------------------
with st.sidebar:
    st.header("Demo Controls")
    emp_id = st.number_input("Current Employee ID", min_value=1, value=1, step=1)
    cust_id = st.text_input("Current Customer ID", value="EMP001")
    st.session_state.state.current_employee_id = emp_id
    st.session_state.state.current_customer_id = cust_id

    if st.button("Clear Conversation"):
        st.session_state.messages = []
        st.session_state.state = ConversationState()
        st.rerun()

    st.markdown("---")
    st.caption("Group 108 | V01 Small Context Window")

# -------------------------------------------------
# Display chat history
# -------------------------------------------------
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

# -------------------------------------------------
# Confirmation Handler
# -------------------------------------------------
def handle_confirmation(user_text: str) -> str:
    state = st.session_state.state
    if not state.pending_action:
        return "There is no pending action."

    answer = user_text.strip().upper()
    if answer not in ["YES", "NO"]:
        return "Please reply **YES** to confirm or **NO** to cancel."

    if answer == "NO":
        state.clear_pending()
        log_event("confirmation", {"action": "cancelled_by_user"})
        return "Your request has been cancelled."

    action = state.pending_action
    result = "Action failed."

    try:
        if action["type"] == "booking":
            result = book_room(
                employee_id=action["employee_id"],
                room_name=action["room_name"],
                booking_date=action["booking_date"],
                start_time=action["start_time"],
                end_time=action["end_time"]
            )
        elif action["type"] == "cancel_booking":
            result = cancel_booking(action["booking_id"], action["employee_id"])
        elif action["type"] == "maintenance":
            result = create_maintenance_ticket(
                employee_id=action["employee_id"],
                customer_id=action["customer_id"],
                issue_description=action["issue_description"],
                room_name=action.get("room_name")
            )
        elif action["type"] == "update_ticket":
            result = update_ticket_status(
                action["ticket_id"],
                action["new_status"],
                action["employee_id"]
            )
        elif action["type"] == "cancel_ticket":
            result = cancel_ticket(action["ticket_id"], action["employee_id"])
    except Exception as e:
        result = f"Error: {str(e)}"

    log_event("confirmation", {
        "action_type": action["type"],
        "result": result,
        "success": "successfully" in result.lower()
    })

    if "successfully" in result.lower():
        state.clear_pending()

    return result

# -------------------------------------------------
# Main Chat Logic
# -------------------------------------------------
user_input = st.chat_input("How can I help you today?")

if user_input:
    # Show user message
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.write(user_input)

    # 1. Handle confirmation if pending
    if st.session_state.state.pending_action:
        reply = handle_confirmation(user_input)
        st.session_state.messages.append({"role": "assistant", "content": reply})
        with st.chat_message("assistant"):
            st.write(reply)
        st.stop()

    # 2. Normal flow – send to Gemini
    try:
        with st.chat_message("assistant"):
            with st.spinner("ServiceMate is thinking..."):

                # Optional: use context manager for very long chats
                # (Gemini chat object already keeps history; we log tokens later)

                response = st.session_state.chat.send_message(user_input)
                assistant_reply = response.text or "I could not generate a response."

                # Simple detection of confirmation request
                # (You can improve this with structured output later)
                lower = assistant_reply.lower()
                if "reply yes" in lower or "confirm" in lower and "yes" in lower:
                    # The model asked for confirmation – we can store a pending action
                    # if you parse the details. For now we rely on the model
                    # and the tools being called only after confirmation.
                    pass

                st.write(assistant_reply)

                # Log
                log_event("llm", {
                    "user_message": user_input,
                    "assistant_reply": assistant_reply[:300],
                    "model": MODEL_NAME
                })

        st.session_state.messages.append({
            "role": "assistant",
            "content": assistant_reply
        })

    except Exception as e:
        error_msg = f"Agent error: {str(e)}"
        st.error(error_msg)
        log_event("error", {"message": str(e)})