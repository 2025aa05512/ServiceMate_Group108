# ServiceMate: A Tool-Using Conversational Agent with Memory
# Course: AIMLCZG521 (CONVERSATIONAL AI)
# GROUP NUMBER : 108
## 1. Project Overview

ServiceMate is an AI-powered service management assistant designed to simplify service-related operations through an intelligent conversational interface.

The system uses a Large Language Model (LLM) to understand user queries, maintain conversation context, and perform service-related tasks. It provides features such as availability checking, booking management, maintenance support, and memory management.

The project follows a modular Python architecture, making it easier to maintain, extend, and integrate different functionalities.

## 2. Project Objectives

- Develop an intelligent AI-based service management assistant.
- Enable natural language interaction between users and the system.
- Manage bookings and availability efficiently.
- Provide maintenance-related assistance.
- Maintain short-term and long-term conversation memory.
- Manage customer and service-related information using a database.
- Evaluate system performance using predefined test cases and evaluation metrics.

## 3. Key Features

### 3.1 AI Conversational Assistant
- Understands user queries using an LLM.
- Generates relevant responses.
- Maintains conversational context.

### 3.2 Availability Management
- Checks service and resource availability.
- Supports availability-related operations.

### 3.3 Booking Management
- Handles booking-related operations.
- Supports booking workflows.

### 3.4 Maintenance Management
- Provides maintenance-related functionality.
- Supports maintenance operations.

### 3.5 Memory Management
- Maintains short-term conversation memory.
- Supports long-term memory storage.
- Helps preserve relevant information across interactions.

### 3.6 Context Management
- Maintains conversation context.
- Tracks ongoing user interactions.
- Helps manage pending actions.

### 3.7 Database Management
- Stores structured application data.
- Uses database schemas and seed data.
- Supports database operations through Python.

### 3.8 Testing and Evaluation
- Uses predefined test cases.
- Executes automated tests.
- Evaluates system performance using metrics.

## 4. Technologies Used

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| Large Language Model (LLM) | AI-based response generation |
| Google Gemini API | Generative AI integration |
| SQLite | Database management |
| JSON | Test cases and structured data |
| SQL | Database schema and queries |
| Git | Version control |
| Google Colab / Python Environment/ Visual Studio | Development and execution |

## 5. Project Folder Structure

```text
ServiceMate/
│
├── app.py
├── agent.py
├── context_manager.py
├── conversation_state.py
├── llm_handler.py
├── prompt_manager.py
│
├── tools/
│   ├── __init__.py
│   ├── availability.py
│   ├── booking.py
│   ├── maintenance.py
│   └── memory_tools.py
│
├── memory/
│   ├── short_term.py
│   └── long_term.py
│
├── database/
│   ├── db.py
│   ├── schema.sql
│   └── seed_data.py
│
├── prompts/
│   └── system_prompt.txt
│
├── logs/
│   └── .gitkeep
│
├── tests/
│   ├── test_cases.json
│   └── run_tests.py
│
├── evaluation/
│   └── metrics.py
│
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 6. Description of Project Modules

| File / Folder | Description |
|---|---|
| app.py | Main application entry point |
| agent.py | Handles AI agent operations |
| context_manager.py | Manages conversation context |
| conversation_state.py | Maintains current conversation state |
| llm_handler.py | Handles communication with the LLM |
| prompt_manager.py | Manages prompts |
| tools/ | Contains service-related tools |
| availability.py | Availability-related operations |
| booking.py | Booking-related operations |
| maintenance.py | Maintenance-related operations |
| memory_tools.py | Memory-related tools |
| memory/ | Stores memory management modules |
| short_term.py | Handles short-term memory |
| long_term.py | Handles long-term memory |
| database/ | Contains database-related files |
| db.py | Database connection and operations |
| schema.sql | Defines database structure |
| seed_data.py | Inserts initial database data |
| prompts/ | Stores system prompts |
| system_prompt.txt | Contains the assistant's system instructions |
| logs/ | Stores application logs |
| tests/ | Contains test cases and test execution scripts |
| evaluation/ | Contains evaluation metrics |
| requirements.txt | Lists project dependencies |
| .env.example | Example environment configuration |
| .gitignore | Specifies files excluded from Git |

## 7. System Architecture

The ServiceMate system follows a modular AI-agent architecture.

**Working Flow:**

1. User submits a query through the application.
2. The agent receives and processes the query.
3. The context manager retrieves relevant conversation context.
4. The prompt manager prepares the required instructions.
5. The LLM handler communicates with the language model.
6. The agent selects and invokes relevant tools when required.
7. Tools interact with the database or memory modules.
8. The system generates and returns a response to the user.

```text
          USER
            |
            v
        app.py
            |
            v
        agent.py
            |
     +------+------+
     |             |
     v             v
