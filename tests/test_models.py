"""Tests for database models."""

import pytest
from datetime import datetime

from app.models import Database, WeatherRecord, Base


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database."""
    db_path = tmp_path / "test_weather.db"
    db = Database(str(db_path))
    db.create_tables()
    return db


@pytest.fixture
def sample_record():
    """Create a sample weather record."""
    return {
        "city": "London",
        "country": "GB",
        "timestamp": datetime(2024, 1, 15, 12, 0, 0),
        "temperature": 10.5,
        "feels_like": 8.2,
        "temp_min": 9.0,
        "temp_max": 12.0,
        "pressure": 1013,
        "humidity": 75,
        "wind_speed": 5.5,
        "wind_deg": 180,
        "weather_main": "Clouds",
        "weather_description": "scattered clouds",
        "visibility": 10000,
        "clouds": 40,
        "api_response_time": datetime(2024, 1, 15, 12, 0, 1)
    }


class TestDatabase:
    """Test Database class."""

    def test_create_database(self, tmp_path):
        """Test database creation."""
        db_path = tmp_path / "new_db.db"
        db = Database(str(db_path))
        db.create_tables()

        session = db.get_session()
        assert session is not None
        session.close()

    def test_get_session(self, test_db):
        """Test session creation."""
        session = test_db.get_session()
        assert session is not None
        session.close()


class TestWeatherRecord:
    """Test WeatherRecord model."""

    def test_create_record(self, test_db, sample_record):
        """Test creating a weather record."""
        session = test_db.get_session()
        try:
            record = WeatherRecord(**sample_record)
            session.add(record)
            session.commit()

            assert record.id is not None
            assert record.city == "London"
            assert record.temperature == 10.5
        finally:
            session.close()

    def test_query_records(self, test_db, sample_record):
        """Test querying weather records."""
        session = test_db.get_session()
        try:
            # Add multiple records
            record1 = WeatherRecord(**sample_record)
            sample_record["city"] = "Paris"
            record2 = WeatherRecord(**sample_record)

            session.add_all([record1, record2])
            session.commit()

            # Query all
            records = session.query(WeatherRecord).all()
            assert len(records) == 2

            # Query by city
            london_records = session.query(WeatherRecord).filter(
                WeatherRecord.city == "London"
            ).all()
            assert len(london_records) == 1
        finally:
            session.close()

    def test_to_dict(self, test_db, sample_record):
        """Test record serialization to dictionary."""
        session = test_db.get_session()
        try:
            record = WeatherRecord(**sample_record)
            session.add(record)
            session.commit()

            data = record.to_dict()

            assert data["city"] == "London"
            assert data["temperature"] == 10.5
            assert data["humidity"] == 75
            assert "timestamp" in data
            assert isinstance(data["timestamp"], str)  # ISO format
        finally:
            session.close()

    def test_record_repr(self, sample_record):
        """Test record string representation."""
        record = WeatherRecord(**sample_record)
        repr_str = repr(record)

        assert "London" in repr_str
        assert "10.5" in repr_str

    def test_optional_fields(self, test_db, sample_record):
        """Test that optional fields can be None."""
        session = test_db.get_session()
        try:
            sample_record["wind_deg"] = None
            sample_record["visibility"] = None
            sample_record["clouds"] = None

            record = WeatherRecord(**sample_record)
            session.add(record)
            session.commit()

            retrieved = session.query(WeatherRecord).first()
            assert retrieved.wind_deg is None
            assert retrieved.visibility is None
            assert retrieved.clouds is None
        finally:
            session.close()
