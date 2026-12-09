import os
from datetime import datetime, timezone
from sqlalchemy import create_engine, String, ForeignKey, DateTime, Boolean, false
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512))

class Domain(Base):
    __tablename__ = "domains"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(63), unique=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

def get_db():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is required")
    engine = get_engine(url)
    with sessionmaker(bind=engine)() as session:
        yield session

from functools import lru_cache

@lru_cache(maxsize=4)
def get_engine(url):
    return create_engine(url, pool_pre_ping=True)

if __name__ == "__main__":
    Base.metadata.create_all(get_engine(os.environ["DATABASE_URL"]))