Context Manager  Prompt Manager
     |             |
     +------+------+
            |
            v
       LLM Handler
            |
            v
       Service Tools
            |
     +------+------+------+
     |      |      |      |
 Availability Booking Maintenance Memory
     |      |      |      |
     +------+------+------+
            |
            v
       Database / Memory
            |
            v
       Final Response
```

## 8. Installation and Setup

### Prerequisites

- Python 3.11 or 3.12
- Required API access
- Git
- A suitable Python development environment

### Step 1: Clone the Repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
```

### Step 2: Navigate to the Project Directory

```bash
cd ServiceMate
```

### Step 3: Install Dependencies on Windows

```powershell
if (!(Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Step 4: Configure Environment Variables

Create the local configuration file if it does not already exist.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Open `.env` and replace the `GEMINI_API_KEY` placeholder with a Gemini API key.

Do not upload your actual API key or `.env` file to GitHub.

### Step 5: Run the Application

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Streamlit initializes the local SQLite database on first launch. To run an isolated evaluation, set `SERVICEMATE_DB_PATH` to a fresh SQLite path and `SERVICEMATE_LOG_DIR` to a dedicated directory before starting Streamlit. Preserve the original JSONL from that run.

### Separate databases for rehearsal and Prayogshala

Use your rehearsal database locally. The Prayogshala baseline is a fresh SQLite fixture with the synthetic accounts, rooms, bookings, tickets and memory records needed by the evaluation. It preserves booking and ticket IDs 1–3 and starts with no pending actions. The seed routine leaves previously initialized databases in place.

To recreate a baseline from a clean clone, set `SERVICEMATE_DB_PATH` to a new file in the notebook before running the seed module.

```python
import os
import subprocess
import sys
from pathlib import Path

baseline = Path("database/prayogshala-baseline.db").resolve()
if not baseline.exists():
    env = {**os.environ, "SERVICEMATE_DB_PATH": str(baseline)}
    subprocess.run([sys.executable, "-m", "database.seed_data"], env=env, check=True)
```

Upload the prepared baseline or generate it using the cell above. Run Streamlit against a **copy** of that baseline. Give each independent case group a new copy, and keep the same working copy across the memory and pending-action restart sequences. Set `SERVICEMATE_SESSION_DATE=2026-12-09` for the initial fixture date. Change it only where the test plan calls for a dated restart.

## 9. Testing

The project includes a testing module to verify application functionality.

Test-related files:

- `tests/test_cases.json` – Contains predefined test cases.
- `tests/run_tests.py` – Lists the evaluation cases and records manually scored runs.
- `evaluation/metrics.py` – Contains evaluation metrics.

Run the automated regression suite and list the fixed evaluation cases.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tests.run_tests list
```

## 10. Evaluation

The project includes an evaluation module to assess the performance of the ServiceMate assistant.

Evaluation focuses on:

- Response quality.
- Accuracy of responses.
- Correct execution of service-related operations.
- Conversation context handling.
- Tool execution performance.

## 11. Future Enhancements

- Develop a web-based user interface.
- Improve long-term memory retrieval.
- Integrate additional service management tools.
- Enhance AI response accuracy.
- Implement authentication and role-based access.
- Add advanced analytics and reporting.
- Deploy the application to a cloud platform.

## 12. Team Members

| S. No. | Student Name | BITS ID |
|:---:|---|---|
| 1 | DHARINI R | 2025AA05497 |
| 2 | GARIMELLA NIKHITHA | 2025AA05512 |
| 3 | NEHA RAJ | 2025AA05672 |
| 4 | YERRAMSETTI VENKATA DAVALI KRISHNA MEGHANA | 2025AA05745 |

## 13. Conclusion

ServiceMate demonstrates the integration of Artificial Intelligence, Large Language Models, memory management, database operations, and modular tool execution into a service management assistant.

The project aims to improve user interaction, automate service-related tasks, and provide an extensible architecture for intelligent service management applications.

---

**Project Name:** ServiceMate  
**Project Domain:** Artificial Intelligence and Generative AI  
**Programming Language:** Python  
**AI Integration:** Large Language Model (LLM)  
**Database:** SQLite  
**Development Environment:** Python / Google Colab
