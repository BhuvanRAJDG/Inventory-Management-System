"""Inventory Management System — Python SQLite Demonstration Runner.

Executes the MySQL 8.0-targeted SQL scripts (1_schema.sql, 2_data.sql,
3_queries.sql, and 4_transaction.sql) against an in-memory SQLite 3 database
with foreign key enforcement enabled. Explicit SQL dialect mapping is applied
only where MySQL and SQLite differ (START TRANSACTION -> BEGIN; MySQL stored
procedure block skipped in favor of Python try/except transaction control).

Usage:
    python run_demo.py
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from typing import Iterable

PROJECT_DIR = Path(__file__).parent
CURRENCY_COLUMNS = {
    "unit_price",
    "total_purchase_value",
    "avg_unit_price",
}
INTEGER_COLUMNS = {
    "supplier_id",
    "product_id",
    "purchase_id",
    "sale_id",
    "qty",
    "stock_qty",
    "reorder_level",
    "stock_shortfall",
    "total_qty_sold",
    "product_count",
    "initial_stock",
    "updated_stock",
    "stock_after_rollback",
    "failed_sale_row_count",
}


def create_fresh_connection() -> sqlite3.Connection:
    """Create a fresh in-memory SQLite connection with FK constraints enabled."""
    # isolation_level=None puts sqlite3 in autocommit mode so explicit
    # BEGIN / COMMIT / ROLLBACK statements control transactions cleanly.
    conn = sqlite3.connect(":memory:", isolation_level=None)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def load_schema_and_data(conn: sqlite3.Connection, base_dir: Path = PROJECT_DIR) -> None:
    """Load 1_schema.sql and 2_data.sql into the database."""
    for filename in ("1_schema.sql", "2_data.sql"):
        sql_text = (base_dir / filename).read_text(encoding="utf-8")
        conn.executescript(sql_text)


def parse_numbered_queries(sql_path: Path) -> list[tuple[str, list[str]]]:
    """Parse 3_queries.sql into ordered (title, statements) tuples."""
    lines = sql_path.read_text(encoding="utf-8").splitlines()
    sections: list[tuple[str, list[str]]] = []
    current_title = ""
    buffer: list[str] = []

    def flush_buffer() -> None:
        if not current_title:
            return
        sql_chunk = "\n".join(buffer).strip()
        stmts = [s.strip() for s in sql_chunk.split(";") if s.strip()]
        if stmts:
            sections.append((current_title, stmts))

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("-- Q"):
            flush_buffer()
            buffer = []
            current_title = stripped[3:].strip()
        elif not stripped.startswith("--"):
            buffer.append(line)

    flush_buffer()
    return sections


def parse_transaction_scenarios(sql_path: Path) -> dict[str, list[str]]:
    """Extract Scenario A and Scenario B SQL statements from 4_transaction.sql."""
    lines = sql_path.read_text(encoding="utf-8").splitlines()
    scenarios: dict[str, list[str]] = {"SCENARIO_A": [], "SCENARIO_B": []}
    buffers: dict[str, list[str]] = {"SCENARIO_A": [], "SCENARIO_B": []}
    active_key: str | None = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("-- [MYSQL_STORED_PROCEDURE_START]"):
            break
        if stripped.startswith("-- [SCENARIO_A]"):
            active_key = "SCENARIO_A"
            continue
        if stripped.startswith("-- [SCENARIO_B]"):
            active_key = "SCENARIO_B"
            continue
        if stripped.startswith("--") or active_key is None:
            continue
        buffers[active_key].append(line)

    for key, buf in buffers.items():
        sql_chunk = "\n".join(buf).strip()
        scenarios[key] = [s.strip() for s in sql_chunk.split(";") if s.strip()]

    return scenarios


def map_mysql_to_sqlite(sql_stmt: str) -> str:
    """Translate MySQL transaction start syntax to SQLite equivalent."""
    if sql_stmt.strip().upper() == "START TRANSACTION":
        return "BEGIN"
    return sql_stmt


def execute_transaction_scenario(
    conn: sqlite3.Connection, statements: Iterable[str]
) -> tuple[bool, str | None, list[tuple[str, list[str], list[tuple]]]]:
    """Execute a parsed transaction scenario on SQLite with rollback on error.

    Returns (committed, error_message, select_outputs).
    """
    select_outputs: list[tuple[str, list[str], list[tuple]]] = []
    in_tx = False
    aborted = False
    committed = False
    error_message: str | None = None

    for raw_stmt in statements:
        stmt = map_mysql_to_sqlite(raw_stmt)
        upper_stmt = stmt.upper()

        if upper_stmt == "BEGIN":
            conn.execute("BEGIN")
            in_tx = True
            aborted = False
            continue

        if upper_stmt == "COMMIT":
            if in_tx and not aborted:
                conn.execute("COMMIT")
                in_tx = False
                committed = True
            elif in_tx and aborted:
                conn.execute("ROLLBACK")
                in_tx = False
            continue

        if upper_stmt == "ROLLBACK":
            if in_tx:
                conn.execute("ROLLBACK")
                in_tx = False
            aborted = False
            continue

        if upper_stmt.startswith("SELECT"):
            cur = conn.execute(stmt)
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            select_outputs.append((stmt, cols, rows))
            continue

        if aborted:
            continue

        try:
            conn.execute(stmt)
        except sqlite3.IntegrityError as exc:
            error_message = str(exc)
            aborted = True
            if in_tx:
                conn.execute("ROLLBACK")
                in_tx = False
            committed = False

    if in_tx:
        conn.execute("ROLLBACK")

    return committed, error_message, select_outputs


def format_cell(col_name: str, value: object) -> str:
    """Format table values consistently (currency to 2 decimals)."""
    if value is None:
        return "NULL"
    if col_name in CURRENCY_COLUMNS:
        return f"{float(value):.2f}"
    if col_name in INTEGER_COLUMNS and isinstance(value, (int, float)):
        return str(int(value))
    return str(value)


def is_numeric_column(col_name: str, rows: list[tuple], col_idx: int) -> bool:
    """Determine if a column should be right-aligned."""
    if col_name in CURRENCY_COLUMNS or col_name in INTEGER_COLUMNS:
        return True
    return all(isinstance(r[col_idx], (int, float)) for r in rows if r[col_idx] is not None)


def print_table(cols: list[str], rows: list[tuple], indent: str = "  ") -> None:
    """Print an aligned ASCII result table and row count."""
    formatted_rows = [
        [format_cell(col, val) for col, val in zip(cols, row)]
        for row in rows
    ]
    widths = [
        max([len(col)] + [len(f_row[i]) for f_row in formatted_rows])
        for i, col in enumerate(cols)
    ]
    right_aligned = [is_numeric_column(col, rows, i) for i, col in enumerate(cols)]

    def fmt_line(values: list[str]) -> str:
        cells = [
            val.rjust(w) if right_aligned[i] else val.ljust(w)
            for i, (val, w) in enumerate(zip(values, widths))
        ]
        return indent + " | ".join(cells)

    separator = indent + "-+-".join("-" * w for w in widths)
    print(fmt_line(cols))
    print(separator)
    if formatted_rows:
        for f_row in formatted_rows:
            print(fmt_line(f_row))
    else:
        print(f"{indent}(no rows returned)")
    print(f"{indent}Rows returned: {len(rows)}")


def print_banner() -> None:
    """Print application header and engine details."""
    line = "=" * 78
    print(line)
    print("  INVENTORY MANAGEMENT SYSTEM")
    print(line)
    print(f"  DB Engine    : SQLite {sqlite3.sqlite_version} (Built-in local execution)")
    print("  Primary SQL  : MySQL 8.0+ compatible scripts (1_schema.sql .. 4_transaction.sql)")
    print(line)


def get_table_counts(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """Return record counts for all four core tables."""
    tables = ("Supplier", "Product", "Purchase", "Sale")
    return [
        (tbl, conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        for tbl in tables
    ]


def run_constraint_tests() -> list[tuple[str, bool, str]]:
    """Execute negative integrity/CHECK/FK tests on an isolated fresh database."""
    test_conn = create_fresh_connection()
    load_schema_and_data(test_conn)

    cases = [
        (
            "Invalid foreign key (Product.supplier_id = 999)",
            "INSERT INTO Product VALUES (99, 'Invalid Item', 999, 100.00, 10, 5)",
        ),
        (
            "Invalid foreign key (Purchase.product_id = 999)",
            "INSERT INTO Purchase VALUES (99, 999, 10, '2026-03-15')",
        ),
        (
            "Invalid foreign key (Sale.product_id = 999)",
            "INSERT INTO Sale VALUES (99, 999, 5, '2026-03-15')",
        ),
        (
            "Zero purchase quantity (Purchase.qty = 0)",
            "INSERT INTO Purchase VALUES (99, 1, 0, '2026-03-15')",
        ),
        (
            "Negative sale quantity (Sale.qty = -5)",
            "INSERT INTO Sale VALUES (99, 1, -5, '2026-03-15')",
        ),
        (
            "Negative stock quantity (Product.stock_qty = -1)",
            "UPDATE Product SET stock_qty = -1 WHERE product_id = 1",
        ),
        (
            "Zero unit price (Product.unit_price = 0.00)",
            "INSERT INTO Product VALUES (99, 'Free Item', 1, 0.00, 5, 2)",
        ),
        (
            "Negative unit price (Product.unit_price = -50.00)",
            "INSERT INTO Product VALUES (99, 'Bad Price Item', 1, -50.00, 5, 2)",
        ),
        (
            "Negative reorder level (Product.reorder_level = -1)",
            "INSERT INTO Product VALUES (99, 'Bad Reorder Item', 1, 50.00, 5, -1)",
        ),
    ]

    results: list[tuple[str, bool, str]] = []
    for label, sql in cases:
        try:
            test_conn.execute(sql)
            results.append((label, False, "Unexpectedly succeeded without IntegrityError"))
        except sqlite3.IntegrityError as exc:
            results.append((label, True, f"Rejected as expected ({exc})"))
    test_conn.close()
    return results


def main() -> int:
    """Run full demo: schema/data load, Q1-Q10, constraint tests, transactions, summary."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    print_banner()
    conn = create_fresh_connection()
    load_schema_and_data(conn)

    print("\n[1] INITIAL TABLE RECORD COUNTS (Before Transaction Demo)")
    print_table(["table_name", "record_count"], get_table_counts(conn))

    # Execute business reports from 3_queries.sql
    print("\n[2] BUSINESS REPORTS & ANALYTICS")
    query_sections = parse_numbered_queries(PROJECT_DIR / "3_queries.sql")
    test_results: list[tuple[str, bool, str]] = []

    for title, statements in query_sections:
        print(f"\n{title}")
        last_cols: list[str] = []
        last_rows: list[tuple] = []
        for stmt in statements:
            cur = conn.execute(stmt)
            if stmt.upper().startswith("SELECT"):
                last_cols = [desc[0] for desc in cur.description]
                last_rows = cur.fetchall()
        print_table(last_cols, last_rows)
        q_label = title.split(".", 1)[0]
        test_results.append((f"Query {q_label}", len(last_rows) > 0, f"{len(last_rows)} rows"))

    # Execute integrity constraint tests
    print("\n[3] DATABASE CONSTRAINT & REFERENTIAL INTEGRITY TESTS")
    constraint_results = run_constraint_tests()
    for label, passed, detail in constraint_results:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {label}: {detail}")
        test_results.append((label, passed, detail))

    # Execute Bonus Transactions from 4_transaction.sql
    print("\n[4] BONUS TRANSACTION DEMONSTRATION (from 4_transaction.sql)")
    print("  Dialect Note: Primary SQL uses MySQL 8.0 START TRANSACTION and")
    print("  sp_record_sale (DECLARE EXIT HANDLER FOR SQLEXCEPTION).")
    print("  SQLite maps START TRANSACTION -> BEGIN and handles rollback via")
    print("  Python try/except sqlite3.IntegrityError.")

    scenarios = parse_transaction_scenarios(PROJECT_DIR / "4_transaction.sql")

    # Scenario A: Successful Sale
    print("\n--- Scenario A: Successful Sale (4 units of Product 7: Laptop Stand) ---")
    committed_a, err_a, selects_a = execute_transaction_scenario(conn, scenarios["SCENARIO_A"])
    labels_a = ["Initial Stock (Before COMMIT)", "Updated Stock (After COMMIT)", "Inserted Sale Record (sale_id = 19)"]
    for lbl, (_, cols, rows) in zip(labels_a, selects_a):
        print(f"  {lbl}:")
        print_table(cols, rows, indent="    ")
    if committed_a and err_a is None:
        print("  [SUCCESS] Transaction committed atomically; stock updated and sale persisted.")
    else:
        print(f"  [ERROR] Transaction failed unexpectedly: {err_a}")
    scenario_a_ok = (
        committed_a
        and err_a is None
        and selects_a[0][2][0][2] == 18
        and selects_a[1][2][0][2] == 14
        and len(selects_a[2][2]) == 1
    )
    test_results.append(("Transaction Scenario A (COMMIT)", scenario_a_ok, "Stock 18 -> 14; Sale 19 saved"))

    # Scenario B: Insufficient Stock & Rollback
    print("\n--- Scenario B: Insufficient Stock (25 units of Product 9: Calculator; available = 4) ---")
    committed_b, err_b, selects_b = execute_transaction_scenario(conn, scenarios["SCENARIO_B"])
    labels_b = [
        "Initial Stock (Before Transaction)",
        "Stock After ROLLBACK (Must Remain Unchanged)",
        "Failed Sale Verification (Must Be 0 Rows)",
    ]
    for lbl, (_, cols, rows) in zip(labels_b, selects_b):
        print(f"  {lbl}:")
        print_table(cols, rows, indent="    ")
    if not committed_b and err_b is not None:
        print(f"  [REJECTED & ROLLED BACK] {err_b}. All changes rolled back cleanly.")
    else:
        print("  [ERROR] Insufficient-stock transaction was not rejected as expected.")
    scenario_b_ok = (
        not committed_b
        and err_b is not None
        and selects_b[0][2][0][2] == 4
        and selects_b[1][2][0][2] == 4
        and selects_b[2][2][0][0] == 0
    )
    test_results.append(("Transaction Scenario B (ROLLBACK)", scenario_b_ok, "Stock kept at 4; Sale 20 = 0 rows"))

    print("\n[5] TABLE RECORD COUNTS (After Bonus Transaction)")
    print_table(["table_name", "record_count"], get_table_counts(conn))

    # Final Test Summary
    passed_count = sum(1 for _, ok, _ in test_results if ok)
    total_count = len(test_results)
    print("\n[6] FINAL TEST SUMMARY (Verified on SQLite)")
    print(f"  Total Checks Executed : {total_count}")
    print(f"  Passed                : {passed_count}")
    print(f"  Failed                : {total_count - passed_count}")
    print("=" * 78)

    conn.close()
    return 0 if passed_count == total_count else 1


if __name__ == "__main__":
    raise SystemExit(main())
