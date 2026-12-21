import numpy as np
import networkx as nx
import joblib
import os
import random
from datetime import datetime

MODELS_DIR = os.path.dirname(os.path.abspath(__file__))

#  Load trained ML models
def load_models():
    models = {}
    try:
        models["safety_model"]   = joblib.load(os.path.join(MODELS_DIR, "safety_model.pkl"))
        models["safety_scaler"]  = joblib.load(os.path.join(MODELS_DIR, "safety_scaler.pkl"))
        models["traffic_model"]  = joblib.load(os.path.join(MODELS_DIR, "traffic_model.pkl"))
        models["traffic_scaler"] = joblib.load(os.path.join(MODELS_DIR, "traffic_scaler.pkl"))
        models["road_model"]     = joblib.load(os.path.join(MODELS_DIR, "road_model.pkl"))
        models["road_scaler"]    = joblib.load(os.path.join(MODELS_DIR, "road_scaler.pkl"))
        print("  [RouteScorer] All ML models loaded successfully.")
    except FileNotFoundError:
        print("  [RouteScorer] WARNING: Models not found. Run train_models.py first.")
    return models

MODELS = load_models()

#  Predict Safety Level  (0=unsafe, 1=moderate, 2=safe)

def predict_safety(hour, lighting, crime, pop_density, road_width, near_police):
    if "safety_model" not in MODELS:
        return random.randint(0, 2)
    features = np.array([[hour, lighting, crime, pop_density, road_width, near_police]])
    features_s = MODELS["safety_scaler"].transform(features)
    return int(MODELS["safety_model"].predict(features_s)[0])

#  Predict Traffic Congestion  (0–10)

def predict_traffic(hour, day_of_week, road_type, num_signals, distance_km, weather):
    if "traffic_model" not in MODELS:
        return round(random.uniform(1, 8), 2)
    features = np.array([[hour, day_of_week, road_type, num_signals, distance_km, weather]])
    features_s = MODELS["traffic_scaler"].transform(features)
    val = MODELS["traffic_model"].predict(features_s)[0]
    return round(float(np.clip(val, 0, 10)), 2)

#  Predict Road Condition  (0=poor, 1=fair, 2=good)

def predict_road(age, potholes, flood, last_repair, surface, gradient):
    if "road_model" not in MODELS:
        return random.randint(0, 2)
    features = np.array([[age, potholes, flood, last_repair, surface, gradient]])
    features_s = MODELS["road_scaler"].transform(features)
    return int(MODELS["road_model"].predict(features_s)[0])

#  Build a synthetic road graph for a route

def build_route_graph(route_segments):
    """
    Uses NetworkX (Graph Theory) to model route as a
    weighted directed graph. Each edge has:
      - distance, safety_weight, traffic_weight, road_weight
    """
    G = nx.DiGraph()
    for i, seg in enumerate(route_segments):
        src  = f"node_{i}"
        dst  = f"node_{i+1}"
        G.add_edge(src, dst,
                   distance=seg["distance"],
                   safety_w=seg["safety_weight"],
                   traffic_w=seg["traffic_weight"],
                   road_w=seg["road_weight"])
    return G


def composite_weight(G, u, v, data):
    """Custom weight for Dijkstra: balances all three ML scores."""
    return (
        data["distance"]  * 0.30 +
        data["traffic_w"] * 0.35 +
        data["safety_w"]  * 0.25 +
        data["road_w"]    * 0.10
    )

#  Generate 3 candidate routes with ML scoring

