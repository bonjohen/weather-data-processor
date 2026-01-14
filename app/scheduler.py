"""Scheduler for periodic weather data fetching."""

import logging
from typing import List

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.models import Database, WeatherRecord
from app.weather_client import WeatherClient, WeatherAPIError

logger = logging.getLogger(__name__)


class WeatherScheduler:
    """Manages scheduled weather data fetching."""

    def __init__(self, client: WeatherClient, database: Database, cities: List[str]):
        """
        Initialize the scheduler.

        Args:
            client: WeatherClient instance for API calls
            database: Database instance for storing data
            cities: List of cities to track (format: "city" or "city,country_code")
        """
        self.client = client
        self.database = database
        self.cities = cities
        self.scheduler = BackgroundScheduler()
        self._is_running = False

    def _fetch_and_store(self, city: str, country_code: str = None):
        """Fetch weather for a city and store in database."""
        try:
            logger.info(f"Fetching weather for {city}")
            weather_data = self.client.fetch_weather(city, country_code)

            session = self.database.get_session()
            try:
                # Check for duplicate (same city and timestamp)
                existing = session.query(WeatherRecord).filter(
                    WeatherRecord.city == weather_data.city,
                    WeatherRecord.timestamp == weather_data.timestamp
                ).first()

                if existing:
                    logger.debug(f"Skipping duplicate record for {weather_data.city} at {weather_data.timestamp}")
                    return

                record = WeatherRecord(
                    city=weather_data.city,
                    country=weather_data.country,
                    timestamp=weather_data.timestamp,
                    temperature=weather_data.temperature,
                    feels_like=weather_data.feels_like,
                    temp_min=weather_data.temp_min,
                    temp_max=weather_data.temp_max,
                    pressure=weather_data.pressure,
                    humidity=weather_data.humidity,
                    wind_speed=weather_data.wind_speed,
                    wind_deg=weather_data.wind_deg,
                    weather_main=weather_data.weather_main,
                    weather_description=weather_data.weather_description,
                    visibility=weather_data.visibility,
                    clouds=weather_data.clouds,
                    api_response_time=weather_data.api_response_time
                )
                session.add(record)
                session.commit()
                logger.info(f"Stored weather data for {weather_data.city}: {weather_data.temperature}°C")
            finally:
                session.close()

        except WeatherAPIError as e:
            logger.error(f"Failed to fetch weather for {city}: {e}")
        except Exception as e:
            logger.exception(f"Unexpected error fetching weather for {city}: {e}")

    def _fetch_all_cities(self):
        """Fetch weather for all configured cities."""
        logger.info(f"Starting scheduled fetch for {len(self.cities)} cities")
        for city_spec in self.cities:
            # Parse city specification (supports "city" or "city,country_code")
            parts = city_spec.split(",")
            city = parts[0].strip()
            country_code = parts[1].strip() if len(parts) > 1 else None
            self._fetch_and_store(city, country_code)

    def start(self, interval_hours: int = 1):
        """
        Start the scheduler.

        Args:
            interval_hours: Hours between fetches (default: 1)
        """
        if self._is_running:
            logger.warning("Scheduler is already running")
            return

        # Run immediately on start
        self._fetch_all_cities()

        # Schedule recurring job
        self.scheduler.add_job(
            self._fetch_all_cities,
            trigger=IntervalTrigger(hours=interval_hours),
            id="weather_fetch",
            name="Fetch weather data",
            replace_existing=True
        )

        self.scheduler.start()
        self._is_running = True
        logger.info(f"Scheduler started - fetching every {interval_hours} hour(s)")

    def stop(self):
        """Stop the scheduler."""
        if self._is_running:
            self.scheduler.shutdown(wait=False)
            self._is_running = False
            logger.info("Scheduler stopped")

    def fetch_now(self):
        """Trigger an immediate fetch for all cities."""
        logger.info("Manual fetch triggered")
        self._fetch_all_cities()

    @property
    def is_running(self) -> bool:
        """Check if scheduler is running."""
        return self._is_running
