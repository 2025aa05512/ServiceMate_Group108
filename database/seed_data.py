from database.db import get_connection, init_db

def seed():
    init_db()
    with get_connection() as conn:
        # Employees
        conn.executemany("""
            INSERT OR IGNORE INTO employees (name, email, customer_id)
            VALUES (?, ?, ?)
        """, [
            ("Arun Kumar", "arun@gmail.com", "EMP001"),
            ("Priya Sharma", "priya@gmail.com", "EMP002"),
            ("Rahul Raj", "rahul@gmail.com", "EMP003"),
            ("Dharini", "dharini@gmail.com", "EMP004"),
            ("Meghana", "meghana@gmail.com", "EMP005"),
            ("Neha", "neha@gmail.com", "EMP006"),
            ("Nikhitha", "nikhitha@gmail.com", "EMP007"),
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