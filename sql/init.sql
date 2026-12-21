CREATE TABLE IF NOT EXISTS exchange_rates (
    id SERIAL PRIMARY KEY,
    rate_date DATE NOT NULL,
    currency_code VARCHAR(10) NOT NULL,
    currency_name VARCHAR(120) NOT NULL,
    nominal NUMERIC(18, 4) NOT NULL,
    rate_value NUMERIC(18, 6) NOT NULL,
    unit_rate NUMERIC(18, 6) NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
    CONSTRAINT uq_rate_date_currency UNIQUE (rate_date, currency_code)
);

CREATE INDEX IF NOT EXISTS idx_exchange_rates_code_date
    ON exchange_rates (currency_code, rate_date DESC);
