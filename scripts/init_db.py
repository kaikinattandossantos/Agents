from app.core.logging import configure_logging
from app.services.commands import run_init_db


if __name__ == "__main__":
    configure_logging()
    run_init_db()
