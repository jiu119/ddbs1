import argparse
import os
import re
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT


DATABASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_NAME = re.compile(r"[A-Za-z0-9_]{1,64}")


def read_sql(path: Path, database: str) -> str:
    """将仓库 SQL 的默认库替换为已校验的开发或测试库名。"""
    if not DATABASE_NAME.fullmatch(database):
        raise ValueError("数据库名须为 1 至 64 位字母、数字或下划线")
    sql = path.read_text(encoding="utf-8")
    quoted = f"`{database}`"
    sql = re.sub(
        r"^CREATE DATABASE IF NOT EXISTS library\b",
        f"CREATE DATABASE IF NOT EXISTS {quoted}",
        sql,
        flags=re.M,
    )
    return re.sub(r"^USE library;", f"USE {quoted};", sql, flags=re.M)


def initialize(args: argparse.Namespace) -> None:
    schema = read_sql(DATABASE_DIR / "schema" / "schema.sql", args.database)
    seed = read_sql(DATABASE_DIR / "seed" / "seed.sql", args.database)

    with pymysql.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=os.getenv("DDBS_INIT_PASSWORD", ""),
        charset="utf8mb4",
        autocommit=True,
        connect_timeout=5,
        read_timeout=60,
        write_timeout=30,
        client_flag=CLIENT.MULTI_STATEMENTS,
        init_command="SET time_zone = '+00:00'",
    ) as connection, connection.cursor() as cursor:
        if args.reset:
            print(f"删除数据库 {args.database} …", flush=True)
            cursor.execute(f"DROP DATABASE IF EXISTS `{args.database}`")

        for name, sql in (("schema.sql", schema), ("seed.sql", seed)):
            print(f"执行 {name} …", flush=True)
            cursor.execute(sql)
            while cursor.nextset():
                pass

        cursor.execute("SELECT VERSION()")
        print(f"数据库版本  {cursor.fetchone()[0]}")
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = %s",
            (args.database,),
        )
        print(f"数据库  {args.database}  表数  {cursor.fetchone()[0]}")
        cursor.execute("SELECT campus_id, campus_name, status FROM campus ORDER BY sort_order")
        for campus in cursor.fetchall():
            print("  ".join(campus))
        cursor.execute("SELECT COUNT(*) FROM inventory")
        print(f"馆藏副本数  {cursor.fetchone()[0]}")
        cursor.execute("SELECT COUNT(*) FROM app_user")
        print(f"账户数  {cursor.fetchone()[0]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="初始化 TiDB 库及演示数据")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4000)
    parser.add_argument("--user", default="root")
    parser.add_argument("--database", default="library")
    parser.add_argument("--reset", action="store_true", help="先删除指定数据库再重建")
    args = parser.parse_args()

    try:
        initialize(args)
    except ValueError as error:
        parser.error(str(error))
    except pymysql.MySQLError as error:
        error_number = error.args[0] if error.args and isinstance(error.args[0], int) else "未知"
        parser.exit(1, f"TiDB 初始化失败，错误类型 {type(error).__name__}，代码 {error_number}。\n")


if __name__ == "__main__":
    main()
