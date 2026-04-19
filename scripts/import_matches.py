from app.core.logging import configure_logging
from app.services.commands import run_import_matches


if __name__ == "__main__":
    configure_logging()
    run_import_matches()
