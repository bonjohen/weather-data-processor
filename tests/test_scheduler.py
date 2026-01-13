"""Tests for the weather scheduler."""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime

from app.scheduler import WeatherScheduler
from app.models import Database, WeatherRecord
from app.validators import WeatherDataSchema
from app.weather_client import WeatherAPIError


@pytest.fixture
def test_db(tmp_path):
    """Create a temporary test database."""
    db_path = tmp_path / "test_weather.db"
    db = Database(str(db_path))
    db.create_tables()
    return db


@pytest.fixture
def mock_client():
    """Create a mock weather client."""
    return Mock()


@pytest.fixture
def mock_weather_data():
    """Create mock weather data."""
    return WeatherDataSchema(
        city="London",
        country="GB",
        timestamp=datetime.utcnow(),
        temperature=10.5,
        feels_like=8.2,
        temp_min=9.0,
        temp_max=12.0,
        pressure=1013,
        humidity=75,
        wind_speed=5.5,
        wind_deg=180,
        weather_main="Clouds",
        weather_description="scattered clouds",
        visibility=10000,
        clouds=40,
        api_response_time=datetime.utcnow()
    )


@pytest.fixture
def scheduler(mock_client, test_db):
    """Create a scheduler instance."""
    return WeatherScheduler(
        client=mock_client,
        database=test_db,
        cities=["London", "Paris,FR"]
    )


class TestWeatherSchedulerInit:
    """Test WeatherScheduler initialization."""

    def test_init(self, mock_client, test_db):
        """Test scheduler initialization."""
        cities = ["London", "Paris"]
        scheduler = WeatherScheduler(mock_client, test_db, cities)

        assert scheduler.client == mock_client
        assert scheduler.database == test_db
        assert scheduler.cities == cities
        assert not scheduler.is_running

    def test_init_with_country_codes(self, mock_client, test_db):
        """Test scheduler handles city,country format."""
        cities = ["London,GB", "Paris,FR"]
        scheduler = WeatherScheduler(mock_client, test_db, cities)
        assert scheduler.cities == cities


class TestWeatherSchedulerFetch:
    """Test fetch functionality."""

    def test_fetch_and_store_success(self, scheduler, mock_weather_data, test_db):
        """Test successful fetch and store."""
        scheduler.client.fetch_weather.return_value = mock_weather_data

        scheduler._fetch_and_store("London")

        scheduler.client.fetch_weather.assert_called_once_with("London", None)

        # Verify data was stored
        session = test_db.get_session()
        try:
            records = session.query(WeatherRecord).all()
            assert len(records) == 1
            assert records[0].city == "London"
            assert records[0].temperature == 10.5
        finally:
            session.close()

    def test_fetch_and_store_with_country(self, scheduler, mock_weather_data):
        """Test fetch with country code."""
        scheduler.client.fetch_weather.return_value = mock_weather_data

        scheduler._fetch_and_store("Paris", "FR")

        scheduler.client.fetch_weather.assert_called_once_with("Paris", "FR")

    def test_fetch_and_store_api_error(self, scheduler, test_db):
        """Test handling of API errors."""
        scheduler.client.fetch_weather.side_effect = WeatherAPIError("API Error")

        # Should not raise, just log error
        scheduler._fetch_and_store("London")

        # Verify no data was stored
        session = test_db.get_session()
        try:
            records = session.query(WeatherRecord).all()
            assert len(records) == 0
        finally:
            session.close()

    def test_fetch_all_cities(self, scheduler, mock_weather_data):
        """Test fetching all configured cities."""
        scheduler.client.fetch_weather.return_value = mock_weather_data

        scheduler._fetch_all_cities()

        assert scheduler.client.fetch_weather.call_count == 2
        scheduler.client.fetch_weather.assert_any_call("London", None)
        scheduler.client.fetch_weather.assert_any_call("Paris", "FR")


class TestWeatherSchedulerControl:
    """Test scheduler start/stop functionality."""

    def test_start_scheduler(self, scheduler, mock_weather_data):
        """Test starting the scheduler."""
        scheduler.client.fetch_weather.return_value = mock_weather_data

        with patch.object(scheduler.scheduler, 'start'):
            scheduler.start(interval_hours=1)

            assert scheduler.is_running
            scheduler.scheduler.start.assert_called_once()

    def test_start_already_running(self, scheduler, mock_weather_data):
        """Test starting an already running scheduler."""
        scheduler.client.fetch_weather.return_value = mock_weather_data
        scheduler._is_running = True

        # Should not start again
        with patch.object(scheduler.scheduler, 'start') as mock_start:
            scheduler.start()
            mock_start.assert_not_called()

    def test_stop_scheduler(self, scheduler):
        """Test stopping the scheduler."""
        scheduler._is_running = True

        with patch.object(scheduler.scheduler, 'shutdown'):
            scheduler.stop()

            assert not scheduler.is_running
            scheduler.scheduler.shutdown.assert_called_once_with(wait=False)

    def test_stop_not_running(self, scheduler):
        """Test stopping a non-running scheduler."""
        scheduler._is_running = False

        with patch.object(scheduler.scheduler, 'shutdown') as mock_shutdown:
            scheduler.stop()
            mock_shutdown.assert_not_called()

    def test_fetch_now(self, scheduler, mock_weather_data):
        """Test manual fetch trigger."""
        scheduler.client.fetch_weather.return_value = mock_weather_data

        scheduler.fetch_now()

        assert scheduler.client.fetch_weather.call_count == 2

    def test_is_running_property(self, scheduler):
        """Test is_running property."""
        assert not scheduler.is_running

        scheduler._is_running = True
        assert scheduler.is_running
