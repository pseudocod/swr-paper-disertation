-- Shared schema for all three APIs.
CREATE TABLE items (
    id         BIGSERIAL PRIMARY KEY,
    name       TEXT        NOT NULL,
    payload    TEXT        NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 100,000 seed rows. The read endpoint picks a random id in [1, 100000].
INSERT INTO items (name, payload)
SELECT 'item-' || g, repeat(md5(g::text), 4)
FROM generate_series(1, 100000) AS g;

ANALYZE items;
