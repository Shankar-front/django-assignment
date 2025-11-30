import pandas as pd
import requests
import polyline

from django.http import JsonResponse
from math import radians, sin, cos, sqrt, atan2


FUEL_DATA = None

def home(request):
    return JsonResponse({"message": "API is running. Use /route/?start=City&end=City"})

def load_fuel_data():
    """Load the CSV with fuel prices."""
    global FUEL_DATA
    if FUEL_DATA is None:
        try:
            FUEL_DATA = pd.read_csv('routes/fuel_prices.csv')
            print("Fuel data loaded.")
        except Exception as e:
            print("Could not load CSV:", e)
            FUEL_DATA = pd.DataFrame()
    return FUEL_DATA


def geocode(location):
    """Convert 'New York, NY' to latitude/longitude using free Nominatim API."""
    url = f"https://nominatim.openstreetmap.org/search?q={location}&format=json&limit=1"
    response = requests.get(url, headers={"User-Agent": "django-app"})
    data = response.json()

    if not data:
        return None

    return float(data[0]['lat']), float(data[0]['lon'])


def haversine(lat1, lng1, lat2, lng2):
    """Calculate distance between two lat/lng points in miles."""
    R = 3959  # earth radius miles
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return R * 2 * atan2(sqrt(a), sqrt(1 - a))


def get_route(request):
    start = request.GET.get("start")
    end = request.GET.get("end")

    if not start or not end:
        return JsonResponse({"error": "Provide start and end locations"})

    # Geocode both locations
    start_coords = geocode(start)
    end_coords = geocode(end)

    if not start_coords or not end_coords:
        return JsonResponse({"error": "Could not geocode input locations"})

    start_lat, start_lng = start_coords
    end_lat, end_lng = end_coords

    # Load fuel CSV
    fuel_data = load_fuel_data()

    if fuel_data.empty:
        return JsonResponse({"error": "Fuel CSV is empty or missing."})

    # Build OSRM route request (lon,lat)
    osrm_url = f"http://router.project-osrm.org/route/v1/driving/{start_lng},{start_lat};{end_lng},{end_lat}?overview=full&geometries=polyline"

    route_res = requests.get(osrm_url).json()

    # Check if routing failed
    if "routes" not in route_res:
        return JsonResponse({"error": "OSRM did not return any routes", "osrm_response": route_res})

    route = route_res["routes"][0]
    poly = route["geometry"]
    points = polyline.decode(poly)  # list of lat/lng tuples

    # Fuel stop logic
    stops = []
    current_distance = 0
    total_cost = 0
    mpg = 10
    vehicle_range = 500  # miles

    # Pick CHEAPEST fuel station from entire CSV
    cheapest_station = fuel_data.loc[fuel_data["Retail Price"].idxmin()]

    cheapest_price = float(cheapest_station["Retail Price"])
    cheapest_location = f"{cheapest_station['City']}, {cheapest_station['State']}"
    cheapest_name = cheapest_station["Truckstop Name"]

    prev = points[0]

    for i, point in enumerate(points):
        dist = haversine(prev[0], prev[1], point[0], point[1])
        current_distance += dist

        # Stop for fuel every 500 miles or at the end
        if current_distance >= vehicle_range or i == len(points) - 1:

            stops.append({
                "location": cheapest_location,
                "station": cheapest_name,
                "price": cheapest_price
            })

            fuel_needed = current_distance / mpg
            total_cost += fuel_needed * cheapest_price

            current_distance = 0

        prev = point

    # Map URL (static)
    map_url = f"http://router.project-osrm.org/route/v1/driving/{start_lng},{start_lat};{end_lng},{end_lat}.png?overview=full"

    return JsonResponse({
        "start": start,
        "end": end,
        "map_url": map_url,
        "fuel_stops": stops,
        "total_fuel_cost": round(total_cost, 2)
    })
