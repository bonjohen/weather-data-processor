"""Application configuration."""

import os
from typing import List


class Config:
    """Base configuration."""

    # Flask
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    DEBUG = False
    TESTING = False

    # Database
    DATABASE_PATH = os.environ.get("DATABASE_PATH", "weather_data.db")

    # OpenWeatherMap API
    OPENWEATHERMAP_API_KEY = os.environ.get("OPENWEATHERMAP_API_KEY", "")

    # Cities to track (comma-separated, supports "city" or "city,country_code")
    CITIES_TO_TRACK: List[str] = os.environ.get(
        "CITIES_TO_TRACK",
        "London,GB,Paris,FR,New York,US,Tokyo,JP,Sydney,AU"
    ).split(",")

    # Scheduler
    FETCH_INTERVAL_HOURS = int(os.environ.get("FETCH_INTERVAL_HOURS", "1"))

    @classmethod
    def parse_cities(cls) -> List[str]:
        """Parse cities configuration into proper format."""
        raw_cities = os.environ.get(
            "CITIES_TO_TRACK",
            "London,GB;Paris,FR;New York,US;Tokyo,JP;Sydney,AU"
        )
        return [city.strip() for city in raw_cities.split(";") if city.strip()]


class DevelopmentConfig(Config):
    """Development configuration."""

    DEBUG = True
    DATABASE_PATH = "weather_data_dev.db"


class TestingConfig(Config):
    """Testing configuration."""

    TESTING = True
    DATABASE_PATH = ":memory:"


class ProductionConfig(Config):
    """Production configuration."""

    DEBUG = False

    @classmethod
    def validate(cls):
        """Validate production configuration."""
        if not cls.OPENWEATHERMAP_API_KEY:
            raise ValueError("OPENWEATHERMAP_API_KEY must be set in production")
        if cls.SECRET_KEY == "dev-secret-key-change-in-production":
            raise ValueError("SECRET_KEY must be changed in production")


# Configuration dictionary
config = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig
}


def get_config():
    """Get configuration based on environment."""
    env = os.environ.get("FLASK_ENV", "development")
    return config.get(env, config["default"])
