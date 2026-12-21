import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, GradientBoostingRegressor
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, mean_squared_error, classification_report
import joblib
import os

#  CONSTANTS
MODELS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR   = os.path.join(os.path.dirname(MODELS_DIR), "data")
RANDOM_STATE = 42
np.random.seed(RANDOM_STATE)

#  1. SAFETY CLASSIFICATION MODEL
def generate_safety_data(n=3000):
    """
    Synthetic dataset for safety prediction.
    Features: hour_of_day, lighting_score, crime_index,
              population_density, road_width, near_police_station
    Label:    safety_level (0=unsafe, 1=moderate, 2=safe)
    """
    hour             = np.random.randint(0, 24, n)
    lighting         = np.random.uniform(0, 10, n)
    crime_index      = np.random.uniform(0, 10, n)
    pop_density      = np.random.uniform(0, 10, n)
    road_width       = np.random.uniform(1, 10, n)
    near_police      = np.random.randint(0, 2, n)

    # Rule-based labeling to simulate real data
    safety_score = (
        (10 - crime_index) * 0.35 +
        lighting           * 0.25 +
        pop_density        * 0.15 +
        road_width         * 0.10 +
        near_police        * 10 * 0.10 +
        # Night penalty
        np.where((hour >= 22) | (hour <= 5), -2, 1) * 0.05
    )

    labels = np.where(safety_score >= 7, 2,
             np.where(safety_score >= 4, 1, 0))

    df = pd.DataFrame({
        "hour_of_day":       hour,
        "lighting_score":    lighting,
        "crime_index":       crime_index,
        "population_density":pop_density,
        "road_width":        road_width,
        "near_police":       near_police,
        "safety_level":      labels
    })
    return df

def train_safety_model():
    print("\n[1/3] Training Safety Classification Model...")
    df = generate_safety_data()
    df.to_csv(os.path.join(DATA_DIR, "safety_data.csv"), index=False)

    X = df.drop("safety_level", axis=1)
    y = df["safety_level"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE
    )

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    model = RandomForestClassifier(
        n_estimators=150,
        max_depth=10,
        random_state=RANDOM_STATE,
        class_weight="balanced"
    )
    model.fit(X_train_s, y_train)

    y_pred = model.predict(X_test_s)
    acc = accuracy_score(y_test, y_pred)
    print(f"   ✓ Accuracy: {acc:.4f} ({acc*100:.2f}%)")
    print(f"   ✓ Report:\n{classification_report(y_test, y_pred, target_names=['Unsafe','Moderate','Safe'])}")

    joblib.dump(model,  os.path.join(MODELS_DIR, "safety_model.pkl"))
    joblib.dump(scaler, os.path.join(MODELS_DIR, "safety_scaler.pkl"))
    print("   ✓ Saved: safety_model.pkl, safety_scaler.pkl")
    return acc

#  2. TRAFFIC REGRESSION MODEL
def generate_traffic_data(n=3000):
    """
    Features: hour_of_day, day_of_week, road_type,
              num_signals, distance_km, weather_score
    Label:    congestion_score (0–10)
    """
    hour        = np.random.randint(0, 24, n)
    day         = np.random.randint(0, 7, n)          # 0=Mon … 6=Sun
    road_type   = np.random.randint(0, 3, n)          # 0=lane, 1=road, 2=highway
    num_signals = np.random.randint(0, 20, n)
    distance    = np.random.uniform(0.5, 15, n)
    weather     = np.random.uniform(0, 10, n)         # 0=bad … 10=clear

    # Rush-hour peaks: 8–10 AM and 5–8 PM on weekdays
    peak_factor = np.where(
        (day < 5) & (((hour >= 8) & (hour <= 10)) | ((hour >= 17) & (hour <= 20))),
        4.0, 0.5
    )
    congestion = (
        peak_factor +
        num_signals * 0.2 +
        (10 - weather) * 0.3 +
        (3 - road_type) * 0.5 +
        np.random.normal(0, 0.5, n)
    ).clip(0, 10)

    df = pd.DataFrame({
        "hour_of_day":  hour,
        "day_of_week":  day,
        "road_type":    road_type,
        "num_signals":  num_signals,
        "distance_km":  distance,
        "weather_score":weather,
        "congestion":   congestion
    })
    return df