def generate_routes(origin_coords, dest_coords, gmaps_routes, num_routes=3):
    """
    Takes Google Maps routes, attaches ML predictions to each
    segment, scores them, and returns ranked results.

    gmaps_routes: list of dicts returned by Google Maps Directions API
    """
    now        = datetime.now()
    hour       = now.hour
    day_of_week = now.weekday()

    scored_routes = []

    for idx, route in enumerate(gmaps_routes[:num_routes]):
        legs     = route.get("legs", [{}])
        leg      = legs[0]
        distance = leg.get("distance", {}).get("value", 5000) / 1000   # km
        duration = leg.get("duration", {}).get("value", 1200) / 60     # min

        # ── Simulate segment-level ML features ──────────────
        segments = []
        num_segs = max(3, int(distance))
        seg_dist = distance / num_segs

        for s in range(num_segs):
            lighting    = np.random.uniform(3, 10) if hour in range(6, 20) else np.random.uniform(0, 5)
            crime       = np.random.uniform(0, 7)
            pop_den     = np.random.uniform(2, 9)
            road_w_feat = np.random.uniform(3, 10)
            near_pol    = np.random.randint(0, 2)
            road_type   = np.random.randint(0, 3)
            num_signals = np.random.randint(1, 10)
            weather     = np.random.uniform(5, 10)
            road_age    = np.random.uniform(0, 20)
            potholes    = np.random.uniform(0, 6)
            flood       = np.random.randint(0, 2)
            last_repair = np.random.uniform(6, 48)
            surface     = np.random.randint(0, 3)
            gradient    = np.random.uniform(0, 10)

            safety_pred  = predict_safety(hour, lighting, crime, pop_den, road_w_feat, near_pol)
            traffic_pred = predict_traffic(hour, day_of_week, road_type, num_signals, seg_dist, weather)
            road_pred    = predict_road(road_age, potholes, flood, last_repair, surface, gradient)

            # Convert labels to weights (higher weight = worse)
            safety_w  = {2: 1.0, 1: 3.0, 0: 6.0}[safety_pred]
            traffic_w = traffic_pred                      # already 0–10
            road_w    = {2: 1.0, 1: 3.0, 0: 5.0}[road_pred]

            segments.append({
                "distance":       seg_dist,
                "safety_weight":  safety_w,
                "traffic_weight": traffic_w,
                "road_weight":    road_w,
                "safety_label":   ["Unsafe", "Moderate", "Safe"][safety_pred],
                "traffic_label":  round(traffic_pred, 1),
                "road_label":     ["Poor", "Fair", "Good"][road_pred],
            })

        # ── Graph-based optimal path ─────────────────────────
        G     = build_route_graph(segments)
        nodes = list(G.nodes)
        path  = nx.dijkstra_path(G, nodes[0], nodes[-1], weight=composite_weight)

        # ── Aggregate segment scores ─────────────────────────
        avg_safety  = np.mean([s["safety_weight"]  for s in segments])
        avg_traffic = np.mean([s["traffic_weight"] for s in segments])
        avg_road    = np.mean([s["road_weight"]    for s in segments])

        # Final route score: 0–100 (higher = better)
        raw_score = (
            (7  - avg_safety)  / 5  * 40 +
            (10 - avg_traffic) / 10 * 35 +
            (5  - avg_road)    / 4  * 25
        )
        final_score = round(float(np.clip(raw_score, 0, 100)), 1)

        # ── Readable labels ──────────────────────────────────
        dominant_safety  = max(segments, key=lambda s: s["safety_weight"])["safety_label"]
        dominant_road    = max(segments, key=lambda s: s["road_weight"])["road_label"]
        traffic_status   = "Heavy" if avg_traffic > 6 else "Moderate" if avg_traffic > 3 else "Light"

        # Route overview polyline from Google
        overview_poly = route.get("overview_polyline", {}).get("points", "")

        scored_routes.append({
            "route_id":       idx + 1,
            "label":          ["Fastest", "Safest", "Balanced"][idx % 3],
            "distance_km":    round(distance, 2),
            "duration_min":   round(duration, 1),
            "safety_score":   round((1 - (avg_safety - 1) / 5) * 100, 1),
            "traffic_score":  round((1 - avg_traffic / 10) * 100, 1),
            "road_score":     round((1 - (avg_road - 1) / 4) * 100, 1),
            "overall_score":  final_score,
            "safety_label":   dominant_safety,
            "road_label":     dominant_road,
            "traffic_label":  traffic_status,
            "segments":       segments,
            "overview_poly":  overview_poly,
            "graph_nodes":    len(path),
        })

    # Sort: highest score first
    scored_routes.sort(key=lambda r: r["overall_score"], reverse=True)
    for rank, r in enumerate(scored_routes):
        r["rank"] = rank + 1

    return scored_routes