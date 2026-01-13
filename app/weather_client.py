"""OpenWeatherMap API client with rate limiting and error handling."""

import logging
import time
from datetime import datetime
from typing import Optional

import requests
from ratelimit import limits, sleep_and_retry

from app.validators import WeatherDataSchema, CityQuerySchema

logger = logging.getLogger(__name__)

# OpenWeatherMap free tier: 60 calls/minute, 1,000,000 calls/month
CALLS_PER_MINUTE = 60
ONE_MINUTE = 60


class WeatherAPIError(Exception):
    """Base exception for weather API errors."""

    pass


class RateLimitError(WeatherAPIError):
    """Raised when API rate limit is exceeded."""

    pass


class InvalidCityError(WeatherAPIError):
    """Raised when city is not found."""

    pass


class WeatherClient:
    """Client for fetching weather data from OpenWeatherMap API."""

    BASE_URL = "https://api.openweathermap.org/data/2.5/weather"

    def __init__(self, api_key: str, timeout: int = 10):
        if not api_key:
            raise ValueError("API key is required")
        self.api_key = api_key
        self.timeout = timeout
        self._last_request_time: Optional[float] = None

    @sleep_and_retry
    @limits(calls=CALLS_PER_MINUTE, period=ONE_MINUTE)
    def _make_request(self, params: dict) -> dict:
        """Make rate-limited request to the API."""
        try:
            response = requests.get(
                self.BASE_URL,
                params=params,
                timeout=self.timeout
            )
            self._last_request_time = time.time()

            if response.status_code == 429:
                logger.warning("Rate limit exceeded, backing off...")
                raise RateLimitError("API rate limit exceeded")

            if response.status_code == 404:
                raise InvalidCityError(f"City not found: {params.get('q', 'unknown')}")

            if response.status_code == 401:
                raise WeatherAPIError("Invalid API key")

            response.raise_for_status()
            return response.json()

        except requests.exceptions.Timeout:
            logger.error("Request timed out")
            raise WeatherAPIError("Request timed out")
        except requests.exceptions.ConnectionError:
            logger.error("Connection error")
            raise WeatherAPIError("Failed to connect to weather API")
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {e}")
            raise WeatherAPIError(f"Request failed: {e}")

    def fetch_weather(self, city: str, country_code: Optional[str] = None) -> WeatherDataSchema:
        """
        Fetch current weather data for a city.

        Args:
            city: City name
            country_code: Optional ISO 3166 country code

        Returns:
            Validated WeatherDataSchema object

        Raises:
            WeatherAPIError: If the API request fails
            InvalidCityError: If the city is not found
            ValidationError: If the response data is invalid
        """
        # Validate input
        query = CityQuerySchema(city=city, country_code=country_code)

        # Build query string
        location = query.city
        if query.country_code:
            location = f"{location},{query.country_code}"

        params = {
            "q": location,
            "appid": self.api_key,
            "units": "metric"  # Get temperature in Celsius
        }

        logger.info(f"Fetching weather for: {location}")
        data = self._make_request(params)
        response_time = datetime.utcnow()

        # Parse and validate the response
        return self._parse_response(data, response_time)

    def _parse_response(self, data: dict, response_time: datetime) -> WeatherDataSchema:
        """Parse API response into validated schema."""
        try:
            weather_info = data.get("weather", [{}])[0]

            validated_data = WeatherDataSchema(
                city=data["name"],
                country=data["sys"]["country"],
                timestamp=datetime.utcfromtimestamp(data["dt"]),
                temperature=data["main"]["temp"],
                feels_like=data["main"]["feels_like"],
                temp_min=data["main"]["temp_min"],
                temp_max=data["main"]["temp_max"],
                pressure=data["main"]["pressure"],
                humidity=data["main"]["humidity"],
                wind_speed=data["wind"]["speed"],
                wind_deg=data["wind"].get("deg"),
                weather_main=weather_info.get("main", "Unknown"),
                weather_description=weather_info.get("description", "No description"),
                visibility=data.get("visibility"),
                clouds=data.get("clouds", {}).get("all"),
                api_response_time=response_time
            )

            logger.debug(f"Successfully parsed weather data for {validated_data.city}")
            return validated_data

        except KeyError as e:
            logger.error(f"Missing required field in API response: {e}")
            raise WeatherAPIError(f"Invalid API response: missing {e}")
