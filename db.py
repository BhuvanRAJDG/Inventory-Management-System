"""Database abstraction and business logic for the Inventory Management System.

Supports both SQLite (zero-configuration local file or in-memory database)
and MySQL 8.0+ (via PyMySQL), preserving identical 3NF schema, constraints,
business reports, and atomic transaction semantics.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

try:
    import pymysql
    from pymysql.cursors import DictCursor
except ImportError:  # pragma: no cover - optional when running SQLite only
    pymysql = None  # type: ignore[assignment]
    DictCursor = None  # type: ignore[assignment]


class InventoryError(Exception):
    """Base application exception with HTTP status code."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class NotFoundError(InventoryError):
    """Raised when a requested entity does not exist."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=404)


class ConstraintViolationError(InventoryError):
    """Raised when a database CHECK, UNIQUE, or FOREIGN KEY rule fails."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message, status_code=status_code)


def get_config() -> dict[str, Any]:
    """Read database configuration from environment variables."""
    engine = os.getenv("DB_ENGINE", "sqlite").strip().lower()
    sqlite_path = os.getenv("SQLITE_PATH", str(BASE_DIR / "inventory.db")).strip()
    return {
        "engine": engine,
        "sqlite_path": sqlite_path,
        "mysql_host": os.getenv("MYSQL_HOST", "localhost"),
        "mysql_port": int(os.getenv("MYSQL_PORT", "3306")),
        "mysql_user": os.getenv("MYSQL_USER", "root"),
        "mysql_password": os.getenv("MYSQL_PASSWORD", ""),
        "mysql_database": os.getenv("MYSQL_DATABASE", "inventory_management"),
    }


