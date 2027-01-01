from app.db import engine
from app.services.embeddings import MiniLM, CACHE
from app.commands.download_embedding_model import main as download


def check():
    with engine.connect() as conn:
        row = conn.exec_driver_sql(
            "SELECT current_database(),current_setting('server_version'),default_version,installed_version FROM pg_available_extensions WHERE name='vector'"
        ).first()
        if not row:
            raise SystemExit("Install compatible pgvector server files first.")
        print("Database, server, available and installed vector versions", tuple(row))
        if not row[-1]:
            raise SystemExit("Enable vector and apply Alembic migrations.")
        print(
            "Cosine distance",
            conn.exec_driver_sql("SELECT '[1,0]'::vector <=> '[0,1]'::vector").scalar(),
        )
        print(
            "Indexes",
            conn.exec_driver_sql(
                "SELECT indexname FROM pg_indexes WHERE tablename IN ('memory_entries','memory_versions')"
            )
            .scalars()
            .all(),
        )
    if not (CACHE / "model.safetensors").exists():
        download()
    else:
        net = MiniLM()
        print(net.info, net.query("Campus library schedule").shape)


if __name__ == "__main__":
    try:
        check()
    except Exception as exc:
        raise SystemExit(
            "Check database connectivity, model files and ML dependencies ("
            + type(exc).__name__
            + ")"
        ) from None
