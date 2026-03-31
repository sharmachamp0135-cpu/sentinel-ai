"""
backend/main.py

Node 2 of the Sentinel AI pipeline: AI Brain (FastAPI Backend).

Exposes POST /api/v1/predict which:
  1. Receives a network flow JSON payload from the simulator.
  2. Scales the 13 behavioural features using the pre-trained StandardScaler.
  3. Classifies the flow using the pre-trained XGBClassifier.
  4. Computes a SHAP explanation and extracts the top-3 contributing features.
  5. Returns a structured JSON response conforming to ARCHITECTURE.md §4.1.

RULES compliance:
  - Models loaded ONCE at startup (not per-request) — ARCHITECTURE.md §6 / RULES.md §4.2.
  - Frontend (Streamlit) must NEVER import this module — RULES.md §3.2.
  - All errors are caught and returned as structured HTTP responses — RULES.md §4.1.
"""

import logging
import sys
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

import joblib
import numpy as np
import shap
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from xgboost import XGBClassifier
from sklearn.preprocessing import LabelEncoder, StandardScaler


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("sentinel_ai")


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODELS_DIR: Path = Path(__file__).parent.parent / "models"
MODEL_PATH: Path = MODELS_DIR / "xgboost_model.pkl"
SCALER_PATH: Path = MODELS_DIR / "scaler.pkl"
ENCODER_PATH: Path = MODELS_DIR / "label_encoder.pkl"

# The NORMAL class label — used to determine is_threat flag.
NORMAL_CLASS: str = "Normal"

# Maximum number of processed flows to retain in memory for dashboard access.
MAX_LOG_SIZE: int = 1000

# Feature names in the EXACT order the StandardScaler was fitted on.
# This must align with FEATURE_COLUMNS in train_model.py.
# Each string matches the key used in the API "features" dict (ARCHITECTURE.md §4).
FEATURE_ORDER: List[str] = [
    "flow_duration",
    "total_fwd_packets",
    "total_bwd_packets",
    "total_length_fwd_packets",
    "total_length_bwd_packets",
    "fwd_packet_length_max",
    "fwd_packet_length_min",
    "fwd_packet_length_mean",
    "bwd_packet_length_max",
    "bwd_packet_length_min",
    "bwd_packet_length_mean",
    "flow_bytes_per_sec",
    "flow_packets_per_sec",
]

# ---------------------------------------------------------------------------
# Application State (module-level — populated at startup, read per-request)
# ---------------------------------------------------------------------------

# Holds the three loaded artefacts after startup.
MODEL_REGISTRY: Dict[str, Any] = {}

# Rolling in-memory log of processed flows (ARCHITECTURE.md §5).
threat_log: Deque[Dict] = deque(maxlen=MAX_LOG_SIZE)


# ---------------------------------------------------------------------------
# Pydantic Schemas — Step 2.5 (match ARCHITECTURE.md §4.1 exactly)
# ---------------------------------------------------------------------------


class NetworkFeatures(BaseModel):
    """
    The 13 behavioural feature inputs for the ML model.
    Field names are the snake_case keys defined in the API contract.
    Integer-typed fields (packet counts) accept both int and float.
    """

    flow_duration: float = Field(..., description="Duration of the network flow in microseconds.")
    total_fwd_packets: float = Field(..., description="Total forward packets in the flow.")
    total_bwd_packets: float = Field(..., description="Total backward packets in the flow.")
    total_length_fwd_packets: float = Field(..., description="Total bytes of forward packets.")
    total_length_bwd_packets: float = Field(..., description="Total bytes of backward packets.")
    fwd_packet_length_max: float = Field(..., description="Max length of a forward packet.")
    fwd_packet_length_min: float = Field(..., description="Min length of a forward packet.")
    fwd_packet_length_mean: float = Field(..., description="Mean length of forward packets.")
    bwd_packet_length_max: float = Field(..., description="Max length of a backward packet.")
    bwd_packet_length_min: float = Field(..., description="Min length of a backward packet.")
    bwd_packet_length_mean: float = Field(..., description="Mean length of backward packets.")
    flow_bytes_per_sec: float = Field(..., description="Flow rate in bytes per second.")
    flow_packets_per_sec: float = Field(..., description="Flow rate in packets per second.")


