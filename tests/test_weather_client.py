"""Tests for the weather API client."""

import pytest
import responses
from datetime import datetime

from app.weather_client import (
    WeatherClient,
    WeatherAPIError,
    RateLimitError,
    InvalidCityError,
    NetworkError,
    WeatherData
)


@pytest.fixture
def api_key():
    """Test API key."""
    return "test_api_key_12345"


@pytest.fixture
def client(api_key):
    """Weather client instance with retries disabled for faster tests."""
    return WeatherClient(api_key=api_key, timeout=5, max_retries=1)


@pytest.fixture
def mock_weather_response():
    """Mock successful API response."""
    return {
        "name": "London",
        "sys": {"country": "GB"},
        "dt": 1705320000,
        "main": {
            "temp": 10.5,
            "feels_like": 8.2,
            "temp_min": 9.0,
            "temp_max": 12.0,
            "pressure": 1013,
            "humidity": 75
        },
        "wind": {
            "speed": 5.5,
            "deg": 180
        },
        "weather": [{
            "main": "Clouds",
            "description": "scattered clouds"
        }],
        "visibility": 10000,
        "clouds": {"all": 40}
    }


class TestWeatherClientInit:
    """Test WeatherClient initialization."""

    def test_init_with_api_key(self, api_key):
        """Test client initialization with API key."""
        client = WeatherClient(api_key=api_key)
        assert client.api_key == api_key

    def test_init_without_api_key(self):
        """Test client raises error without API key."""
        with pytest.raises(ValueError, match="API key is required"):
            WeatherClient(api_key="")

    def test_init_with_custom_timeout(self, api_key):
        """Test client initialization with custom timeout."""
        client = WeatherClient(api_key=api_key, timeout=30)
        assert client.timeout == 30


class TestWeatherClientFetch:
    """Test weather fetching functionality."""

    @responses.activate
    def test_fetch_weather_success(self, client, mock_weather_response):
        """Test successful weather fetch."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        result = client.fetch_weather("London")

        assert result.city == "London"
        assert result.country == "GB"
        assert result.temperature == 10.5
        assert result.humidity == 75

    @responses.activate
    def test_fetch_weather_with_country(self, client, mock_weather_response):
        """Test weather fetch with country code."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        result = client.fetch_weather("London", "GB")

        assert result.city == "London"
        assert len(responses.calls) == 1
        # URL-encoded: comma becomes %2C
        assert "London%2CGB" in responses.calls[0].request.url

    @responses.activate
    def test_fetch_weather_not_found(self, client):
        """Test handling of city not found."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={"cod": "404", "message": "city not found"},
            status=404
        )

        with pytest.raises(InvalidCityError):
            client.fetch_weather("NonexistentCity123")

    @responses.activate
    def test_fetch_weather_rate_limit(self, client):
        """Test handling of rate limit error."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={"cod": 429, "message": "rate limit exceeded"},
            status=429
        )

        with pytest.raises(RateLimitError):
            client.fetch_weather("London")

    @responses.activate
    def test_fetch_weather_invalid_api_key(self, client):
        """Test handling of invalid API key."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={"cod": 401, "message": "Invalid API key"},
            status=401
        )

        with pytest.raises(WeatherAPIError, match="Invalid API key"):
            client.fetch_weather("London")

    @responses.activate
    def test_fetch_weather_timeout(self, client):
        """Test handling of request timeout."""
        from requests.exceptions import Timeout

        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            body=Timeout()
        )

        with pytest.raises(NetworkError, match="timed out"):
            client.fetch_weather("London")

    @responses.activate
    def test_fetch_weather_connection_error(self, client):
        """Test handling of connection error."""
        from requests.exceptions import ConnectionError

        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            body=ConnectionError()
        )

        with pytest.raises(NetworkError, match="Connection failed"):
            client.fetch_weather("London")

    @responses.activate
    def test_fetch_weather_missing_field(self, client, mock_weather_response):
        """Test handling of missing required field in response."""
        del mock_weather_response["main"]["temp"]

        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        with pytest.raises(WeatherAPIError, match="Invalid API response"):
            client.fetch_weather("London")


class TestWeatherClientValidation:
    """Test input validation in weather client."""

    @responses.activate
    def test_city_sanitization(self, client, mock_weather_response):
        """Test that city input is sanitized."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        # Should not raise even with potentially unsafe characters
        result = client.fetch_weather("New York")
        assert result is not None


class TestWeatherClientRetry:
    """Test retry logic."""

    @responses.activate
    def test_retry_on_server_error(self, api_key, mock_weather_response):
        """Test that server errors trigger retries."""
        # First request fails with 500, second succeeds
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={"error": "server error"},
            status=500
        )
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        client = WeatherClient(api_key=api_key, timeout=5, max_retries=2)
        result = client.fetch_weather("London")

        assert result.city == "London"
        assert len(responses.calls) == 2

    @responses.activate
    def test_max_retries_exhausted(self, api_key):
        """Test that NetworkError is raised after max retries."""
        # All requests fail
        for _ in range(3):
            responses.add(
                responses.GET,
                "https://api.openweathermap.org/data/2.5/weather",
                json={"error": "server error"},
                status=500
            )

        client = WeatherClient(api_key=api_key, timeout=5, max_retries=3)

        with pytest.raises(NetworkError, match="Server error"):
            client.fetch_weather("London")

        assert len(responses.calls) == 3

    def test_custom_max_retries(self, api_key):
        """Test custom max_retries configuration."""
        client = WeatherClient(api_key=api_key, max_retries=5)
        assert client.max_retries == 5


class TestWeatherClientRequestCount:
    """Test request counting."""

    @responses.activate
    def test_request_count_increments(self, api_key, mock_weather_response):
        """Test that request count increments on success."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        client = WeatherClient(api_key=api_key, max_retries=1)
        assert client.request_count == 0

        client.fetch_weather("London")
        assert client.request_count == 1

        client.fetch_weather("Paris")
        assert client.request_count == 2


class TestGetWeatherMethod:
    """Test the get_weather convenience method."""

    @responses.activate
    def test_get_weather_returns_dataclass(self, api_key, mock_weather_response):
        """Test that get_weather returns a WeatherData dataclass."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        client = WeatherClient(api_key=api_key, max_retries=1)
        result = client.get_weather("London")

        assert isinstance(result, WeatherData)
        assert result.city == "London"
        assert result.country == "GB"
        assert result.temperature == 10.5
        assert result.humidity == 75
        assert result.pressure == 1013
        assert result.description == "scattered clouds"
        assert result.feels_like == 8.2
        assert result.wind_speed == 5.5

    @responses.activate
    def test_weather_data_str(self, api_key, mock_weather_response):
        """Test WeatherData string representation."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        client = WeatherClient(api_key=api_key, max_retries=1)
        result = client.get_weather("London")

        str_repr = str(result)
        assert "London" in str_repr
        assert "GB" in str_repr
        assert "10.5" in str_repr
        assert "scattered clouds" in str_repr
        assert "75%" in str_repr