def train_traffic_model():
    print("\n[2/3] Training Traffic Regression Model...")
    df = generate_traffic_data()
    df.to_csv(os.path.join(DATA_DIR, "traffic_data.csv"), index=False)

    X = df.drop("congestion", axis=1)
    y = df["congestion"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE
    )

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    model = GradientBoostingRegressor(
        n_estimators=150,
        learning_rate=0.1,
        max_depth=5,
        random_state=RANDOM_STATE
    )
    model.fit(X_train_s, y_train)

    y_pred = model.predict(X_test_s)
    rmse = np.sqrt(mean_squared_error(y_test, y_pred))
    print(f"   ✓ RMSE: {rmse:.4f}")
    print(f"   ✓ R²  : {model.score(X_test_s, y_test):.4f}")

    joblib.dump(model,  os.path.join(MODELS_DIR, "traffic_model.pkl"))
    joblib.dump(scaler, os.path.join(MODELS_DIR, "traffic_scaler.pkl"))
    print("   ✓ Saved: traffic_model.pkl, traffic_scaler.pkl")
    return rmse

#  3. ROAD CONDITION MODEL

def generate_road_data(n=3000):
    """
    Features: road_age_years, pothole_density, flood_prone,
              last_repair_months, surface_type, gradient
    Label:    road_condition (0=poor, 1=fair, 2=good)
    """
    age          = np.random.uniform(0, 30, n)
    potholes     = np.random.uniform(0, 10, n)
    flood        = np.random.randint(0, 2, n)
    last_repair  = np.random.uniform(0, 60, n)     # months
    surface      = np.random.randint(0, 3, n)      # 0=dirt, 1=asphalt, 2=concrete
    gradient     = np.random.uniform(0, 15, n)     # degrees

    condition_score = (
        (30 - age)       / 30  * 3 +
        (10 - potholes)  / 10  * 3 +
        (1 - flood)             * 1 +
        (60 - last_repair)/ 60  * 1.5 +
        surface                * 0.5 +
        (15 - gradient)  / 15  * 1
    )

    labels = np.where(condition_score >= 7, 2,
             np.where(condition_score >= 4, 1, 0))

    df = pd.DataFrame({
        "road_age_years":    age,
        "pothole_density":   potholes,
        "flood_prone":       flood,
        "last_repair_months":last_repair,
        "surface_type":      surface,
        "gradient":          gradient,
        "road_condition":    labels
    })
    return df


def train_road_model():
    print("\n[3/3] Training Road Condition Classification Model...")
    df = generate_road_data()
    df.to_csv(os.path.join(DATA_DIR, "road_data.csv"), index=False)

    X = df.drop("road_condition", axis=1)
    y = df["road_condition"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE
    )

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s  = scaler.transform(X_test)

    model = RandomForestClassifier(
        n_estimators=150,
        max_depth=10,
        random_state=RANDOM_STATE,
        class_weight="balanced"
    )
    model.fit(X_train_s, y_train)

    y_pred = model.predict(X_test_s)
    acc = accuracy_score(y_test, y_pred)
    print(f"   ✓ Accuracy: {acc:.4f} ({acc*100:.2f}%)")
    print(f"   ✓ Report:\n{classification_report(y_test, y_pred, target_names=['Poor','Fair','Good'])}")

    joblib.dump(model,  os.path.join(MODELS_DIR, "road_model.pkl"))
    joblib.dump(scaler, os.path.join(MODELS_DIR, "road_scaler.pkl"))
    print("   ✓ Saved: road_model.pkl, road_scaler.pkl")
    return acc

#  ENTRY POINT
if __name__ == "__main__":
    os.makedirs(DATA_DIR, exist_ok=True)
    print("=" * 55)
    print("  Intelligent Last-Mile Navigation — Model Trainer")
    print("=" * 55)

    s_acc  = train_safety_model()
    t_rmse = train_traffic_model()
    r_acc  = train_road_model()

    print("\n" + "=" * 55)
    print("  TRAINING COMPLETE — Summary")
    print("=" * 55)
    print(f"  Safety  Classification  Accuracy : {s_acc*100:.2f}%")
    print(f"  Traffic Regression      RMSE     : {t_rmse:.4f}")
    print(f"  Road    Classification  Accuracy : {r_acc*100:.2f}%")
    print("=" * 55)
    print("\n  All models saved in /models/")
    print("  Run  python app.py  to start the web server.\n")