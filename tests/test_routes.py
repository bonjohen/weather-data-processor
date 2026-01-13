"""Tests for Flask routes."""

import pytest
from datetime import datetime, timedelta
from flask import Flask

from app.models import Database, WeatherRecord
from app.routes import weather_bp, init_routes


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database."""
    db_path = tmp_path / "test_weather.db"
    db = Database(str(db_path))
    db.create_tables()
    return db


@pytest.fixture
def app(test_db):
    """Create Flask test application."""
    app = Flask(__name__, template_folder="../templates")
    app.config["TESTING"] = True
    app.register_blueprint(weather_bp)
    init_routes(test_db)
    return app


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


@pytest.fixture
def sample_record():
    """Sample weather record data."""
    return {
        "city": "London",
        "country": "GB",
        "timestamp": datetime.utcnow(),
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
        "api_response_time": datetime.utcnow()
    }


def add_weather_records(db, records_data):
    """Helper to add multiple records to database."""
    session = db.get_session()
    try:
        for data in records_data:
            record = WeatherRecord(**data)
            session.add(record)
        session.commit()
    finally:
        session.close()


class TestIndexRoute:
    """Test index route."""

    def test_index_returns_html(self, client):
        """Test that index returns HTML page."""
        response = client.get("/")
        assert response.status_code == 200
        assert b"Weather Data Dashboard" in response.data


class TestCitiesRoute:
    """Test cities API route."""

    def test_get_cities_empty(self, client):
        """Test getting cities when none exist."""
        response = client.get("/api/cities")
        assert response.status_code == 200
        assert response.json == []

    def test_get_cities_with_data(self, client, test_db, sample_record):
        """Test getting cities with existing data."""
        add_weather_records(test_db, [sample_record])

        response = client.get("/api/cities")
        assert response.status_code == 200

        cities = response.json
        assert len(cities) == 1
        assert cities[0]["city"] == "London"
        assert cities[0]["country"] == "GB"
        assert cities[0]["record_count"] == 1

    def test_get_cities_multiple(self, client, test_db, sample_record):
        """Test getting multiple cities."""
        records = [
            sample_record.copy(),
            {**sample_record.copy(), "city": "Paris", "country": "FR"}
        ]
        add_weather_records(test_db, records)

        response = client.get("/api/cities")
        assert response.status_code == 200
        assert len(response.json) == 2


class TestWeatherHistoryRoute:
    """Test weather history API route."""

    def test_get_history_empty(self, client):
        """Test getting history for city with no data."""
        response = client.get("/api/weather/London")
        assert response.status_code == 200
        assert response.json == []

    def test_get_history_with_data(self, client, test_db, sample_record):
        """Test getting weather history."""
        add_weather_records(test_db, [sample_record])

        response = client.get("/api/weather/London")
        assert response.status_code == 200

        data = response.json
        assert len(data) == 1
        assert data[0]["city"] == "London"
        assert data[0]["temperature"] == 10.5

    def test_get_history_case_insensitive(self, client, test_db, sample_record):
        """Test that city search is case insensitive."""
        add_weather_records(test_db, [sample_record])

        response = client.get("/api/weather/london")
        assert response.status_code == 200
        assert len(response.json) == 1

    def test_get_history_with_date_range(self, client, test_db, sample_record):
        """Test getting history with date filters."""
        now = datetime.utcnow()
        records = [
            {**sample_record.copy(), "timestamp": now - timedelta(days=5)},
            {**sample_record.copy(), "timestamp": now - timedelta(days=2)},
            {**sample_record.copy(), "timestamp": now}
        ]
        add_weather_records(test_db, records)

        start = (now - timedelta(days=3)).isoformat()
        response = client.get(f"/api/weather/London?start={start}")
        assert response.status_code == 200
        assert len(response.json) == 2

    def test_get_history_invalid_date(self, client):
        """Test handling of invalid date format."""
        response = client.get("/api/weather/London?start=invalid-date")
        assert response.status_code == 400
        assert "Invalid date format" in response.json["error"]


class TestLatestWeatherRoute:
    """Test latest weather API route."""

    def test_get_latest_not_found(self, client):
        """Test getting latest when no data exists."""
        response = client.get("/api/weather/London/latest")
        assert response.status_code == 404
        assert "No data found" in response.json["error"]

    def test_get_latest_success(self, client, test_db, sample_record):
        """Test getting latest weather successfully."""
        add_weather_records(test_db, [sample_record])

        response = client.get("/api/weather/London/latest")
        assert response.status_code == 200
        assert response.json["city"] == "London"
        assert response.json["temperature"] == 10.5


class TestWeatherStatsRoute:
    """Test weather statistics API route."""

    def test_get_stats_not_found(self, client):
        """Test getting stats when no data exists."""
        response = client.get("/api/weather/London/stats")
        assert response.status_code == 404

    def test_get_stats_success(self, client, test_db, sample_record):
        """Test getting weather statistics."""
        now = datetime.utcnow()
        records = [
            {**sample_record.copy(), "timestamp": now, "temperature": 10.0},
            {**sample_record.copy(), "timestamp": now - timedelta(hours=1), "temperature": 12.0},
            {**sample_record.copy(), "timestamp": now - timedelta(hours=2), "temperature": 8.0}
        ]
        add_weather_records(test_db, records)

        response = client.get("/api/weather/London/stats")
        assert response.status_code == 200

        stats = response.json
        assert stats["city"] == "London"
        assert stats["record_count"] == 3
        assert stats["temperature"]["average"] == 10.0
        assert stats["temperature"]["min"] == 8.0
        assert stats["temperature"]["max"] == 12.0

    def test_get_stats_custom_days(self, client, test_db, sample_record):
        """Test getting stats with custom day range."""
        add_weather_records(test_db, [sample_record])

        response = client.get("/api/weather/London/stats?days=30")
        assert response.status_code == 200
        assert response.json["period_days"] == 30

    def test_get_stats_invalid_days(self, client):
        """Test handling of invalid days parameter."""
        response = client.get("/api/weather/London/stats?days=500")
        assert response.status_code == 400
        assert "between 1 and 365" in response.json["error"]


class TestHealthRoute:
    """Test health check route."""

    def test_health_check(self, client):
        """Test health check endpoint."""
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json["status"] == "healthy"
        assert response.json["database"] == "connected"
