"""Run Alembic with the isolated test configuration."""

from test_server import configure

configure()
from alembic.config import main

main()
