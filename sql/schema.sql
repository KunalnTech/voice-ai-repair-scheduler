-- Run only in a dedicated demo database.
CREATE TABLE IF NOT EXISTS customers (
    id integer PRIMARY KEY,
    name text NOT NULL,
    contact_allowed boolean NOT NULL DEFAULT true
);
CREATE TABLE IF NOT EXISTS technicians (
    id integer PRIMARY KEY,
    name text NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
    id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers(id),
    technician_id integer NOT NULL REFERENCES technicians(id),
    slot_at timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('booked', 'cancelled'))
);
-- PostgreSQL enforces one active booking per technician and time.
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_technician_slot
    ON visits (technician_id, slot_at) WHERE status = 'booked';
CREATE TABLE IF NOT EXISTS waiting_list (
    customer_id integer PRIMARY KEY REFERENCES customers(id),
    position integer NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS call_responses (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id uuid NOT NULL,
    visit_id integer NOT NULL,
    event jsonb NOT NULL,
    decision jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE VIEW technician_schedule AS
    SELECT v.id AS visit_id, v.technician_id, t.name AS technician,
           c.name AS customer, v.slot_at
    FROM visits v JOIN technicians t ON t.id = v.technician_id
    JOIN customers c ON c.id = v.customer_id
    WHERE v.status = 'booked';
