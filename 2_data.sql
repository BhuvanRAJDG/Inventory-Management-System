-- =============================================================================
-- Inventory Management System (Campus & Office Supply Store)
-- File: 2_data.sql
-- Purpose: Fictional 2026 sample dataset (5 Suppliers, 15 Products,
--          20 Purchases, 18 Sales; prices in INR)
-- Consistency Rule (Opening Stock = 0 for new 2026 store launch):
--   For every product, stock_qty = SUM(Purchase.qty) - SUM(Sale.qty).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Suppliers (5 records)
--    Suppliers 1 (4 products), 2 (4 products), and 3 (3 products) supply > 2 items.
-- -----------------------------------------------------------------------------
INSERT INTO Supplier (supplier_id, name, city, phone) VALUES
    (1, 'Kalpataru Campus Stationers',  'Tumakuru',   '9880142101'),
    (2, 'Deccan Digital Peripherals',   'Bengaluru',  '9845278202'),
    (3, 'Nandi Tech & Power Solutions', 'Bengaluru',  '9901634303'),
    (4, 'Malnad Study Essentials',      'Shivamogga', '9448195404'),
    (5, 'Cauvery Office Mart',          'Mysuru',     '9740512505');

-- -----------------------------------------------------------------------------
-- 2. Products (15 records, unit_price in INR)
--    Low-stock items (stock_qty < reorder_level): Products 2, 5, 8, 9, 12 (5 items)
--    Unsold items (0 sales): Products 4, 11, 15 (3 items)
-- -----------------------------------------------------------------------------
INSERT INTO Product (product_id, name, supplier_id, unit_price, stock_qty, reorder_level) VALUES
    (1,  'Spiral Ruled Notebook (200 Pages)',    1,   95.00, 45, 30),
    (2,  'Engineering Drawing Kit',              1,  420.00,  7, 12),
    (3,  'Whiteboard Marker Set (Pack of 4)',    1,  140.00, 20, 15),
    (4,  'Graph & Lab Record Book',              1,  110.00, 50, 20),
    (5,  'USB 3.2 Flash Drive 64GB',             2,  549.00,  6, 15),
    (6,  'Braided HDMI Cable (2m)',              2,  320.00, 23, 10),
    (7,  'Aluminum Foldable Laptop Stand',       2,  899.00, 18,  8),
    (8,  'Over-Ear Wired Headphones',            2, 1250.00,  6, 10),
    (9,  'Scientific Calculator fx-991',         3, 1150.00,  4, 12),
    (10, '4-Socket Surge Extension Board',       3,  480.00, 28, 10),
    (11, 'LED Rechargeable Desk Lamp',           3,  750.00, 22,  8),
    (12, 'Anti-Slip Extended Mouse Pad',         4,  260.00,  7, 15),
    (13, 'Mechanical Pencil & Lead Set',         4,  185.00, 35, 20),
    (14, 'A4 Copier Paper Ream (500 Sheets)',    5,  310.00, 30, 25),
    (15, 'Expanding Document Folder (12 Pocket)',5,  225.00, 35, 10);

-- -----------------------------------------------------------------------------
-- 3. Purchases (20 records, all in 2026)
--    15 initial stock purchases + 5 mid-quarter restocks
-- -----------------------------------------------------------------------------
INSERT INTO Purchase (purchase_id, product_id, qty, purchase_date) VALUES
    (1,   1, 100, '2026-01-05'),
    (2,   2,  25, '2026-01-06'),
    (3,   3,  40, '2026-01-07'),
    (4,   4,  50, '2026-01-08'),
    (5,   5,  30, '2026-01-10'),
    (6,   6,  35, '2026-01-11'),
    (7,   7,  24, '2026-01-12'),
    (8,   8,  20, '2026-01-13'),
    (9,   9,  30, '2026-01-14'),
    (10, 10,  25, '2026-01-15'),
    (11, 11,  22, '2026-01-16'),
    (12, 12,  40, '2026-01-18'),
    (13, 13,  60, '2026-01-19'),
    (14, 14,  50, '2026-01-20'),
    (15, 15,  35, '2026-01-21'),
    (16,  1,  80, '2026-02-12'),
    (17,  3,  35, '2026-02-15'),
    (18,  5,  20, '2026-02-20'),
    (19, 10,  20, '2026-02-26'),
    (20, 14,  40, '2026-03-05');

-- -----------------------------------------------------------------------------
-- 4. Sales (18 records, all in 2026)
--    Products 4, 11, and 15 have zero sales.
--    Product 1 (Spiral Ruled Notebook) is the best-seller with 135 units sold.
-- -----------------------------------------------------------------------------
INSERT INTO Sale (sale_id, product_id, qty, sale_date) VALUES
    (1,   1, 50, '2026-01-18'),
    (2,   2, 18, '2026-01-22'),
    (3,   3, 30, '2026-01-25'),
    (4,   5, 22, '2026-01-28'),
    (5,   6, 12, '2026-02-01'),
    (6,   7,  6, '2026-02-03'),
    (7,   8, 14, '2026-02-05'),
    (8,   9, 15, '2026-02-07'),
    (9,   1, 45, '2026-02-10'),
    (10,  3, 25, '2026-02-18'),
    (11,  5, 22, '2026-02-24'),
    (12, 10, 17, '2026-02-28'),
    (13, 12, 33, '2026-03-01'),
    (14, 13, 25, '2026-03-02'),
    (15, 14, 32, '2026-03-03'),
    (16,  1, 40, '2026-03-04'),
    (17,  9, 11, '2026-03-08'),
    (18, 14, 28, '2026-03-10');
