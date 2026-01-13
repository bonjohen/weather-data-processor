"""Tests for data validation schemas."""

import pytest
from datetime import datetime
from pydantic import ValidationError

from app.validators import WeatherDataSchema, CityQuerySchema, DateRangeSchema


class TestWeatherDataSchema:
    """Test WeatherDataSchema validation."""

    @pytest.fixture
    def valid_weather_data(self):
        """Valid weather data fixture."""
        return {
            "city": "London",
            "country": "GB",
            "timestamp": datetime.now(),
            "temperature": 15.5,
            "feels_like": 14.0,
            "temp_min": 13.0,
            "temp_max": 17.0,
            "pressure": 1013,
            "humidity": 65,
            "wind_speed": 5.5,
            "wind_deg": 180,
            "weather_main": "Clouds",
            "weather_description": "scattered clouds",
            "visibility": 10000,
            "clouds": 40,
            "api_response_time": datetime.now()
        }

    def test_valid_data(self, valid_weather_data):
        """Test validation with valid data."""
        schema = WeatherDataSchema(**valid_weather_data)
        assert schema.city == "London"
        assert schema.temperature == 15.5

    def test_temperature_rounding(self, valid_weather_data):
        """Test temperature values are rounded to 2 decimal places."""
        valid_weather_data["temperature"] = 15.5678
        schema = WeatherDataSchema(**valid_weather_data)
        assert schema.temperature == 15.57

    def test_invalid_temperature_too_high(self, valid_weather_data):
        """Test rejection of unrealistic high temperature."""
        valid_weather_data["temperature"] = 100.0
        with pytest.raises(ValidationError) as exc_info:
            WeatherDataSchema(**valid_weather_data)
        assert "temperature" in str(exc_info.value)

    def test_invalid_temperature_too_low(self, valid_weather_data):
        """Test rejection of unrealistic low temperature."""
        valid_weather_data["temperature"] = -150.0
        with pytest.raises(ValidationError) as exc_info:
            WeatherDataSchema(**valid_weather_data)
        assert "temperature" in str(exc_info.value)

    def test_invalid_humidity(self, valid_weather_data):
        """Test rejection of invalid humidity."""
        valid_weather_data["humidity"] = 150
        with pytest.raises(ValidationError) as exc_info:
            WeatherDataSchema(**valid_weather_data)
        assert "humidity" in str(exc_info.value)

    def test_invalid_pressure(self, valid_weather_data):
        """Test rejection of invalid pressure."""
        valid_weather_data["pressure"] = 500
        with pytest.raises(ValidationError) as exc_info:
            WeatherDataSchema(**valid_weather_data)
        assert "pressure" in str(exc_info.value)

    def test_optional_fields(self, valid_weather_data):
        """Test that optional fields can be None."""
        valid_weather_data["wind_deg"] = None
        valid_weather_data["visibility"] = None
        valid_weather_data["clouds"] = None

        schema = WeatherDataSchema(**valid_weather_data)
        assert schema.wind_deg is None
        assert schema.visibility is None
        assert schema.clouds is None

    def test_missing_required_field(self, valid_weather_data):
        """Test that missing required fields raise error."""
        del valid_weather_data["temperature"]
        with pytest.raises(ValidationError):
            WeatherDataSchema(**valid_weather_data)


class TestCityQuerySchema:
    """Test CityQuerySchema validation."""

    def test_valid_city(self):
        """Test validation with valid city."""
        schema = CityQuerySchema(city="London")
        assert schema.city == "London"

    def test_city_with_country(self):
        """Test validation with city and country code."""
        schema = CityQuerySchema(city="London", country_code="gb")
        assert schema.city == "London"
        assert schema.country_code == "GB"  # Should be uppercase

    def test_city_sanitization(self):
        """Test that city names are sanitized."""
        schema = CityQuerySchema(city="New York")
        assert schema.city == "New York"

    def test_city_with_special_chars(self):
        """Test sanitization removes special characters."""
        schema = CityQuerySchema(city="London<script>alert('xss')</script>")
        assert "<script>" not in schema.city
        assert "London" in schema.city

    def test_empty_city(self):
        """Test rejection of empty city."""
        with pytest.raises(ValidationError):
            CityQuerySchema(city="")

    def test_city_too_long(self):
        """Test rejection of city name exceeding max length."""
        with pytest.raises(ValidationError):
            CityQuerySchema(city="A" * 101)

    def test_invalid_country_code(self):
        """Test rejection of invalid country code length."""
        with pytest.raises(ValidationError):
            CityQuerySchema(city="London", country_code="GBR")


class TestDateRangeSchema:
    """Test DateRangeSchema validation."""

    def test_valid_date_range(self):
        """Test validation with valid date range."""
        start = datetime(2024, 1, 1)
        end = datetime(2024, 1, 31)
        schema = DateRangeSchema(start_date=start, end_date=end)
        assert schema.start_date == start
        assert schema.end_date == end

    def test_no_dates(self):
        """Test validation with no dates specified."""
        schema = DateRangeSchema()
        assert schema.start_date is None
        assert schema.end_date is None

    def test_only_start_date(self):
        """Test validation with only start date."""
        start = datetime(2024, 1, 1)
        schema = DateRangeSchema(start_date=start)
        assert schema.start_date == start
        assert schema.end_date is None

    def test_invalid_date_range(self):
        """Test rejection of end date before start date."""
        start = datetime(2024, 1, 31)
        end = datetime(2024, 1, 1)
        with pytest.raises(ValidationError) as exc_info:
            DateRangeSchema(start_date=start, end_date=end)
        assert "end_date must be after start_date" in str(exc_info.value)
