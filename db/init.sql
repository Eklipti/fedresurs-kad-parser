CREATE TABLE parsing_status (
    id SERIAL PRIMARY KEY,
    inn TEXT UNIQUE NOT NULL CHECK (inn ~ '^[0-9]{10,12}$'),
    status TEXT NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE FUNCTION update_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_update_timestamp
BEFORE UPDATE ON parsing_status
FOR EACH ROW
EXECUTE FUNCTION update_timestamp();


CREATE TABLE subjects_case_numbers (
    id SERIAL PRIMARY KEY,
    inn TEXT UNIQUE NOT NULL REFERENCES parsing_status(inn) ON DELETE CASCADE,
    case_number TEXT NOT NULL,
    publish_date DATE NOT NULL
);

CREATE TABLE subjects_reason_bankruptcy (
    id SERIAL PRIMARY KEY,
    inn TEXT UNIQUE NOT NULL REFERENCES parsing_status(inn) ON DELETE CASCADE,
    last_document_date DATE NOT NULL,
    last_document_name TEXT NOT NULL
);