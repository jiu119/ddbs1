# 三校区分布式图书借阅与馆藏查询系统

课程设计原型，采用 Vue 3 + FastAPI + TiDB。系统面向多校区高校图书馆，三校区作为业务维度，数据存放在同一个 TiDB 逻辑库 `library` 中；分片、Region 调度、Raft 多副本和故障转移由 TiDB 负责，应用侧不再维护三套数据库连接和分片路由。

## 校区约定

| 校区 | 编码 | 业务含义 |
| --- | --- | --- |
| 北校区 | `NORTH` | 馆藏归属、借阅办理、预约目标校区 |
| 东校区 | `EAST` | 馆藏归属、借阅办理、预约目标校区 |
| 南校区 | `SOUTH` | 馆藏归属、借阅办理、预约目标校区 |

- 校区编码固定为 `NORTH`、`EAST`、`SOUTH`。
- 一个 TiDB 逻辑库承载全部校区数据，通过 `campus_id`、`home_campus_id`、`target_campus_id`、`source_campus_id` 表达校区归属。
- 跨校区检索、借阅、预约和调拨在一个数据库内完成，不使用应用层扇出或跨节点复制。

## 文档

- [需求分析文档](docs/01_需求分析文档.docx)
- [设计文档](docs/02_设计文档.docx)
- [API 接口说明](docs/other/API接口说明.md)
- [项目目录说明](docs/other/项目目录结构.md)

## 技术栈

| 层次 | 技术 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite |
| 后端 | FastAPI、SQLAlchemy 2.0、PyMySQL |
| 数据库 | TiDB（TiDB Server、PD、TiKV） |
| 部署 | TiUP Playground；可选 Docker Compose |
| 测试 | pytest、接口测试与事务一致性测试 |

## 目标目录入口

```text
ddbs/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py          # 认证、权限和数据库会话依赖
│   │   │   └── v1/              # 按业务对象拆分的 HTTP 路由
│   │   ├── core/                # 配置、安全和统一错误
│   │   ├── db/                  # 单 Engine、Session 和模型基类
│   │   ├── models/              # SQLAlchemy 表模型，一对象一文件
│   │   ├── schemas/             # Pydantic 请求与响应模型
│   │   └── services/            # 借还、预约、检索、调拨和统计
│   ├── tests/                   # 单元测试与接口测试
│   ├── main.py                  # FastAPI 入口
│   ├── requirements.txt
│   └── start.ps1
├── ddbs1-frontend/
│   └── src/
│       ├── api/                 # API 请求封装
│       ├── components/          # 公共与业务组件
│       ├── router/              # 页面路由
│       ├── stores/              # 登录、校区与集群状态
│       ├── types/               # TypeScript 类型
│       ├── utils/               # 请求和时间工具
│       └── views/               # 页面
├── database/
│   ├── schema/                  # TiDB 表结构与索引
│   ├── seed/                    # 校区、书目、馆藏和账户种子数据
│   └── init/                    # 建库、建表和种子数据执行脚本
├── deploy/
│   └── tidb/                    # TiUP Playground 启停与说明
├── scripts/                     # 启动、重置和校验脚本
├── tests/                       # 端到端测试与测试数据
└── docs/                        # 需求、设计和其他说明
```

完整职责与文件落点见 [docs/other/项目目录结构.md](docs/other/项目目录结构.md)。

## 简化约定

- 只有一个逻辑库 `library`，FastAPI 只维护一个 SQLAlchemy Engine 和连接池。
- 不实现应用层水平分片、分片路由、Scatter–Gather、Outbox/Inbox 复制或调拨 Saga。
- 借阅、归还、预约履约、调拨接收与取消均使用 TiDB 本地事务，由数据库保证原子性和一致性。
- 不使用 Alembic、Redis、消息队列、Nginx 和微服务拆分；表结构以 `database/schema/schema.sql` 为唯一来源。
- 不使用 TiDB Placement Rules、TiFlash、TiCDC 和多机房容灾；这些能力不属于课程原型范围。
- 前端页面只保留一层 `views/`，不建立大量按业务域嵌套的空目录。

## TiDB 本地运行

课程环境推荐使用 TiUP Playground 启动单机多副本集群：

```powershell
tiup playground --db 1 --kv 3 --pd 1
```

默认端口：

| 组件 | 端口 |
| --- | --- |
| TiDB Server | `4000` |
| PD | `2379` |
| TiKV | `20160` 起 |

建议至少 8 GB 可用内存。集群启动后，TiDB 连接串为：

```text
mysql+pymysql://root@127.0.0.1:4000/library?charset=utf8mb4
```

后端通过 `DDBS_DATABASE_URL` 覆盖连接串；未设置时使用上述默认值。

安装下面的后端依赖并启动 TiDB 后，在项目根目录运行初始化脚本。脚本使用已安装的 PyMySQL：

```powershell
.\database\init\init.ps1
```

默认种子账户：

| 账户 | 初始密码 | 角色 |
| --- | --- | --- |
| `admin` | `Admin@12345` | `SYS_ADMIN` |
| `lib_north`、`lib_east`、`lib_south` | `Lib@12345` | `LIBRARIAN` |
| `reader_north`、`reader_east`、`reader_south` | `Reader@12345` | `READER` |

数据库定义以 `database/schema/schema.sql` 为唯一来源，共 11 张表：

