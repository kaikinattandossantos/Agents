from app.core.logging import configure_logging
from app.services.commands import run_export_shot_outcome_model_dataset


if __name__ == "__main__":
    configure_logging()
    run_export_shot_outcome_model_dataset()
