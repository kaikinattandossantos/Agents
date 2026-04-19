from app.core.logging import configure_logging
from app.services.commands import run_train_possession_value_engine


if __name__ == "__main__":
    configure_logging()
    run_train_possession_value_engine()
