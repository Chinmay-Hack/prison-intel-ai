"""Five fictional telephone stations. DEMO DATA: no real prison and no real line."""

NORTH, SOUTH = "Demo Facility North", "Demo Facility South"


def _station(number: int, prison: str, block: str, station: str, location: str) -> dict:
    return {
        "code": f"PHONE-{number:03d}", "name": f"{block} telephone {station}", "prison": prison,
        "block": block, "station_number": station, "location": location,
        "description": "Fictional demonstration station with a simulated audio feed.",
        "is_active": True, "feed_connected": True, "monitoring_authorized": True,
        "authorization_reference": "DEMO-AUTHORIZATION", "is_demo": True,
    }


# The locations are those of the seeded demo recordings, which are linked by them.
TELEPHONES = (
    _station(1, NORTH, "Block A", "A-01", "Call booth 2"),
    _station(2, NORTH, "Block A", "A-02", "Infirmary desk"),
    _station(3, NORTH, "Block B", "B-01", "Block B common area"),
    _station(4, SOUTH, "Block B", "B-02", "Workshop"),
    _station(5, SOUTH, "Block C", "C-01", "Call booth 1"),
)