- 基础与账户：`campus`、`book`、`app_user`、`reader`
- 馆藏与流通：`inventory`、`loan`、`reservation`、`transfer`
- 榜单：`hot_rank_batch`、`hot_rank_item`
- 幂等：`idempotency_record`

数据库不再按校区拆表或拆库。`campus` 只作为业务字典；馆藏、借阅、预约和调拨通过校区字段过滤，TiDB 自动按 Region 分布并提供多副本。

## 本地运行

后端使用 Python 3.12。在项目根目录运行：

```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements-dev.txt
.\database\init\init.ps1
$env:DDBS_JWT_SECRET = & .\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.\backend\start.ps1
```

默认监听本机 8000 端口。打开 `http://127.0.0.1:8000/docs` 查看接口，`/openapi.json` 提供机器可读的定义。仅运行应用时可以安装 `backend/requirements.txt`。TiDB 不可达时根路径与接口文档仍可访问，使用有效管理员令牌请求集群状态会返回 `503 DB_UNAVAILABLE`。

在启动脚本所在的 PowerShell 会话中设置环境变量。例如 `$env:DDBS_CORS_ORIGINS = 'http://localhost:5173'`。使用以下配置：

| 环境变量 | 默认值与用途 |
| --- | --- |
| `DDBS_DATABASE_URL` | 本机 `127.0.0.1:4000/library` 的 PyMySQL 连接串，格式见上文 |
| `DDBS_DB_POOL_SIZE`、`DDBS_DB_MAX_OVERFLOW` | 5、10，数据库连接池大小与额外连接数 |
| `DDBS_DB_POOL_RECYCLE`、`DDBS_DB_CONNECT_TIMEOUT` | 1800 秒、3 秒，连接回收期限与连接超时 |
| `DDBS_JWT_SECRET`、`DDBS_JWT_EXPIRE_MINUTES` | HS256 签名密钥由环境提供，至少 32 字节，有效期默认 120 分钟 |
| `DDBS_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173`，逗号分隔 |
| `DDBS_LOAN_DAYS`、`DDBS_RESERVATION_HOLD_HOURS` | 30 天、48 小时，默认借期与预约取书期 |
| `DDBS_IDEMPOTENCY_TTL_HOURS`、`DDBS_STATS_MAX_DAYS` | 24 小时、366 天，幂等有效期与统计窗口上限 |
| `DDBS_INIT_PASSWORD` | 初始化脚本连接所用密码，默认空，按数据库账户配置 |

### 后端测试

在项目根目录运行下列命令，可在没有 TiDB 时执行 HTTP 契约、事务回滚和幂等快速测试：

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -m 'not tidb'
Pop-Location
```

集成测试使用独立测试库。以下示例针对本机开发 TiDB，在项目根目录运行：

```powershell
.\database\init\init.ps1 -Database library_test
$env:DDBS_TEST_DATABASE_URL = 'mysql+pymysql://root@127.0.0.1:4000/library_test?charset=utf8mb4'
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -m tidb
Pop-Location
```

初始化默认保留现有数据。显式传入 `-Reset` 会先删除目标库。TiDB 集成测试只写入和清理独立测试数据，检验回滚及不同连接并发提交。

### 前端

```powershell
cd ddbs1-frontend
npm install
npm run dev
```

### 认证与集群状态

```text
POST /api/v1/auth/login
GET  /api/v1/auth/me
POST /api/v1/auth/change-password
GET  /api/v1/nodes
```

使用种子账户的所属校区、用户名和密码调用登录接口，再把返回的 `data.access_token` 作为 Bearer 令牌。Swagger UI 可通过 **Authorize** 设置令牌。集群状态只对 `SYS_ADMIN` 开放，返回 TiDB 版本、TiKV Store 状态和去重后的 Region 总数。重启服务时保留同一签名密钥可继续使用尚未过期的令牌。

### 回收过期预约

使用指向目标 TiDB 实例的 `DDBS_DATABASE_URL`，在项目根目录执行以下命令。命令分批处理到达取书截止时间的就绪预约，提交后输出本次回收数 `expired_reservations=N`。没有到期预约时输出 `expired_reservations=0`。

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.expire_reservations --batch-size 100
Pop-Location
```

## 当前状态

数据库层已完成 TiDB 迁移：

- `database/schema/schema.sql` 为 MySQL 兼容 DDL，共 11 张表；
- `database/seed/seed.sql` 提供三校区、书目、30 个馆藏副本和演示账户；
- `backend/app/db/session.py` 使用单个 TiDB Engine 和连接池；
- `backend/app/models/` 已映射 11 张表；
- `backend/app/api/v1/nodes.py` 返回 TiDB、Store 和 Region 概况；
- 已删除旧三节点模型、Outbox/Inbox、调拨接收凭证、节点健康日志、应用层分片、复制和 Saga 目录；
- 旧三 PostgreSQL Compose 已由 `deploy/tidb/` 的 TiUP Playground 说明替代。

后端已交付认证、管理员集群状态、读者开户与维护、书目检索与维护、三校区馆藏检索、校区字典维护、借还、借阅历史、跨校区预约、履约、调拨、统计和热门排行榜。Swagger UI 中可以查看 35 项已注册的业务接口。数据库连接按 UTC 处理时间，流通写入和榜单发布使用 TiDB 悲观事务。阶段验收记录见 [后端阶段任务书](docs/other/FastAPI后端阶段任务书.md)。
