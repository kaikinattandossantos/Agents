from app.core.logging import configure_logging
from app.services.commands import run_export_next_dangerous_event_model_dataset


if __name__ == "__main__":
    configure_logging()
    run_export_next_dangerous_event_model_dataset()