class PredictRequest(BaseModel):
    """
    Full request payload for POST /api/v1/predict.
    Top-level fields match the System Variable Schema in ARCHITECTURE.md §3.
    """

    flow_id: str = Field(..., description="Unique UUID for this simulated network flow.")
    src_ip: str = Field(..., description="Source IP Address (simulated).")
    dest_ip: str = Field(..., description="Destination IP Address (simulated).")
    src_port: int = Field(..., description="Source port number.")
    dest_port: int = Field(..., description="Destination port number.")
    protocol: str = Field(..., description="Network protocol (e.g., TCP, UDP).")
    features: NetworkFeatures = Field(..., description="The 13 behavioural ML feature inputs.")


class ThreatAnalysis(BaseModel):
    """
    The nested analysis block returned inside the prediction response.
    """

    prediction_class: str = Field(
        ...,
        description="Model output class. Enum: Normal | DoS | Port Scan | Brute Force | Botnet.",
    )
    confidence_score: float = Field(
        ..., ge=0.0, le=1.0, description="Prediction probability for the winning class."
    )
    is_threat: bool = Field(
        ..., description="True when prediction_class is not 'Normal'."
    )
    top_shap_features: Dict[str, float] = Field(
        ..., description="Top-3 features by absolute SHAP value and their contribution scores."
    )


class PredictResponse(BaseModel):
    """
    Full response payload for POST /api/v1/predict.
    Matches the Response Payload contract in ARCHITECTURE.md §4.1.
    """

    flow_id: str
    status: str
    analysis: ThreatAnalysis
    timestamp: str = Field(..., description="UTC timestamp of when the prediction was made.")


