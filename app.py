"""Main application entry point."""

import logging
import os
import sys

from flask import Flask
from dotenv import load_dotenv

from app.models import Database
from app.routes import weather_bp, init_routes
from app.weather_client import WeatherClient
from app.scheduler import WeatherScheduler
from config import get_config

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("weather_app.log")
    ]
)
logger = logging.getLogger(__name__)


def create_app(config_class=None):
    """Application factory."""
    app = Flask(__name__, template_folder="templates")

    # Load configuration
    if config_class is None:
        config_class = get_config()
    app.config.from_object(config_class)

    # Initialize database
    db = Database(config_class.DATABASE_PATH)
    db.create_tables()
    logger.info(f"Database initialized at {config_class.DATABASE_PATH}")

    # Initialize routes
    app.register_blueprint(weather_bp)
    init_routes(db)

    # Store db in app context for access elsewhere
    app.config['DATABASE'] = db

    return app


def create_scheduler(app):
    """Create and configure the weather scheduler."""
    config = app.config

    api_key = os.environ.get("OPENWEATHERMAP_API_KEY", "")
    if not api_key:
        logger.warning("OPENWEATHERMAP_API_KEY not set - scheduler will not fetch data")
        return None

    # Parse cities from configuration
    cities_raw = os.environ.get(
        "CITIES_TO_TRACK",
        "London,GB;Paris,FR;New York,US;Tokyo,JP;Sydney,AU"
    )
    cities = [city.strip() for city in cities_raw.split(";") if city.strip()]

    client = WeatherClient(api_key=api_key)
    scheduler = WeatherScheduler(
        client=client,
        database=app.config['DATABASE'],
        cities=cities
    )

    logger.info(f"Scheduler configured for {len(cities)} cities")
    return scheduler


def main():
    """Run the application."""
    app = create_app()

    # Create and start scheduler
    scheduler = create_scheduler(app)
    if scheduler:
        interval = int(os.environ.get("FETCH_INTERVAL_HOURS", "1"))
        scheduler.start(interval_hours=interval)
        logger.info(f"Scheduler started - fetching every {interval} hour(s)")

    # Run Flask app
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))

    logger.info(f"Starting Flask server at http://{host}:{port}")

    try:
        app.run(host=host, port=port, debug=app.config.get("DEBUG", False))
    finally:
        if scheduler:
            scheduler.stop()
            logger.info("Scheduler stopped")


if __name__ == "__main__":
    main()
