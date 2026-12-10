"""
CoolCity AI — FastAPI entrypoint.
Run locally with: uvicorn app.main:app --reload
"""
import os
import joblib
import pickle
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles


def load_model_file(filepath: str):
    """Load a serialized object using joblib with pickle fallback."""
    try:
        return joblib.load(filepath)
    except Exception:
        with open(filepath, "rb") as f:
            return pickle.load(f)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the Random Forest model and Scaler at startup
    model_path = os.path.join(os.path.dirname(__file__), "ml", "rf_model_anom.pkl")
    scaler_path = os.path.join(os.path.dirname(__file__), "ml", "feature_scaler_anom.pkl")
    
    if os.path.exists(model_path):
        app.state.rf_model = load_model_file(model_path)
    else:
        app.state.rf_model = None
        print(f"Warning: Model not found at {model_path}")

    if os.path.exists(scaler_path):
        app.state.feature_scaler = load_model_file(scaler_path)
    else:
        app.state.feature_scaler = None
        print(f"Warning: Scaler not found at {scaler_path}")
    
    yield
    
    # Cleanup on shutdown
    app.state.rf_model = None
    app.state.feature_scaler = None


app = FastAPI(title="CoolCity AI", version="0.1.0", lifespan=lifespan)

# Allow the local React dev server to call this API during development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {"status": "CoolCity AI backend is running"}


# Route modules get included here as they're built, e.g.:
from app.routes import heatmap, simulate, report
app.include_router(heatmap.router)
app.include_router(simulate.router)
app.include_router(report.router)

from app.routes import optimize
app.include_router(optimize.router)

# Mount standalone demo frontend (served at same-origin /demo)
app.mount("/demo", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="static")
