from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from geopy.distance import geodesic
from geopy.geocoders import Nominatim
import os, requests, random, math, hashlib
import secrets
from models.route_scorer import generate_routes

load_dotenv()

app = Flask(__name__)
CORS(app)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or secrets.token_urlsafe(50)

GMAPS_KEY  = os.getenv("GOOGLE_MAPS_API_KEY", "")
# user_agent updated to be unique to avoid Nominatim blocks
geolocator = Nominatim(user_agent="naviq_jiit_project_v2", timeout=10)

# ── Average speeds (km/h) by congestion level ─────────
def est_speed(congestion_score):
    """Convert ML congestion score (0-10) to avg speed km/h"""
    if congestion_score >= 8:   return 10   # very heavy
    if congestion_score >= 6:   return 18   # heavy
    if congestion_score >= 4:   return 28   # moderate
    if congestion_score >= 2:   return 38   # light
    return 48                               # free flow

def calc_duration(distance_km, congestion):
    """Return realistic duration in minutes"""
    speed = est_speed(congestion)
    signal_delay = distance_km * 1.5
    base_time = (distance_km / speed) * 60
    return round(base_time + signal_delay, 1)

# ── Geocoding Logic ───────────────────────────────────
def geocode_address(address):
    # Try Google first if key is valid
    if GMAPS_KEY and not GMAPS_KEY.startswith("AIzaSyA"): # Basic check for default placeholder
        try:
            url = "https://maps.googleapis.com/maps/api/geocode/json"
            resp = requests.get(url, params={"address": address, "key": GMAPS_KEY}, timeout=8)
            data = resp.json()
            if data["status"] == "OK":
                loc = data["results"][0]["geometry"]["location"]
                return {"lat": loc["lat"], "lng": loc["lng"], 
                        "formatted": data["results"][0]["formatted_address"]}
        except Exception as e:
            print(f" [Google Geocode Error] {e}")

    # Fallback to Nominatim
    try:
        loc = geolocator.geocode(address)
        if loc:
            return {"lat": loc.latitude, "lng": loc.longitude, "formatted": loc.address}
    except Exception as e:
        print(f" [Nominatim Error] {e}")
    
    return None

# ── FIX: Dynamic Distance Calculation ────────────────
def calc_real_distance(origin_c, dest_c, route_index=0):
    """
    Calculates distance based on specific coordinates.
    Uses a hash-based seed to ensure different locations 
    produce different route 'personalities'.
    """
    try:
        o_lat, o_lng = origin_c["lat"], origin_c["lng"]
        d_lat, d_lng = dest_c["lat"], dest_c["lng"]
        
        straight_km = geodesic((o_lat, o_lng), (d_lat, d_lng)).kilometers
        
        # Create a unique seed for THIS specific trip and route index
        # This prevents every location from returning the same 'random' factor
        seed_str = f"{o_lat}{o_lng}{d_lat}{d_lng}{route_index}"
        seed_int = int(hashlib.md5(seed_str.encode()).hexdigest(), 16)
        random.seed(seed_int)
        
        # Road factor (different for every unique O-D pair)
        # Typically city roads are 1.2x to 1.6x the straight line
        factor = 1.25 + (random.random() * 0.4) 
        
        return round(straight_km * factor, 2)
    except:
        return round(random.uniform(5, 15), 2)

# ── ROUTES endpoint ────────────────────────────────────
@app.route("/api/routes", methods=["POST"])
def get_routes():
    data = request.get_json()
    origin = data.get("origin", "").strip()
    destination = data.get("destination", "").strip()
    origin_c = data.get("origin_coords", {})
    dest_c = data.get("dest_coords", {})

    if not origin or not destination:
        return jsonify({"error": "Origin and destination required"}), 400

    # 1. Ensure we have coordinates
    if not origin_c.get("lat"):
        origin_c = geocode_address(origin)
    if not dest_c.get("lat"):
        dest_c = geocode_address(destination)

    if not origin_c or not dest_c:
        return jsonify({"error": "Could not locate addresses. Please be more specific (e.g., 'JIIT Noida')."}), 404

    # 2. Check for Google Directions
    gmaps_routes = []
    has_gmaps = bool(GMAPS_KEY and not GMAPS_KEY.startswith("YOUR_"))

    if has_gmaps:
        try:
            url = "https://maps.googleapis.com/maps/api/directions/json"
            resp = requests.get(url, params={
                "origin": f"{origin_c['lat']},{origin_c['lng']}", 
                "destination": f"{dest_c['lat']},{dest_c['lng']}",
                "alternatives": "true", "key": GMAPS_KEY
            }, timeout=10)
            gmaps_routes = resp.json().get("routes", [])
        except:
            pass

    # 3. Fallback to Simulated Routes if no Google Directions
    if not gmaps_routes:
        for i in range(3):
            dist_km = calc_real_distance(origin_c, dest_c, i)
            # Create unique congestion for this route based on seed
            seed_str = f"cong{origin_c['lat']}{i}"
            random.seed(int(hashlib.md5(seed_str.encode()).hexdigest(), 16))
            
            avg_cong = random.uniform(2, 8)
            dur_min = calc_duration(dist_km, avg_cong)
            
            gmaps_routes.append({
                "legs": [{
                    "distance": {"value": int(dist_km * 1000), "text": f"{dist_km} km"},
                    "duration": {"value": int(dur_min * 60), "text": f"{int(dur_min)} mins"},
                }],
                "overview_polyline": {"points": ""},
            })

    # 4. Score via ML (This calls your models/route_scorer.py)
    scored = generate_routes(origin_c, dest_c, gmaps_routes)

    # 5. Final Duration Refinement
    for route in scored:
        dist = route.get("distance_km", 5)
        # Convert traffic score (0-100) to congestion (0-10)
        cong = (100 - route.get("traffic_score", 50)) / 10
        route["duration_min"] = calc_duration(dist, cong)

    return jsonify({
        "routes": scored,
        "origin": origin,
        "destination": destination,
        "origin_coords": origin_c,
        "dest_coords": dest_c,
        "demo_mode": not has_gmaps
    })

@app.route("/")
def index():
    return render_template("index.html", api_key=GMAPS_KEY)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
