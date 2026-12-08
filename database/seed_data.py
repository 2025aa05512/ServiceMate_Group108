from database.db import get_connection, init_db

def seed():
    init_db()
    with get_connection(write=True) as conn:
        if conn.execute("SELECT 1 FROM demo_seed WHERE id = 1").fetchone():
            return
        conn.execute("INSERT INTO demo_seed(id) VALUES (1)")
        if conn.execute("SELECT 1 FROM employees LIMIT 1").fetchone():
            return
        # Employees
        conn.executemany("""
            INSERT OR IGNORE INTO employees (name, email, customer_id)
            VALUES (?, ?, ?)
        """, [
            ("Demo Employee 001", "emp001@example.test", "EMP001"),
            ("Demo Employee 002", "emp002@example.test", "EMP002"),
            ("Demo Employee 003", "emp003@example.test", "EMP003"),
            ("Demo Employee 004", "emp004@example.test", "EMP004"),
            ("Demo Employee 005", "emp005@example.test", "EMP005"),
            ("Demo Employee 006", "emp006@example.test", "EMP006"),
            ("Demo Employee 007", "emp007@example.test", "EMP007"),
        ])

        # Rooms
        rooms = [
            ("Conference A", 10, "First Floor"),
            ("Conference B", 15, "Second Floor"),
            ("Meeting Room C", 6, "Third Floor"),
            ("Meeting Room D", 8, "First Floor"),
            ("Conference E", 20, "Second Floor"),
            ("Meeting Room F", 5, "Third Floor"),
            ("Training Room G", 30, "Fourth Floor"),
            ("Conference H", 12, "First Floor"),
            ("Meeting Room I", 4, "Second Floor"),
            ("Conference J", 25, "Third Floor"),
        ]
        conn.executemany("""
            INSERT OR IGNORE INTO rooms (room_name, capacity, location)
            VALUES (?, ?, ?)
        """, rooms)

        # Sample bookings
        conn.executemany("""
            INSERT OR IGNORE INTO bookings
            (employee_id, room_id, booking_date, start_time, end_time, status)
            VALUES (?, ?, ?, ?, ?, ?)
        """, [
            (1, 1, "2026-12-10", "10:00", "11:00", "confirmed"),
            (2, 2, "2026-12-10", "11:00", "12:00", "confirmed"),
            (3, 3, "2026-12-11", "14:00", "15:00", "confirmed"),
        ])

        # Sample tickets
        conn.executemany("""
            INSERT OR IGNORE INTO maintenance_tickets
            (employee_id, customer_id, room_id, issue_description, status)
            VALUES (?, ?, ?, ?, ?)
        """, [
            (1, "EMP001", 1, "Air conditioning is not working", "open"),
            (2, "EMP002", 2, "Projector is not working", "open"),
            (3, "EMP003", 3, "Light needs repair", "in_progress"),
        ])

        # Memory
        conn.executemany("""
            INSERT OR IGNORE INTO customer_memory
            (customer_id, memory_type, memory_value)
            VALUES (?, ?, ?)
        """, [
            ("EMP001", "preference", "Prefers Conference A"),
            ("EMP001", "past_event", "Previously reported AC issue"),
            ("EMP002", "preference", "Prefers Conference B"),
            ("EMP003", "preference", "Prefers Meeting Room C"),
        ])

    print("Seed data inserted successfully")

if __name__ == "__main__":
    seed()