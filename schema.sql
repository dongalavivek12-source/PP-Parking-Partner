CREATE TABLE IF NOT EXISTS owners (
    phone TEXT PRIMARY KEY, name TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('Student','Faculty','Visitor'))
);
CREATE TABLE IF NOT EXISTS vehicles (
    plate TEXT PRIMARY KEY, phone TEXT NOT NULL REFERENCES owners(phone),
    vehicle_type TEXT NOT NULL DEFAULT 'Car' CHECK(vehicle_type IN ('Motorcycle','Scooter','Car','SUV','Van','Truck','Bus'))
);
CREATE TABLE IF NOT EXISTS passes (
    id INTEGER PRIMARY KEY, plate TEXT NOT NULL REFERENCES vehicles(plate),
    plan TEXT NOT NULL CHECK(plan IN ('Monthly','Yearly')),
    starts TEXT NOT NULL, expires TEXT NOT NULL, price INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS zones (
    id TEXT PRIMARY KEY, category TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS slots (
    code TEXT PRIMARY KEY, zone TEXT NOT NULL REFERENCES zones(id),
    bay_type TEXT NOT NULL DEFAULT 'Four-wheeler' CHECK(bay_type IN ('Two-wheeler','Four-wheeler','Large vehicle')),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0, 1))
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY, plate TEXT NOT NULL REFERENCES vehicles(plate),
    slot TEXT NOT NULL REFERENCES slots(code), entered INTEGER NOT NULL,
    exited INTEGER, pass_id INTEGER REFERENCES passes(id),
    fee INTEGER, CHECK(exited IS NULL OR exited >= entered)
);
CREATE UNIQUE INDEX IF NOT EXISTS active_slot ON sessions(slot) WHERE exited IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS active_vehicle ON sessions(plate) WHERE exited IS NULL;
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY, plate TEXT NOT NULL REFERENCES vehicles(plate),
    occurred INTEGER NOT NULL, reason TEXT NOT NULL
);


CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('student','staff')),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL COLLATE NOCASE,
    role TEXT NOT NULL CHECK(role IN ('student','staff')),
    code_hash TEXT NOT NULL UNIQUE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    used_at INTEGER
);
CREATE INDEX IF NOT EXISTS invites_email ON invites(email);
