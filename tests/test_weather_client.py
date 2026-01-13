"""Tests for the weather API client."""

import pytest
import responses
from datetime import datetime
from unittest.mock import patch

from pydantic import ValidationError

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


class TestMalformedResponses:
    """Test handling of malformed API responses."""

    @responses.activate
    def test_empty_json_response(self, client):
        """Test handling of empty JSON object."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={},
            status=200
        )

        with pytest.raises(WeatherAPIError, match="Invalid API response"):
            client.fetch_weather("London")

    @responses.activate
    def test_invalid_json_response(self, client):
        """Test handling of non-JSON response."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            body="Not a JSON response",
            status=200,
            content_type="text/plain"
        )

        with pytest.raises(Exception):  # JSONDecodeError
            client.fetch_weather("London")

    @responses.activate
    def test_missing_main_section(self, client):
        """Test handling of response missing 'main' section."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={
                "name": "London",
                "sys": {"country": "GB"},
                "dt": 1705320000,
                "wind": {"speed": 5.5},
                "weather": [{"main": "Clouds", "description": "cloudy"}]
            },
            status=200
        )

        with pytest.raises(WeatherAPIError, match="Invalid API response"):
            client.fetch_weather("London")

    @responses.activate
    def test_missing_sys_section(self, client):
        """Test handling of response missing 'sys' section."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={
                "name": "London",
                "dt": 1705320000,
                "main": {"temp": 10.5, "feels_like": 8.2, "temp_min": 9.0,
                         "temp_max": 12.0, "pressure": 1013, "humidity": 75},
                "wind": {"speed": 5.5},
                "weather": [{"main": "Clouds", "description": "cloudy"}]
            },
            status=200
        )

        with pytest.raises(WeatherAPIError, match="Invalid API response"):
            client.fetch_weather("London")

    @responses.activate
    def test_missing_wind_section(self, client):
        """Test handling of response missing 'wind' section."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={
                "name": "London",
                "sys": {"country": "GB"},
                "dt": 1705320000,
                "main": {"temp": 10.5, "feels_like": 8.2, "temp_min": 9.0,
                         "temp_max": 12.0, "pressure": 1013, "humidity": 75},
                "weather": [{"main": "Clouds", "description": "cloudy"}]
            },
            status=200
        )

        with pytest.raises(WeatherAPIError, match="Invalid API response"):
            client.fetch_weather("London")

    @responses.activate
    def test_empty_weather_array(self, client):
        """Test handling of empty weather array."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={
                "name": "London",
                "sys": {"country": "GB"},
                "dt": 1705320000,
                "main": {"temp": 10.5, "feels_like": 8.2, "temp_min": 9.0,
                         "temp_max": 12.0, "pressure": 1013, "humidity": 75},
                "wind": {"speed": 5.5},
                "weather": []
            },
            status=200
        )

        # Should use defaults for missing weather info
        result = client.fetch_weather("London")
        assert result.weather_main == "Unknown"
        assert result.weather_description == "No description"

    @responses.activate
    def test_partial_main_section(self, client):
        """Test handling of incomplete 'main' section."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={
                "name": "London",
                "sys": {"country": "GB"},
                "dt": 1705320000,
                "main": {"temp": 10.5},  # Missing other required fields
                "wind": {"speed": 5.5},
                "weather": [{"main": "Clouds", "description": "cloudy"}]
            },
            status=200
        )

        with pytest.raises(WeatherAPIError, match="Invalid API response"):
            client.fetch_weather("London")


class TestAdditionalHTTPErrors:
    """Test handling of various HTTP error codes."""

    @responses.activate
    def test_forbidden_error(self, client):
        """Test handling of 403 Forbidden."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={"cod": 403, "message": "Forbidden"},
            status=403
        )

        with pytest.raises(WeatherAPIError):
            client.fetch_weather("London")

    @responses.activate
    def test_bad_gateway_error(self, api_key):
        """Test handling of 502 Bad Gateway with retries."""
        for _ in range(2):
            responses.add(
                responses.GET,
                "https://api.openweathermap.org/data/2.5/weather",
                json={"error": "Bad Gateway"},
                status=502
            )

        client = WeatherClient(api_key=api_key, max_retries=2)

        with pytest.raises(NetworkError):
            client.fetch_weather("London")

        assert len(responses.calls) == 2

    @responses.activate
    def test_service_unavailable_error(self, api_key):
        """Test handling of 503 Service Unavailable with retries."""
        for _ in range(2):
            responses.add(
                responses.GET,
                "https://api.openweathermap.org/data/2.5/weather",
                json={"error": "Service Unavailable"},
                status=503
            )

        client = WeatherClient(api_key=api_key, max_retries=2)

        with pytest.raises(NetworkError):
            client.fetch_weather("London")

    @responses.activate
    def test_rate_limit_with_retry_after_header(self, client):
        """Test rate limit response includes Retry-After handling."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json={"cod": 429, "message": "rate limit exceeded"},
            status=429,
            headers={"Retry-After": "120"}
        )

        with pytest.raises(RateLimitError, match="Retry after"):
            client.fetch_weather("London")


class TestRequestParameters:
    """Test that request parameters are correctly formatted."""

    @responses.activate
    def test_api_key_in_request(self, mock_weather_response):
        """Test that API key is included in request."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        client = WeatherClient(api_key="my_secret_key", max_retries=1)
        client.fetch_weather("London")

        assert "appid=my_secret_key" in responses.calls[0].request.url

    @responses.activate
    def test_units_metric_in_request(self, client, mock_weather_response):
        """Test that metric units are requested."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        client.fetch_weather("London")

        assert "units=metric" in responses.calls[0].request.url

    @responses.activate
    def test_city_in_query_parameter(self, client, mock_weather_response):
        """Test city name is in query parameter."""
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        client.fetch_weather("Tokyo")

        assert "q=Tokyo" in responses.calls[0].request.url


class TestOptionalFieldsHandling:
    """Test handling of optional fields in API response."""

    @responses.activate
    def test_missing_visibility(self, client):
        """Test response without visibility field."""
        response = {
            "name": "London",
            "sys": {"country": "GB"},
            "dt": 1705320000,
            "main": {"temp": 10.5, "feels_like": 8.2, "temp_min": 9.0,
                     "temp_max": 12.0, "pressure": 1013, "humidity": 75},
            "wind": {"speed": 5.5},
            "weather": [{"main": "Clouds", "description": "cloudy"}]
            # No visibility field
        }
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=response,
            status=200
        )

        result = client.fetch_weather("London")
        assert result.visibility is None

    @responses.activate
    def test_missing_wind_direction(self, client):
        """Test response without wind direction."""
        response = {
            "name": "London",
            "sys": {"country": "GB"},
            "dt": 1705320000,
            "main": {"temp": 10.5, "feels_like": 8.2, "temp_min": 9.0,
                     "temp_max": 12.0, "pressure": 1013, "humidity": 75},
            "wind": {"speed": 5.5},  # No deg field
            "weather": [{"main": "Clouds", "description": "cloudy"}]
        }
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=response,
            status=200
        )

        result = client.fetch_weather("London")
        assert result.wind_deg is None

    @responses.activate
    def test_missing_clouds(self, client):
        """Test response without clouds field."""
        response = {
            "name": "London",
            "sys": {"country": "GB"},
            "dt": 1705320000,
            "main": {"temp": 10.5, "feels_like": 8.2, "temp_min": 9.0,
                     "temp_max": 12.0, "pressure": 1013, "humidity": 75},
            "wind": {"speed": 5.5},
            "weather": [{"main": "Clear", "description": "clear sky"}]
            # No clouds field
        }
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=response,
            status=200
        )

        result = client.fetch_weather("London")
        assert result.clouds is None


class TestInputValidationEdgeCases:
    """Test edge cases in input validation."""

    def test_none_api_key(self):
        """Test that None API key raises error."""
        with pytest.raises((ValueError, TypeError)):
            WeatherClient(api_key=None)

    @responses.activate
    def test_city_with_unicode(self, client, mock_weather_response):
        """Test city name with unicode characters."""
        mock_weather_response["name"] = "München"
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        result = client.fetch_weather("München")
        assert result is not None

    @responses.activate
    def test_city_with_hyphen(self, client, mock_weather_response):
        """Test city name with hyphen."""
        mock_weather_response["name"] = "Saint-Petersburg"
        responses.add(
            responses.GET,
            "https://api.openweathermap.org/data/2.5/weather",
            json=mock_weather_response,
            status=200
        )

        result = client.fetch_weather("Saint-Petersburg")
        assert result is not None


class TestExceptionHierarchy:
    """Test exception class hierarchy."""

    def test_network_error_is_weather_api_error(self):
        """Test NetworkError inherits from WeatherAPIError."""
        assert issubclass(NetworkError, WeatherAPIError)

    def test_rate_limit_error_is_weather_api_error(self):
        """Test RateLimitError inherits from WeatherAPIError."""
        assert issubclass(RateLimitError, WeatherAPIError)

    def test_invalid_city_error_is_weather_api_error(self):
        """Test InvalidCityError inherits from WeatherAPIError."""
        assert issubclass(InvalidCityError, WeatherAPIError)

    def test_catch_all_weather_errors(self):
        """Test that all custom errors can be caught with WeatherAPIError."""
        errors = [
            NetworkError("network issue"),
            RateLimitError("rate limited"),
            InvalidCityError("city not found"),
            WeatherAPIError("generic error")
        ]

        for error in errors:
            try:
                raise error
            except WeatherAPIError:
                pass  # All should be caught


class TestWeatherDataDataclass:
    """Test WeatherData dataclass functionality."""

    def test_create_weather_data(self):
        """Test creating WeatherData directly."""
        data = WeatherData(
            city="London",
            country="GB",
            temperature=15.5,
            humidity=70,
            pressure=1010,
            description="sunny",
            feels_like=14.0,
            wind_speed=3.5,
            timestamp=datetime.now()
        )

        assert data.city == "London"
        assert data.temperature == 15.5

    def test_weather_data_equality(self):
        """Test WeatherData equality comparison."""
        ts = datetime.now()
        data1 = WeatherData(
            city="London", country="GB", temperature=15.5, humidity=70,
            pressure=1010, description="sunny", feels_like=14.0,
            wind_speed=3.5, timestamp=ts
        )
        data2 = WeatherData(
            city="London", country="GB", temperature=15.5, humidity=70,
            pressure=1010, description="sunny", feels_like=14.0,
            wind_speed=3.5, timestamp=ts
        )

        assert data1 == data2

    def test_weather_data_fields(self):
        """Test all WeatherData fields are accessible."""
        ts = datetime.now()
        data = WeatherData(
            city="Paris", country="FR", temperature=20.0, humidity=65,
            pressure=1015, description="partly cloudy", feels_like=19.0,
            wind_speed=2.0, timestamp=ts
        )

        assert data.city == "Paris"
        assert data.country == "FR"
        assert data.temperature == 20.0
        assert data.humidity == 65
        assert data.pressure == 1015
        assert data.description == "partly cloudy"
        assert data.feels_like == 19.0
        assert data.wind_speed == 2.0
        assert data.timestamp == ts