def _normalize_value(value: Any) -> Any:
    """Convert Decimal and date/datetime objects to JSON-safe Python types."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _normalize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: _normalize_value(v) for k, v in row.items()} for row in rows]


def _translate_sql(sql: str, engine: str) -> str:
    """Translate '?' placeholders to '%s' when executing on MySQL."""
    if engine == "mysql":
        return sql.replace("?", "%s")
    return sql


def _friendly_db_error(exc: Exception) -> str:
    """Map low-level SQLite/MySQL integrity errors to clear business messages."""
    raw = str(exc)
    lower = raw.lower()
    if "chk_product_stock" in lower or ("check constraint" in lower and "stock" in lower):
        return "Insufficient stock: stock quantity cannot fall below 0 (transaction rolled back)."
    if "chk_product_price" in lower or ("check constraint" in lower and "price" in lower):
        return "Unit price must be greater than 0."
    if "chk_product_reorder" in lower or ("check constraint" in lower and "reorder" in lower):
        return "Reorder level must be 0 or greater."
    if "chk_purchase_qty" in lower or "chk_sale_qty" in lower:
        return "Transaction quantity must be greater than 0."
    if "foreign key" in lower or "cannot delete or update a parent row" in lower or "1451" in lower:
        return "Operation blocked by referential integrity: record is referenced by existing inventory or transactions."
    if "unique" in lower or "duplicate entry" in lower:
        return "A supplier with this phone number already exists."
    return f"Database integrity error: {raw}"


class DatabaseManager:
    """Encapsulates connection lifecycle, queries, transactions, and initialization."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or get_config()
        self.engine = self.config["engine"]
        if self.engine not in ("sqlite", "mysql"):
            raise ValueError(f"Unsupported DB_ENGINE: {self.engine}")
        if self.engine == "mysql" and pymysql is None:
            raise RuntimeError("PyMySQL is required when DB_ENGINE=mysql.")

    def _connect(self) -> Any:
        if self.engine == "sqlite":
            conn = sqlite3.connect(self.config["sqlite_path"], isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            return conn

        return pymysql.connect(
            host=self.config["mysql_host"],
            port=self.config["mysql_port"],
            user=self.config["mysql_user"],
            password=self.config["mysql_password"],
            database=self.config["mysql_database"],
            charset="utf8mb4",
            autocommit=True,
            cursorclass=DictCursor,
        )

    @contextmanager
    def connection(self) -> Iterator[Any]:
        """Yield an open database connection and ensure cleanup."""
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self, conn: Any) -> Iterator[None]:
        """Execute statements in an atomic transaction with automatic ROLLBACK on error."""
        if self.engine == "sqlite":
            conn.execute("BEGIN;")
        else:
            conn.begin()
        try:
            yield
            if self.engine == "sqlite":
                conn.execute("COMMIT;")
            else:
                conn.commit()
        except Exception:
            if self.engine == "sqlite":
                conn.execute("ROLLBACK;")
            else:
                conn.rollback()
            raise

    def fetch_all(self, conn: Any, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        """Execute a SELECT and return normalized row dicts."""
        query = _translate_sql(sql, self.engine)
        cur = conn.cursor()
        cur.execute(query, params)
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        return _normalize_rows(rows)

    def fetch_one(self, conn: Any, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        """Execute a SELECT and return one normalized row dict or None."""
        rows = self.fetch_all(conn, sql, params)
        return rows[0] if rows else None

    def execute_dml(self, conn: Any, sql: str, params: tuple[Any, ...] = ()) -> int:
        """Execute INSERT/UPDATE/DELETE and return affected row count."""
        query = _translate_sql(sql, self.engine)
        cur = conn.cursor()
        try:
            cur.execute(query, params)
            return cur.rowcount
        except Exception as exc:
            raise ConstraintViolationError(_friendly_db_error(exc)) from exc
        finally:
            cur.close()

    def _run_sql_script(self, conn: Any, sql_text: str) -> None:
        """Execute multi-statement SQL script cleanly across SQLite and MySQL."""
        lines = [line for line in sql_text.splitlines() if not line.strip().startswith("--")]
        cleaned = "\n".join(lines)
        for stmt in cleaned.split(";"):
            stmt_clean = stmt.strip()
            if stmt_clean:
                cur = conn.cursor()
                cur.execute(stmt_clean)
                cur.close()

    def _extract_view_statements(self) -> list[str]:
        """Extract DROP VIEW / CREATE VIEW vw_low_stock statements from 3_queries.sql."""
        lines = (BASE_DIR / "3_queries.sql").read_text(encoding="utf-8").splitlines()
        in_q10 = False
        sql_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("-- Q10."):
                in_q10 = True
                continue
            if in_q10 and not stripped.startswith("--"):
                sql_lines.append(line)
        stmts = [s.strip() for s in "\n".join(sql_lines).split(";") if s.strip()]
        return [s for s in stmts if s.upper().startswith(("DROP VIEW", "CREATE VIEW"))]

    def ensure_initialized(self, reset: bool = False) -> None:
        """Create schema, seed data, and vw_low_stock if absent or reset=True."""
        if self.engine == "mysql" and reset:
            # Ensure target database exists before connecting to it
            raw_conn = pymysql.connect(
                host=self.config["mysql_host"],
                port=self.config["mysql_port"],
                user=self.config["mysql_user"],
                password=self.config["mysql_password"],
                charset="utf8mb4",
                autocommit=True,
            )
            try:
                with raw_conn.cursor() as cur:
                    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{self.config['mysql_database']}`;")
            finally:
                raw_conn.close()

        with self.connection() as conn:
            if not reset:
                if self.engine == "sqlite":
                    exists = self.fetch_one(
                        conn,
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='Supplier'",
                    )
                else:
                    exists = self.fetch_one(conn, "SHOW TABLES LIKE 'Supplier'")
                if exists:
                    return

            for filename in ("1_schema.sql", "2_data.sql"):
                self._run_sql_script(conn, (BASE_DIR / filename).read_text(encoding="utf-8"))
            for view_stmt in self._extract_view_statements():
                cur = conn.cursor()
                cur.execute(view_stmt)
                cur.close()

    # ------------------------------------------------------------------
    # Dashboard & Catalog Queries
    # ------------------------------------------------------------------
    def get_dashboard_data(self) -> dict[str, Any]:
        """Return live KPIs, chart datasets, low-stock alerts, and recent ledger items."""
        with self.connection() as conn:
            kpis = self.fetch_one(
                conn,
                """
                SELECT
                    (SELECT COUNT(*) FROM Supplier) AS total_suppliers,
                    (SELECT COUNT(*) FROM Product) AS total_products,
                    (SELECT COALESCE(SUM(stock_qty), 0) FROM Product) AS total_stock_units,
                    (SELECT ROUND(COALESCE(SUM(unit_price * stock_qty), 0), 2) FROM Product) AS inventory_value,
                    (SELECT COUNT(*) FROM vw_low_stock) AS low_stock_count,
                    (SELECT COUNT(*) FROM Product p LEFT JOIN Sale s ON s.product_id = p.product_id WHERE s.sale_id IS NULL) AS unsold_products_count,
                    (SELECT COALESCE(SUM(qty), 0) FROM Sale) AS total_units_sold,
                    (SELECT ROUND(COALESCE(SUM(s.qty * p.unit_price), 0), 2) FROM Sale s JOIN Product p ON p.product_id = s.product_id) AS total_sales_revenue,
                    (SELECT ROUND(COALESCE(SUM(pu.qty * p.unit_price), 0), 2) FROM Purchase pu JOIN Product p ON p.product_id = pu.product_id) AS total_purchase_spend,
                    (SELECT ROUND(COALESCE(AVG(unit_price), 0), 2) FROM Product) AS avg_unit_price
                """,
            )
            low_stock_items = self.fetch_all(
                conn,
                "SELECT * FROM vw_low_stock ORDER BY stock_shortfall DESC, product_id ASC",
            )
            top_products = self.fetch_all(
                conn,
                """
                SELECT p.product_id, p.name AS product_name, SUM(s.qty) AS total_qty_sold,
                       ROUND(SUM(s.qty * p.unit_price), 2) AS revenue
                FROM Sale s
                JOIN Product p ON p.product_id = s.product_id
                GROUP BY p.product_id, p.name
                ORDER BY total_qty_sold DESC, p.product_id ASC
                LIMIT 6
                """,
            )
            supplier_spend = self.fetch_all(
                conn,
                """
                SELECT su.supplier_id, su.name AS supplier_name,
                       ROUND(COALESCE(SUM(pu.qty * p.unit_price), 0), 2) AS total_purchase_value
                FROM Supplier su
                LEFT JOIN Product p ON p.supplier_id = su.supplier_id
                LEFT JOIN Purchase pu ON pu.product_id = p.product_id
                GROUP BY su.supplier_id, su.name
                ORDER BY total_purchase_value DESC, su.supplier_id ASC
                """,
            )
            recent_sales = self.fetch_all(
                conn,
                """
                SELECT s.sale_id, s.product_id, p.name AS product_name, s.qty,
                       ROUND(s.qty * p.unit_price, 2) AS line_total, s.sale_date
                FROM Sale s
                JOIN Product p ON p.product_id = s.product_id
                ORDER BY s.sale_date DESC, s.sale_id DESC
                LIMIT 5
                """,
            )
            recent_purchases = self.fetch_all(
                conn,
                """
                SELECT pu.purchase_id, pu.product_id, p.name AS product_name, pu.qty,
                       ROUND(pu.qty * p.unit_price, 2) AS line_total, pu.purchase_date
                FROM Purchase pu
                JOIN Product p ON p.product_id = pu.product_id
                ORDER BY pu.purchase_date DESC, pu.purchase_id DESC
                LIMIT 5
                """,
            )
        return {
            "engine": self.engine,
            "kpis": kpis,
            "low_stock_items": low_stock_items,
            "top_products": top_products,
            "supplier_spend": supplier_spend,
            "recent_sales": recent_sales,
            "recent_purchases": recent_purchases,
        }

    # ------------------------------------------------------------------
    # Suppliers CRUD
    # ------------------------------------------------------------------
    def list_suppliers(self, search: str = "") -> list[dict[str, Any]]:
        with self.connection() as conn:
            sql = """
                SELECT
                    su.supplier_id,
                    su.name,
                    su.city,
                    su.phone,
                    COUNT(DISTINCT p.product_id) AS product_count,
                    ROUND(COALESCE(SUM(pu.qty * p.unit_price), 0), 2) AS total_purchase_value
                FROM Supplier su
                LEFT JOIN Product p ON p.supplier_id = su.supplier_id
                LEFT JOIN Purchase pu ON pu.product_id = p.product_id
            """
            params: tuple[Any, ...] = ()
            if search.strip():
                like = f"%{search.strip()}%"
                sql += " WHERE su.name LIKE ? OR su.city LIKE ? OR su.phone LIKE ?"
                params = (like, like, like)
            sql += " GROUP BY su.supplier_id, su.name, su.city, su.phone ORDER BY su.supplier_id ASC"
            return self.fetch_all(conn, sql, params)

    def create_supplier(self, name: str, city: str, phone: str) -> dict[str, Any]:
        with self.connection() as conn:
            next_id = self.fetch_one(conn, "SELECT COALESCE(MAX(supplier_id), 0) + 1 AS nid FROM Supplier")["nid"]
            self.execute_dml(
                conn,
                "INSERT INTO Supplier (supplier_id, name, city, phone) VALUES (?, ?, ?, ?)",
                (next_id, name, city, phone),
            )
            return self.fetch_one(conn, "SELECT * FROM Supplier WHERE supplier_id = ?", (next_id,))

    def update_supplier(self, supplier_id: int, name: str, city: str, phone: str) -> dict[str, Any]:
        with self.connection() as conn:
            existing = self.fetch_one(conn, "SELECT * FROM Supplier WHERE supplier_id = ?", (supplier_id,))
            if not existing:
                raise NotFoundError(f"Supplier {supplier_id} not found.")
            self.execute_dml(
                conn,
                "UPDATE Supplier SET name = ?, city = ?, phone = ? WHERE supplier_id = ?",
                (name, city, phone, supplier_id),
            )
            return self.fetch_one(conn, "SELECT * FROM Supplier WHERE supplier_id = ?", (supplier_id,))

    def delete_supplier(self, supplier_id: int) -> None:
        with self.connection() as conn:
            existing = self.fetch_one(conn, "SELECT * FROM Supplier WHERE supplier_id = ?", (supplier_id,))
            if not existing:
                raise NotFoundError(f"Supplier {supplier_id} not found.")
            self.execute_dml(conn, "DELETE FROM Supplier WHERE supplier_id = ?", (supplier_id,))

    # ------------------------------------------------------------------
    # Products CRUD
    # ------------------------------------------------------------------
    def list_products(
        self,
        search: str = "",
        supplier_id: int | None = None,
        low_stock_only: bool = False,
        min_price: float | None = None,
        max_price: float | None = None,
    ) -> list[dict[str, Any]]:
        with self.connection() as conn:
            clauses: list[str] = []
            params: list[Any] = []
            if search.strip():
                like = f"%{search.strip()}%"
                clauses.append("(p.name LIKE ? OR su.name LIKE ?)")
                params.extend([like, like])
            if supplier_id is not None:
                clauses.append("p.supplier_id = ?")
                params.append(supplier_id)
            if low_stock_only:
                clauses.append("p.stock_qty < p.reorder_level")
            if min_price is not None and max_price is not None:
                clauses.append("p.unit_price BETWEEN ? AND ?")
                params.extend([min_price, max_price])
            elif min_price is not None:
                clauses.append("p.unit_price >= ?")
                params.append(min_price)
            elif max_price is not None:
                clauses.append("p.unit_price <= ?")
                params.append(max_price)

            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            sql = f"""
                SELECT
                    p.product_id,
                    p.name,
                    p.supplier_id,
                    su.name AS supplier_name,
                    su.phone AS supplier_phone,
                    p.unit_price,
                    p.stock_qty,
                    p.reorder_level,
                    CASE WHEN p.stock_qty < p.reorder_level THEN p.reorder_level - p.stock_qty ELSE 0 END AS stock_shortfall,
                    COALESCE((SELECT SUM(s.qty) FROM Sale s WHERE s.product_id = p.product_id), 0) AS total_sold
                FROM Product p
                JOIN Supplier su ON su.supplier_id = p.supplier_id
                {where_sql}
                ORDER BY p.product_id ASC
            """
            return self.fetch_all(conn, sql, tuple(params))

    def create_product(
        self, name: str, supplier_id: int, unit_price: float, stock_qty: int, reorder_level: int
    ) -> dict[str, Any]:
        with self.connection() as conn:
            next_id = self.fetch_one(conn, "SELECT COALESCE(MAX(product_id), 0) + 1 AS nid FROM Product")["nid"]
            self.execute_dml(
                conn,
                """
                INSERT INTO Product (product_id, name, supplier_id, unit_price, stock_qty, reorder_level)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (next_id, name, supplier_id, unit_price, stock_qty, reorder_level),
            )
            return self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (next_id,))

    def update_product(
        self, product_id: int, name: str, supplier_id: int, unit_price: float, stock_qty: int, reorder_level: int
    ) -> dict[str, Any]:
        with self.connection() as conn:
            existing = self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (product_id,))
            if not existing:
                raise NotFoundError(f"Product {product_id} not found.")
            self.execute_dml(
                conn,
                """
                UPDATE Product
                SET name = ?, supplier_id = ?, unit_price = ?, stock_qty = ?, reorder_level = ?
                WHERE product_id = ?
                """,
                (name, supplier_id, unit_price, stock_qty, reorder_level, product_id),
            )
            return self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (product_id,))

    def delete_product(self, product_id: int) -> None:
        with self.connection() as conn:
            existing = self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (product_id,))
            if not existing:
                raise NotFoundError(f"Product {product_id} not found.")
            self.execute_dml(conn, "DELETE FROM Product WHERE product_id = ?", (product_id,))

    # ------------------------------------------------------------------
    # Purchases & Sales (Atomic Transactions)
    # ------------------------------------------------------------------
    def list_purchases(self, product_id: int | None = None) -> list[dict[str, Any]]:
        with self.connection() as conn:
            where_sql = "WHERE pu.product_id = ?" if product_id is not None else ""
            params = (product_id,) if product_id is not None else ()
            return self.fetch_all(
                conn,
                f"""
                SELECT
                    pu.purchase_id,
                    pu.product_id,
                    p.name AS product_name,
                    su.name AS supplier_name,
                    pu.qty,
                    p.unit_price,
                    ROUND(pu.qty * p.unit_price, 2) AS total_cost,
                    pu.purchase_date
                FROM Purchase pu
                JOIN Product p ON p.product_id = pu.product_id
                JOIN Supplier su ON su.supplier_id = p.supplier_id
                {where_sql}
                ORDER BY pu.purchase_date DESC, pu.purchase_id DESC
                """,
                params,
            )

    def record_purchase(self, product_id: int, qty: int, purchase_date: str | None = None) -> dict[str, Any]:
        """Atomically record a purchase and increment product stock."""
        tx_date = purchase_date or date.today().isoformat()
        with self.connection() as conn:
            product = self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (product_id,))
            if not product:
                raise NotFoundError(f"Product {product_id} not found.")
            initial_stock = product["stock_qty"]

            with self.transaction(conn):
                next_id = self.fetch_one(conn, "SELECT COALESCE(MAX(purchase_id), 0) + 1 AS nid FROM Purchase")["nid"]
                self.execute_dml(
                    conn,
                    "INSERT INTO Purchase (purchase_id, product_id, qty, purchase_date) VALUES (?, ?, ?, ?)",
                    (next_id, product_id, qty, tx_date),
                )
                self.execute_dml(
                    conn,
                    "UPDATE Product SET stock_qty = stock_qty + ? WHERE product_id = ?",
                    (qty, product_id),
                )

            updated_product = self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (product_id,))
            inserted_purchase = self.fetch_one(conn, "SELECT * FROM Purchase WHERE purchase_id = ?", (next_id,))
            return {
                "committed": True,
                "initial_stock": initial_stock,
                "updated_stock": updated_product["stock_qty"],
                "purchase": inserted_purchase,
                "product": updated_product,
            }

    def list_sales(self, product_id: int | None = None) -> list[dict[str, Any]]:
        with self.connection() as conn:
            where_sql = "WHERE s.product_id = ?" if product_id is not None else ""
            params = (product_id,) if product_id is not None else ()
            return self.fetch_all(
                conn,
                f"""
                SELECT
                    s.sale_id,
                    s.product_id,
                    p.name AS product_name,
                    su.name AS supplier_name,
                    s.qty,
                    p.unit_price,
                    ROUND(s.qty * p.unit_price, 2) AS total_amount,
                    s.sale_date
                FROM Sale s
                JOIN Product p ON p.product_id = s.product_id
                JOIN Supplier su ON su.supplier_id = p.supplier_id
                {where_sql}
                ORDER BY s.sale_date DESC, s.sale_id DESC
                """,
                params,
            )

    def record_sale(self, product_id: int, qty: int, sale_date: str | None = None) -> dict[str, Any]:
        """Atomically record a sale and deduct stock; rolls back on insufficient stock."""
        tx_date = sale_date or date.today().isoformat()
        with self.connection() as conn:
            product = self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (product_id,))
            if not product:
                raise NotFoundError(f"Product {product_id} not found.")
            initial_stock = product["stock_qty"]

            next_id = self.fetch_one(conn, "SELECT COALESCE(MAX(sale_id), 0) + 1 AS nid FROM Sale")["nid"]
            try:
                with self.transaction(conn):
                    self.execute_dml(
                        conn,
                        "INSERT INTO Sale (sale_id, product_id, qty, sale_date) VALUES (?, ?, ?, ?)",
                        (next_id, product_id, qty, tx_date),
                    )
                    self.execute_dml(
                        conn,
                        "UPDATE Product SET stock_qty = stock_qty - ? WHERE product_id = ?",
                        (qty, product_id),
                    )
            except ConstraintViolationError as exc:
                # Re-verify after ROLLBACK that neither stock nor Sale changed
                after_product = self.fetch_one(conn, "SELECT stock_qty FROM Product WHERE product_id = ?", (product_id,))
                failed_rows = self.fetch_one(conn, "SELECT COUNT(*) AS cnt FROM Sale WHERE sale_id = ?", (next_id,))["cnt"]
                raise ConstraintViolationError(
                    f"{exc.message} (Stock unchanged at {after_product['stock_qty']}; failed sale rows persisted: {failed_rows})",
                    status_code=409,
                ) from exc

            updated_product = self.fetch_one(conn, "SELECT * FROM Product WHERE product_id = ?", (product_id,))
            inserted_sale = self.fetch_one(conn, "SELECT * FROM Sale WHERE sale_id = ?", (next_id,))
            return {
                "committed": True,
                "initial_stock": initial_stock,
                "updated_stock": updated_product["stock_qty"],
                "sale": inserted_sale,
                "product": updated_product,
            }

    # ------------------------------------------------------------------
    # Business Reports & Analytics (All 10 SQL Queries)
    # ------------------------------------------------------------------
    def get_business_reports(self, min_price: float = 200.0, max_price: float = 600.0) -> list[dict[str, Any]]:
        """Execute all 10 business SQL reports against the live database."""
        with self.connection() as conn:
            r1 = self.fetch_all(
                conn,
                """
                SELECT product_id, name AS product_name, unit_price
                FROM Product
                WHERE unit_price BETWEEN ? AND ?
                ORDER BY unit_price ASC, product_id ASC
                """,
                (min_price, max_price),
            )
            r2 = self.fetch_all(
                conn,
                """
                SELECT product_id, name AS product_name, stock_qty, reorder_level,
                       (reorder_level - stock_qty) AS stock_shortfall
                FROM Product
                WHERE stock_qty < reorder_level
                ORDER BY stock_shortfall DESC, product_id ASC
                """,
            )
            r3 = self.fetch_all(
                conn,
                """
                SELECT p.product_id, p.name AS product_name, SUM(s.qty) AS total_qty_sold
                FROM Sale s
                JOIN Product p ON p.product_id = s.product_id
                GROUP BY p.product_id, p.name
                ORDER BY total_qty_sold DESC, p.product_id ASC
                """,
            )
            r4 = self.fetch_all(
                conn,
                """
                SELECT su.supplier_id, su.name AS supplier_name,
                       ROUND(SUM(pu.qty * p.unit_price), 2) AS total_purchase_value
                FROM Purchase pu
                JOIN Product  p  ON p.product_id   = pu.product_id
                JOIN Supplier su ON su.supplier_id = p.supplier_id
                GROUP BY su.supplier_id, su.name
                ORDER BY total_purchase_value DESC, su.supplier_id ASC
                """,
            )
            r5 = self.fetch_all(
                conn,
                """
                SELECT su.supplier_id, su.name AS supplier_name, COUNT(p.product_id) AS product_count
                FROM Supplier su
                JOIN Product p ON p.supplier_id = su.supplier_id
                GROUP BY su.supplier_id, su.name
                HAVING COUNT(p.product_id) > 2
                ORDER BY product_count DESC, su.supplier_id ASC
                """,
            )
            r6 = self.fetch_all(
                conn,
                """
                SELECT p.product_id, p.name AS product_name, su.name AS supplier_name,
                       COALESCE(SUM(s.qty), 0) AS total_qty_sold
                FROM Product p
                JOIN Supplier su ON su.supplier_id = p.supplier_id
                LEFT JOIN Sale s ON s.product_id = p.product_id
                GROUP BY p.product_id, p.name, su.name
                ORDER BY p.product_id ASC
                """,
            )
            r7 = self.fetch_all(
                conn,
                """
                SELECT p.product_id, p.name AS product_name, p.stock_qty, p.unit_price
                FROM Product p
                LEFT JOIN Sale s ON s.product_id = p.product_id
                WHERE s.sale_id IS NULL
                ORDER BY p.product_id ASC
                """,
            )
            r8 = self.fetch_all(
                conn,
                """
                SELECT p.product_id, p.name AS product_name, SUM(s.qty) AS total_qty_sold
                FROM Sale s
                JOIN Product p ON p.product_id = s.product_id
                GROUP BY p.product_id, p.name
                HAVING SUM(s.qty) = (
                    SELECT MAX(product_totals.total_qty)
                    FROM (SELECT SUM(qty) AS total_qty FROM Sale GROUP BY product_id) AS product_totals
                )
                ORDER BY p.product_id ASC
                """,
            )
            r9 = self.fetch_all(
                conn,
                """
                SELECT product_id, name AS product_name, unit_price,
                       ROUND((SELECT AVG(unit_price) FROM Product), 2) AS avg_unit_price
                FROM Product
                WHERE unit_price > (SELECT AVG(unit_price) FROM Product)
                ORDER BY unit_price DESC, product_id ASC
                """,
            )
            r10 = self.fetch_all(
                conn,
                """
                SELECT product_id, product_name, stock_qty, reorder_level,
                       stock_shortfall, supplier_name, supplier_phone
                FROM vw_low_stock
                ORDER BY stock_shortfall DESC, product_id ASC
                """,
            )

        return [
            {
                "id": "price_band_catalog",
                "number": 1,
                "title": "Price Band Catalog",
                "subtitle": f"Products priced between Rs. {min_price:.2f} and Rs. {max_price:.2f}, sorted ascending",
                "sql": "SELECT product_id, name AS product_name, unit_price FROM Product WHERE unit_price BETWEEN ? AND ? ORDER BY unit_price ASC, product_id ASC;",
                "columns": ["product_id", "product_name", "unit_price"],
                "currency_columns": ["unit_price"],
                "rows": r1,
            },
            {
                "id": "low_stock_alerts",
                "number": 2,
                "title": "Low-Stock Reorder Alert",
                "subtitle": "Products currently operating below their configured reorder threshold",
                "sql": "SELECT product_id, name AS product_name, stock_qty, reorder_level, (reorder_level - stock_qty) AS stock_shortfall FROM Product WHERE stock_qty < reorder_level ORDER BY stock_shortfall DESC, product_id ASC;",
                "columns": ["product_id", "product_name", "stock_qty", "reorder_level", "stock_shortfall"],
                "currency_columns": [],
                "rows": r2,
            },
            {
                "id": "product_sales_volume",
                "number": 3,
                "title": "Product Sales Volume",
                "subtitle": "Total units sold per active product ranked by demand",
                "sql": "SELECT p.product_id, p.name AS product_name, SUM(s.qty) AS total_qty_sold FROM Sale s JOIN Product p ON p.product_id = s.product_id GROUP BY p.product_id, p.name ORDER BY total_qty_sold DESC, p.product_id ASC;",
                "columns": ["product_id", "product_name", "total_qty_sold"],
                "currency_columns": [],
                "rows": r3,
            },
            {
                "id": "supplier_procurement_spend",
                "number": 4,
                "title": "Supplier Procurement Spend",
                "subtitle": "Total historical purchase value grouped by supplier",
                "sql": "SELECT su.supplier_id, su.name AS supplier_name, ROUND(SUM(pu.qty * p.unit_price), 2) AS total_purchase_value FROM Purchase pu JOIN Product p ON p.product_id = pu.product_id JOIN Supplier su ON su.supplier_id = p.supplier_id GROUP BY su.supplier_id, su.name ORDER BY total_purchase_value DESC, su.supplier_id ASC;",
                "columns": ["supplier_id", "supplier_name", "total_purchase_value"],
                "currency_columns": ["total_purchase_value"],
                "rows": r4,
            },
            {
                "id": "core_multi_item_suppliers",
                "number": 5,
                "title": "Core Multi-Item Suppliers",
                "subtitle": "Key suppliers providing more than two distinct catalog products",
                "sql": "SELECT su.supplier_id, su.name AS supplier_name, COUNT(p.product_id) AS product_count FROM Supplier su JOIN Product p ON p.supplier_id = su.supplier_id GROUP BY su.supplier_id, su.name HAVING COUNT(p.product_id) > 2 ORDER BY product_count DESC, su.supplier_id ASC;",
                "columns": ["supplier_id", "supplier_name", "product_count"],
                "currency_columns": [],
                "rows": r5,
            },
            {
                "id": "complete_sales_matrix",
                "number": 6,
                "title": "Complete Product Sales Matrix",
                "subtitle": "All catalog items with supplier attribution and zero-filled unsold counts",
                "sql": "SELECT p.product_id, p.name AS product_name, su.name AS supplier_name, COALESCE(SUM(s.qty), 0) AS total_qty_sold FROM Product p JOIN Supplier su ON su.supplier_id = p.supplier_id LEFT JOIN Sale s ON s.product_id = p.product_id GROUP BY p.product_id, p.name, su.name ORDER BY p.product_id ASC;",
                "columns": ["product_id", "product_name", "supplier_name", "total_qty_sold"],
                "currency_columns": [],
                "rows": r6,
            },
            {
                "id": "unsold_inventory",
                "number": 7,
                "title": "Zero-Movement (Unsold) Inventory",
                "subtitle": "Stocked catalog items with no recorded sales transactions",
                "sql": "SELECT p.product_id, p.name AS product_name, p.stock_qty, p.unit_price FROM Product p LEFT JOIN Sale s ON s.product_id = p.product_id WHERE s.sale_id IS NULL ORDER BY p.product_id ASC;",
                "columns": ["product_id", "product_name", "stock_qty", "unit_price"],
                "currency_columns": ["unit_price"],
                "rows": r7,
            },
            {
                "id": "top_performing_product",
                "number": 8,
                "title": "Top-Performing Product(s)",
                "subtitle": "Highest-volume selling product(s), including tie detection",
                "sql": "SELECT p.product_id, p.name AS product_name, SUM(s.qty) AS total_qty_sold FROM Sale s JOIN Product p ON p.product_id = s.product_id GROUP BY p.product_id, p.name HAVING SUM(s.qty) = (SELECT MAX(t.total_qty) FROM (SELECT SUM(qty) AS total_qty FROM Sale GROUP BY product_id) AS t) ORDER BY p.product_id ASC;",
                "columns": ["product_id", "product_name", "total_qty_sold"],
                "currency_columns": [],
                "rows": r8,
            },
            {
                "id": "premium_priced_items",
                "number": 9,
                "title": "Premium-Priced Catalog Items",
                "subtitle": "Products priced above the catalog-wide average unit price",
                "sql": "SELECT product_id, name AS product_name, unit_price, ROUND((SELECT AVG(unit_price) FROM Product), 2) AS avg_unit_price FROM Product WHERE unit_price > (SELECT AVG(unit_price) FROM Product) ORDER BY unit_price DESC, product_id ASC;",
                "columns": ["product_id", "product_name", "unit_price", "avg_unit_price"],
                "currency_columns": ["unit_price", "avg_unit_price"],
                "rows": r9,
            },
            {
                "id": "actionable_reorder_directory",
                "number": 10,
                "title": "Actionable Reorder Directory (vw_low_stock)",
                "subtitle": "Live database view combining shortfall quantities with supplier phone contacts",
                "sql": "SELECT product_id, product_name, stock_qty, reorder_level, stock_shortfall, supplier_name, supplier_phone FROM vw_low_stock ORDER BY stock_shortfall DESC, product_id ASC;",
                "columns": ["product_id", "product_name", "stock_qty", "reorder_level", "stock_shortfall", "supplier_name", "supplier_phone"],
                "currency_columns": [],
                "rows": r10,
            },
        ]