# ---------------------------------------------------------------------------
# Startup / Shutdown — Step 2.4 (load models once into MODULE_REGISTRY)
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan handler.

    Loads the three model artefacts from disk into MODULE_REGISTRY at startup.
    Fails loudly with a critical log and sys.exit if any artefact is missing
    (RULES.md §4.2 — Graceful Degradation: no silent startup failures).
    """
    logger.info("=== Sentinel AI Backend — Startup ===")

    for path, key in [
        (MODEL_PATH, "model"),
        (SCALER_PATH, "scaler"),
        (ENCODER_PATH, "label_encoder"),
    ]:
        if not path.exists():
            logger.critical(
                "STARTUP FAILED: Required artefact '%s' not found. "
                "Run backend/train_model.py first.",
                path,
            )
            sys.exit(1)

        MODEL_REGISTRY[key] = joblib.load(path)
        logger.info("Loaded artefact: %s → MODEL_REGISTRY['%s']", path.name, key)

    # Pre-build the SHAP TreeExplainer once at startup (expensive operation).
    # Re-creating it per-request would add significant per-call latency.
    MODEL_REGISTRY["shap_explainer"] = shap.TreeExplainer(MODEL_REGISTRY["model"])
    logger.info("SHAP TreeExplainer initialised.")
    logger.info("=== Startup complete. Server is ready. ===")

    yield  # Server is running.

    logger.info("=== Sentinel AI Backend — Shutdown ===")
    MODEL_REGISTRY.clear()


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Sentinel AI — NIDS Backend",
    description=(
        "AI-powered Network Intrusion Detection System backend. "
        "Classifies network flows and provides SHAP-based explainability."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Helper functions (SRP: one responsibility each)
# ---------------------------------------------------------------------------


def extract_feature_array(features: NetworkFeatures) -> np.ndarray:
    """
    Convert a NetworkFeatures Pydantic model into a 2D numpy array.

    The features are arranged in FEATURE_ORDER to guarantee column alignment
    with the StandardScaler that was fitted during offline training.

    Args:
        features: Validated Pydantic model from the request body.

    Returns:
        A numpy array of shape (1, 13) ready for scaler.transform().
    """
    feature_dict: Dict[str, float] = features.model_dump()
    # Build the row in the exact column order the scaler expects.
    row: List[float] = [feature_dict[key] for key in FEATURE_ORDER]
    return np.array([row], dtype=np.float64)


def run_prediction(
    X_raw: np.ndarray,
    scaler: StandardScaler,
    model: XGBClassifier,
    label_encoder: LabelEncoder,
) -> Tuple[str, float, int]:
    """
    Scale the raw feature array and run it through the XGBoost classifier.

    Args:
        X_raw:         Shape (1, 13) raw feature array from the request.
        scaler:        Fitted StandardScaler from the training pipeline.
        model:         Fitted XGBClassifier from the training pipeline.
        label_encoder: Fitted LabelEncoder for int→string class translation.

    Returns:
        A tuple of (prediction_class_string, confidence_score, class_index).

    Raises:
        RuntimeError: If the model output cannot be decoded.
    """
    X_scaled: np.ndarray = scaler.transform(X_raw)

    # predict_proba returns shape (1, n_classes) for multi:softprob.
    probabilities: np.ndarray = model.predict_proba(X_scaled)[0]
    predicted_class_idx: int = int(np.argmax(probabilities))
    confidence_score: float = float(probabilities[predicted_class_idx])

    prediction_class: str = label_encoder.inverse_transform([predicted_class_idx])[0]

    return prediction_class, confidence_score, predicted_class_idx


def compute_shap_top3(
    explainer: shap.TreeExplainer,
    X_scaled: np.ndarray,
    predicted_class_idx: int,
) -> Dict[str, float]:
    """
    Calculate SHAP values for the incoming flow and extract the top-3
    features by absolute contribution for the predicted class.

    Multi-class SHAP handling:
        - Newer SHAP (≥0.40): shap_values is ndarray of shape (1, n_features, n_classes).
        - Older SHAP: shap_values is a list of n_class arrays each of shape (1, n_features).
    Both cases are handled explicitly to avoid silent dimension errors.

    Args:
        explainer:          Pre-built shap.TreeExplainer.
        X_scaled:           Shape (1, 13) scaled feature array.
        predicted_class_idx: Integer index of the winning class.

    Returns:
        Dict of {feature_name: shap_value} for the top-3 features.
    """
    # check_additivity=False prevents slow verification pass on every request.
    raw_shap = explainer.shap_values(X_scaled, check_additivity=False)

    # Normalise multi-class SHAP output to a 1D array for the predicted class.
    if isinstance(raw_shap, np.ndarray) and raw_shap.ndim == 3:
        # Modern SHAP: shape (n_samples, n_features, n_classes)
        class_shap: np.ndarray = raw_shap[0, :, predicted_class_idx]
    elif isinstance(raw_shap, list):
        # Legacy SHAP: list of (n_samples, n_features) arrays indexed by class
        class_shap = raw_shap[predicted_class_idx][0, :]
    else:
        # Fallback: binary or unexpected shape — treat as flat.
        class_shap = np.array(raw_shap).flatten()

    # Rank features by absolute SHAP contribution and take top 3.
    abs_shap: np.ndarray = np.abs(class_shap)
    top3_indices: np.ndarray = np.argsort(abs_shap)[::-1][:3]

    top_shap_features: Dict[str, float] = {
        FEATURE_ORDER[i]: round(float(class_shap[i]), 6)
        for i in top3_indices
    }
    return top_shap_features


# ---------------------------------------------------------------------------
# Routes — Steps 2.6 & 2.7
# ---------------------------------------------------------------------------


@app.post(
    "/api/v1/predict",
    response_model=PredictResponse,
    summary="Classify a network flow and return SHAP explainability.",
    tags=["Prediction"],
)
async def predict(request_body: PredictRequest) -> PredictResponse:
    """
    POST /api/v1/predict

    Receives a network flow payload, classifies it with the XGBoost model,
    and returns the prediction class, confidence score, threat flag, and
    top-3 SHAP feature contributions.

    Args:
        request_body: Validated PredictRequest payload.

    Returns:
        PredictResponse with the full analysis block.

    Raises:
        HTTPException 422: Pydantic validation failure (malformed payload).
        HTTPException 500: Unexpected error during inference or SHAP computation.
    """
    try:
        # --- Step 2.6: Get prediction ---
        X_raw: np.ndarray = extract_feature_array(request_body.features)

        scaler: StandardScaler = MODEL_REGISTRY["scaler"]
        model: XGBClassifier = MODEL_REGISTRY["model"]
        label_encoder: LabelEncoder = MODEL_REGISTRY["label_encoder"]
        explainer: shap.TreeExplainer = MODEL_REGISTRY["shap_explainer"]

        X_scaled: np.ndarray = scaler.transform(X_raw)

        prediction_class, confidence_score, predicted_class_idx = run_prediction(
            X_raw, scaler, model, label_encoder
        )
        is_threat: bool = prediction_class != NORMAL_CLASS

        # --- Step 2.7: Compute SHAP top-3 ---
        top_shap_features: Dict[str, float] = compute_shap_top3(
            explainer, X_scaled, predicted_class_idx
        )

        # --- Assemble response ---
        analysis = ThreatAnalysis(
            prediction_class=prediction_class,
            confidence_score=round(confidence_score, 6),
            is_threat=is_threat,
            top_shap_features=top_shap_features,
        )

        response = PredictResponse(
            flow_id=request_body.flow_id,
            status="success",
            analysis=analysis,
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

        # Append to rolling in-memory log for dashboard consumption.
        log_entry: Dict = response.model_dump()
        log_entry["src_ip"] = request_body.src_ip
        log_entry["dest_ip"] = request_body.dest_ip
        log_entry["protocol"] = request_body.protocol
        threat_log.append(log_entry)

        if is_threat:
            logger.warning(
                "THREAT DETECTED | flow_id=%s | class=%s | confidence=%.4f | src=%s",
                request_body.flow_id,
                prediction_class,
                confidence_score,
                request_body.src_ip,
            )

        return response

    except KeyError as exc:
        # A required model artefact is missing from MODEL_REGISTRY.
        logger.error("Model registry key error: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Server configuration error: missing model artefact '{exc}'.",
        )
    except Exception as exc:
        # Catch-all for unexpected inference or SHAP errors — never fail silently.
        logger.error("Prediction error for flow_id=%s: %s", request_body.flow_id, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Inference failed: {str(exc)}",
        )


@app.get(
    "/api/v1/logs",
    summary="Retrieve the rolling log of last 1,000 analysed flows.",
    tags=["Dashboard"],
)
async def get_logs() -> Dict:
    """
    GET /api/v1/logs

    Returns the rolling in-memory log of the last 1,000 processed flows.
    Used by the Streamlit dashboard to populate historical charts and threat feeds.

    Returns:
        JSON dict with 'count' and 'flows' list (newest last).
    """
    return {
        "count": len(threat_log),
        "flows": list(threat_log),
    }


@app.get("/health", summary="Health check endpoint.", tags=["Meta"])
async def health_check() -> Dict:
    """
    GET /health

    Lightweight liveness probe. Confirms the server is running and all
    three model artefacts are loaded in MODEL_REGISTRY.

    Returns:
        JSON dict with status and loaded artefact names.
    """
    loaded_keys: List[str] = list(MODEL_REGISTRY.keys())
    return {
        "status": "ok",
        "loaded_artefacts": loaded_keys,
        "flow_log_size": len(threat_log),
    }
