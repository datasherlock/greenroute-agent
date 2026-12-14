"""Synthetic SQLite travel, eco-stay, activity, and booking repository.

All records are 100% synthetic toy data created for deterministic local testing,
evaluation, and public demonstration.
"""

import sqlite3
import threading
import uuid
from dataclasses import dataclass
from typing import Any

BASELINE_FLIGHT_CO2_PER_KM = 0.255  # kg CO2e / passenger-km (short-haul reference)
BASELINE_CAR_CO2_PER_KM = 0.171  # kg CO2e / passenger-km (petrol car reference)
OFFSET_USD_PER_TON = 24.0  # synthetic verified carbon offset rate ($/metric ton)


@dataclass(frozen=True)
class TransitOption:
    """Synthetic transit route record."""

    route_id: str
    origin: str
    destination: str
    mode: str
    operator: str
    duration_hours: float
    price_usd: float
    co2_kg: float
    distance_km: float
    departure_window: str


@dataclass(frozen=True)
class EcoStay:
    """Synthetic eco-certified accommodation record."""

    stay_id: str
    city: str
    name: str
    property_code: str
    nightly_usd: float
    co2_per_night_kg: float
    eco_rating: float
    transit_walk_mins: int
    amenities: tuple[str, ...]


@dataclass(frozen=True)
class LocalActivity:
    """Synthetic low-carbon local experience record."""

    activity_id: str
    city: str
    name: str
    category: str
    cost_usd: float
    co2_kg: float
    duration_hours: float
    accessibility_friendly: bool
    summary: str


SEED_TRANSIT: tuple[TransitOption, ...] = (
    # London <-> Amsterdam
    TransitOption(
        "TR-LON-AMS-01",
        "London",
        "Amsterdam",
        "rail",
        "EuroGreen Rail",
        3.9,
        135.0,
        6.2,
        540.0,
        "08:15-12:10",
    ),
    TransitOption(
        "TR-LON-AMS-02",
        "London",
        "Amsterdam",
        "ev_coach",
        "VoltLine Coach",
        9.5,
        68.0,
        14.5,
        540.0,
        "07:00-16:30",
    ),
    TransitOption(
        "TR-LON-AMS-03",
        "London",
        "Amsterdam",
        "flight",
        "SkyHop Air",
        1.2,
        185.0,
        142.0,
        540.0,
        "09:30-10:45",
    ),
    TransitOption(
        "TR-AMS-LON-01",
        "Amsterdam",
        "London",
        "rail",
        "EuroGreen Rail",
        4.0,
        140.0,
        6.2,
        540.0,
        "14:40-18:40",
    ),
    # London <-> Paris
    TransitOption(
        "TR-LON-PAR-01",
        "London",
        "Paris",
        "rail",
        "ChannelStar HighSpeed",
        2.3,
        120.0,
        4.8,
        460.0,
        "09:00-11:20",
    ),
    TransitOption(
        "TR-LON-PAR-02",
        "London",
        "Paris",
        "ev_coach",
        "VoltLine Coach",
        7.8,
        55.0,
        11.2,
        460.0,
        "08:00-15:50",
    ),
    TransitOption(
        "TR-LON-PAR-03",
        "London",
        "Paris",
        "flight",
        "AeroBudget",
        1.1,
        160.0,
        121.0,
        460.0,
        "10:15-11:20",
    ),
    # Seattle <-> Portland
    TransitOption(
        "TR-SEA-PDX-01",
        "Seattle",
        "Portland",
        "rail",
        "Cascadia Electric Rail",
        3.5,
        48.0,
        8.4,
        280.0,
        "08:30-12:00",
    ),
    TransitOption(
        "TR-SEA-PDX-02",
        "Seattle",
        "Portland",
        "ev_coach",
        "Evergreen Express",
        3.8,
        32.0,
        10.1,
        280.0,
        "09:15-13:00",
    ),
    TransitOption(
        "TR-SEA-PDX-03",
        "Seattle",
        "Portland",
        "flight",
        "PacificHop",
        0.9,
        145.0,
        92.0,
        280.0,
        "10:00-10:55",
    ),
    # Seattle <-> Vancouver
    TransitOption(
        "TR-SEA-YVR-01",
        "Seattle",
        "Vancouver",
        "rail",
        "Cascadia Electric Rail",
        4.1,
        56.0,
        7.6,
        230.0,
        "07:45-11:50",
    ),
    TransitOption(
        "TR-SEA-YVR-02",
        "Seattle",
        "Vancouver",
        "ev_coach",
        "Evergreen Express",
        4.0,
        38.0,
        9.4,
        230.0,
        "08:30-12:30",
    ),
    # San Francisco <-> Portland
    TransitOption(
        "TR-SFO-PDX-01",
        "San Francisco",
        "Portland",
        "rail",
        "CoastStarlight Sleeper",
        16.5,
        118.0,
        24.5,
        1020.0,
        "18:00-10:30+1",
    ),
    TransitOption(
        "TR-SFO-PDX-02",
        "San Francisco",
        "Portland",
        "ev_coach",
        "PacificVolt Coach",
        12.0,
        84.0,
        29.0,
        1020.0,
        "07:30-19:30",
    ),
    TransitOption(
        "TR-SFO-PDX-03",
        "San Francisco",
        "Portland",
        "flight",
        "WestJetter",
        1.8,
        175.0,
        215.0,
        1020.0,
        "09:00-10:50",
    ),
    # Tokyo <-> Kyoto
    TransitOption(
        "TR-TYO-KYO-01",
        "Tokyo",
        "Kyoto",
        "rail",
        "Hikari Green Express",
        2.2,
        95.0,
        4.1,
        450.0,
        "08:00-10:15",
    ),
    TransitOption(
        "TR-TYO-KYO-02",
        "Tokyo",
        "Kyoto",
        "ev_coach",
        "NipponVolt Coach",
        6.5,
        45.0,
        12.0,
        450.0,
        "07:30-14:00",
    ),
    TransitOption(
        "TR-TYO-KYO-03",
        "Tokyo",
        "Kyoto",
        "flight",
        "NipponAir",
        1.1,
        155.0,
        118.0,
        450.0,
        "09:45-10:50",
    ),
)

