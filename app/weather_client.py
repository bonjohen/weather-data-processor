"""OpenWeatherMap API client with rate limiting and error handling."""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import requests
from ratelimit import limits, sleep_and_retry

from app.validators import WeatherDataSchema, CityQuerySchema

logger = logging.getLogger(__name__)

# OpenWeatherMap free tier: 60 calls/minute, 1,000,000 calls/month
CALLS_PER_MINUTE = 60
ONE_MINUTE = 60

# Retry configuration
MAX_RETRIES = 3
RETRY_BACKOFF_FACTOR = 2  # Exponential backoff multiplier
INITIAL_RETRY_DELAY = 1   # Initial delay in seconds


class WeatherAPIError(Exception):
    """Base exception for weather API errors."""

    pass


class RateLimitError(WeatherAPIError):
    """Raised when API rate limit is exceeded."""

    pass


class InvalidCityError(WeatherAPIError):
    """Raised when city is not found."""

    pass


class NetworkError(WeatherAPIError):
    """Raised when network-related errors occur."""

    pass


@dataclass
class WeatherData:
    """Lightweight structured weather data object."""

    city: str
    country: str
    temperature: float
    humidity: int
    pressure: int
    description: str
    feels_like: float
    wind_speed: float
    timestamp: datetime

    def __str__(self) -> str:
        return (
            f"{self.city}, {self.country}: {self.temperature}°C, "
            f"{self.description}, Humidity: {self.humidity}%"
        )


class WeatherClient:
    """Client for fetching weather data from OpenWeatherMap API."""

    BASE_URL = "https://api.openweathermap.org/data/2.5/weather"

    def __init__(self, api_key: str, timeout: int = 10, max_retries: int = MAX_RETRIES):
        if not api_key:
            raise ValueError("API key is required")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self._last_request_time: Optional[float] = None
        self._request_count = 0
        logger.info(f"WeatherClient initialized (timeout={timeout}s, max_retries={max_retries})")

    @property
    def request_count(self) -> int:
        """Total number of successful API requests made."""
        return self._request_count

    @sleep_and_retry
    @limits(calls=CALLS_PER_MINUTE, period=ONE_MINUTE)
    def _make_request(self, params: dict) -> dict:
        """Make rate-limited request to the API with retry logic."""
        last_exception = None
        query = params.get('q', 'unknown')

        for attempt in range(self.max_retries):
            try:
                start_time = time.time()
                logger.debug(f"API request attempt {attempt + 1}/{self.max_retries} for {query}")

                response = requests.get(
                    self.BASE_URL,
                    params=params,
                    timeout=self.timeout
                )

                elapsed_time = time.time() - start_time
                self._last_request_time = time.time()

                logger.debug(
                    f"API response: status={response.status_code}, "
                    f"time={elapsed_time:.2f}s, size={len(response.content)} bytes"
                )

                # Handle specific HTTP status codes
                if response.status_code == 429:
                    retry_after = response.headers.get('Retry-After', 60)
                    logger.warning(
                        f"Rate limit exceeded for {query}. Retry-After: {retry_after}s"
                    )
                    raise RateLimitError(f"API rate limit exceeded. Retry after {retry_after}s")

                if response.status_code == 404:
                    logger.warning(f"City not found: {query}")
                    raise InvalidCityError(f"City not found: {query}")

                if response.status_code == 401:
                    logger.error("Invalid API key provided")
                    raise WeatherAPIError("Invalid API key")

                if response.status_code >= 500:
                    logger.warning(f"Server error {response.status_code}, will retry...")
                    raise NetworkError(f"Server error: {response.status_code}")

                response.raise_for_status()
                self._request_count += 1

                logger.info(
                    f"Successfully fetched weather for {query} "
                    f"(attempt {attempt + 1}, {elapsed_time:.2f}s)"
                )
                return response.json()

            except requests.exceptions.Timeout:
                last_exception = NetworkError(f"Request timed out after {self.timeout}s")
                logger.warning(
                    f"Request timeout for {query} (attempt {attempt + 1}/{self.max_retries})"
                )

            except requests.exceptions.ConnectionError as e:
                last_exception = NetworkError(f"Connection failed: {e}")
                logger.warning(
                    f"Connection error for {query} (attempt {attempt + 1}/{self.max_retries})"
                )

            except NetworkError as e:
                # Server errors - will retry
                last_exception = e

            except (RateLimitError, InvalidCityError, WeatherAPIError):
                # Don't retry these errors - re-raise immediately
                raise

            except requests.exceptions.RequestException as e:
                last_exception = WeatherAPIError(f"Request failed: {e}")
                logger.warning(
                    f"Request error for {query} (attempt {attempt + 1}/{self.max_retries}): {e}"
                )

            # Exponential backoff before retry
            if attempt < self.max_retries - 1:
                delay = INITIAL_RETRY_DELAY * (RETRY_BACKOFF_FACTOR ** attempt)
                logger.info(f"Retrying in {delay:.1f}s...")
                time.sleep(delay)

        # All retries exhausted
        logger.error(
            f"All {self.max_retries} attempts failed for {query}. Last error: {last_exception}"
        )
        raise last_exception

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
            weather_list = data.get("weather", [])
            weather_info = weather_list[0] if weather_list else {}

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

    def get_weather(self, city: str, country_code: Optional[str] = None) -> WeatherData:
        """
        Fetch current weather and return a simple WeatherData object.

        This is a convenience method that returns a lightweight dataclass
        with the most commonly needed weather information.

        Args:
            city: City name (e.g., "London", "New York")
            country_code: Optional ISO 3166 country code (e.g., "GB", "US")

        Returns:
            WeatherData object with temperature, humidity, pressure, description

        Raises:
            WeatherAPIError: If the API request fails after all retries
            InvalidCityError: If the city is not found
            NetworkError: If network-related errors occur
            RateLimitError: If API rate limit is exceeded

        Example:
            >>> client = WeatherClient(api_key="your-key")
            >>> weather = client.get_weather("London", "GB")
            >>> print(weather)
            London, GB: 15.5°C, scattered clouds, Humidity: 72%
            >>> print(f"Temperature: {weather.temperature}°C")
            Temperature: 15.5°C
        """
        schema = self.fetch_weather(city, country_code)

        return WeatherData(
            city=schema.city,
            country=schema.country,
            temperature=schema.temperature,
            humidity=schema.humidity,
            pressure=schema.pressure,
            description=schema.weather_description,
            feels_like=schema.feels_like,
            wind_speed=schema.wind_speed,
            timestamp=schema.timestamp
        )
