-- =========================================================
-- NAACI Markets - Seed Data
-- =========================================================
-- Populates the database with fake test users and stock data
-- so the frontend has something to display during development.
--
-- Run with:
--   docker exec -i naaci-postgres psql "postgresql://neondb_owner:npg_ApEzuv3Xc4qi@ep-young-bread-aypz2qn5-pooler.c-5.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require" < database/seeds.sql
--
-- NOTE: password_hash values below are placeholders, NOT real
-- bcrypt hashes. If you need to actually log in as these users
-- through auth_service, ask the backend person to register them
-- normally (so a real bcrypt hash gets generated), or hash the
-- password "test1234" using their auth_service's hashing method.
-- =========================================================

-- ---------------------------------------------------------
-- 1. users
-- ---------------------------------------------------------
INSERT INTO users (email, password_hash, name)
VALUES
    ('gowri@test.com',   '$2b$12$placeholderhashvalue1234567890abcdefg', 'Gowri'),
    ('nisarga@test.com', '$2b$12$placeholderhashvalue1234567890abcdefg', 'Nisarga')
ON CONFLICT (email) DO NOTHING;


-- ---------------------------------------------------------
-- 2. user_profiles
-- ---------------------------------------------------------
-- NOTE: user_id below assumes Gowri = id 1, Nisarga = id 2
-- (true if users table was empty before this insert).
INSERT INTO user_profiles (user_id, email, name, phone)
VALUES
    (1, 'gowri@test.com',   'Gowri',   '9876543210'),
    (2, 'nisarga@test.com', 'Nisarga', '9876500000')
ON CONFLICT (user_id) DO NOTHING;


-- ---------------------------------------------------------
-- 3. stock_cache  (insert BEFORE watchlists/portfolios/orders
--    reference these symbols, for realism)
-- ---------------------------------------------------------
INSERT INTO stock_cache (symbol, company_name, current_price, price_change, price_change_percent, volume)
VALUES
    ('AAPL',  'Apple Inc.',      178.50, 2.30,  1.30,  '52,340,000'),
    ('GOOGL', 'Alphabet Inc.',   142.30, -1.20, -0.84, '18,120,000'),
    ('TSLA',  'Tesla Inc.',      245.80, 5.60,  2.33,  '95,760,000'),
    ('MSFT',  'Microsoft Corp.', 410.15, 1.05,  0.26,  '21,430,000'),
    ('AMZN',  'Amazon.com Inc.', 178.90, -0.75, -0.42, '33,210,000')
ON CONFLICT (symbol) DO NOTHING;


-- ---------------------------------------------------------
-- 4. watchlists
-- ---------------------------------------------------------
INSERT INTO watchlists (user_id, stock_symbol)
VALUES
    (1, 'AAPL'),
    (1, 'GOOGL'),
    (2, 'TSLA'),
    (2, 'MSFT')
ON CONFLICT DO NOTHING;


-- ---------------------------------------------------------
-- 5. portfolios
-- ---------------------------------------------------------
INSERT INTO portfolios (user_id, stock_symbol, quantity, buy_price)
VALUES
    (1, 'AAPL',  10, 178.50),
    (1, 'GOOGL', 5,  142.30),
    (2, 'TSLA',  3,  240.00);


-- ---------------------------------------------------------
-- 6. price_alerts
-- ---------------------------------------------------------
INSERT INTO price_alerts (user_id, stock_symbol, target_price, alert_type)
VALUES
    (1, 'AAPL', 200.00, 'above'),
    (1, 'TSLA', 150.00, 'below'),
    (2, 'MSFT', 400.00, 'above');


-- ---------------------------------------------------------
-- 7. orders
-- ---------------------------------------------------------
INSERT INTO orders (user_id, stock_symbol, quantity, price_at_purchase, order_type)
VALUES
    (1, 'AAPL',  10, 178.50, 'buy'),
    (1, 'GOOGL', 2,  142.30, 'sell'),
    (2, 'TSLA',  3,  240.00, 'buy');

-- =========================================================
-- END OF SEED DATA
-- =========================================================
