-- =============================================================================
-- Inventory Management System
-- File: 3_queries.sql
-- Purpose: Business reporting and analytics SQL queries, MySQL 8.0 & SQLite compatible
-- =============================================================================

-- Q1. List products priced between Rs. 200.00 and Rs. 600.00, sorted by price
SELECT
    product_id,
    name AS product_name,
    unit_price
FROM Product
WHERE unit_price BETWEEN 200.00 AND 600.00
ORDER BY unit_price ASC, product_id ASC;

-- Q2. Display low-stock products where stock_qty is less than reorder_level
SELECT
    product_id,
    name AS product_name,
    stock_qty,
    reorder_level,
    (reorder_level - stock_qty) AS stock_shortfall
FROM Product
WHERE stock_qty < reorder_level
ORDER BY stock_shortfall DESC, product_id ASC;

-- Q3. Calculate total quantity sold per product using GROUP BY and SUM
SELECT
    p.product_id,
    p.name AS product_name,
    SUM(s.qty) AS total_qty_sold
FROM Sale s
JOIN Product p ON p.product_id = s.product_id
GROUP BY p.product_id, p.name
ORDER BY total_qty_sold DESC, p.product_id ASC;

-- Q4. Calculate supplier-wise total purchase value using JOIN and SUM
SELECT
    su.supplier_id,
    su.name AS supplier_name,
    ROUND(SUM(pu.qty * p.unit_price), 2) AS total_purchase_value
FROM Purchase pu
JOIN Product  p  ON p.product_id   = pu.product_id
JOIN Supplier su ON su.supplier_id = p.supplier_id
GROUP BY su.supplier_id, su.name
ORDER BY total_purchase_value DESC, su.supplier_id ASC;

-- Q5. Find suppliers supplying more than two products using GROUP BY and HAVING
SELECT
    su.supplier_id,
    su.name AS supplier_name,
    COUNT(p.product_id) AS product_count
FROM Supplier su
JOIN Product p ON p.supplier_id = su.supplier_id
GROUP BY su.supplier_id, su.name
HAVING COUNT(p.product_id) > 2
ORDER BY product_count DESC, su.supplier_id ASC;

-- Q6. Display product name, supplier name, and total quantity sold (including 0 for unsold products)
SELECT
    p.product_id,
    p.name AS product_name,
    su.name AS supplier_name,
    COALESCE(SUM(s.qty), 0) AS total_qty_sold
FROM Product p
JOIN Supplier su ON su.supplier_id = p.supplier_id
LEFT JOIN Sale s ON s.product_id = p.product_id
GROUP BY p.product_id, p.name, su.name
ORDER BY p.product_id ASC;

-- Q7. Retrieve products that have never been sold using LEFT JOIN and IS NULL
SELECT
    p.product_id,
    p.name AS product_name,
    p.stock_qty,
    p.unit_price
FROM Product p
LEFT JOIN Sale s ON s.product_id = p.product_id
WHERE s.sale_id IS NULL
ORDER BY p.product_id ASC;

-- Q8. Retrieve the best-selling product using a subquery (handles ties correctly)
SELECT
    p.product_id,
    p.name AS product_name,
    SUM(s.qty) AS total_qty_sold
FROM Sale s
JOIN Product p ON p.product_id = s.product_id
GROUP BY p.product_id, p.name
HAVING SUM(s.qty) = (
    SELECT MAX(product_totals.total_qty)
    FROM (
        SELECT SUM(qty) AS total_qty
        FROM Sale
        GROUP BY product_id
    ) AS product_totals
)
ORDER BY p.product_id ASC;

-- Q9. Retrieve products priced above the average product price using a subquery
SELECT
    product_id,
    name AS product_name,
    unit_price,
    ROUND((SELECT AVG(unit_price) FROM Product), 2) AS avg_unit_price
FROM Product
WHERE unit_price > (SELECT AVG(unit_price) FROM Product)
ORDER BY unit_price DESC, product_id ASC;

-- Q10. Create view vw_low_stock and retrieve low-stock items with supplier contact details
DROP VIEW IF EXISTS vw_low_stock;

CREATE VIEW vw_low_stock AS
SELECT
    p.product_id,
    p.name AS product_name,
    p.stock_qty,
    p.reorder_level,
    (p.reorder_level - p.stock_qty) AS stock_shortfall,
    su.name AS supplier_name,
    su.phone AS supplier_phone
FROM Product p
JOIN Supplier su ON su.supplier_id = p.supplier_id
WHERE p.stock_qty < p.reorder_level;

SELECT
    product_id,
    product_name,
    stock_qty,
    reorder_level,
    stock_shortfall,
    supplier_name,
    supplier_phone
FROM vw_low_stock
ORDER BY stock_shortfall DESC, product_id ASC;
