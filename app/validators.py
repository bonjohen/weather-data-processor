"""Data validation schemas using Pydantic."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class WeatherDataSchema(BaseModel):
    """Validation schema for weather data from OpenWeatherMap API."""

    city: str = Field(..., min_length=1, max_length=100)
    country: str = Field(..., min_length=2, max_length=10)
    timestamp: datetime

    temperature: float = Field(..., ge=-100, le=60)
    feels_like: float = Field(..., ge=-100, le=70)
    temp_min: float = Field(..., ge=-100, le=60)
    temp_max: float = Field(..., ge=-100, le=60)

    pressure: int = Field(..., ge=800, le=1200)
    humidity: int = Field(..., ge=0, le=100)

    wind_speed: float = Field(..., ge=0, le=200)
    wind_deg: Optional[int] = Field(None, ge=0, le=360)

    weather_main: str = Field(..., min_length=1, max_length=50)
    weather_description: str = Field(..., min_length=1, max_length=200)

    visibility: Optional[int] = Field(None, ge=0, le=50000)
    clouds: Optional[int] = Field(None, ge=0, le=100)

    api_response_time: datetime

    @field_validator("temperature", "feels_like", "temp_min", "temp_max")
    @classmethod
    def round_temperature(cls, v: float) -> float:
        """Round temperature to 2 decimal places."""
        return round(v, 2)

    @field_validator("wind_speed")
    @classmethod
    def round_wind_speed(cls, v: float) -> float:
        """Round wind speed to 2 decimal places."""
        return round(v, 2)


class CityQuerySchema(BaseModel):
    """Validation schema for city query parameters."""

    city: str = Field(..., min_length=1, max_length=100)
    country_code: Optional[str] = Field(None, min_length=2, max_length=2)

    @field_validator("city")
    @classmethod
    def sanitize_city(cls, v: str) -> str:
        """Sanitize city name - only allow alphanumeric, spaces, and hyphens."""
        sanitized = "".join(c for c in v if c.isalnum() or c in " -")
        if not sanitized:
            raise ValueError("City name must contain valid characters")
        return sanitized.strip()

    @field_validator("country_code")
    @classmethod
    def uppercase_country(cls, v: Optional[str]) -> Optional[str]:
        """Convert country code to uppercase."""
        return v.upper() if v else None


class DateRangeSchema(BaseModel):
    """Validation schema for date range queries."""

    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None

    @field_validator("end_date")
    @classmethod
    def end_after_start(cls, v: Optional[datetime], info) -> Optional[datetime]:
        """Ensure end_date is after start_date if both are provided."""
        start = info.data.get("start_date")
        if v and start and v < start:
            raise ValueError("end_date must be after start_date")
        return v
