PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS employees (
    employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    customer_id TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS rooms (
    room_id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_name TEXT UNIQUE NOT NULL,
    capacity INTEGER NOT NULL,
    location TEXT
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    room_id INTEGER NOT NULL,
    booking_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    status TEXT DEFAULT 'confirmed',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (employee_id) REFERENCES employees(employee_id),
    FOREIGN KEY (room_id) REFERENCES rooms(room_id)
);

CREATE TABLE IF NOT EXISTS maintenance_tickets (
    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    customer_id TEXT,
    room_id INTEGER,
    issue_description TEXT NOT NULL,
    status TEXT DEFAULT 'open',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT,
    FOREIGN KEY (employee_id) REFERENCES employees(employee_id),
    FOREIGN KEY (room_id) REFERENCES rooms(room_id)
);

CREATE TABLE IF NOT EXISTS customer_memory (
    memory_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id TEXT NOT NULL,
    memory_type TEXT NOT NULL,
    memory_value TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_bookings_room_date ON bookings(room_id, booking_date, status);
CREATE INDEX IF NOT EXISTS idx_memory_customer ON customer_memory(customer_id);
CREATE TABLE IF NOT EXISTS pending_actions (
    employee_id INTEGER PRIMARY KEY REFERENCES employees(employee_id),
    action TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS maintenance_ticket_requires_room
BEFORE INSERT ON maintenance_tickets
WHEN NEW.room_id IS NULL
BEGIN
    SELECT RAISE(ABORT, 'Maintenance tickets require a room');
END;

CREATE TRIGGER IF NOT EXISTS maintenance_ticket_keeps_room
BEFORE UPDATE OF room_id ON maintenance_tickets
WHEN NEW.room_id IS NULL
BEGIN
    SELECT RAISE(ABORT, 'Maintenance tickets require a room');
END;

CREATE TABLE IF NOT EXISTS demo_seed (
    id INTEGER PRIMARY KEY CHECK (id = 1)
);
