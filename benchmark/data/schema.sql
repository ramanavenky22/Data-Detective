-- Business definitions (shown to the LLM with the schema):
-- * revenue = gross item revenue, SUM(order_items.quantity * order_items.unit_price), before discounts.
-- * order_discounts lists discounts applied to an order; an order can have several.
-- * a share or rate is a fraction between 0 and 1; a percentage is between 0 and 100.
-- * money columns are in dollars unless the column name says otherwise (shipping_cost_cents is in cents).
-- * an order can be split into several shipments; delivered_date is NULL while a shipment is in transit.
-- * customer_profiles columns are NULL when the value was never recorded.

CREATE TABLE customers (
    customer_id VARCHAR PRIMARY KEY,
    customer_name VARCHAR NOT NULL,
    segment VARCHAR NOT NULL,
    region VARCHAR NOT NULL
);

CREATE TABLE products (
    product_id VARCHAR PRIMARY KEY,
    product_name VARCHAR NOT NULL,
    category VARCHAR NOT NULL
);

CREATE TABLE orders (
    order_id VARCHAR PRIMARY KEY,
    customer_id VARCHAR NOT NULL,
    order_date DATE NOT NULL,
    status VARCHAR NOT NULL,
    sales_channel VARCHAR NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE order_discounts (
    discount_id VARCHAR PRIMARY KEY,
    order_id VARCHAR NOT NULL,
    discount_code VARCHAR NOT NULL,
    discount_amount DECIMAL(10, 2) NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id)
);

CREATE TABLE order_items (
    order_id VARCHAR NOT NULL,
    customer_id VARCHAR NOT NULL,
    product_id VARCHAR NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    PRIMARY KEY (order_id, product_id),
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE shipments (
    shipment_id VARCHAR PRIMARY KEY,
    order_id VARCHAR NOT NULL,
    carrier VARCHAR NOT NULL,
    shipped_date DATE NOT NULL,
    delivered_date DATE,
    shipping_cost_cents INTEGER NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id)
);

CREATE TABLE customer_profiles (
    customer_id VARCHAR PRIMARY KEY,
    signup_channel VARCHAR,
    age INTEGER,
    newsletter BOOLEAN NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);
