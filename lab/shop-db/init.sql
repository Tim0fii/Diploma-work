-- Demo shop schema (shop-db, PostgreSQL 18). Runs once on first container start.
-- Stock is effectively unlimited so long experiment runs never hit "out of stock".

CREATE TABLE products (
    id          integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku         text    NOT NULL UNIQUE,
    name        text    NOT NULL,
    price_cents integer NOT NULL CHECK (price_cents > 0),
    stock       bigint  NOT NULL CHECK (stock >= 0)
);

CREATE TABLE orders (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    status      text        NOT NULL,
    total_cents integer     NOT NULL
);

CREATE TABLE order_items (
    order_id    bigint  NOT NULL REFERENCES orders (id),
    product_id  integer NOT NULL REFERENCES products (id),
    quantity    integer NOT NULL CHECK (quantity > 0),
    price_cents integer NOT NULL,
    PRIMARY KEY (order_id, product_id)
);

INSERT INTO products (sku, name, price_cents, stock)
SELECT format('SKU-%s', lpad(n::text, 3, '0')),
       format('Demo product %s', n),
       500 + (n * 137) % 9500,
       1000000000
FROM generate_series(1, 20) AS n;
