import os
from sqlalchemy import create_engine, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))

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
