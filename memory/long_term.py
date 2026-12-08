"""
memory/long_term.py
-------------------
Persistent long-term memory using the customer_memory table.
Supports retrieve, update and forget.
"""

from database.db import get_connection
import json
from typing import List, Dict, Optional


class LongTermMemory:
    def get(self, customer_id: str) -> List[Dict]:
        """Retrieve all memories for a customer."""
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT memory_type, memory_value, created_at
                FROM customer_memory
                WHERE customer_id = ?
                ORDER BY created_at DESC
            """, (customer_id,))
            rows = cur.fetchall()
            return [
                {
                    "memory_type": r["memory_type"],
                    "memory_value": r["memory_value"],
                    "created_at": r["created_at"]
                }
                for r in rows
            ]

    def get_as_text(self, customer_id: str) -> str:
        """Return memories as a readable string (for prompt injection)."""
        memories = self.get(customer_id)
        if not memories:
            return "No previous memories found."
        lines = [f"- {m['memory_type']}: {m['memory_value']}" for m in memories]
        return "\n".join(lines)

    def add(self, customer_id: str, memory_type: str, memory_value: str) -> str:
        """Add a new memory fact."""
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO customer_memory (customer_id, memory_type, memory_value)
                VALUES (?, ?, ?)
            """, (customer_id, memory_type, memory_value))
            return "Memory added successfully."

    def forget(
        self,
        customer_id: str,
        memory_type: Optional[str] = None,
        memory_value: Optional[str] = None
    ) -> str:
        """
        Forget memories.
        - If both type and value given → delete exact match
        - If only type given → delete all of that type
        """
        with get_connection() as conn:
            cur = conn.cursor()
            if memory_type and memory_value:
                cur.execute("""
                    DELETE FROM customer_memory
                    WHERE customer_id = ? AND memory_type = ? AND memory_value = ?
                """, (customer_id, memory_type, memory_value))
            elif memory_type:
                cur.execute("""
                    DELETE FROM customer_memory
                    WHERE customer_id = ? AND memory_type = ?
                """, (customer_id, memory_type))
            else:
                return "Please specify memory_type (and optionally memory_value)."

            return f"Memory forgotten. Rows affected: {cur.rowcount}"

    def clear_all(self, customer_id: str) -> str:
        """Remove every memory for a customer (use carefully)."""
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM customer_memory WHERE customer_id = ?", (customer_id,))
            return f"All memories cleared. Rows affected: {cur.rowcount}"