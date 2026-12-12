"""Automated unit and integration tests for the Inventory Management System.

Verifies SQL schema constraints, referential integrity, logical stock
consistency, all 10 business SQL reports (including tie handling), atomic
transaction commit/rollback behavior, and the full Flask REST API + frontend
HTML integration.

Run:
    python test_inventory.py
    python -m pytest test_inventory.py -v
"""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import create_app
from db import DatabaseManager
from run_demo import (
    PROJECT_DIR,
    create_fresh_connection,
    execute_transaction_scenario,
    load_schema_and_data,
    parse_numbered_queries,
    parse_transaction_scenarios,
)


class InventoryDatabaseTests(unittest.TestCase):
    """Direct SQL schema, query, constraint, and transaction tests."""

    def setUp(self) -> None:
        self.conn = create_fresh_connection()
        load_schema_and_data(self.conn)

    def tearDown(self) -> None:
        self.conn.close()

    def _run_query_by_number(self, q_num: int) -> list[tuple]:
        sections = parse_numbered_queries(PROJECT_DIR / "3_queries.sql")
        _, stmts = sections[q_num - 1]
        rows: list[tuple] = []
        for stmt in stmts:
            cur = self.conn.execute(stmt)
            if stmt.upper().startswith("SELECT"):
                rows = cur.fetchall()
        return rows

    def test_initial_record_counts(self) -> None:
        counts = {
            tbl: self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            for tbl in ("Supplier", "Product", "Purchase", "Sale")
        }
        self.assertEqual(counts, {"Supplier": 5, "Product": 15, "Purchase": 20, "Sale": 18})

    def test_logical_stock_consistency(self) -> None:
        rows = self.conn.execute(
            """
            SELECT p.product_id,
                   p.stock_qty,
                   COALESCE((SELECT SUM(qty) FROM Purchase pu WHERE pu.product_id = p.product_id), 0)
                   - COALESCE((SELECT SUM(qty) FROM Sale s WHERE s.product_id = p.product_id), 0) AS expected_stock
            FROM Product p
            ORDER BY p.product_id
            """
        ).fetchall()
        for product_id, actual_stock, expected_stock in rows:
            self.assertEqual(actual_stock, expected_stock, f"Mismatch for product_id={product_id}")

    def test_invalid_foreign_keys(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Product VALUES (99, 'Ghost Product', 999, 100.00, 10, 5)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Purchase VALUES (99, 999, 10, '2026-03-15')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Sale VALUES (99, 999, 5, '2026-03-15')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("DELETE FROM Supplier WHERE supplier_id = 1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("DELETE FROM Product WHERE product_id = 1")

    def test_zero_purchase_quantity_rejected(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Purchase VALUES (99, 1, 0, '2026-03-15')")

    def test_negative_sale_quantity_rejected(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Sale VALUES (99, 1, -4, '2026-03-15')")

    def test_negative_stock_rejected(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Product VALUES (99, 'Bad Stock', 1, 50.00, -1, 5)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE Product SET stock_qty = -1 WHERE product_id = 1")

    def test_invalid_unit_price_rejected(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Product VALUES (99, 'Zero Price', 1, 0.00, 5, 2)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO Product VALUES (99, 'Negative Price', 1, -25.50, 5, 2)")

    def test_all_ten_queries(self) -> None:
        q1 = self._run_query_by_number(1)
        self.assertEqual([r[0] for r in q1], [15, 12, 14, 6, 2, 10, 5])

        q2 = self._run_query_by_number(2)
        self.assertEqual([r[0] for r in q2], [5, 9, 12, 2, 8])

        q3 = self._run_query_by_number(3)
        self.assertEqual(len(q3), 12)
        self.assertEqual(q3[0], (1, "Spiral Ruled Notebook (200 Pages)", 135))

        q4 = self._run_query_by_number(4)
        self.assertEqual(len(q4), 5)
        self.assertEqual(q4[0][0], 2)
        self.assertAlmostEqual(q4[0][2], 85226.00, places=2)

        q5 = self._run_query_by_number(5)
        self.assertEqual([r[0] for r in q5], [1, 2, 3])

        q6 = self._run_query_by_number(6)
        self.assertEqual(len(q6), 15)
        self.assertEqual([r[0] for r in q6 if r[3] == 0], [4, 11, 15])

        q7 = self._run_query_by_number(7)
        self.assertEqual([r[0] for r in q7], [4, 11, 15])

        q8 = self._run_query_by_number(8)
        self.assertEqual(q8, [(1, "Spiral Ruled Notebook (200 Pages)", 135)])

        q9 = self._run_query_by_number(9)
        self.assertEqual([r[0] for r in q9], [8, 9, 7, 11, 5, 10])

        q10 = self._run_query_by_number(10)
        self.assertEqual([r[0] for r in q10], [5, 9, 12, 2, 8])

    def test_q8_handles_ties_correctly(self) -> None:
        self.conn.execute("INSERT INTO Sale VALUES (90, 11, 135, '2026-03-14')")
        q8 = self._run_query_by_number(8)
        self.assertEqual([r[0] for r in q8], [1, 11])

    def test_scenario_a_successful_transaction(self) -> None:
        scenarios = parse_transaction_scenarios(PROJECT_DIR / "4_transaction.sql")
        committed, err, selects = execute_transaction_scenario(self.conn, scenarios["SCENARIO_A"])
        self.assertTrue(committed)
        self.assertIsNone(err)
        self.assertEqual(selects[0][2][0][2], 18)
        self.assertEqual(selects[1][2][0][2], 14)
        self.assertEqual(selects[2][2], [(19, 7, 4, "2026-03-15")])

    def test_scenario_b_failed_transaction_and_rollback(self) -> None:
        scenarios = parse_transaction_scenarios(PROJECT_DIR / "4_transaction.sql")
        committed, err, selects = execute_transaction_scenario(self.conn, scenarios["SCENARIO_B"])
        self.assertFalse(committed)
        self.assertIsNotNone(err)
        self.assertEqual(selects[0][2][0][2], 4)
        self.assertEqual(selects[1][2][0][2], 4)
        self.assertEqual(selects[2][2][0][0], 0)
        count_20 = self.conn.execute("SELECT COUNT(*) FROM Sale WHERE sale_id = 20").fetchone()[0]
        self.assertEqual(count_20, 0)


class InventoryApiIntegrationTests(unittest.TestCase):
    """End-to-end Flask API, UI HTML, CRUD, and transaction tests."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        db_file = str(Path(self.tmp_dir.name) / "test_inventory.db")
        self.db_manager = DatabaseManager(
            {
                "engine": "sqlite",
                "sqlite_path": db_file,
                "mysql_host": "localhost",
                "mysql_port": 3306,
                "mysql_user": "root",
                "mysql_password": "",
                "mysql_database": "inventory_management",
            }
        )
        self.app = create_app(db_manager=self.db_manager, init_db=True)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_frontend_html_title_and_no_academic_leakage(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("<title>Inventory Management System</title>", html)
        self.assertIn("Reports &amp; Analytics", html)
        for forbidden in ("1SI24AD", "Siddaganga", "Bhuvan", "Anusha", "Anirudh", "SQL Reports"):
            self.assertNotIn(forbidden, html)

    def test_dashboard_live_kpis(self) -> None:
        data = self.client.get("/api/dashboard").get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["kpis"]["total_suppliers"], 5)
        self.assertEqual(data["kpis"]["total_products"], 15)
        self.assertEqual(data["kpis"]["low_stock_count"], 5)
        self.assertEqual(data["kpis"]["unsold_products_count"], 3)
        self.assertEqual(len(data["low_stock_items"]), 5)
        self.assertEqual(len(data["top_products"]), 6)

    def test_supplier_crud_and_constraints(self) -> None:
        # Create valid supplier
        res = self.client.post(
            "/api/suppliers",
            json={"name": "Apex Office Depot", "city": "Hubballi", "phone": "9800012345"},
        )
        self.assertEqual(res.status_code, 201)
        new_id = res.get_json()["item"]["supplier_id"]

        # Duplicate phone must fail
        dup = self.client.post(
            "/api/suppliers",
            json={"name": "Another Vendor", "city": "Mysuru", "phone": "9800012345"},
        )
        self.assertEqual(dup.status_code, 409)

        # Update supplier
        upd = self.client.put(
            f"/api/suppliers/{new_id}",
            json={"name": "Apex Office Depot LLP", "city": "Hubballi", "phone": "9800012345"},
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.get_json()["item"]["name"], "Apex Office Depot LLP")

        # Referenced supplier cannot be deleted (ON DELETE RESTRICT)
        blocked = self.client.delete("/api/suppliers/1")
        self.assertEqual(blocked.status_code, 409)

        # Unreferenced supplier can be deleted
        deleted = self.client.delete(f"/api/suppliers/{new_id}")
        self.assertEqual(deleted.status_code, 200)

    def test_product_crud_filters_and_constraints(self) -> None:
        # Filter low stock and price range
        low = self.client.get("/api/products?low_stock=1").get_json()
        self.assertEqual(len(low["items"]), 5)
        band = self.client.get("/api/products?min_price=200&max_price=600").get_json()
        self.assertEqual(len(band["items"]), 7)

        # Invalid unit price rejected
        bad_price = self.client.post(
            "/api/products",
            json={"name": "Zero Price", "supplier_id": 1, "unit_price": 0, "stock_qty": 5, "reorder_level": 2},
        )
        self.assertEqual(bad_price.status_code, 409)

        # Invalid FK rejected
        bad_fk = self.client.post(
            "/api/products",
            json={"name": "Bad FK", "supplier_id": 999, "unit_price": 100, "stock_qty": 5, "reorder_level": 2},
        )
        self.assertEqual(bad_fk.status_code, 409)

        # Create, update, delete valid unreferenced product
        created = self.client.post(
            "/api/products",
            json={"name": "Desk Organizer Tray", "supplier_id": 1, "unit_price": 340.00, "stock_qty": 12, "reorder_level": 5},
        )
        self.assertEqual(created.status_code, 201)
        pid = created.get_json()["item"]["product_id"]

        updated = self.client.put(
            f"/api/products/{pid}",
            json={"name": "Mesh Desk Organizer", "supplier_id": 1, "unit_price": 360.00, "stock_qty": 15, "reorder_level": 5},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["item"]["unit_price"], 360.0)

        self.assertEqual(self.client.delete(f"/api/products/{pid}").status_code, 200)

    def test_purchase_and_sale_atomic_transactions_via_api(self) -> None:
        # Valid purchase increments stock (Product 9: 4 -> 14)
        pur = self.client.post("/api/purchases", json={"product_id": 9, "qty": 10, "purchase_date": "2026-04-01"})
        self.assertEqual(pur.status_code, 201)
        self.assertEqual(pur.get_json()["initial_stock"], 4)
        self.assertEqual(pur.get_json()["updated_stock"], 14)

        # Valid sale deducts stock atomically (Product 7: 18 -> 14)
        sale_ok = self.client.post("/api/sales", json={"product_id": 7, "qty": 4, "sale_date": "2026-04-02"})
        self.assertEqual(sale_ok.status_code, 201)
        self.assertEqual(sale_ok.get_json()["initial_stock"], 18)
        self.assertEqual(sale_ok.get_json()["updated_stock"], 14)

        # Excessive sale rolls back cleanly and persists 0 sale rows
        before_sales_count = len(self.client.get("/api/sales").get_json()["items"])
        sale_fail = self.client.post("/api/sales", json={"product_id": 7, "qty": 99, "sale_date": "2026-04-02"})
        self.assertEqual(sale_fail.status_code, 409)
        self.assertIn("rolled back", sale_fail.get_json()["error"].lower())

        after_sales_count = len(self.client.get("/api/sales").get_json()["items"])
        self.assertEqual(after_sales_count, before_sales_count)

        prod7 = [p for p in self.client.get("/api/products").get_json()["items"] if p["product_id"] == 7][0]
        self.assertEqual(prod7["stock_qty"], 14)

    def test_all_ten_business_reports_and_reset(self) -> None:
        rep_res = self.client.get("/api/reports?min_price=200&max_price=600").get_json()
        self.assertTrue(rep_res["ok"])
        reports = rep_res["reports"]
        self.assertEqual(len(reports), 10)
        self.assertEqual([len(r["rows"]) for r in reports], [7, 5, 12, 5, 3, 15, 3, 1, 6, 5])
        # Verify Q8 displayed SQL matches executed SQL alias
        self.assertIn("product_totals", reports[7]["sql"])

        # Verify /api/low-stock reads directly from vw_low_stock
        low_res = self.client.get("/api/low-stock").get_json()
        self.assertEqual(len(low_res["items"]), 5)
        self.assertEqual([r["product_id"] for r in low_res["items"]], [5, 9, 12, 2, 8])

        # Verify dynamic parameters & empty result handling
        narrow = self.client.get("/api/reports?min_price=1000&max_price=1300").get_json()["reports"][0]
        self.assertEqual(len(narrow["rows"]), 2)
        empty = self.client.get("/api/reports?min_price=9000&max_price=9999").get_json()["reports"][0]
        self.assertEqual(empty["rows"], [])

        # Verify reset protection rejects missing/invalid confirmation
        self.client.post("/api/sales", json={"product_id": 7, "qty": 2, "sale_date": "2026-04-03"})
        blocked_reset = self.client.post("/api/database/reset", json={})
        self.assertEqual(blocked_reset.status_code, 400)
        self.assertEqual(len(self.client.get("/api/sales").get_json()["items"]), 19)

        # Verify confirmed reset restores initial dataset
        reset = self.client.post("/api/database/reset", json={"confirm": "RESET"})
        self.assertEqual(reset.status_code, 200)
        self.assertEqual(len(self.client.get("/api/sales").get_json()["items"]), 18)

    def test_concurrent_sales_prevent_overselling_and_id_collisions(self) -> None:
        # Product 9 starts with stock_qty = 4; two concurrent threads each try to buy 3 units.
        # Only one can succeed (leaving stock=1); the second must roll back.
        def attempt_sale() -> int:
            app_instance = create_app(db_manager=self.db_manager, init_db=False)
            client = app_instance.test_client()
            resp = client.post("/api/sales", json={"product_id": 9, "qty": 3, "sale_date": "2026-04-04"})
            return resp.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(lambda _: attempt_sale(), range(2)))

        self.assertEqual(statuses, [201, 409])
        prod9 = [p for p in self.client.get("/api/products").get_json()["items"] if p["product_id"] == 9][0]
        self.assertEqual(prod9["stock_qty"], 1)

    def test_persistence_across_app_restart(self) -> None:
        self.client.post("/api/sales", json={"product_id": 7, "qty": 2, "sale_date": "2026-04-05"})
        restarted_app = create_app(db_manager=self.db_manager, init_db=True)
        restarted_client = restarted_app.test_client()
        sales = restarted_client.get("/api/sales").get_json()["items"]
        self.assertEqual(len(sales), 19)
        prod7 = [p for p in restarted_client.get("/api/products").get_json()["items"] if p["product_id"] == 7][0]
        self.assertEqual(prod7["stock_qty"], 16)


if __name__ == "__main__":
    unittest.main(verbosity=2)
