"""Flask routes for the weather data web interface."""

from datetime import datetime, timedelta
from typing import Optional

from flask import Blueprint, render_template, jsonify, request
from pydantic import ValidationError
from sqlalchemy import func, text

from app.models import Database, WeatherRecord
from app.validators import DateRangeSchema

weather_bp = Blueprint("weather", __name__)

# Database instance (initialized in app factory)
db: Optional[Database] = None


def init_routes(database: Database):
    """Initialize routes with database instance."""
    global db
    db = database


@weather_bp.route("/")
def index():
    """Render the main dashboard."""
    return render_template("index.html")


@weather_bp.route("/api/cities")
def get_cities():
    """Get list of all cities with recorded data."""
    session = db.get_session()
    try:
        cities = session.query(
            WeatherRecord.city,
            WeatherRecord.country,
            func.count(WeatherRecord.id).label("record_count"),
            func.max(WeatherRecord.timestamp).label("last_updated")
        ).group_by(
            WeatherRecord.city, WeatherRecord.country
        ).all()

        return jsonify([
            {
                "city": city,
                "country": country,
                "record_count": count,
                "last_updated": last.isoformat() if last else None
            }
            for city, country, count, last in cities
        ])
    finally:
        session.close()


@weather_bp.route("/api/weather/<city>")
def get_weather_history(city: str):
    """Get weather history for a specific city."""
    # Parse and validate date range parameters
    try:
        start_str = request.args.get("start")
        end_str = request.args.get("end")

        start_date = datetime.fromisoformat(start_str) if start_str else None
        end_date = datetime.fromisoformat(end_str) if end_str else None

        date_range = DateRangeSchema(start_date=start_date, end_date=end_date)
    except (ValueError, ValidationError) as e:
        return jsonify({"error": f"Invalid date format: {e}"}), 400

    session = db.get_session()
    try:
        query = session.query(WeatherRecord).filter(
            WeatherRecord.city.ilike(city)
        )

        if date_range.start_date:
            query = query.filter(WeatherRecord.timestamp >= date_range.start_date)
        if date_range.end_date:
            query = query.filter(WeatherRecord.timestamp <= date_range.end_date)

        records = query.order_by(WeatherRecord.timestamp.desc()).limit(1000).all()

        return jsonify([record.to_dict() for record in records])
    finally:
        session.close()


@weather_bp.route("/api/weather/<city>/latest")
def get_latest_weather(city: str):
    """Get the most recent weather record for a city."""
    session = db.get_session()
    try:
        record = session.query(WeatherRecord).filter(
            WeatherRecord.city.ilike(city)
        ).order_by(
            WeatherRecord.timestamp.desc()
        ).first()

        if not record:
            return jsonify({"error": "No data found for this city"}), 404

        return jsonify(record.to_dict())
    finally:
        session.close()


@weather_bp.route("/api/weather/<city>/stats")
def get_weather_stats(city: str):
    """Get statistical summary for a city's weather data."""
    # Default to last 7 days if no range specified
    days = request.args.get("days", 7, type=int)
    if days < 1 or days > 365:
        return jsonify({"error": "Days must be between 1 and 365"}), 400

    cutoff = datetime.utcnow() - timedelta(days=days)

    session = db.get_session()
    try:
        stats = session.query(
            func.count(WeatherRecord.id).label("count"),
            func.avg(WeatherRecord.temperature).label("avg_temp"),
            func.min(WeatherRecord.temperature).label("min_temp"),
            func.max(WeatherRecord.temperature).label("max_temp"),
            func.avg(WeatherRecord.humidity).label("avg_humidity"),
            func.avg(WeatherRecord.wind_speed).label("avg_wind"),
            func.avg(WeatherRecord.pressure).label("avg_pressure")
        ).filter(
            WeatherRecord.city.ilike(city),
            WeatherRecord.timestamp >= cutoff
        ).first()

        if not stats or stats.count == 0:
            return jsonify({"error": "No data found for this city"}), 404

        return jsonify({
            "city": city,
            "period_days": days,
            "record_count": stats.count,
            "temperature": {
                "average": round(stats.avg_temp, 2) if stats.avg_temp else None,
                "min": round(stats.min_temp, 2) if stats.min_temp else None,
                "max": round(stats.max_temp, 2) if stats.max_temp else None
            },
            "humidity_avg": round(stats.avg_humidity, 1) if stats.avg_humidity else None,
            "wind_speed_avg": round(stats.avg_wind, 2) if stats.avg_wind else None,
            "pressure_avg": round(stats.avg_pressure, 1) if stats.avg_pressure else None
        })
    finally:
        session.close()


@weather_bp.route("/api/health")
def health_check():
    """Health check endpoint."""
    session = db.get_session()
    try:
        # Test database connection
        session.execute(text("SELECT 1"))
        return jsonify({"status": "healthy", "database": "connected"})
    except Exception as e:
        return jsonify({"status": "unhealthy", "error": str(e)}), 500
    finally:
        session.close()
