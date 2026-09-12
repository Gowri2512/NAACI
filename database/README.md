# NAACI Markets — Database Schema

This document describes the database used by the NAACI Markets backend.

- **Database engine:** PostgreSQL (hosted on [Neon](https://neon.tech))
- **Database name:** `neondb`
- **Tables:** auto-created by SQLAlchemy when each backend service starts
  (`Base.metadata.create_all(bind=engine)`), based on the models in
  `backend/*/models.py`. This file documents what those models produce.

## How to connect

```bash
docker exec -it naaci-postgres psql "postgresql://neondb_owner:npg_ApEzuv3Xc4qi@ep-young-bread-aypz2qn5-pooler.c-5.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
```

Then list tables with `\dt`, or inspect one with `\d table_name`.

## Tables

### `users`
Created by **auth_service**. Stores login credentials.

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| email | String | Unique, required |
| password_hash | String | Bcrypt hash, required |
| name | String | Required |
| created_at | DateTime | Auto-set on insert |

### `user_profiles`
Created by **user_service**. Extra profile info, linked to `users.id` by `user_id` (no formal foreign key constraint is defined in code).

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| user_id | Integer | Unique, required — matches `users.id` |
| email | String | Unique, required |
| name | String | Required |
| phone | String | Optional |
| created_at | DateTime | Auto-set on insert |

### `watchlists`
Created by **user_service**. Stocks a user is tracking.

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| user_id | Integer | Required — matches `users.id` |
| stock_symbol | String(10) | Required, e.g. "AAPL" |
| added_at | DateTime | Auto-set on insert |

### `portfolios`
Created by **user_service**. Stocks a user owns.

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| user_id | Integer | Required |
| stock_symbol | String(10) | Required |
| quantity | Integer | Required |
| buy_price | Float | Required |
| bought_at | DateTime | Auto-set on insert |

### `price_alerts`
Created by **user_service**. Notifies a user when a stock hits a target price.

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| user_id | Integer | Required |
| stock_symbol | String(10) | Required |
| target_price | Float | Required |
| alert_type | String(10) | `"above"` or `"below"` |
| created_at | DateTime | Auto-set on insert |

### `stock_cache`
Created by **data_service**. Caches fetched stock prices (expires after 5 min in application logic) to avoid excessive calls to Alpha Vantage.

| Column | Type | Notes |
|---|---|---|
| symbol | String(10) | **Primary key** |
| company_name | String(255) | |
| current_price | Float | |
| price_change | Float | Absolute change |
| price_change_percent | Float | Percent change |
| volume | String(50) | Stored as text, not a number |
| last_updated | DateTime | Auto-updated on every write |

### `orders`
Created by **data_service**. Records every buy/sell order placed.

| Column | Type | Notes |
|---|---|---|
| id | Integer | Primary key |
| user_id | Integer | Required |
| stock_symbol | String(10) | Required |
| quantity | Integer | Required |
| price_at_purchase | Float | ⚠️ Named `price_at_purchase`, not `price` |
| order_type | String(10) | `"buy"` or `"sell"` |
| created_at | DateTime | Auto-set on insert |

> **Note:** `orders` has no `status` column in the current models (e.g. no "completed"/"pending" tracking). If the frontend needs order status, flag this to the backend person.

## Relationships

None of the tables use formal SQL foreign keys yet — `user_id` and `stock_symbol` are plain integer/string columns that are expected to match `users.id` and `stock_cache.symbol` respectively, but this isn't enforced by the database. This is worth discussing with the backend team if data integrity becomes an issue.

## Related files in this folder

- `seeds.sql` — fake test users (Gowri, Nisarga) and fake stocks (AAPL, GOOGL, TSLA, MSFT, AMZN) for development/demo purposes.
- `indexes.sql` — performance indexes on frequently-queried columns (`user_id`, `stock_symbol`, etc).

## Applying seeds and indexes

```bash
docker exec -i naaci-postgres psql "postgresql://neondb_owner:npg_ApEzuv3Xc4qi@ep-young-bread-aypz2qn5-pooler.c-5.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require" < database/indexes.sql

docker exec -i naaci-postgres psql "postgresql://neondb_owner:npg_ApEzuv3Xc4qi@ep-young-bread-aypz2qn5-pooler.c-5.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require" < database/seeds.sql
```
