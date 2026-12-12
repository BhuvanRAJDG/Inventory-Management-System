# Inventory Management System

A lightweight, full-stack inventory and stock control web application built on a normalized Third Normal Form (3NF) relational SQL schema. Designed for supply and retail operations to track suppliers, products, restocking purchases, customer sales, and low-stock reorder alerts with atomic database transactions.

---

## Key Features

- **Live Operational Dashboard:** Real-time KPIs (inventory valuation, stock units, low-stock alerts, sales revenue), top-selling product and supplier spend charts, and actionable reorder alerts powered by `vw_low_stock`.
- **Product & Supplier Management:** Full create, edit, delete, search, supplier filtering, and price-band filtering with strict `CHECK`, `UNIQUE`, and `FOREIGN KEY` (`ON UPDATE CASCADE ON DELETE RESTRICT`) enforcement.
- **Atomic Purchases & Sales:**
  - Recording a purchase atomically logs the shipment and increments `stock_qty`.
  - Recording a sale executes inside a database transaction (`INSERT INTO Sale` + `UPDATE Product`), automatically executing `ROLLBACK` if available stock is insufficient (`CHECK (stock_qty >= 0)`).
- **Reports & Analytics:** Presents ten live operational and financial SQL reports (price-band catalog, reorder alerts, product sales volume, supplier spend, multi-item suppliers, zero-filled sales matrix, unsold inventory, top-performing products with tie handling, above-average priced items, and `vw_low_stock`), complete with CSV export and SQL inspection.
- **Dual Database Support:** Runs out-of-the-box on built-in **SQLite** and supports **MySQL 8.0+** via environment configuration.

---

## Database Schema (3NF)

| Table | Columns | Key Constraints |
|---|---|---|
| `Supplier` | `supplier_id`, `name`, `city`, `phone` | `PK(supplier_id)`, `UNIQUE(phone)`, `NOT NULL` |
| `Product` | `product_id`, `name`, `supplier_id`, `unit_price`, `stock_qty`, `reorder_level` | `PK(product_id)`, `FK(supplier_id)`, `unit_price > 0`, `stock_qty >= 0`, `reorder_level >= 0` |
| `Purchase` | `purchase_id`, `product_id`, `qty`, `purchase_date` | `PK(purchase_id)`, `FK(product_id)`, `qty > 0` |
| `Sale` | `sale_id`, `product_id`, `qty`, `sale_date` | `PK(sale_id)`, `FK(product_id)`, `qty > 0` |

View: `vw_low_stock` exposes low-stock items (`stock_qty < reorder_level`), `stock_shortfall`, and supplier contact phone numbers.

---

## Project Structure

```text
inventory-management/
├── app.py                  # Flask REST API and web server
├── db.py                   # Database manager (SQLite & MySQL 8.0+), CRUD, transactions, reports
├── setup_db.py             # Database initialization and reset utility
├── 1_schema.sql            # 3NF DDL schema with PK, FK, DEFAULT, and CHECK constraints
├── 2_data.sql              # Seed dataset (5 suppliers, 15 products, 20 purchases, 18 sales)
├── 3_queries.sql           # Business reporting SQL queries and vw_low_stock view
├── 4_transaction.sql       # Atomic transaction scripts and MySQL sp_record_sale procedure
├── templates/
│   └── index.html          # Responsive web application layout
├── static/
│   ├── css/styles.css      # Application styles
│   └── js/app.js           # Interactive frontend controller
├── run_demo.py             # Console report & transaction verification runner
├── test_inventory.py       # Automated database, API, and integration test suite
├── Run-App.bat             # Windows launcher for the web application
├── Run-Demo.bat            # Windows launcher for CLI reports and tests
├── requirements.txt        # Python dependencies
├── .env.example            # Sample environment configuration
├── .gitignore              # Excludes .env, *.db, caches, and virtual environments
└── LICENSE                 # MIT License
```

---

## Quick Start

### 1. Install Dependencies

```powershell
python -m pip install -r requirements.txt
```

*(Using a virtual environment such as `python -m venv .venv` is recommended for local development; keep virtual environments and `.env` excluded from version control.)*

### 2. Configure Environment (Optional for SQLite)

By default, the application uses a local SQLite database (`inventory.db`) and initializes automatically on startup. To customize settings or connect **MySQL 8.0+**:

```powershell
copy .env.example .env
```

Edit `.env` to set `DB_ENGINE=mysql` and provide your own `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, and `MYSQL_DATABASE`.

### 3. Initialize or Reset the Database

```powershell
python setup_db.py --reset
```

To initialize directly in MySQL 8.0+ from SQL scripts, create the target database and run `1_schema.sql`, `2_data.sql`, `3_queries.sql`, and `4_transaction.sql` in order.

### 4. Run the Web Application

```powershell
python app.py
```

Or double-click `Run-App.bat` on Windows, then open `http://127.0.0.1:5000` in your browser.

---

## Running Automated Tests & CLI Reports

```powershell
# Run automated database, constraint, transaction, and Flask API integration tests
python -m pytest test_inventory.py -v

# Run standalone console report & SQL verification
python run_demo.py
```

---

## Reference Acknowledgement & License

This application builds upon a four-table SQL inventory schema baseline (`Supplier`, `Product`, `Purchase`, `Sale`) and expands it into a full-stack operational system with a normalized 3NF DDL/DML suite, dual SQLite/MySQL backend, atomic transaction handling, REST API, and interactive web dashboard.

Licensed under the [MIT License](LICENSE).
