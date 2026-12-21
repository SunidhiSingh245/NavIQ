# NavIQ
A Flask last-mile navigation prototype that compares routes using traffic, road condition, and safety scores. The scoring models were trained on synthetic data. Treat the scores as demo estimates.

## Run locally
Use Python 3.12 in a virtual environment. Install dependencies with `python -m pip install -r requirements.txt`, then start `python app.py` and open http://127.0.0.1:5000/.

Optional Google Maps features use a key supplied through `GOOGLE_MAPS_API_KEY`. Copy `.env.example` to `.env` to set local values. The page sends the Maps key to the browser, so use a key restricted to your development origin and needed APIs. The checked-in model files can be recreated with `python models/train_models.py`.
