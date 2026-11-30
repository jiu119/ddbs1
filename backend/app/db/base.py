from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 SQLAlchemy 模型的基类。

    物理表结构以 database/schema/schema.sql 为准；本文件只负责映射。
    """
