CREATE TABLE IF NOT EXISTS customers (
    id uuid PRIMARY KEY,
    full_name text NOT NULL,
    email text NOT NULL UNIQUE,
    phone text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS customers_email_lower_idx ON customers (lower(email));

CREATE TABLE IF NOT EXISTS applications (
    ref text PRIMARY KEY CHECK (ref ~ '^BVS-[0-9]{5}$'),
    customer_id uuid NOT NULL REFERENCES customers (id),
    service text NOT NULL,
    status text NOT NULL,
    step smallint NOT NULL CHECK (step BETWEEN 0 AND 3),
    blocker text,
    appointment text,
    travel_date text,
    days_open integer CHECK (days_open >= 0),
    previous_contacts integer NOT NULL CHECK (previous_contacts >= 0)
);

ALTER TABLE applications
    ADD COLUMN IF NOT EXISTS days_open integer CHECK (days_open >= 0),
    DROP COLUMN IF EXISTS opened_on;

CREATE INDEX IF NOT EXISTS applications_customer_id_idx ON applications (customer_id);

CREATE TABLE IF NOT EXISTS tickets (
    id uuid PRIMARY KEY,
    number text NOT NULL UNIQUE,
    application_ref text REFERENCES applications (ref),
    contact_email text,
    reason text NOT NULL,
    category text NOT NULL,
    priority text NOT NULL,
    team text NOT NULL,
    status text NOT NULL,
    rule text NOT NULL,
    due_at timestamptz NOT NULL,
    escalation text,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS tickets_application_ref_idx ON tickets (application_ref);

CREATE TABLE IF NOT EXISTS ticket_events (
    id uuid PRIMARY KEY,
    ticket_id uuid NOT NULL REFERENCES tickets (id),
    text text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ticket_events_ticket_id_idx ON ticket_events (ticket_id);

CREATE TABLE IF NOT EXISTS documents (
    id uuid PRIMARY KEY,
    application_ref text REFERENCES applications (ref),
    ticket_id uuid REFERENCES tickets (id),
    type text NOT NULL,
    s3_key text NOT NULL,
    extracted_fields jsonb NOT NULL DEFAULT '{}'::jsonb,
    check_status text NOT NULL,
    decision text,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS documents_application_ref_idx ON documents (application_ref);
CREATE INDEX IF NOT EXISTS documents_ticket_id_idx ON documents (ticket_id);
