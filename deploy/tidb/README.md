# TiDB 本地环境

课程环境推荐使用 TiUP Playground 启动单机三副本 TiKV 集群：

```powershell
tiup playground --db 1 --kv 3 --pd 1
```

默认端口：

| 组件 | 端口 |
| --- | --- |
| TiDB Server | `4000` |
| PD | `2379` |
| TiKV | `20160` 起 |

建议至少 8 GB 可用内存。启动后使用 TiDB 的 MySQL 协议客户端连接：

```text
mysql -h 127.0.0.1 -P 4000 -u root
```

后端连接串：

```text
mysql+pymysql://root@127.0.0.1:4000/library?charset=utf8mb4
```

Windows 上先按项目的本地运行说明安装后端依赖。随后从项目根目录通过 PyMySQL 初始化数据库：

```powershell
.\database\init\init.ps1
```

集成测试用 `-Database library_test` 初始化独立库。需要 MySQL 客户端的上文示例用于手动执行 SQL 和查看集群信息。

Playground 前台运行，停止时在该终端按 `Ctrl+C`。本目录不包含自动拉取镜像或自动启动集群的脚本。
