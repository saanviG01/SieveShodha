"""Start isolated browser test API from backend/."""

import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv("../.env")


def configure():
    url = (
        os.getenv("TEST_DATABASE_URL")
        or f"postgresql+psycopg://sieve:{os.environ['POSTGRES_PASSWORD']}@127.0.0.1:{os.getenv('POSTGRES_PORT', '5432')}/sieve_test"
    )
    if not make_url(url).database.endswith("_test"):
        raise ValueError("Use a dedicated _test database")
    os.environ.update(
        DATABASE_URL=url,
        UPLOAD_DIR=str(Path("../.local/test-files").resolve()),
        SECURE_COOKIES="false",
    )


if __name__ == "__main__":
    configure()
    os.environ["ORIGIN"] = "http://localhost:5174"
    from alembic.config import Config
    from alembic import command
    import uvicorn

    command.upgrade(Config("alembic.ini"), "head")
    uvicorn.run("app.main:app", port=8001)
