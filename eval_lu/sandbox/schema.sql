CREATE TABLE products (
    sku_id        TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    category      TEXT NOT NULL,
    unit_price    REAL NOT NULL,
    warranty_days INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE refund_policies (
    rule_id       TEXT PRIMARY KEY,
    category      TEXT NOT NULL UNIQUE,
    window_days   INTEGER NOT NULL,
    returnable    INTEGER NOT NULL,
    text          TEXT NOT NULL
);

CREATE TABLE orders (
    order_id     TEXT PRIMARY KEY,
    customer_id  TEXT NOT NULL,
    status       TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    delivered_at TEXT,
    total_amount REAL NOT NULL
);

CREATE TABLE order_items (
    order_id TEXT NOT NULL,
    sku_id   TEXT NOT NULL,
    qty      INTEGER NOT NULL,
    price    REAL NOT NULL,
    category TEXT NOT NULL,
    status   TEXT NOT NULL DEFAULT 'active',
    PRIMARY KEY (order_id, sku_id)
);

CREATE TABLE refunds (
    refund_id  TEXT PRIMARY KEY,
    order_id   TEXT NOT NULL,
    sku_id     TEXT NOT NULL,
    amount     REAL NOT NULL,
    reason     TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE tickets (
    ticket_id  TEXT PRIMARY KEY,
    order_id   TEXT NOT NULL,
    reason     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE env_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
