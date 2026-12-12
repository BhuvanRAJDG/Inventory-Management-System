-- =============================================================================
-- Inventory Management System (Campus & Office Supply Store)
-- File: 4_transaction.sql
-- Purpose: Atomic sale recording + stock deduction using transactions
-- Primary Target: MySQL 8.0+ (executed identically by run_demo.py on SQLite
--                 by mapping START TRANSACTION -> BEGIN and catching errors)
-- Note: No triggers are used, preventing double stock deduction.
-- =============================================================================

-- [SCENARIO_A] Successful Sale: 4 units of Product 7 (Aluminum Foldable Laptop Stand)
-- Initial stock = 18; expected updated stock = 14; sale_id = 19 persisted.
SELECT product_id, name AS product_name, stock_qty AS initial_stock
FROM Product
WHERE product_id = 7;

START TRANSACTION;

INSERT INTO Sale (sale_id, product_id, qty, sale_date)
VALUES (19, 7, 4, '2026-03-15');

UPDATE Product
SET stock_qty = stock_qty - 4
WHERE product_id = 7;

COMMIT;

SELECT product_id, name AS product_name, stock_qty AS updated_stock
FROM Product
WHERE product_id = 7;

SELECT sale_id, product_id, qty, sale_date
FROM Sale
WHERE sale_id = 19;

-- [SCENARIO_B] Insufficient Stock: 25 units of Product 9 (Scientific Calculator fx-991)
-- Initial stock = 4; attempting stock_qty - 25 violates chk_product_stock (stock_qty >= 0).
-- Transaction must reject, execute ROLLBACK, leave stock = 4, and persist 0 rows for sale_id = 20.
SELECT product_id, name AS product_name, stock_qty AS initial_stock
FROM Product
WHERE product_id = 9;

START TRANSACTION;

INSERT INTO Sale (sale_id, product_id, qty, sale_date)
VALUES (20, 9, 25, '2026-03-15');

UPDATE Product
SET stock_qty = stock_qty - 25
WHERE product_id = 9;

ROLLBACK;

SELECT product_id, name AS product_name, stock_qty AS stock_after_rollback
FROM Product
WHERE product_id = 9;

SELECT COUNT(*) AS failed_sale_row_count
FROM Sale
WHERE sale_id = 20;

-- [MYSQL_STORED_PROCEDURE_START]
-- MySQL 8.0 Atomic Exception-Safe Stored Procedure (skipped by SQLite runner)
-- Ensures a failed UPDATE can NEVER leave a sale accidentally committed.
DROP PROCEDURE IF EXISTS sp_record_sale;

DELIMITER //
CREATE PROCEDURE sp_record_sale(
    IN p_sale_id    INT,
    IN p_product_id INT,
    IN p_qty        INT,
    IN p_sale_date  DATE
)
BEGIN
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    INSERT INTO Sale (sale_id, product_id, qty, sale_date)
    VALUES (p_sale_id, p_product_id, p_qty, p_sale_date);

    UPDATE Product
    SET stock_qty = stock_qty - p_qty
    WHERE product_id = p_product_id;

    IF ROW_COUNT() <> 1 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Target product not found; sale rolled back.';
    END IF;

    COMMIT;
END //
DELIMITER ;
-- [MYSQL_STORED_PROCEDURE_END]
