from app.core.logging import configure_logging
from app.services.commands import run_train_goalkeeper_shotstop_model


if __name__ == "__main__":
    configure_logging()
    run_train_goalkeeper_shotstop_model()
