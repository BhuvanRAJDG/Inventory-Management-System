"""Flask web application for the Inventory Management System.

Serves the responsive web interface and JSON REST API backed by SQLite
(default) or MySQL 8.0+ (configured via .env).
"""
from __future__ import annotations

import os
from datetime import date
from typing import Any

from flask import Flask, jsonify, render_template, request

from db import DatabaseManager, InventoryError


def _parse_int(value: Any, field: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise InventoryError(f"{field} must be a valid integer.", status_code=400) from exc


def _parse_float(value: Any, field: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise InventoryError(f"{field} must be a valid number.", status_code=400) from exc


def _parse_non_empty(value: Any, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise InventoryError(f"{field} is required.", status_code=400)
    return text


def _parse_date(value: Any, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        return date.today().isoformat()
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise InventoryError(f"{field} must be in YYYY-MM-DD format.", status_code=400) from exc
    return text


def create_app(db_manager: DatabaseManager | None = None, init_db: bool = True) -> Flask:
    """Application factory for testability and standalone execution."""
    app = Flask(__name__)
    db = db_manager or DatabaseManager()
    if init_db:
        db.ensure_initialized(reset=False)
    app.config["DB_MANAGER"] = db

    @app.errorhandler(InventoryError)
    def handle_inventory_error(err: InventoryError):
        return jsonify({"ok": False, "error": err.message}), err.status_code

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True, "engine": db.engine})

    @app.get("/api/dashboard")
    def dashboard():
        return jsonify({"ok": True, **db.get_dashboard_data()})

    # --- Suppliers ---
    @app.get("/api/suppliers")
    def get_suppliers():
        search = request.args.get("search", "")
        return jsonify({"ok": True, "items": db.list_suppliers(search=search)})

    @app.post("/api/suppliers")
    def post_supplier():
        payload = request.get_json(silent=True) or {}
        name = _parse_non_empty(payload.get("name"), "Supplier name")
        city = _parse_non_empty(payload.get("city"), "City")
        phone = _parse_non_empty(payload.get("phone"), "Phone number")
        created = db.create_supplier(name=name, city=city, phone=phone)
        return jsonify({"ok": True, "item": created}), 201

    @app.put("/api/suppliers/<int:supplier_id>")
    def put_supplier(supplier_id: int):
        payload = request.get_json(silent=True) or {}
        name = _parse_non_empty(payload.get("name"), "Supplier name")
        city = _parse_non_empty(payload.get("city"), "City")
        phone = _parse_non_empty(payload.get("phone"), "Phone number")
        updated = db.update_supplier(supplier_id=supplier_id, name=name, city=city, phone=phone)
        return jsonify({"ok": True, "item": updated})

    @app.delete("/api/suppliers/<int:supplier_id>")
    def delete_supplier(supplier_id: int):
        db.delete_supplier(supplier_id)
        return jsonify({"ok": True})

    # --- Products ---
    @app.get("/api/products")
    def get_products():
        search = request.args.get("search", "")
        sup_raw = request.args.get("supplier_id", "").strip()
        supplier_id = _parse_int(sup_raw, "supplier_id") if sup_raw else None
        low_stock_only = request.args.get("low_stock", "").lower() in ("1", "true", "yes")
        min_raw = request.args.get("min_price", "").strip()
        max_raw = request.args.get("max_price", "").strip()
        min_price = _parse_float(min_raw, "min_price") if min_raw else None
        max_price = _parse_float(max_raw, "max_price") if max_raw else None
        if min_price is not None and max_price is not None and min_price > max_price:
            raise InventoryError("Minimum price cannot exceed maximum price.", status_code=400)
        items = db.list_products(
            search=search,
            supplier_id=supplier_id,
            low_stock_only=low_stock_only,
            min_price=min_price,
            max_price=max_price,
        )
        return jsonify({"ok": True, "items": items})

    @app.post("/api/products")
    def post_product():
        payload = request.get_json(silent=True) or {}
        name = _parse_non_empty(payload.get("name"), "Product name")
        supplier_id = _parse_int(payload.get("supplier_id"), "Supplier")
        unit_price = _parse_float(payload.get("unit_price"), "Unit price")
        stock_qty = _parse_int(payload.get("stock_qty", 0), "Stock quantity")
        reorder_level = _parse_int(payload.get("reorder_level", 10), "Reorder level")
        created = db.create_product(
            name=name,
            supplier_id=supplier_id,
            unit_price=unit_price,
            stock_qty=stock_qty,
            reorder_level=reorder_level,
        )
        return jsonify({"ok": True, "item": created}), 201

    @app.put("/api/products/<int:product_id>")
    def put_product(product_id: int):
        payload = request.get_json(silent=True) or {}
        name = _parse_non_empty(payload.get("name"), "Product name")
        supplier_id = _parse_int(payload.get("supplier_id"), "Supplier")
        unit_price = _parse_float(payload.get("unit_price"), "Unit price")
        stock_qty = _parse_int(payload.get("stock_qty"), "Stock quantity")
        reorder_level = _parse_int(payload.get("reorder_level"), "Reorder level")
        updated = db.update_product(
            product_id=product_id,
            name=name,
            supplier_id=supplier_id,
            unit_price=unit_price,
            stock_qty=stock_qty,
            reorder_level=reorder_level,
        )
        return jsonify({"ok": True, "item": updated})

    @app.delete("/api/products/<int:product_id>")
    def delete_product(product_id: int):
        db.delete_product(product_id)
        return jsonify({"ok": True})

    # --- Purchases ---
    @app.get("/api/purchases")
    def get_purchases():
        pid_raw = request.args.get("product_id", "").strip()
        product_id = _parse_int(pid_raw, "product_id") if pid_raw else None
        return jsonify({"ok": True, "items": db.list_purchases(product_id=product_id)})

    @app.post("/api/purchases")
    def post_purchase():
        payload = request.get_json(silent=True) or {}
        product_id = _parse_int(payload.get("product_id"), "Product")
        qty = _parse_int(payload.get("qty"), "Quantity")
        purchase_date = _parse_date(payload.get("purchase_date"), "Purchase date")
        result = db.record_purchase(product_id=product_id, qty=qty, purchase_date=purchase_date)
        return jsonify({"ok": True, **result}), 201

    # --- Sales (Atomic Transaction) ---
    @app.get("/api/sales")
    def get_sales():
        pid_raw = request.args.get("product_id", "").strip()
        product_id = _parse_int(pid_raw, "product_id") if pid_raw else None
        return jsonify({"ok": True, "items": db.list_sales(product_id=product_id)})

    @app.post("/api/sales")
    def post_sale():
        payload = request.get_json(silent=True) or {}
        product_id = _parse_int(payload.get("product_id"), "Product")
        qty = _parse_int(payload.get("qty"), "Quantity")
        sale_date = _parse_date(payload.get("sale_date"), "Sale date")
        result = db.record_sale(product_id=product_id, qty=qty, sale_date=sale_date)
        return jsonify({"ok": True, **result}), 201

    # --- Low-Stock View Endpoint (vw_low_stock) ---
    @app.get("/api/low-stock")
    def get_low_stock():
        return jsonify({"ok": True, "items": db.list_low_stock()})

    # --- Reports & Analytics ---
    @app.get("/api/reports")
    def get_reports():
        min_raw = request.args.get("min_price", "200.00").strip()
        max_raw = request.args.get("max_price", "600.00").strip()
        min_price = _parse_float(min_raw, "min_price")
        max_price = _parse_float(max_raw, "max_price")
        if min_price > max_price:
            raise InventoryError("Minimum price cannot exceed maximum price.", status_code=400)
        reports = db.get_business_reports(min_price=min_price, max_price=max_price)
        return jsonify({"ok": True, "reports": reports})

    # --- Protected Sample Dataset Restore ---
    @app.post("/api/database/reset")
    def reset_database():
        allow_reset = os.getenv("ALLOW_DB_RESET", "true").strip().lower() in ("1", "true", "yes")
        if not allow_reset:
            raise InventoryError("Database reset is disabled by server configuration.", status_code=403)
        payload = request.get_json(silent=True) or {}
        if payload.get("confirm") != "RESET":
            raise InventoryError('Confirmation required: send {"confirm": "RESET"}.', status_code=400)
        db.ensure_initialized(reset=True)
        return jsonify({"ok": True, "message": "Database restored to initial sample dataset."})

    return app


if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("FLASK_PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    application = create_app()
    application.run(host=host, port=port, debug=debug)
