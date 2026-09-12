-- =========================================================
-- NAACI Markets - Indexes
-- =========================================================
-- These speed up common lookups (by user, by stock symbol, etc).
-- Tables are auto-created by SQLAlchemy; this file only adds
-- extra indexes that improve query performance.
--
-- Run with:
--   docker exec -i naaci-postgres psql "postgresql://neondb_owner:npg_ApEzuv3Xc4qi@ep-young-bread-aypz2qn5-pooler.c-5.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require" < database/indexes.sql
--
-- NOTE: id, email (users), user_id (user_profiles), and symbol
-- (stock_cache) already have indexes from SQLAlchemy's
-- index=True / unique=True / primary_key=True flags in models.py.
-- The indexes below cover columns that do NOT already have one.
-- =========================================================

-- ---------------------------------------------------------
-- watchlists
-- ---------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_watchlists_user_id ON watchlists(user_id);
CREATE INDEX IF NOT EXISTS idx_watchlists_stock_symbol ON watchlists(stock_symbol);
-- Prevent the same user adding the same stock twice
CREATE UNIQUE INDEX IF NOT EXISTS idx_watchlists_user_stock ON watchlists(user_id, stock_symbol);

-- ---------------------------------------------------------
-- portfolios
-- ---------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_portfolios_user_id ON portfolios(user_id);
CREATE INDEX IF NOT EXISTS idx_portfolios_stock_symbol ON portfolios(stock_symbol);

-- ---------------------------------------------------------
-- price_alerts
-- ---------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_price_alerts_user_id ON price_alerts(user_id);
CREATE INDEX IF NOT EXISTS idx_price_alerts_stock_symbol ON price_alerts(stock_symbol);

-- ---------------------------------------------------------
-- orders
-- ---------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_orders_user_id ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_stock_symbol ON orders(stock_symbol);
CREATE INDEX IF NOT EXISTS idx_orders_created_at ON orders(created_at);

-- ---------------------------------------------------------
-- stock_cache
-- ---------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_stock_cache_last_updated ON stock_cache(last_updated);

-- =========================================================
-- END OF INDEXES
-- =========================================================