SEED_STAYS: tuple[EcoStay, ...] = (
    EcoStay(
        "ST-AMS-01",
        "Amsterdam",
        "Canal Solar Boutique Hotel",
        "ECO-AMS-101",
        165.0,
        4.2,
        4.8,
        3,
        ("solar_power", "bike_rental", "vegan_breakfast", "step_free_access"),
    ),
    EcoStay(
        "ST-AMS-02",
        "Amsterdam",
        "Jordaan Timber Eco-Hostel",
        "ECO-AMS-202",
        82.0,
        2.9,
        4.5,
        4,
        ("geothermal_heating", "bike_rental", "refill_station"),
    ),
    EcoStay(
        "ST-AMS-03",
        "Amsterdam",
        "Harbor Luxury Grand (Uncertified)",
        "STD-AMS-999",
        340.0,
        28.5,
        2.4,
        15,
        ("spa", "valet_parking"),
    ),
    EcoStay(
        "ST-PAR-01",
        "Paris",
        "Marais Green Canopy Hotel",
        "ECO-PAR-101",
        175.0,
        4.5,
        4.7,
        2,
        ("100pct_renewable", "vegan_breakfast", "step_free_access"),
    ),
    EcoStay(
        "ST-PAR-02",
        "Paris",
        "Seine Solar Lodge",
        "ECO-PAR-202",
        115.0,
        3.4,
        4.4,
        5,
        ("solar_power", "bike_storage", "zero_plastic"),
    ),
    EcoStay(
        "ST-PDX-01",
        "Portland",
        "Willamette Zero-Carbon Inn",
        "ECO-PDX-101",
        138.0,
        3.1,
        4.9,
        2,
        ("hydro_power", "bike_rental", "vegan_breakfast", "step_free_access"),
    ),
    EcoStay(
        "ST-PDX-02",
        "Portland",
        "Pearl District Eco-Pods",
        "ECO-PDX-202",
        79.0,
        2.3,
        4.6,
        3,
        ("hydro_power", "refill_station", "transit_pass"),
    ),
    EcoStay(
        "ST-YVR-01",
        "Vancouver",
        "False Creek Timber Lodge",
        "ECO-YVR-101",
        148.0,
        2.8,
        4.8,
        3,
        ("hydro_power", "bike_rental", "step_free_access"),
    ),
    EcoStay(
        "ST-KYO-01",
        "Kyoto",
        "Arashiyama Bamboo Ryokan",
        "ECO-KYO-101",
        160.0,
        3.5,
        4.9,
        4,
        ("solar_power", "vegetarian_kaiseki", "step_free_access"),
    ),
    EcoStay(
        "ST-KYO-02",
        "Kyoto",
        "Kamo River Green Guesthouse",
        "ECO-KYO-202",
        88.0,
        2.5,
        4.5,
        3,
        ("bike_rental", "zero_plastic", "refill_station"),
    ),
)

