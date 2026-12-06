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
    ADD COLUMN IF NOT EXISTS days_open integer CHECK (days_open >= 0);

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

-- Shared chat ticket metadata. Existing rows and sample numbers are preserved.
ALTER TABLE tickets
    ADD COLUMN IF NOT EXISTS chat_session_id uuid,
    ADD COLUMN IF NOT EXISTS subject text NOT NULL DEFAULT 'Customer enquiry',
    ADD COLUMN IF NOT EXISTS customer_name text NOT NULL DEFAULT 'Website visitor',
    ADD COLUMN IF NOT EXISTS why text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS next_action text NOT NULL DEFAULT 'Reply to the customer',
    ADD COLUMN IF NOT EXISTS conversation jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ADD COLUMN IF NOT EXISTS acknowledgement_state text NOT NULL DEFAULT 'not-sent';
ALTER TABLE tickets ALTER COLUMN due_at DROP NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS tickets_chat_session_id_idx ON tickets (chat_session_id);
ALTER TABLE ticket_events ADD COLUMN IF NOT EXISTS event_key text;
CREATE UNIQUE INDEX IF NOT EXISTS ticket_events_key_idx ON ticket_events (ticket_id, event_key);
CREATE INDEX IF NOT EXISTS tickets_created_at_idx ON tickets (created_at DESC);

-- Serialize against ticket inserts while aligning the sequence on schema reapplication.
CREATE SEQUENCE IF NOT EXISTS ticket_number_seq START WITH 1042;
LOCK TABLE tickets IN SHARE ROW EXCLUSIVE MODE;
SELECT setval('ticket_number_seq', GREATEST(
    1041,
    COALESCE((SELECT MAX(number::numeric) FROM tickets WHERE number ~ '^[0-9]+$'), 1041),
    (SELECT CASE WHEN is_called THEN last_value ELSE last_value - 1 END FROM ticket_number_seq)
)::bigint, true);

-- Document uploads: s3_key holds the upload's folder, files lists each file in it.
ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS files jsonb NOT NULL DEFAULT '[]'::jsonb;

-- One row per chat that asked for something real (no message text, names or emails).
-- Escalated when a ticket has the same chat_session_id. Feeds the staff dashboard.
CREATE TABLE IF NOT EXISTS chat_requests (
    session_id uuid PRIMARY KEY,
    channel text NOT NULL DEFAULT 'Chat',
    topic text NOT NULL,
    first_reply_ms integer CHECK (first_reply_ms >= 0),
    started_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS chat_requests_started_at_idx ON chat_requests (started_at);
CREATE INDEX IF NOT EXISTS documents_created_at_idx ON documents (created_at DESC);
