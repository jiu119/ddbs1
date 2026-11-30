# 三校区分布式图书借阅与馆藏查询系统 API 接口说明

版本：V1.1  
日期：2026 年 11 月  
数据库：TiDB 单逻辑库 `library`  
接口范围：35 项（原有 33 项及校区字典 2 项）

## 目录

- [1. 通用约定](#1-通用约定)
- [2. 通用数据结构](#2-通用数据结构)
- [3. 认证与账户接口](#3-认证与账户接口)
- [4. 读者接口](#4-读者接口)
- [5. 书目接口](#5-书目接口)
- [6. 馆藏接口](#6-馆藏接口)
- [7. 借阅接口](#7-借阅接口)
- [8. 预约接口](#8-预约接口)
- [9. 调拨接口](#9-调拨接口)
- [10. 统计、排行榜与集群接口](#10-统计排行榜与集群接口)
- [11. 状态码与错误码](#11-状态码与错误码)

---

## 1. 通用约定

### 1.1 基础信息

| 项目 | 约定 |
| --- | --- |
| 基础路径 | `/api/v1` |
| 数据库 | TiDB，MySQL 协议，逻辑库 `library` |
| 协议 | HTTPS；开发环境可使用 HTTP |
| 请求格式 | `application/json; charset=utf-8` |
| 响应格式 | `application/json; charset=utf-8` |
| 时间格式 | ISO 8601，例如 `2026-11-23T12:00:00+08:00` |
| 主键格式 | UUID 字符串，数据库类型 `CHAR(36)` |
| 分页 | `page` 从 1 开始，`page_size` 默认 20，最大 100 |
| 校区编码 | `NORTH`（北）、`EAST`（东）、`SOUTH`（南） |
| 请求追踪 | 每个业务响应包含 `meta.request_id`，响应头回传 `X-Request-ID` |

### 1.2 请求头

| 请求头 | 是否必须 | 说明 |
| --- | --- | --- |
| `Authorization: Bearer <JWT>` | 除登录外必须 | 用户身份令牌 |
| `Content-Type: application/json` | 有请求体时必须 | JSON 请求体 |
| `Idempotency-Key` | 指定写接口必须 | 8—80 字符；同键同请求重放首次响应，同键不同请求体返回 409 |
| `X-Request-ID` | 可选 | 客户端追踪 ID，1–80 位字母、数字、点、下划线或连字符。缺失或无效时服务端生成 ID，并用响应头回传 |

需要 `Idempotency-Key` 的接口：

1. `POST /readers`
2. `POST /books`、`PATCH /books/{book_id}`
3. `POST /campuses/{campus_id}/inventory`、`PATCH /campuses/{campus_id}/inventory/{copy_id}`
4. `POST /campuses/{campus_id}/loans`、`POST /campuses/{campus_id}/loans/{loan_id}/return`
5. 预约创建、取消、就绪、履约
6. 调拨创建、接收、取消
7. `POST /admin/hot-ranks/rebuild`
8. `PATCH /readers/{reader_id}`、`PATCH /campuses/{campus_id}`

### 1.3 响应包装

成功响应：

```json
{
  "data": {},
  "meta": {
    "request_id": "01K00000000000000000000000",
    "as_of": "2026-11-23T12:00:00+08:00"
  }
}
```

错误响应：

```json
{
  "error": {
    "code": "DB_UNAVAILABLE",
    "message": "数据库暂不可用",
    "details": {}
  },
  "meta": {
    "request_id": "01K00000000000000000000000"
  }
}
```

跨校区查询在一个 TiDB 逻辑库内完成；TiKV 副本故障由数据库处理。

读者、书目、馆藏和校区更新至少提交一个可更新字段。允许为空的字段可用 `null` 清除。读者、书目和馆藏的更新额外提交读取时获得的 `version`，版本有变化时返回 `409 VERSION_CONFLICT`。

### 1.4 权限角色

| 角色 | 数据范围 |
| --- | --- |
| `READER` | 本人读者记录、本人借阅与预约 |
| `LIBRARIAN` | JWT `campus_scope` 指定校区 |
| `SYS_ADMIN` | 全系统 |

### 1.5 状态码

| 状态码 | 含义 |
| --- | --- |
| `200 OK` | 查询、更新、归还、接收或取消成功 |
| `201 Created` | 读者、账户、书目、馆藏、借阅、预约、调拨或榜单创建成功 |
| `400 Bad Request` | JSON 解析或参数格式错误 |
| `401 Unauthorized` | 未认证、密码错误或令牌无效 |
| `403 Forbidden` | 角色不足、校区越权或账户停用 |
| `404 Not Found` | 资源不存在 |
| `409 Conflict` | 状态冲突、版本冲突或重复业务记录 |
| `422 Unprocessable Entity` | 字段校验或业务规则不满足 |
| `503 Service Unavailable` | TiDB 不可连接或整体不可用 |
| `500 Internal Server Error` | 未分类服务端错误 |

---

## 2. 通用数据结构

### 2.1 `Meta`

| 字段 | 类型 | 必有 | 说明 |
| --- | --- | --- | --- |
| `request_id` | string | 是 | 请求追踪 ID |
| `as_of` | string(date-time) | 是 | 本次响应的数据观察时间 |

### 2.2 `PageInfo`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `page` | integer | 当前页 |
| `page_size` | integer | 每页数量 |
| `total` | integer | 总记录数 |
| `has_more` | boolean | 是否还有下一页 |

### 2.3 `Campus`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `campus_id` | `NORTH`、`EAST`、`SOUTH` | 校区编码 |
| `campus_name` | string | 校区名称 |
| `status` | string | `ENABLED`、`DISABLED` |
| `sort_order` | integer | 展示顺序 |

### 2.4 `UserContext`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `user_id` | string(UUID) | 账户 ID |
| `username` | string | 登录名 |
| `role` | string | `READER`、`LIBRARIAN`、`SYS_ADMIN` |
| `home_campus_id` | string | 账户所属校区 |
| `campus_scope` | string[] | 管理操作的校区范围。系统管理员为全部三校区，图书管理员为所属校区，读者为空并通过 `reader_id` 限定本人操作 |
| `reader_id` | string(UUID)，可空 | 读者账户关联的读者 ID |

### 2.5 `Reader`

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `reader_id` | string(UUID) | 否 | 读者 ID |
| `home_campus_id` | string | 否 | 所属校区 |
| `card_no` | string | 否 | 借阅证号 |
| `name` | string | 否 | 姓名 |
| `email` | string | 是 | 邮箱 |
| `phone` | string | 是 | 电话 |
| `status` | string | 否 | `ACTIVE`、`SUSPENDED`、`CLOSED` |
| `max_loans` | integer | 否 | 借阅额度 |
| `version` | integer | 否 | 主档版本 |
| `created_at` | string(date-time) | 否 | 创建时间 |
| `updated_at` | string(date-time) | 否 | 更新时间 |

### 2.6 `Book`

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `book_id` | string(UUID) | 否 | 书目 ID |
| `isbn` | string | 否 | ISBN |
| `title` | string | 否 | 书名 |
| `author` | string | 是 | 作者 |
| `publisher` | string | 是 | 出版社 |
| `published_on` | string(date) | 是 | 出版日期 |
| `category` | string | 是 | 分类 |
| `keywords` | string | 是 | 检索关键词 |
| `version` | integer | 否 | 版本 |
| `created_at` | string(date-time) | 否 | 创建时间 |
| `updated_at` | string(date-time) | 否 | 更新时间 |

### 2.7 `BookHolding`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `campus_id` | string | 校区 |
| `total` | integer | 非遗失副本总数 |
| `available` | integer | 可借数量 |
| `in_transit` | integer | 在途数量 |
| `shelf_locations` | string[] | 非遗失副本的非空架位，去重排序 |

### 2.8 `Inventory`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `copy_id` | string(UUID) | 副本 ID |
| `book_id` | string(UUID) | 书目 ID |
| `campus_id` | string | 当前所属校区 |
| `barcode` | string | 条码 |
| `status` | string | `AVAILABLE`、`BORROWED`、`RESERVED`、`IN_TRANSIT`、`MAINTENANCE`、`LOST` |
| `shelf_location` | string | 架位 |
| `version` | integer | 版本 |
| `created_at` | string(date-time) | 创建时间 |
| `updated_at` | string(date-time) | 更新时间 |

### 2.9 `Loan`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `loan_id` | string(UUID) | 借阅 ID |
| `campus_id` | string | 实际借阅校区 |
| `copy_id` | string(UUID) | 副本 ID |
| `reader_id` | string(UUID) | 读者 ID |
| `reader_home_campus_id` | string | 读者所属校区快照 |
| `reader_name_snapshot` | string | 办理时姓名快照 |
| `reader_version` | integer | 办理时读者版本 |
| `borrowed_at` | string(date-time) | 借出时间 |
| `due_at` | string(date-time) | 应还时间 |
| `returned_at` | string(date-time)，可空 | 归还时间 |
| `status` | string | `OPEN`、`OVERDUE`、`RETURNED` |
| `return_operator_id` | string(UUID)，可空 | 归还经办人 |

### 2.10 `Reservation`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `reservation_id` | string(UUID) | 预约 ID |
| `target_campus_id` | string | 目标校区 |
| `book_id` | string(UUID) | 书目 ID |
| `reader_id` | string(UUID) | 读者 ID |
| `reader_home_campus_id` | string | 读者所属校区快照 |
| `copy_id` | string(UUID)，可空 | 就绪后预留副本 |
| `status` | string | `WAITING`、`READY`、`FULFILLED`、`CANCELLED`、`EXPIRED` |
| `queue_position` | integer，可空 | `WAITING` 在同校区、同书目等待队列中的位置，从 1 开始。其余状态为空 |
| `ready_at` | string(date-time)，可空 | 就绪时间 |
| `expires_at` | string(date-time)，可空 | 取书截止时间 |
| `version` | integer | 版本 |
| `created_at` | string(date-time) | 创建时间 |

### 2.11 `Transfer`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `transfer_id` | string(UUID) | 调拨 ID |
| `source_campus_id` | string | 源校区 |
| `target_campus_id` | string | 目标校区 |
| `copy_id` | string(UUID) | 副本 ID |
| `book_id` | string(UUID) | 书目 ID |
| `status` | string | `IN_TRANSIT`、`COMPLETED`、`CANCELLED` |
| `requested_by` | string(UUID) | 发起人 |
| `created_at` | string(date-time) | 创建时间 |
| `completed_at` | string(date-time)，可空 | 完成时间 |
| `cancelled_at` | string(date-time)，可空 | 取消时间 |
| `version` | integer | 版本 |

### 2.12 `HotRankItem`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `rank_no` | integer | 名次 |
| `book_id` | string(UUID) | 书目 ID |
| `title` | string | 书名 |
| `author` | string，可空 | 作者 |
| `loan_count` | integer | 统计窗口内借阅次数 |
| `score` | number | 排序分数，当前等于窗口内借阅次数 |

### 2.13 `ClusterStatus`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `status` | string | `UP`、`DEGRADED`、`DOWN` |
| `tidb_version` | string | TiDB 版本 |
| `store_count` | integer | 已观测 TiKV Store 数量，排除已退役 Store |
| `region_count` | integer | 集群内按 `REGION_ID` 去重后的总数，Region 元数据不可读时为 0 并返回 `DEGRADED` |
| `stores` | object[] | `store_id`、`status`、`region_count` |
| `checked_at` | string(date-time) | 检查时间 |

---

## 3. 认证与账户接口

### 3.1 登录

`POST /api/v1/auth/login`

**权限：** 公开  
**说明：** 按 `home_campus_id` 和 `username` 校验账户；不进行数据库节点路由。

JWT 的 `sub` 标识账户。受保护接口验证签名和有效期，再读取账户当前角色与状态。`DDBS_JWT_SECRET` 缺失或不符合长度要求时返回 `503 AUTH_UNAVAILABLE`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `home_campus_id` | string | 是 | 账户所属校区 |
| `username` | string | 是 | 登录名 |
| `password` | string | 是 | 明文密码，仅通过 HTTPS 传输 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.access_token` | string | JWT |
| `data.token_type` | string | 固定为 `Bearer` |
| `data.expires_at` | string(date-time) | 令牌过期时间 |
| `data.user` | UserContext | 当前账户上下文 |

#### 错误

- `401 INVALID_CREDENTIALS`
- `403 ACCOUNT_DISABLED`
- `503 AUTH_UNAVAILABLE`
- `503 DB_UNAVAILABLE`

### 3.2 获取当前账户

`GET /api/v1/auth/me`

**权限：** 登录用户

#### 参数

无额外参数。

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.user` | UserContext | 当前账户上下文 |

#### 错误

- `401 UNAUTHENTICATED`
- `403 ACCOUNT_DISABLED`

### 3.3 修改密码

`POST /api/v1/auth/change-password`

**权限：** 登录用户  
**说明：** 校验当前密码后重新哈希并更新 `app_user.password_hash`。V1 不维护令牌撤销表，修改后应退出并重新登录。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `current_password` | string | 是 | 当前密码，8—64 字符 |
| `new_password` | string | 是 | 新密码，8—64 字符，必须与当前密码不同 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.user_id` | string(UUID) | 当前账户 ID |
| `data.password_changed` | boolean | 固定为 `true` |
| `data.requires_relogin` | boolean | 固定为 `true` |

#### 错误

- `400 VALIDATION_ERROR`
- `401 UNAUTHENTICATED`
- `401 INVALID_CURRENT_PASSWORD`
- `403 ACCOUNT_DISABLED`
- `422 PASSWORD_NOT_CHANGED`
- `503 DB_UNAVAILABLE`

### 3.4 创建读者并开户

`POST /api/v1/readers`

**权限：** `SYS_ADMIN`  
**幂等：** 必须携带 `Idempotency-Key`。  
**说明：** 在同一 TiDB 事务内创建 `reader` 和 `app_user`，角色固定为 `READER`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `home_campus_id` | string | 是 | 读者所属校区 |
| `card_no` | string | 是 | 借阅证号，全局唯一 |
| `name` | string | 是 | 读者姓名 |
| `username` | string | 是 | 登录名，3—64 字符，全局唯一 |
| `initial_password` | string | 是 | 初始密码，8—64 字符 |
| `email` | string | 否 | 邮箱 |
| `phone` | string | 否 | 电话 |
| `status` | string | 否 | 默认 `ACTIVE` |
| `max_loans` | integer | 否 | 默认 10，必须大于等于 0 |

#### 返回 `201`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.reader` | Reader | 新建读者 |
| `data.account.user_id` | string(UUID) | 账户 ID |
| `data.account.username` | string | 登录名 |
| `data.account.role` | string | 固定为 `READER` |

#### 错误

- `409 CARD_NO_ALREADY_EXISTS`
- `409 USERNAME_ALREADY_EXISTS`
- `409 IDEMPOTENCY_KEY_REUSED`
- `409 CAMPUS_DISABLED`
- `422 VALIDATION_ERROR`
- `503 DB_UNAVAILABLE`

---

## 4. 读者接口

### 4.1 查询读者

`GET /api/v1/readers/{reader_id}`

**权限：** `SYS_ADMIN`、读者所属校区的 `LIBRARIAN` 或读者本人  
**说明：** 单库直接查询，不需要 `home_campus_id` 路由参数。

#### 路径参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `reader_id` | string(UUID) | 是 | 读者 ID |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.reader` | Reader | 读者主档 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`

### 4.2 更新读者

`PATCH /api/v1/readers/{reader_id}`

**权限：** `SYS_ADMIN`  
**幂等：** 必须携带 `Idempotency-Key`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `email` | string | 否 | 邮箱 |
| `phone` | string | 否 | 电话 |
| `status` | string | 否 | `ACTIVE`、`SUSPENDED`、`CLOSED` |
| `max_loans` | integer | 否 | 借阅额度，必须大于等于 0 |
| `version` | integer | 是 | 当前版本，用于乐观锁 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.reader` | Reader | 更新后的读者 |

#### 错误

- `404 RESOURCE_NOT_FOUND`
- `409 VERSION_CONFLICT`
- `422 VALIDATION_ERROR`

### 4.3 查询本人借阅

`GET /api/v1/readers/me/loans`

**权限：** `READER`

按借出时间倒序分页，时间相同时按借阅 ID 倒序排列。到达 `due_at` 且尚未归还的记录在查询时显示为 `OVERDUE`，状态筛选采用同一口径。

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `status` | string | 否 | `OPEN`、`OVERDUE`、`RETURNED` |
| `page` | integer | 否 | 默认 1 |
| `page_size` | integer | 否 | 默认 20，最大 100 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.items` | Loan[] | 借阅记录 |
| `data.page_info` | PageInfo | 分页信息 |

### 4.4 查询本人预约

`GET /api/v1/readers/me/reservations`

**权限：** `READER`

按创建时间倒序分页，时间相同时按预约 ID 倒序排列。排位以完整等待队列为准，不受个人范围或分页参数影响。

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `status` | string | 否 | 预约状态 |
| `page` | integer | 否 | 默认 1 |
| `page_size` | integer | 否 | 默认 20，最大 100 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.items` | Reservation[] | 预约记录 |
| `data.page_info` | PageInfo | 分页信息 |

---

## 5. 书目接口

### 5.1 查询书目列表

`GET /api/v1/books`

**权限：** 登录用户

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `q` | string | 否 | 书名、作者、关键词模糊检索 |
| `isbn` | string | 否 | ISBN 精确检索 |
| `category` | string | 否 | 分类 |
| `campus_id` | string | 否 | 校区；仅影响馆藏数量摘要 |
| `page` | integer | 否 | 默认 1 |
| `page_size` | integer | 否 | 默认 20，最大 100 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.items` | object[] | 每项包含 `book`、`total_copies`、`available_copies` |
| `data.page_info` | PageInfo | 分页信息 |

### 5.2 查询单个书目

`GET /api/v1/books/{book_id}`

**权限：** 登录用户

#### 路径参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `book_id` | string(UUID) | 是 | 书目 ID |

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `campus_id` | string | 否 | 指定校区；缺省返回全部校区馆藏摘要 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.book` | Book | 书目信息 |
| `data.holdings` | BookHolding[] | 各校区馆藏摘要 |

无副本的校区也返回摘要，数量为 0。

#### 错误

- `404 RESOURCE_NOT_FOUND`

### 5.3 创建书目

`POST /api/v1/books`

**权限：** `SYS_ADMIN`  
**幂等：** 必须携带 `Idempotency-Key`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `isbn` | string | 是 | ISBN，全局唯一 |
| `title` | string | 是 | 书名 |
| `author` | string | 否 | 作者 |
| `publisher` | string | 否 | 出版社 |
| `published_on` | string(date) | 否 | 出版日期 |
| `category` | string | 否 | 分类 |
| `keywords` | string | 否 | 检索关键词 |

#### 返回 `201`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.book` | Book | 新建书目 |

#### 错误

- `409 ISBN_ALREADY_EXISTS`
- `422 VALIDATION_ERROR`

### 5.4 更新书目

`PATCH /api/v1/books/{book_id}`

**权限：** `SYS_ADMIN`  
**幂等：** 必须携带 `Idempotency-Key`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `title` | string | 否 | 书名 |
| `author` | string | 否 | 作者 |
| `publisher` | string | 否 | 出版社 |
| `category` | string | 否 | 分类 |
| `keywords` | string | 否 | 关键词 |
| `version` | integer | 是 | 当前版本 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.book` | Book | 更新后的书目 |

#### 错误

- `404 RESOURCE_NOT_FOUND`
- `409 VERSION_CONFLICT`

---

## 6. 馆藏接口

### 6.1 跨校区馆藏检索

`GET /api/v1/inventory/search`

**权限：** 登录用户  
**说明：** 分页单位为书目，馆藏在同一 TiDB 库中按本页书目、校区和架位统一聚合。指定 `campus_id` 只限定馆藏摘要的校区。无副本的校区返回数量为 0 的摘要。

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `book_id` | string(UUID) | 否 | 指定书目 |
| `q` | string | 否 | 书名或作者模糊检索 |
| `campus_id` | string | 否 | 指定校区；缺省为全部校区 |
| `page` | integer | 否 | 默认 1 |
| `page_size` | integer | 否 | 默认 20，最大 100 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.items` | object[] | 每项包含 `book_id`、`title`、`author`、`campuses` |
| `data.items[].campuses` | BookHolding[] | 各校区总量、可借、在途 |
| `data.page_info` | PageInfo | 分页信息 |

### 6.2 查询本校区馆藏

`GET /api/v1/campuses/{campus_id}/inventory`

**权限：** `LIBRARIAN`，`campus_id` 必须在 `campus_scope` 内。

#### 路径参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `campus_id` | string | 是 | 校区 |

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `book_id` | string(UUID) | 否 | 书目 |
| `status` | string | 否 | 馆藏状态 |
| `page` | integer | 否 | 默认 1 |
| `page_size` | integer | 否 | 默认 20，最大 100 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.items` | Inventory[] | 副本列表 |
| `data.page_info` | PageInfo | 分页信息 |

### 6.3 新增馆藏副本

`POST /api/v1/campuses/{campus_id}/inventory`

**权限：** `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `book_id` | string(UUID) | 是 | 书目 |
| `barcode` | string | 是 | 条码，全局唯一 |
| `shelf_location` | string | 否 | 架位 |
| `status` | string | 否 | 默认 `AVAILABLE`；允许 `AVAILABLE`、`MAINTENANCE` |

#### 返回 `201`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.inventory` | Inventory | 新建副本 |

#### 错误

- `404 RESOURCE_NOT_FOUND`
- `409 BARCODE_ALREADY_EXISTS`
- `409 CAMPUS_DISABLED`
- `422 VALIDATION_ERROR`

### 6.4 更新馆藏副本

`PATCH /api/v1/campuses/{campus_id}/inventory/{copy_id}`

**权限：** `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `shelf_location` | string | 否 | 架位 |
| `status` | string | 否 | 仅允许 `MAINTENANCE`、`LOST`、`AVAILABLE` |
| `version` | integer | 是 | 当前版本 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.inventory` | Inventory | 更新后的副本 |

#### 错误

- `404 RESOURCE_NOT_FOUND`
- `409 VERSION_CONFLICT`
- `409 INVALID_STATE`

已借出、已预留和在途副本由对应流通操作改变状态。馆员可以通过本接口修改这些副本的架位。

### 6.5 查询校区字典

`GET /api/v1/campuses`

所有登录用户可查询。返回 `200` 和 `data.items`，每项为 `Campus`。列表包含启用和停用校区，按 `sort_order` 升序排列，排序值相同时按 `campus_id` 升序排列。

### 6.6 更新校区

`PATCH /api/v1/campuses/{campus_id}`

仅 `SYS_ADMIN` 可更新。须携带 `Idempotency-Key`。路径参数使用固定的三校区编码。

| 字段 | 类型 | 约定 |
| --- | --- | --- |
| `campus_name` | string | 可省略，1–64 个字符 |
| `sort_order` | integer | 可省略，32 位有符号整数，值越小越靠前 |
| `status` | string | 可省略，`ENABLED` 或 `DISABLED` |

成功返回 `200` 和 `data.campus`。停用校区后仍可查询既有资料，新办开户、入库、借阅、预约和调拨返回 `409 CAMPUS_DISABLED`。既有借阅可归还，既有预约和调拨可继续处理。重新启用后可继续办理新业务。无权限返回 `403 FORBIDDEN`，记录不存在返回 `404 RESOURCE_NOT_FOUND`，字段非法返回 `422 VALIDATION_ERROR`。

---

## 7. 借阅接口

### 7.1 创建借阅

`POST /api/v1/campuses/{campus_id}/loans`

**权限：** `READER` 或该校区 `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。  
**说明：** 在一个 TiDB 事务内校验读者、额度、副本状态并写入借阅，更新库存为 `BORROWED`。

读者可以在任一启用校区为本人借阅。图书管理员只能在授权校区办理。额度按该读者在所有校区的未归还记录计算，包含逾期借阅。借期由 `DDBS_LOAN_DAYS` 设置，默认从借出时刻起 30 天。

#### 路径参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `campus_id` | string | 是 | 实际借阅校区 |

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `reader_id` | string(UUID) | 是 | 读者 ID |
| `copy_id` | string(UUID) | 是 | 副本 ID |

#### 返回 `201`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.loan` | Loan | 新建借阅 |
| `data.inventory` | Inventory | 更新后的副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 INVALID_STATE`
- `409 IDEMPOTENCY_KEY_REUSED`
- `409 CAMPUS_DISABLED`
- `422 READER_NOT_ELIGIBLE`
- `503 DB_UNAVAILABLE`

### 7.2 查询本校区借阅记录

`GET /api/v1/campuses/{campus_id}/loans`

**权限：** `LIBRARIAN`

馆员仅能查询授权校区。日期筛选按借出时间执行，与本人借阅查询使用相同的排序和逾期口径。

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `reader_id` | string(UUID) | 否 | 读者 |
| `status` | string | 否 | `OPEN`、`OVERDUE`、`RETURNED` |
| `from` | string(date-time) | 否 | 包含的借出时间下界，须携带时区 |
| `to` | string(date-time) | 否 | 不包含的借出时间上界，须携带时区 |
| `page` | integer | 否 | 默认 1 |
| `page_size` | integer | 否 | 默认 20，最大 100 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.items` | Loan[] | 借阅记录 |
| `data.page_info` | PageInfo | 分页信息 |

同时传入两个边界时，`from` 必须早于 `to`。

### 7.3 归还图书

`POST /api/v1/campuses/{campus_id}/loans/{loan_id}/return`

**权限：** `READER` 或该校区 `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。  
**说明：** 锁定借阅和副本，借阅改为 `RETURNED`，副本恢复 `AVAILABLE`，同一事务提交。

读者只能归还本人借阅，馆员只能在授权范围内办理。停用校区仍可归还既有借阅。相同调用者使用同一幂等键重放原响应，用新幂等键再次归还同一记录返回 `409 LOAN_ALREADY_RETURNED`。

#### 路径参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `campus_id` | string | 是 | 借阅所属校区 |
| `loan_id` | string(UUID) | 是 | 借阅 ID |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.loan` | Loan | 已归还借阅 |
| `data.inventory` | Inventory | 恢复后的副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 LOAN_ALREADY_RETURNED`
- `409 INVALID_STATE`

---

## 8. 预约接口

每个目标校区的每本书维护独立队列，按创建时间、预约 ID 升序排列。到达取书截止时间的 `READY` 预约在查询中显示为 `EXPIRED`，状态筛选使用相同口径。物理副本会在回收命令执行、尝试取消或履约到期预约，或后续借出和分配该副本时释放或重新占用。

### 8.1 创建预约

`POST /api/v1/campuses/{target_campus_id}/reservations`

**权限：** `READER`  
**幂等：** 必须携带 `Idempotency-Key`。

读者为本人预约，在目标校区和书目相同的范围内最多保留一笔有效预约。借阅额度在履约时校验。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `reader_id` | string(UUID) | 是 | 读者 ID |
| `book_id` | string(UUID) | 是 | 书目 ID |

#### 返回 `201`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.reservation` | Reservation | 新建预约 |

#### 错误

- `404 RESOURCE_NOT_FOUND`
- `409 ACTIVE_RESERVATION_EXISTS`
- `409 CAMPUS_DISABLED`
- `422 READER_NOT_ELIGIBLE`

### 8.2 查询目标校区预约队列

`GET /api/v1/campuses/{target_campus_id}/reservations`

**权限：** 目标校区的 `LIBRARIAN`

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `status` | string | 否 | 预约状态 |
| `book_id` | string(UUID) | 否 | 书目 |
| `page` | integer | 否 | 默认 1 |
| `page_size` | integer | 否 | 默认 20，最大 100 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.items` | Reservation[] | 按创建时间及预约 ID 升序排列 |
| `data.page_info` | PageInfo | 分页信息 |

### 8.3 取消预约

`POST /api/v1/campuses/{target_campus_id}/reservations/{reservation_id}/cancel`

**权限：** 读者本人、目标校区的 `LIBRARIAN` 或 `SYS_ADMIN`  
**幂等：** 必须携带 `Idempotency-Key`。

#### 路径参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `target_campus_id` | string | 是 | 目标校区 |
| `reservation_id` | string(UUID) | 是 | 预约 ID |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.reservation` | Reservation | 取消后的预约 |
| `data.inventory` | Inventory，可空 | 若原为 `READY`，返回释放后的副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 INVALID_STATE`
- `409 RESERVATION_EXPIRED`

### 8.4 预约就绪

`POST /api/v1/campuses/{target_campus_id}/reservations/{reservation_id}/ready`

**权限：** 目标校区的 `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。

只给 `WAITING` 队首分配目标校区中同书目的可借副本。成功后副本进入 `RESERVED`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `copy_id` | string(UUID) | 是 | 预留副本 |
| `expires_at` | string(date-time) | 否 | 带时区的未来取书截止时间。缺省从就绪起 48 小时，可通过 `DDBS_RESERVATION_HOLD_HOURS` 调整 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.reservation` | Reservation | 就绪预约 |
| `data.inventory` | Inventory | 状态为 `RESERVED` 的副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 INVALID_STATE`
- `409 NO_AVAILABLE_COPY`
- `422 VALIDATION_ERROR`

### 8.5 预约履约

`POST /api/v1/campuses/{target_campus_id}/reservations/{reservation_id}/fulfill`

**权限：** 目标校区的 `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。  
**说明：** 预约改 `FULFILLED`，副本改 `BORROWED`，新建借阅。

复用借阅的读者资格及跨校区额度检查。到期预约返回 `409 RESERVATION_EXPIRED`，同时回收仍由该预约占用的副本。

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.reservation` | Reservation | 已履约预约 |
| `data.loan` | Loan | 新建借阅 |
| `data.inventory` | Inventory | 已借出副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 INVALID_STATE`
- `409 RESERVATION_EXPIRED`
- `422 READER_NOT_ELIGIBLE`

---

## 9. 调拨接口

调拨在途期间，副本仍计入源校区的馆藏总量与在途量。接收后，同一副本计入目标校区的可借库存。接收和取消只能提交一种终态，使用同一幂等键重放原业务结果，换新键操作已结束的调拨返回 `409 INVALID_STATE`。

### 9.1 创建调拨

`POST /api/v1/transfers`

**权限：** 源校区 `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。  
**说明：** 锁定源校区 `AVAILABLE` 副本，状态改 `IN_TRANSIT`，创建在途调拨。

源校区由副本的当前归属确定，两端校区都须启用。如果副本仍被到期预约占用，会在发起调拨的事务中先回收过期占用，再判断是否可调拨。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `copy_id` | string(UUID) | 是 | 副本 ID |
| `target_campus_id` | string | 是 | 目标校区，必须与副本当前校区不同 |

#### 返回 `201`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.transfer` | Transfer | `IN_TRANSIT` 调拨 |
| `data.inventory` | Inventory | `IN_TRANSIT` 副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 INVALID_STATE`
- `409 CAMPUS_DISABLED`
- `422 SAME_CAMPUS_TRANSFER`

### 9.2 查询调拨详情

`GET /api/v1/transfers/{transfer_id}`

**权限：** 调拨两端校区的 `LIBRARIAN` 或 `SYS_ADMIN`

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.transfer` | Transfer | 调拨详情 |
| `data.inventory` | Inventory | 此副本的当前状态和归属，包含后续流通或调拨产生的变化 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`

### 9.3 接收调拨

`POST /api/v1/transfers/{transfer_id}/receive`

**权限：** 目标校区 `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。  
**说明：** 在一个 TiDB 事务内将副本 `campus_id` 改为目标校区、状态改 `AVAILABLE`，调拨改 `COMPLETED`。

接收保留副本 ID 和条码，清空源校区架位。目标校区可通过馆藏维护登记新架位。既有调拨在校区停用后仍可接收。

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.transfer` | Transfer | 已完成调拨 |
| `data.inventory` | Inventory | 目标校区可借副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 INVALID_STATE`

### 9.4 取消调拨

`POST /api/v1/transfers/{transfer_id}/cancel`

**权限：** 源校区 `LIBRARIAN`  
**幂等：** 必须携带 `Idempotency-Key`。  
**说明：** 仅 `IN_TRANSIT` 可取消；副本恢复 `AVAILABLE`，调拨改 `CANCELLED`。

取消后副本继续归属源校区并保留原架位。既有调拨在校区停用后仍可取消。

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.transfer` | Transfer | 已取消调拨 |
| `data.inventory` | Inventory | 恢复后的副本 |

#### 错误

- `403 FORBIDDEN`
- `404 RESOURCE_NOT_FOUND`
- `409 INVALID_STATE`

---

## 10. 统计、排行榜与集群接口

统计和榜单重建的时间参数必须带时区，例如 `2026-11-01T08:00:00+08:00`。后端统一转换为 UTC，按半开区间筛选，包含开始时刻，排除结束时刻。开始时间须早于结束时间，窗口默认最长 366 天，可通过 `DDBS_STATS_MAX_DAYS` 配置。参数不合法返回 `422 VALIDATION_ERROR`。统计无记录时返回零计数与空列表，数据库连接失败响应 `503 DB_UNAVAILABLE`。

### 10.1 全局统计概览

`GET /api/v1/stats/overview`

**权限：** `SYS_ADMIN`

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `from` | string(date-time) | 是 | 起始时间 |
| `to` | string(date-time) | 是 | 结束时间 |
| `campus_id` | string | 否 | 指定校区，缺省为全局 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.total_books` | integer | 当前书目数。全局统计全部书目，指定校区时按该校区非遗失馆藏中的 `book_id` 去重 |
| `data.total_copies` | integer | 当前非遗失馆藏数。每份副本只计一次，调拨在途时计入源校区 |
| `data.available_copies` | integer | 当前状态为 `AVAILABLE` 的副本数 |
| `data.open_loans` | integer | 窗口内借出且当前未归还的借阅数，包含逾期，按借出校区汇总 |
| `data.active_reservations` | integer | 窗口内创建且当前为 `WAITING` 或有效 `READY` 的预约数，按目标校区统计 |
| `data.campuses` | object[] | 每项包含 `campus_id`、`total_copies`、`available_copies`、`open_loans`。指定校区时只返回该校区，全局含零值校区 |

书目和馆藏取当前快照。未归还借阅按 `borrowed_at` 筛选窗口。预约按 `created_at` 筛选，到达取书截止时刻的 `READY` 预约即时从统计中排除。

### 10.2 本校区流通统计

`GET /api/v1/campuses/{campus_id}/stats/circulation`

**权限：** `LIBRARIAN`，且路径校区属于该账户管理范围。

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `from` | string(date-time) | 是 | 起始时间 |
| `to` | string(date-time) | 是 | 结束时间 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.loan_count` | integer | 窗口内借出次数，按 `borrowed_at` |
| `data.return_count` | integer | 窗口内归还次数，按 `returned_at` |
| `data.unique_readers` | integer | 窗口内借出记录的读者去重数 |
| `data.active_loans` | integer | 该校区当前全部未归还记录数，包含逾期 |
| `data.hot_books` | object[] | 本校区窗口内借出次数最多的 10 本书目，每项含 `book_id`、`title`、`loan_count` |

流通统计取借阅记录上的借出校区。日后调拨副本会改变当前馆藏归属，历史借出与归还仍归原借出校区。热门书目按借阅次数降序排列，并列按 `book_id` 升序排列。

### 10.3 查询当前热门排行榜

`GET /api/v1/hot-ranks/current`

**权限：** 登录用户

#### 查询参数

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `campus_id` | string | 否 | 指定校区；缺省为全局 |
| `limit` | integer | 否 | 默认 10，范围 1–50 |

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.rank_version` | string(UUID)，可空 | 当前榜单批次 |
| `data.period_start` | string(date-time)，可空 | 统计开始 |
| `data.period_end` | string(date-time)，可空 | 统计结束 |
| `data.items` | HotRankItem[] | 榜单 |

全局榜单读取已发布批次的排名和次数，书名与作者取当前书目。指定校区时沿用该批次的统计窗口，以借出校区为条件重新聚合，再应用读取请求的 `limit`。排序规则均为借阅次数降序，并列按 `book_id` 升序，名次从 1 递增。

首次发布前，`rank_version`、`period_start` 和 `period_end` 均为 `null`，`items` 为 `[]`。发布无借阅记录的窗口也会生成批次和时间范围，`items` 为 `[]`。

### 10.4 重建热门排行榜

`POST /api/v1/admin/hot-ranks/rebuild`

**权限：** `SYS_ADMIN`  
**幂等：** 必须携带 `Idempotency-Key`。

#### 请求体

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `period_start` | string(date-time) | 是 | 统计开始 |
| `period_end` | string(date-time) | 是 | 统计结束 |
| `limit` | integer | 否 | 默认 20，范围 1–50，限制全局榜单保存的条目数 |

#### 返回 `201`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.rank_version` | string(UUID) | 新榜单批次 |
| `data.item_count` | integer | 榜单项数 |
| `data.generated_at` | string(date-time) | 生成时间 |

重建按 `borrowed_at` 计算次数并发布。新批次、榜单条目、当前标记和幂等记录在同一事务中提交。前一批次及其条目保留。有效期内使用同一个键和相同参数会返回原发布响应，包括原始版本号。

#### 错误

- `403 FORBIDDEN`
- `422 VALIDATION_ERROR`
- `409 IDEMPOTENCY_KEY_REUSED`
- `409 DB_LOCK_TIMEOUT`、`409 DB_WRITE_CONFLICT`
- `503 DB_UNAVAILABLE`

### 10.5 查询集群状态

`GET /api/v1/nodes`

**权限：** `SYS_ADMIN`  
**说明：** 返回 TiDB 连接、版本、TiKV Store 与 Region 概况；不是逐校区数据库节点状态。

SQL 可达而集群元数据读取失败、Store 列表为空或部分 Store 异常时返回 `200 DEGRADED`。SQL 不可达或已观测 Store 全部异常时返回 `503 DB_UNAVAILABLE`。应用读取 `INFORMATION_SCHEMA.TIKV_STORE_STATUS` 和 `INFORMATION_SCHEMA.TIKV_REGION_STATUS`。

#### 返回 `200`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `data.status` | string | `UP`、`DEGRADED`、`DOWN` |
| `data.tidb_version` | string | TiDB 版本 |
| `data.store_count` | integer | 已观测 TiKV Store 数量，排除已退役 Store |
| `data.region_count` | integer | 集群内去重后的 Region 总数 |
| `data.stores` | object[] | `store_id`、`status`、`region_count` |
| `data.checked_at` | string(date-time) | 检查时间 |

#### 错误

- `401 UNAUTHENTICATED`
- `403 FORBIDDEN` 或 `ACCOUNT_DISABLED`
- `503 AUTH_UNAVAILABLE` 或 `DB_UNAVAILABLE`

---

## 11. 状态码与错误码

### 11.1 HTTP 状态码

| 状态码 | 含义 | 使用场景 |
| --- | --- | --- |
| `200 OK` | 查询或状态更新成功 | 查询、更新、归还、接收、取消 |
| `201 Created` | 资源创建成功 | 读者、书目、馆藏、借阅、预约、调拨、榜单 |
| `400 Bad Request` | 请求格式错误 | JSON 解析或参数类型错误 |
| `401 Unauthorized` | 未认证或凭据无效 | 缺少、过期 JWT，密码错误 |
| `403 Forbidden` | 权限不足 | 角色或校区范围不允许 |
| `404 Not Found` | 资源不存在 | 书目、读者、副本、借阅、预约、调拨 |
| `409 Conflict` | 状态、版本或幂等冲突 | 重复归还、版本过期、重复活动记录 |
| `422 Unprocessable Entity` | 业务校验失败 | 字段校验、读者不满足借阅条件、调拨校区相同 |
| `503 Service Unavailable` | 数据库不可用 | TiDB 连接失败或集群整体不可用 |
| `500 Internal Server Error` | 未分类错误 | 不向客户端暴露堆栈 |

### 11.2 业务错误码

| 错误码 | 典型 HTTP | 说明 |
| --- | --- | --- |
| `VALIDATION_ERROR` | 400/422 | 参数格式、枚举或范围不合法 |
| `UNAUTHENTICATED` | 401 | 未提供有效身份 |
| `INVALID_CREDENTIALS` | 401 | 登录名或密码错误 |
| `INVALID_CURRENT_PASSWORD` | 401 | 修改密码时当前密码错误 |
| `ACCOUNT_DISABLED` | 403 | 账户不可用 |
| `FORBIDDEN` | 403 | 角色或校区越权 |
| `RESOURCE_NOT_FOUND` | 404 | 资源不存在 |
| `METHOD_NOT_ALLOWED` | 405 | 请求方法不受该路径支持 |
| `INVALID_STATE` | 409 | 当前状态不允许该操作 |
| `VERSION_CONFLICT` | 409 | 乐观版本不匹配 |
| `IDEMPOTENCY_KEY_REUSED` | 409 | 操作内的同一幂等键用于不同调用者、目标或请求参数 |
| `IDEMPOTENCY_IN_PROGRESS` | 409 | 同一请求仍在处理，可稍后重试 |
| `DB_DUPLICATE_KEY` | 409 | 数据违反唯一键且没有更具体的业务错误码 |
| `DB_LOCK_TIMEOUT` | 409 | 等待数据库锁超时，可重试 |
| `DB_WRITE_CONFLICT` | 409 | 事务写冲突或死锁，可重试 |
| `CARD_NO_ALREADY_EXISTS` | 409 | 借阅证号重复 |
| `USERNAME_ALREADY_EXISTS` | 409 | 登录名重复 |
| `ISBN_ALREADY_EXISTS` | 409 | ISBN 重复 |
| `BARCODE_ALREADY_EXISTS` | 409 | 条码重复 |
| `CAMPUS_DISABLED` | 409 | 校区已停用，不能办理该校区的新业务 |
| `ACTIVE_RESERVATION_EXISTS` | 409 | 已有有效预约 |
| `RESERVATION_EXPIRED` | 409 | 预约已超过取书截止时间 |
| `LOAN_ALREADY_RETURNED` | 409 | 借阅已归还 |
| `NO_AVAILABLE_COPY` | 409 | 预约就绪时无可用副本 |
| `READER_NOT_ELIGIBLE` | 422 | 读者停用、暂停或不满足借阅条件 |
| `SAME_CAMPUS_TRANSFER` | 422 | 调拨源和目标相同 |
| `PASSWORD_NOT_CHANGED` | 422 | 新密码与当前密码相同 |
| `AUTH_UNAVAILABLE` | 503 | JWT 签名密钥缺失或不符合配置要求 |
| `DB_UNAVAILABLE` | 503 | TiDB 不可连接或整体不可用 |
| `INTERNAL_ERROR` | 500 | 未分类服务端错误 |
