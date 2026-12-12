-- =============================================================================
-- Inventory Management System
-- File: 1_schema.sql
-- Purpose: Normalized 3NF relational database schema with integrity constraints
-- Primary Target: MySQL 8.0+ (compatible with SQLite 3.45+ with FK pragma)
-- =============================================================================

DROP VIEW  IF EXISTS vw_low_stock;
DROP TABLE IF EXISTS Sale;
DROP TABLE IF EXISTS Purchase;
DROP TABLE IF EXISTS Product;
DROP TABLE IF EXISTS Supplier;

-- 1. Supplier Table
-- Functional Dependency: supplier_id -> name, city, phone
CREATE TABLE Supplier (
    supplier_id INT          PRIMARY KEY,
    name        VARCHAR(80)  NOT NULL,
    city        VARCHAR(50)  NOT NULL DEFAULT 'Tumakuru',
    phone       VARCHAR(15)  NOT NULL UNIQUE
);

-- 2. Product Table
-- Functional Dependency: product_id -> name, supplier_id, unit_price, stock_qty, reorder_level
-- Prices are stored in Indian Rupees (INR).
CREATE TABLE Product (
    product_id    INT            PRIMARY KEY,
    name          VARCHAR(80)    NOT NULL,
    supplier_id   INT            NOT NULL,
    unit_price    DECIMAL(10, 2) NOT NULL,
    stock_qty     INT            NOT NULL DEFAULT 0,
    reorder_level INT            NOT NULL DEFAULT 10,
    CONSTRAINT fk_product_supplier
        FOREIGN KEY (supplier_id) REFERENCES Supplier(supplier_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT chk_product_price   CHECK (unit_price > 0),
    CONSTRAINT chk_product_stock   CHECK (stock_qty >= 0),
    CONSTRAINT chk_product_reorder CHECK (reorder_level >= 0)
);

-- 3. Purchase Table
-- Functional Dependency: purchase_id -> product_id, qty, purchase_date
CREATE TABLE Purchase (
    purchase_id   INT  PRIMARY KEY,
    product_id    INT  NOT NULL,
    qty           INT  NOT NULL,
    purchase_date DATE NOT NULL DEFAULT (CURRENT_DATE),
    CONSTRAINT fk_purchase_product
        FOREIGN KEY (product_id) REFERENCES Product(product_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT chk_purchase_qty CHECK (qty > 0)
);

-- 4. Sale Table
-- Functional Dependency: sale_id -> product_id, qty, sale_date
CREATE TABLE Sale (
    sale_id   INT  PRIMARY KEY,
    product_id INT NOT NULL,
    qty        INT NOT NULL,
    sale_date DATE NOT NULL DEFAULT (CURRENT_DATE),
    CONSTRAINT fk_sale_product
        FOREIGN KEY (product_id) REFERENCES Product(product_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT chk_sale_qty CHECK (qty > 0)
);
