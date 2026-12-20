from app.config import get_settings
from app.logging_config import configure_logging
from app.main import create_app

configure_logging(get_settings().log_level)
app = create_app()
