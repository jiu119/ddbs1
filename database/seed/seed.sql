-- TiDB 单逻辑库种子数据。
-- 可重复执行：依赖唯一键使用 INSERT IGNORE。
-- 默认账户：
--   admin / Admin@12345                  SYS_ADMIN，北校区
--   lib_north / Lib@12345                北校区 LIBRARIAN
--   lib_east / Lib@12345                 东校区 LIBRARIAN
--   lib_south / Lib@12345                南校区 LIBRARIAN
--   reader_north / Reader@12345          北校区 READER
--   reader_east / Reader@12345           东校区 READER
--   reader_south / Reader@12345          南校区 READER
-- 密码哈希格式：pbkdf2_sha256$迭代次数$盐$摘要，服务层登录时按该格式校验。

USE library;
SET NAMES utf8mb4;

-- 三校区业务字典
INSERT IGNORE INTO campus (campus_id, campus_name, status, sort_order)
VALUES
    ('NORTH', '北校区', 'ENABLED', 1),
    ('EAST',  '东校区', 'ENABLED', 2),
    ('SOUTH', '南校区', 'ENABLED', 3);

-- 五本固定书目
INSERT IGNORE INTO book
    (book_id, isbn, title, author, publisher, published_on, category, keywords, version)
VALUES
    ('00000000-0000-4000-8000-000000000001', '9787040406641', '数据库系统概论', '王珊、萨师煊', '高等教育出版社', '2014-09-01', '数据库', '数据库,关系模型,SQL', 1),
    ('00000000-0000-4000-8000-000000000002', '9787302565384', '分布式数据库系统原理', '张晨', '清华大学出版社', '2021-01-01', '数据库', '分布式数据库,分片,复制', 1),
    ('00000000-0000-4000-8000-000000000003', '9787111700000', 'TiDB 分布式数据库实践', '课程组', '机械工业出版社', '2024-01-01', '数据库', 'TiDB,TiKV,PD,Region', 1),
    ('00000000-0000-4000-8000-000000000004', '9787115433550', '数据密集型应用系统设计', 'Martin Kleppmann', '人民邮电出版社', '2018-09-01', '系统设计', '分布式系统,复制,一致性与可用性', 1),
    ('00000000-0000-4000-8000-000000000005', '9787111544937', '计算机组成原理', '唐朔飞', '机械工业出版社', '2016-08-01', '计算机基础', '计算机组成,存储系统', 1);

-- 三位读者主档
INSERT IGNORE INTO reader
    (reader_id, home_campus_id, card_no, name, email, phone, status, max_loans, version)
VALUES
    ('20000000-0000-4000-8000-000000000001', 'NORTH', 'R-NORTH-001', '北校区读者', 'reader_north@example.edu', '13800000001', 'ACTIVE', 10, 1),
    ('20000000-0000-4000-8000-000000000002', 'EAST',  'R-EAST-001',  '东校区读者', 'reader_east@example.edu',  '13800000002', 'ACTIVE', 10, 1),
    ('20000000-0000-4000-8000-000000000003', 'SOUTH', 'R-SOUTH-001', '南校区读者', 'reader_south@example.edu', '13800000003', 'ACTIVE', 10, 1);

-- 管理员、校区图书管理员和读者账户
INSERT IGNORE INTO app_user
    (user_id, home_campus_id, username, password_hash, role, reader_id, status)
VALUES
    ('10000000-0000-4000-8000-000000000001', 'NORTH', 'admin', 'pbkdf2_sha256$260000$Jo66NjuiFQOyJz2GqAD1eA==$+S0+uClF+ZSCPS+ZKVAr/rzQQQmioYhmxbkdPmXULCA=', 'SYS_ADMIN', NULL, 'ACTIVE'),
    ('10000000-0000-4000-8000-000000000002', 'NORTH', 'lib_north', 'pbkdf2_sha256$260000$IEH6hnVpVdhtHHFmRurGFA==$l8EwzwyNpzQQOb4bL/05mH5/Mnzr2RCNgDAg7Fie/Xs=', 'LIBRARIAN', NULL, 'ACTIVE'),
    ('10000000-0000-4000-8000-000000000003', 'EAST',  'lib_east',  'pbkdf2_sha256$260000$IEH6hnVpVdhtHHFmRurGFA==$l8EwzwyNpzQQOb4bL/05mH5/Mnzr2RCNgDAg7Fie/Xs=', 'LIBRARIAN', NULL, 'ACTIVE'),
    ('10000000-0000-4000-8000-000000000004', 'SOUTH', 'lib_south', 'pbkdf2_sha256$260000$IEH6hnVpVdhtHHFmRurGFA==$l8EwzwyNpzQQOb4bL/05mH5/Mnzr2RCNgDAg7Fie/Xs=', 'LIBRARIAN', NULL, 'ACTIVE'),
    ('10000000-0000-4000-8000-000000000005', 'NORTH', 'reader_north', 'pbkdf2_sha256$260000$ngK+43sENXg+gtflHt6oJQ==$ttkSGamU7+Mcfo/IFcnY8VqvhZlqE/peqLAzdO35SHc=', 'READER', '20000000-0000-4000-8000-000000000001', 'ACTIVE'),
    ('10000000-0000-4000-8000-000000000006', 'EAST',  'reader_east',  'pbkdf2_sha256$260000$ngK+43sENXg+gtflHt6oJQ==$ttkSGamU7+Mcfo/IFcnY8VqvhZlqE/peqLAzdO35SHc=', 'READER', '20000000-0000-4000-8000-000000000002', 'ACTIVE'),
    ('10000000-0000-4000-8000-000000000007', 'SOUTH', 'reader_south', 'pbkdf2_sha256$260000$ngK+43sENXg+gtflHt6oJQ==$ttkSGamU7+Mcfo/IFcnY8VqvhZlqE/peqLAzdO35SHc=', 'READER', '20000000-0000-4000-8000-000000000003', 'ACTIVE');

-- 每个校区、每本书初始化 2 个可借副本，共 30 个副本。
INSERT IGNORE INTO inventory
    (copy_id, book_id, campus_id, barcode, status, shelf_location, version)
SELECT
    UUID(),
    b.book_id,
    c.campus_id,
    CONCAT(c.campus_id, '-', RIGHT(b.isbn, 4), '-', LPAD(n.copy_no, 2, '0')),
    'AVAILABLE',
    CONCAT('A-', LPAD(n.copy_no, 2, '0')),
    1
FROM book b
CROSS JOIN campus c
CROSS JOIN (SELECT 1 AS copy_no UNION ALL SELECT 2) n;