SEED_ACTIVITIES: tuple[LocalActivity, ...] = (
    LocalActivity(
        "AC-AMS-01",
        "Amsterdam",
        "Electric Canal Boat & Architecture Tour",
        "culture",
        32.0,
        0.8,
        2.0,
        True,
        "Zero-emission solar-charged boat tour through historic canals.",
    ),
    LocalActivity(
        "AC-AMS-02",
        "Amsterdam",
        "Guided Neighborhood Cycling & Windmill Trail",
        "cycling",
        28.0,
        0.2,
        3.5,
        False,
        "Small-group bike loop along Amsterdam Noord and rural polders.",
    ),
    LocalActivity(
        "AC-AMS-03",
        "Amsterdam",
        "Zero-Waste Plant-Forward Tasting Walk",
        "food",
        45.0,
        1.1,
        2.5,
        True,
        "Seasonal vegetarian tasting at 4 local cooperative kitchens.",
    ),
    LocalActivity(
        "AC-PAR-01",
        "Paris",
        "Seine Pedestrian Promenade & Museum Pass",
        "museums",
        38.0,
        0.5,
        4.0,
        True,
        "Walking cultural itinerary connecting Louvre gardens and Orsay.",
    ),
    LocalActivity(
        "AC-PAR-02",
        "Paris",
        "Urban Rooftop Farm & Bakery Workshop",
        "food",
        42.0,
        0.9,
        2.5,
        True,
        "Hands-on sourdough and urban agriculture tasting in Bastille.",
    ),
    LocalActivity(
        "AC-PDX-01",
        "Portland",
        "Forest Park Guided Ecology Hike",
        "nature",
        20.0,
        0.3,
        3.0,
        False,
        "Transit-accessible urban old-growth trail walk with a naturalist.",
    ),
    LocalActivity(
        "AC-PDX-02",
        "Portland",
        "Eastside Bikeway & Plant-Based Food Carts",
        "cycling",
        34.0,
        0.6,
        3.0,
        True,
        "Flat riverfront greenway ride stopping at local vegan carts.",
    ),
    LocalActivity(
        "AC-PDX-03",
        "Portland",
        "Willamette River Kayak Conservation Paddle",
        "nature",
        46.0,
        0.2,
        2.5,
        False,
        "Human-powered wildlife paddle supporting river restoration.",
    ),
    LocalActivity(
        "AC-YVR-01",
        "Vancouver",
        "Stanley Park Seawall Cycle & Indigenous Cedar Walk",
        "nature",
        36.0,
        0.3,
        3.5,
        True,
        "Scenic seawall bike route paired with cultural forest ecology tour.",
    ),
    LocalActivity(
        "AC-KYO-01",
        "Kyoto",
        "Philosopher's Path Walking & Tea Ceremony",
        "culture",
        35.0,
        0.4,
        3.0,
        True,
        "Quiet canal-side walk and organic Uji matcha tea tasting.",
    ),
    LocalActivity(
        "AC-KYO-02",
        "Kyoto",
        "Kamo River Sunrise Cycling & Temple Gardens",
        "cycling",
        30.0,
        0.2,
        3.0,
        False,
        "Low-impact bike tour connecting zen gardens before peak crowds.",
    ),
)


