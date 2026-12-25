from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if settings.DATABASE_URL.startswith("sqlite"):
            def migrate_sqlite(connection):
                columns = {
                    row[1]
                    for row in connection.exec_driver_sql("PRAGMA table_info(users)").fetchall()
                }
                if "coins" not in columns:
                    connection.exec_driver_sql(
                        "ALTER TABLE users ADD COLUMN coins INTEGER NOT NULL DEFAULT 0"
                    )

            await conn.run_sync(migrate_sqlite)
