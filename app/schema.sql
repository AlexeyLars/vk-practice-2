CREATE TABLE IF NOT EXISTS daily (
  run_id uuid NOT NULL, vehicle text NOT NULL, business_date date NOT NULL,
  available_at timestamptz NOT NULL, rentals integer NOT NULL,
  PRIMARY KEY (run_id, vehicle, business_date)
);
CREATE TABLE IF NOT EXISTS rental (
  run_id uuid NOT NULL, event_id text NOT NULL, vehicle text NOT NULL,
  started_at timestamptz NOT NULL, received_at timestamptz NOT NULL,
  PRIMARY KEY (run_id, event_id), CHECK (received_at >= started_at)
);
CREATE TABLE IF NOT EXISTS feature_v1 (
  run_id uuid NOT NULL, vehicle text NOT NULL, as_of timestamptz NOT NULL,
  starts_15m integer NOT NULL, rentals_yesterday integer NOT NULL,
  PRIMARY KEY (run_id, vehicle, as_of)
);
