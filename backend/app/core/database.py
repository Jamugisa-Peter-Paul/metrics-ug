from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import MetaData, text
import logging
import ssl
import asyncio

from app.core.config import settings

logger = logging.getLogger("metrics-db")

# Async engine with SSL for Neon
ssl_context = ssl.create_default_context()
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args={"ssl": ssl_context, "timeout": 30, "statement_cache_size": 0},
)

AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )

async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

async def init_db():
    try:
        for attempt in range(3):
            try:
                async with engine.begin() as conn:
                    from app.models import user, dataset, analytics
                    await conn.run_sync(Base.metadata.create_all)

                    # Ensure users.plan exists
                    res = await conn.execute(
                        text("SELECT 1 FROM information_schema.columns WHERE table_name='users' AND column_name='plan'")
                    )
                    if not res.scalar():
                        type_exists = await conn.execute(text("SELECT 1 FROM pg_type WHERE typname='userplan'"))
                        if not type_exists.scalar():
                            await conn.execute(
                                text("CREATE TYPE userplan AS ENUM ('free','premium','enterprise')")
                            )
                        await conn.execute(
                            text("ALTER TABLE users ADD COLUMN plan userplan NOT NULL DEFAULT 'free'")
                        )
                        await conn.execute(text("ALTER TABLE users ALTER COLUMN plan DROP DEFAULT"))

                    # Ensure datasets.current_version exists
                    res = await conn.execute(
                        text("SELECT 1 FROM information_schema.columns WHERE table_name='datasets' AND column_name='current_version'")
                    )
                    if not res.scalar():
                        await conn.execute(
                            text("ALTER TABLE datasets ADD COLUMN current_version INTEGER NOT NULL DEFAULT 0")
                        )
                        await conn.execute(text("ALTER TABLE datasets ALTER COLUMN current_version DROP DEFAULT"))

                    logger.info("Database initialized")
                    return
            except asyncio.CancelledError:
                # bubble up cancellations (e.g., shutdown)
                raise
            except Exception as e:
                logger.exception("Database init attempt %d failed: %s", attempt + 1, e)
                await asyncio.sleep(2 * (attempt + 1))
        raise RuntimeError("Database initialization failed after 3 attempts")
    except Exception as e:
        logger.exception("Database init failed: %s", e)
        raise