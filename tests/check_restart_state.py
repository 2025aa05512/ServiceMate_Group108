from database.db import get_connection

with get_connection() as connection:

    print("\n--- PENDING ACTIONS ---")

    pending = connection.execute("""
        SELECT employee_id, action
        FROM pending_actions
    """).fetchall()

    for row in pending:
        print(dict(row))

    print("\n--- CONFIRMED BOOKINGS ---")

    bookings = connection.execute("""
        SELECT
            b.booking_id,
            b.employee_id,
            r.room_name,
            b.booking_date,
            b.start_time,
            b.end_time,
            b.status
        FROM bookings b
        JOIN rooms r ON b.room_id = r.room_id
        WHERE b.status = 'confirmed'
        ORDER BY b.booking_id DESC
        LIMIT 10
    """).fetchall()

    for row in bookings:
        print(dict(row))