-- 三校区分布式图书借阅与馆藏查询系统
-- TiDB 单逻辑库 library，MySQL 兼容 DDL。
-- 三校区是业务维度，不再对应三个数据库节点。
-- 业务 ID 由应用生成 UUID 字符串，数据库使用 CHAR(36)。
-- 不声明外键和级联删除，引用完整性由服务层在事务内校验。

CREATE DATABASE IF NOT EXISTS library
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_bin;

USE library;
SET NAMES utf8mb4;

-- 1. 校区字典
CREATE TABLE IF NOT EXISTS campus (
    campus_id     VARCHAR(16)  NOT NULL COMMENT 'NORTH、EAST、SOUTH',
    campus_name   VARCHAR(64)  NOT NULL COMMENT '校区名称',
    status        VARCHAR(16)  NOT NULL DEFAULT 'ENABLED' COMMENT 'ENABLED、DISABLED',
    sort_order    INT          NOT NULL DEFAULT 0 COMMENT '展示顺序',
    created_at    DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (campus_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='校区业务字典';

-- 2. 书目
CREATE TABLE IF NOT EXISTS book (
    book_id       CHAR(36)     NOT NULL COMMENT '书目标识',
    isbn          VARCHAR(20)  NOT NULL,
    title         VARCHAR(200) NOT NULL,
    author        VARCHAR(200) NULL,
    publisher     VARCHAR(200) NULL,
    published_on  DATE         NULL,
    category      VARCHAR(64)  NULL,
    keywords      TEXT         NULL,
    version       BIGINT       NOT NULL DEFAULT 1 COMMENT '乐观锁版本',
    created_at    DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at    DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (book_id),
    UNIQUE KEY uk_book_isbn (isbn),
    KEY idx_book_title (title),
    KEY idx_book_author (author),
    KEY idx_book_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='书目主档';

-- 3. 登录账户
CREATE TABLE IF NOT EXISTS app_user (
    user_id         CHAR(36)     NOT NULL,
    home_campus_id  VARCHAR(16)  NOT NULL,
    username        VARCHAR(64)  NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    role            VARCHAR(20)  NOT NULL COMMENT 'READER、LIBRARIAN、SYS_ADMIN',
    reader_id       CHAR(36)     NULL COMMENT '读者账户关联的读者',
    status          VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE、DISABLED',
    created_at      DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (user_id),
    UNIQUE KEY uk_app_user_username (username),
    KEY idx_app_user_campus (home_campus_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='登录账户';

-- 4. 读者主档
CREATE TABLE IF NOT EXISTS reader (
    reader_id        CHAR(36)     NOT NULL,
    home_campus_id   VARCHAR(16)  NOT NULL,
    card_no          VARCHAR(32)  NOT NULL,
    name             VARCHAR(64)  NOT NULL,
    email            VARCHAR(128) NULL,
    phone            VARCHAR(32)  NULL,
    status           VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE' COMMENT 'ACTIVE、SUSPENDED、CLOSED',
    max_loans        INT          NOT NULL DEFAULT 10,
    version          BIGINT       NOT NULL DEFAULT 1,
    created_at       DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at       DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (reader_id),
    UNIQUE KEY uk_reader_card_no (card_no),
    KEY idx_reader_campus_status (home_campus_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='读者主档';

-- 5. 馆藏副本
CREATE TABLE IF NOT EXISTS inventory (
    copy_id         CHAR(36)     NOT NULL,
    book_id         CHAR(36)     NOT NULL,
    campus_id       VARCHAR(16)  NOT NULL,
    barcode         VARCHAR(32)  NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'AVAILABLE'
                    COMMENT 'AVAILABLE、BORROWED、RESERVED、IN_TRANSIT、MAINTENANCE、LOST',
    shelf_location  VARCHAR(64)  NULL,
    version         BIGINT       NOT NULL DEFAULT 1,
    created_at      DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at      DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (copy_id),
    UNIQUE KEY uk_inventory_barcode (barcode),
    KEY idx_inventory_book_campus_status (book_id, campus_id, status),
    KEY idx_inventory_campus_status (campus_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='馆藏副本';

-- 6. 借阅记录
CREATE TABLE IF NOT EXISTS loan (
    loan_id                CHAR(36)     NOT NULL,
    campus_id              VARCHAR(16)  NOT NULL COMMENT '实际借阅校区',
    copy_id                CHAR(36)     NOT NULL,
    reader_id              CHAR(36)     NOT NULL,
    reader_home_campus_id  VARCHAR(16)  NOT NULL,
    reader_name_snapshot   VARCHAR(64)  NOT NULL,
    reader_version         BIGINT       NOT NULL,
    borrowed_at            DATETIME(6)  NOT NULL,
    due_at                 DATETIME(6)  NOT NULL,
    returned_at            DATETIME(6)  NULL,
    status                 VARCHAR(16)  NOT NULL DEFAULT 'OPEN' COMMENT 'OPEN、OVERDUE、RETURNED',
    return_operator_id     CHAR(36)     NULL,
    active_flag            TINYINT      NULL COMMENT '活动借阅为 1，结束为 NULL',
    PRIMARY KEY (loan_id),
    UNIQUE KEY uk_loan_active_copy (copy_id, active_flag),
    KEY idx_loan_campus_reader_status (campus_id, reader_id, status, borrowed_at),
    KEY idx_loan_reader_borrowed (reader_id, borrowed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='借阅记录';

-- 7. 预约记录
CREATE TABLE IF NOT EXISTS reservation (
    reservation_id         CHAR(36)     NOT NULL,
    target_campus_id       VARCHAR(16)  NOT NULL,
    book_id                CHAR(36)     NOT NULL,
    reader_id              CHAR(36)     NOT NULL,
    reader_home_campus_id  VARCHAR(16)  NOT NULL,
    copy_id                CHAR(36)     NULL COMMENT '就绪后预留副本',
    status                 VARCHAR(16)  NOT NULL DEFAULT 'WAITING'
                           COMMENT 'WAITING、READY、FULFILLED、CANCELLED、EXPIRED',
    ready_at               DATETIME(6)  NULL,
    expires_at             DATETIME(6)  NULL,
    version                BIGINT       NOT NULL DEFAULT 1,
    active_flag            TINYINT      NULL COMMENT '有效预约为 1，结束为 NULL',
    created_at             DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (reservation_id),
    UNIQUE KEY uk_reservation_active (reader_id, target_campus_id, book_id, active_flag),
    KEY idx_reservation_queue (target_campus_id, book_id, status, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='预约记录';

-- 8. 跨校区调拨
CREATE TABLE IF NOT EXISTS transfer (
    transfer_id       CHAR(36)     NOT NULL,
    source_campus_id  VARCHAR(16)  NOT NULL,
    target_campus_id  VARCHAR(16)  NOT NULL,
    copy_id           CHAR(36)     NOT NULL,
    book_id           CHAR(36)     NOT NULL,
    status            VARCHAR(20)  NOT NULL DEFAULT 'IN_TRANSIT'
                      COMMENT 'IN_TRANSIT、COMPLETED、CANCELLED',
    requested_by      CHAR(36)     NOT NULL,
    created_at        DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    completed_at      DATETIME(6)  NULL,
    cancelled_at      DATETIME(6)  NULL,
    version           BIGINT       NOT NULL DEFAULT 1,
    active_flag       TINYINT      NULL COMMENT '在途为 1，结束为 NULL',
    PRIMARY KEY (transfer_id),
    UNIQUE KEY uk_transfer_active_copy (copy_id, active_flag),
    KEY idx_transfer_source_status (source_campus_id, status),
    KEY idx_transfer_target_status (target_campus_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='跨校区调拨';

-- 9. 热门榜单批次
CREATE TABLE IF NOT EXISTS hot_rank_batch (
    rank_version  CHAR(36)     NOT NULL,
    period_start  DATETIME(6)  NOT NULL,
    period_end    DATETIME(6)  NOT NULL,
    generated_at  DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    current_flag  TINYINT      NULL COMMENT '当前榜单为 1，否则 NULL',
    PRIMARY KEY (rank_version),
    UNIQUE KEY uk_hot_rank_current (current_flag)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='热门榜单批次';

-- 10. 热门榜单条目
CREATE TABLE IF NOT EXISTS hot_rank_item (
    rank_version  CHAR(36)      NOT NULL,
    rank_no       INT           NOT NULL,
    book_id       CHAR(36)      NOT NULL,
    loan_count    INT           NOT NULL,
    score         DECIMAL(12,4) NOT NULL,
    PRIMARY KEY (rank_version, rank_no),
    KEY idx_hot_rank_item_book (book_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='热门榜单条目';

-- 11. 幂等请求记录
CREATE TABLE IF NOT EXISTS idempotency_record (
    operation        VARCHAR(64)  NOT NULL COMMENT '操作名，如 LOAN_CREATE',
    idempotency_key  VARCHAR(80)  NOT NULL,
    request_hash     CHAR(64)     NOT NULL COMMENT '请求体 SHA-256',
    status           VARCHAR(16)  NOT NULL DEFAULT 'PROCESSING'
                     COMMENT 'PROCESSING、SUCCEEDED、FAILED',
    response_json    JSON         NULL COMMENT '成功响应重放',
    created_at       DATETIME(6)  NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    expires_at       DATETIME(6)  NOT NULL,
    PRIMARY KEY (operation, idempotency_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='幂等请求记录';
