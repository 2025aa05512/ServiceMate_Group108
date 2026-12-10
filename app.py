import os

import streamlit as st

from agent import ServiceMateAgent
from database.db import DB_PATH, get_connection
from database.seed_data import seed
from llm_handler import LLMHandler, ProviderError
from prompt_manager import PromptManager


@st.cache_resource
def setup_database(database_path):
    seed()
    return True


st.set_page_config(page_title="ServiceMate")
st.title("ServiceMate")
st.caption("Office Facilities Desk · Group 108 · V01")
setup_database(DB_PATH)

with get_connection() as connection:
    accounts = dict(connection.execute(
        "SELECT customer_id, employee_id FROM employees WHERE customer_id IS NOT NULL ORDER BY customer_id"
    ).fetchall())

with st.sidebar:
    customer = st.selectbox("Synthetic demo account", list(accounts))
    clear = st.button("Start new conversation")
    st.caption("Choose a demo account to test customer isolation. This selector is for the synthetic demo.")

if st.session_state.get("customer") != customer or clear:
    st.session_state.customer = customer
    st.session_state.messages = []
    st.session_state.context_cuts = []
    st.session_state.confirmation_id = ""
    st.session_state.room_draft = {}
    st.session_state.maintenance_draft = {}
    st.session_state.availability_offer = {}

if "room_draft" not in st.session_state:
    st.session_state.room_draft = {}
if "maintenance_draft" not in st.session_state:
    st.session_state.maintenance_draft = {}
if "availability_offer" not in st.session_state:
    st.session_state.availability_offer = {}

def display(role, message):
    with st.chat_message(role):
        st.write(message)

for message in st.session_state.messages:
    display(message["role"], message["content"])

key = os.getenv("GEMINI_API_KEY")
if not key:
    try:
        key = st.secrets.get("GEMINI_API_KEY")
    except FileNotFoundError:
        pass

if st.session_state.context_cuts:
    with st.sidebar.expander("Latest turn context budget"):
        st.json(st.session_state.context_cuts)

if not key or key == "your_gemini_api_key_here":
    st.info("Set GEMINI_API_KEY in .env or Streamlit secrets, then reload to enable chat.")
    st.stop()

agent = ServiceMateAgent(None, PromptManager().prompt, accounts[customer], customer,
                         session_date=os.getenv("SERVICEMATE_SESSION_DATE"),
                         history_limit=int(os.getenv("SERVICEMATE_HISTORY_LIMIT", "10")),
                         max_steps=int(os.getenv("SERVICEMATE_MAX_STEPS", "6")),
                         room_draft=st.session_state.room_draft,
                         maintenance_draft=st.session_state.maintenance_draft,
                         availability_offer=st.session_state.availability_offer)
if clear:
    agent.discard_pending()
shown_confirmation_id = st.session_state.get("confirmation_id", "")
pending_action = agent.pending_confirmation()
st.session_state.confirmation_id = pending_action.get("id", "") if pending_action else ""
pending = agent.confirmation_text(pending_action) if pending_action else None
if pending and (not st.session_state.messages or st.session_state.messages[-1]["content"] != pending):
    st.info(pending)

if user_message := st.chat_input("Ask about rooms, bookings or maintenance"):
    display("user", user_message)
    try:
        with st.spinner("Checking your request…"):
            with LLMHandler(api_key=key) as llm:
                agent.client = llm
                answer = agent.run(user_message, st.session_state.messages, confirmation_id=shown_confirmation_id)
    except ProviderError as exc:
        answer = str(exc)
        st.session_state.context_cuts = []
    else:
        st.session_state.context_cuts = agent.context_cuts
        if agent.clear_history:
            st.session_state.messages = []
            st.session_state.room_draft = {}
            st.session_state.maintenance_draft = {}
            st.session_state.availability_offer = {}
            st.session_state.messages.append({"role": "assistant", "content": answer})
            st.rerun()
    st.session_state.messages.extend([
        {"role": "user", "content": user_message},
        {"role": "assistant", "content": answer},
    ])
    st.rerun()
