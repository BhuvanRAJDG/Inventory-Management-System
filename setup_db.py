"""Database initialization and reset script for the Inventory Management System.

Creates the 3NF schema from 1_schema.sql, loads the seed dataset from
2_data.sql, and builds the vw_low_stock view from 3_queries.sql.

Usage:
    python setup_db.py           # Initialize database if not already created
    python setup_db.py --reset   # Drop and recreate tables with initial dataset
"""
from __future__ import annotations

import argparse
from db import DatabaseManager


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize or reset the Inventory Management System database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop existing tables/view and reload initial dataset.",
    )
    args = parser.parse_args()

    db = DatabaseManager()
    db.ensure_initialized(reset=args.reset)
    action = "reset and seeded" if args.reset else "initialized"
    print(f"Database ({db.engine}) successfully {action}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