class TravelCatalogRepository:
    """Thread-safe synthetic SQLite catalog for GreenRoute tools."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self._db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema_and_seed()

    def _init_schema_and_seed(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS transit_routes (
                    route_id TEXT PRIMARY KEY,
                    origin TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    operator TEXT NOT NULL,
                    duration_hours REAL NOT NULL,
                    price_usd REAL NOT NULL,
                    co2_kg REAL NOT NULL,
                    distance_km REAL NOT NULL,
                    departure_window TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS eco_stays (
                    stay_id TEXT PRIMARY KEY,
                    city TEXT NOT NULL,
                    name TEXT NOT NULL,
                    property_code TEXT NOT NULL,
                    nightly_usd REAL NOT NULL,
                    co2_per_night_kg REAL NOT NULL,
                    eco_rating REAL NOT NULL,
                    transit_walk_mins INTEGER NOT NULL,
                    amenities TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS local_activities (
                    activity_id TEXT PRIMARY KEY,
                    city TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    cost_usd REAL NOT NULL,
                    co2_kg REAL NOT NULL,
                    duration_hours REAL NOT NULL,
                    accessibility_friendly INTEGER NOT NULL,
                    summary TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bookings (
                    booking_ref TEXT PRIMARY KEY,
                    itinerary_id TEXT NOT NULL,
                    traveler_name TEXT NOT NULL,
                    total_cost_usd REAL NOT NULL,
                    carbon_kg REAL NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            self._conn.executemany(
                """
                INSERT OR IGNORE INTO transit_routes
                (route_id, origin, destination, mode, operator, duration_hours, price_usd, co2_kg, distance_km, departure_window)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        t.route_id,
                        t.origin,
                        t.destination,
                        t.mode,
                        t.operator,
                        t.duration_hours,
                        t.price_usd,
                        t.co2_kg,
                        t.distance_km,
                        t.departure_window,
                    )
                    for t in SEED_TRANSIT
                ],
            )
            self._conn.executemany(
                """
                INSERT OR IGNORE INTO eco_stays
                (stay_id, city, name, property_code, nightly_usd, co2_per_night_kg, eco_rating, transit_walk_mins, amenities)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        s.stay_id,
                        s.city,
                        s.name,
                        s.property_code,
                        s.nightly_usd,
                        s.co2_per_night_kg,
                        s.eco_rating,
                        s.transit_walk_mins,
                        ",".join(s.amenities),
                    )
                    for s in SEED_STAYS
                ],
            )
            self._conn.executemany(
                """
                INSERT OR IGNORE INTO local_activities
                (activity_id, city, name, category, cost_usd, co2_kg, duration_hours, accessibility_friendly, summary)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        a.activity_id,
                        a.city,
                        a.name,
                        a.category,
                        a.cost_usd,
                        a.co2_kg,
                        a.duration_hours,
                        int(a.accessibility_friendly),
                        a.summary,
                    )
                    for a in SEED_ACTIVITIES
                ],
            )

    def list_supported_cities(self) -> list[str]:
        """Return sorted list of cities available in the synthetic catalog."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT DISTINCT city FROM (
                    SELECT origin AS city FROM transit_routes
                    UNION SELECT destination AS city FROM transit_routes
                    UNION SELECT city FROM eco_stays
                ) ORDER BY city ASC
                """
            ).fetchall()
            return [str(r["city"]) for r in rows]

    def search_transit(
        self,
        origin: str,
        destination: str,
        mode: str = "any",
        max_budget_usd: float = 5000.0,
    ) -> list[dict[str, Any]]:
        """Query transit routes sorted by lowest CO2 emissions first."""
        sql = """
            SELECT * FROM transit_routes
            WHERE LOWER(origin) = LOWER(?)
              AND LOWER(destination) = LOWER(?)
              AND price_usd <= ?
        """
        params: list[Any] = [origin.strip(), destination.strip(), max_budget_usd]
        if mode and mode.lower() != "any":
            sql += " AND LOWER(mode) = LOWER(?)"
            params.append(mode.strip())
        sql += " ORDER BY co2_kg ASC, price_usd ASC"

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def search_stays(
        self,
        city: str,
        max_nightly_usd: float = 1000.0,
        min_eco_rating: float = 4.0,
    ) -> list[dict[str, Any]]:
        """Query eco-stays sorted by highest eco rating and lowest carbon."""
        sql = """
            SELECT * FROM eco_stays
            WHERE LOWER(city) = LOWER(?)
              AND nightly_usd <= ?
              AND eco_rating >= ?
            ORDER BY eco_rating DESC, co2_per_night_kg ASC
        """
        with self._lock:
            rows = self._conn.execute(
                sql, [city.strip(), max_nightly_usd, min_eco_rating]
            ).fetchall()
            results: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["amenities"] = [a for a in str(item["amenities"]).split(",") if a]
                results.append(item)
            return results

    def search_activities(
        self,
        city: str,
        category: str = "any",
        max_cost_usd: float = 500.0,
        require_accessible: bool = False,
    ) -> list[dict[str, Any]]:
        """Query low-carbon local activities."""
        sql = """
            SELECT * FROM local_activities
            WHERE LOWER(city) = LOWER(?)
              AND cost_usd <= ?
        """
        params: list[Any] = [city.strip(), max_cost_usd]
        if category and category.lower() != "any":
            sql += " AND LOWER(category) = LOWER(?)"
            params.append(category.strip())
        if require_accessible:
            sql += " AND accessibility_friendly = 1"
        sql += " ORDER BY co2_kg ASC, cost_usd ASC"

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            results: list[dict[str, Any]] = []
            for r in rows:
                item = dict(r)
                item["accessibility_friendly"] = bool(item["accessibility_friendly"])
                results.append(item)
            return results

    def get_transit_by_ids(self, route_ids: list[str]) -> list[dict[str, Any]]:
        """Fetch specific transit options by ID."""
        if not route_ids:
            return []
        placeholders = ",".join("?" for _ in route_ids)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM transit_routes WHERE route_id IN ({placeholders})",  # nosec B608
                route_ids,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_stay_by_id(self, stay_id: str) -> dict[str, Any] | None:
        """Fetch a single stay by ID."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM eco_stays WHERE stay_id = ?",
                [stay_id.strip()],
            ).fetchone()
            if row is None:
                return None
            item = dict(row)
            item["amenities"] = [a for a in str(item["amenities"]).split(",") if a]
            return item

    def get_activities_by_ids(self, activity_ids: list[str]) -> list[dict[str, Any]]:
        """Fetch specific local activities by ID."""
        if not activity_ids:
            return []
        placeholders = ",".join("?" for _ in activity_ids)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM local_activities WHERE activity_id IN ({placeholders})",  # nosec B608
                activity_ids,
            ).fetchall()
            return [dict(r) for r in rows]

    def create_booking(
        self,
        itinerary_id: str,
        traveler_name: str,
        total_cost_usd: float,
        carbon_kg: float,
    ) -> dict[str, Any]:
        """Persist a synthetic booking confirmation record."""
        booking_ref = f"GR-{uuid.uuid4().hex[:8].upper()}"
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO bookings (booking_ref, itinerary_id, traveler_name, total_cost_usd, carbon_kg, status)
                VALUES (?, ?, ?, ?, ?, 'confirmed')
                """,
                [booking_ref, itinerary_id, traveler_name, total_cost_usd, carbon_kg],
            )
        return {
            "booking_ref": booking_ref,
            "itinerary_id": itinerary_id,
            "traveler_name": traveler_name,
            "total_cost_usd": round(total_cost_usd, 2),
            "carbon_kg": round(carbon_kg, 2),
            "status": "confirmed",
        }

    def close(self) -> None:
        """Close underlying SQLite connection."""
        with self._lock:
            self._conn.close()


_DEFAULT_REPO: TravelCatalogRepository | None = None
_REPO_LOCK = threading.Lock()


def get_catalog_repository(db_path: str | None = None) -> TravelCatalogRepository:
    """Return the shared synthetic catalog repository singleton."""
    global _DEFAULT_REPO
    with _REPO_LOCK:
        if _DEFAULT_REPO is None or (db_path is not None and db_path != _DEFAULT_REPO._db_path):
            _DEFAULT_REPO = TravelCatalogRepository(db_path or ":memory:")
        return _DEFAULT_REPO


def set_catalog_repository(repo: TravelCatalogRepository | None) -> None:
    """Override the singleton repository (used for isolated test fixtures)."""
    global _DEFAULT_REPO
    with _REPO_LOCK:
        _DEFAULT_REPO = repo
