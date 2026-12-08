from database.db import get_connection

def get_employee_memory(customer_id: str) -> str:
    """Retrieve all memories for a customer."""
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("""
            SELECT memory_type, memory_value, created_at
            FROM customer_memory
            WHERE customer_id = ?
            ORDER BY memory_id DESC
        """, (customer_id,))
        rows = cur.fetchall()
        if not rows:
            return "No previous memories found for this employee."
        memories = [{"memory_type": r["memory_type"], "memory_value": r["memory_value"]} for r in rows]
        return "\n".join(f"{m['memory_type']}: {m['memory_value']}" for m in memories)

def update_memory(customer_id: str, memory_type: str, memory_value: str) -> str:
    """Add or update a memory fact."""
    with get_connection(write=True) as conn:
        cur = conn.cursor()
        if memory_type == "preference":
            cur.execute("DELETE FROM customer_memory WHERE customer_id = ? AND memory_type = ?",
                        (customer_id, memory_type))
        elif cur.execute("""
            SELECT 1 FROM customer_memory WHERE customer_id = ? AND memory_type = ? AND memory_value = ?
        """, (customer_id, memory_type, memory_value)).fetchone():
            return "This event is already saved."
        cur.execute("""
            INSERT INTO customer_memory (customer_id, memory_type, memory_value)
            VALUES (?, ?, ?)
        """, (customer_id, memory_type, memory_value))
        return "Memory updated successfully."

def forget_memory(customer_id: str, memory_type: str = None, memory_value: str = None) -> str:
    """Forget a specific memory or all of a type."""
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
            return "Please specify what to forget."
        return f"Memory forgotten. Rows affected: {cur.rowcount}"