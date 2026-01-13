"""SQLite database models for weather data storage."""

from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, Float, String, DateTime, Index
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


class WeatherRecord(Base):
    """Model for storing weather data records."""

    __tablename__ = "weather_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    city = Column(String(100), nullable=False, index=True)
    country = Column(String(10), nullable=False)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Temperature data (stored in Celsius)
    temperature = Column(Float, nullable=False)
    feels_like = Column(Float, nullable=False)
    temp_min = Column(Float, nullable=False)
    temp_max = Column(Float, nullable=False)

    # Atmospheric data
    pressure = Column(Integer, nullable=False)  # hPa
    humidity = Column(Integer, nullable=False)  # percentage

    # Wind data
    wind_speed = Column(Float, nullable=False)  # m/s
    wind_deg = Column(Integer, nullable=True)   # degrees

    # Weather condition
    weather_main = Column(String(50), nullable=False)
    weather_description = Column(String(200), nullable=False)

    # Visibility and clouds
    visibility = Column(Integer, nullable=True)  # meters
    clouds = Column(Integer, nullable=True)      # percentage

    # API response metadata
    api_response_time = Column(DateTime, nullable=False)

    __table_args__ = (
        Index("idx_city_timestamp", "city", "timestamp"),
    )

    def __repr__(self):
        return f"<WeatherRecord(city={self.city}, timestamp={self.timestamp}, temp={self.temperature})>"

    def to_dict(self):
        """Convert record to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "city": self.city,
            "country": self.country,
            "timestamp": self.timestamp.isoformat(),
            "temperature": self.temperature,
            "feels_like": self.feels_like,
            "temp_min": self.temp_min,
            "temp_max": self.temp_max,
            "pressure": self.pressure,
            "humidity": self.humidity,
            "wind_speed": self.wind_speed,
            "wind_deg": self.wind_deg,
            "weather_main": self.weather_main,
            "weather_description": self.weather_description,
            "visibility": self.visibility,
            "clouds": self.clouds,
        }


class Database:
    """Database connection manager."""

    def __init__(self, db_path: str = "weather_data.db"):
        self.engine = create_engine(f"sqlite:///{db_path}", echo=False)
        self.Session = sessionmaker(bind=self.engine)

    def create_tables(self):
        """Create all database tables."""
        Base.metadata.create_all(self.engine)

    def get_session(self):
        """Get a new database session."""
        return self.Session()
