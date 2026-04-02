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

import json
import logging
import sqlite3
import sys
import requests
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

# Phase 7: Automated Alerting Module
from backend.alerts import send_critical_alert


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

# Cache for GeoIP lookups to avoid rate limiting and redundant API calls.
GEO_IP_CACHE: Dict[str, Dict[str, str]] = {}

# Path to the IP blacklist file.
BLACKLIST_PATH: Path = Path(__file__).parent.parent / "data" / "blacklist.json"

# Phase 8: Database Path
DB_PATH: Path = Path(__file__).parent.parent / "data" / "sentinel.db"
FEEDBACK_CSV_PATH: Path = Path(__file__).parent.parent / "data" / "feedback_loop.csv"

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
    enable_webhook: bool = Field(False, description="Whether to send critical alerts via webhook.")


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
    origin_country: Optional[str] = Field(None, description="Country name of the source IP.")
    origin_flag: Optional[str] = Field(None, description="Emoji flag of the country.")


class PredictResponse(BaseModel):
    """
    Full response payload for POST /api/v1/predict.
    Matches the Response Payload contract in ARCHITECTURE.md §4.1.
    """

    flow_id: str
    status: str
    analysis: ThreatAnalysis
    timestamp: str = Field(..., description="UTC timestamp of when the prediction was made.")


class BlockIPRequest(BaseModel):
    """
    Request payload for POST /api/v1/block.
    """
    ip_address: str = Field(..., description="IPv4 address to add to the blacklist.")


class BlockIPResponse(BaseModel):
    """
    Response payload for POST /api/v1/block.
    """
    status: str
    message: str
    blacklisted_ip: str
    timestamp: str


class UnblockIPRequest(BaseModel):
    """
    Request payload for POST /api/v1/unblock.
    """
    ip_address: str = Field(..., description="IPv4 address to remove from the blacklist.")


# ---------------------------------------------------------------------------
# Startup / Shutdown — Step 2.4 (load models once into MODULE_REGISTRY)
# ---------------------------------------------------------------------------


def init_db():
    """Initializes the SQLite database for Phase 8."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Create tables for logs and blacklist
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS threat_logs (
            flow_id TEXT PRIMARY KEY,
            timestamp TEXT,
            src_ip TEXT,
            dest_ip TEXT,
            protocol TEXT,
            prediction_class TEXT,
            confidence_score REAL,
            is_threat INTEGER,
            top_shap_features TEXT,
            origin_country TEXT,
            origin_flag TEXT,
            status TEXT DEFAULT 'pending' -- pending, validated, false_positive
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS blacklist (
            ip_address TEXT PRIMARY KEY,
            added_at TEXT
        )
    """)
    conn.commit()
    conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan handler.

    Loads the three model artefacts from disk into MODULE_REGISTRY at startup.
    Fails loudly with a critical log and sys.exit if any artefact is missing
    (RULES.md §4.2 — Graceful Degradation: no silent startup failures).
    """
    logger.info("=== Sentinel AI Backend — Startup ===")
    
    # Ensure database is initialized
    init_db()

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


def get_geoip_data(ip: str) -> Tuple[str, str]:
    """
    Fetch GeoIP data from ip-api.com.
    Results are cached to GEO_IP_CACHE to prevent rate-limiting and overhead.
    """
    if ip.startswith("192.168.") or ip.startswith("10.") or ip.startswith("127."):
        return "Internal LAN", "🏠"

    if ip in GEO_IP_CACHE:
        return GEO_IP_CACHE[ip]["country"], GEO_IP_CACHE[ip]["flag"]

    try:
        # Note: ip-api.com returns json with 'country' and 'countryCode'
        response = requests.get(f"http://ip-api.com/json/{ip}", timeout=2)
        if response.status_code == 200:
            data = response.json()
            if data.get("status") == "success":
                country = data.get("country", "Unknown")
                code = data.get("countryCode", "")
                
                # Simple crude map for some common flags
                flag_map = {
                    "US": "🇺🇸", "IN": "🇮🇳", "GB": "🇬🇧", "CA": "🇨🇦", "DE": "🇩🇪",
                    "RU": "🇷🇺", "CN": "🇨🇳", "JP": "🇯🇵", "BR": "🇧🇷", "FR": "🇫🇷",
                }
                flag = flag_map.get(code, "🌍")
                
                GEO_IP_CACHE[ip] = {"country": country, "flag": flag}
                return country, flag
    except Exception as e:
        logger.error(f"GeoIP Lookup failed for {ip}: {e}")

    return "Unknown", "❓"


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

        # --- Phase 6: GeoIP Context ---
        country, flag = get_geoip_data(request_body.src_ip)

        # --- Assemble response ---
        analysis = ThreatAnalysis(
            prediction_class=prediction_class,
            confidence_score=round(confidence_score, 6),
            is_threat=is_threat,
            top_shap_features=top_shap_features,
            origin_country=country,
            origin_flag=flag,
        )

        response = PredictResponse(
            flow_id=request_body.flow_id,
            status="success",
            analysis=analysis,
            timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )

        # --- Phase 7: Automated Alerting Trigger ---
        if request_body.enable_webhook and is_threat and confidence_score > 0.95:
            # Preparing lightweight payload for the alerting module
            alert_payload = {
                "prediction_class": prediction_class,
                "origin_country": country,
                "origin_flag": flag,
                "confidence_score": confidence_score,
                "src_ip": request_body.src_ip
            }
            send_critical_alert(alert_payload)

        # Append to rolling in-memory log for dashboard consumption.
        log_entry: Dict = response.model_dump()
        log_entry["src_ip"] = request_body.src_ip
        log_entry["dest_ip"] = request_body.dest_ip
        log_entry["protocol"] = request_body.protocol
        threat_log.append(log_entry)

        # --- Phase 8: SQLite Persistence ---
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO threat_logs 
                (flow_id, timestamp, src_ip, dest_ip, protocol, prediction_class, confidence_score, is_threat, top_shap_features, origin_country, origin_flag)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                response.flow_id,
                response.timestamp,
                request_body.src_ip,
                request_body.dest_ip,
                request_body.protocol,
                prediction_class,
                confidence_score,
                1 if is_threat else 0,
                json.dumps(top_shap_features),
                country,
                flag
            ))
            conn.commit()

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


@app.post(
    "/api/v1/block",
    response_model=BlockIPResponse,
    summary="Add an IP address to the active defense blacklist.",
    tags=["Prevention"],
)
async def block_ip(request: BlockIPRequest) -> BlockIPResponse:
    """
    POST /api/v1/block

    Appends the specified IPv4 address to data/blacklist.json if not already present.
    Creates the directory and file if they do not exist.

    Args:
        request: BlockIPRequest containing the ip_address.

    Returns:
        BlockIPResponse confirming the blocking status.
    """
    ip = request.ip_address
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        # Load existing blacklist
        if BLACKLIST_PATH.exists():
            with open(BLACKLIST_PATH, "r") as f:
                blacklist = json.load(f)
        else:
            BLACKLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
            blacklist = []

        # SQLite update (Sync with existing json for backward compatibility during migration)
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR IGNORE INTO blacklist (ip_address, added_at) VALUES (?, ?)", (ip, timestamp))
            conn.commit()

        # Update and save
        if ip not in blacklist:
            blacklist.append(ip)
            with open(BLACKLIST_PATH, "w") as f:
                json.dump(blacklist, f, indent=4)
            
            logger.info("IP BLOCKED | active_defense=%s | timestamp=%s", ip, timestamp)
            return BlockIPResponse(
                status="success",
                message=f"IP {ip} has been successfully added to the active defense blacklist.",
                blacklisted_ip=ip,
                timestamp=timestamp,
            )
        else:
            return BlockIPResponse(
                status="success",
                message=f"IP {ip} is already on the blacklist.",
                blacklisted_ip=ip,
                timestamp=timestamp,
            )

    except Exception as exc:
        logger.error("Blacklist update failed for ip=%s: %s", ip, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update blacklist: {str(exc)}",
        )


@app.post(
    "/api/v1/unblock",
    summary="Remove an IP address from the active defense blacklist.",
    tags=["Prevention"],
)
async def unblock_ip(request: UnblockIPRequest) -> Dict:
    """
    POST /api/v1/unblock
    Removes the specified IPv4 address from data/blacklist.json if present.
    """
    ip = request.ip_address
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        # SQLite Removal
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM blacklist WHERE ip_address = ?", (ip,))
            conn.commit()

        if BLACKLIST_PATH.exists():
            with open(BLACKLIST_PATH, "r") as f:
                blacklist = json.load(f)
            
            if ip in blacklist:
                blacklist.remove(ip)
                with open(BLACKLIST_PATH, "w") as f:
                    json.dump(blacklist, f, indent=4)
                
                logger.info("IP UNBLOCKED | active_defense=%s | timestamp=%s", ip, timestamp)
                return {
                    "status": "success",
                    "message": f"IP {ip} has been removed from the blacklist.",
                    "timestamp": timestamp
                }
            
        return {
            "status": "success",
            "message": f"IP {ip} was not in the blacklist.",
            "timestamp": timestamp
        }

    except Exception as exc:
        logger.error("Blacklist update failed for unblock ip=%s: %s", ip, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update blacklist: {str(exc)}",
        )


@app.get(
    "/api/v1/blacklist",
    summary="Retrieve the current list of blocked IPs.",
    tags=["Prevention"],
)
async def get_blacklist() -> List[str]:
    """
    GET /api/v1/blacklist
    Returns the current list of blacklisted IPs from SQLite.
    """
    try:
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT ip_address FROM blacklist")
            return [row[0] for row in cursor.fetchall()]
    except Exception as e:
        logger.error(f"Failed to read blacklist: {e}")
        return []


class TriageRequest(BaseModel):
    flow_id: str
    action: str # validate, false_positive


@app.post(
    "/api/v1/triage",
    summary="Update threat status (Validate/False Positive) for Phase 8.",
    tags=["Operational Excellence"],
)
async def triage_threat(request: TriageRequest) -> Dict:
    """
    POST /api/v1/triage
    Updates the status of a threat in the database and logs feedback.
    """
    try:
        status_map = {"validate": "validated", "false_positive": "false_positive"}
        new_status = status_map.get(request.action)
        
        if not new_status:
            raise HTTPException(status_code=400, detail="Invalid action")

        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            
            # Get the log details for the feedback CSV if it's a false positive
            if new_status == "false_positive":
                cursor.execute("SELECT * FROM threat_logs WHERE flow_id = ?", (request.flow_id,))
                row = cursor.fetchone()
                if row:
                    # Save to feedback loop CSV for retraining
                    file_exists = FEEDBACK_CSV_PATH.exists()
                    with open(FEEDBACK_CSV_PATH, "a", newline="") as f:
                        import csv
                        writer = csv.writer(f)
                        if not file_exists:
                            writer.writerow(["flow_id", "timestamp", "prediction_class", "confidence_score", "is_false_positive"])
                        writer.writerow([row[0], row[1], row[5], row[6], 1])

            cursor.execute("UPDATE threat_logs SET status = ? WHERE flow_id = ?", (new_status, request.flow_id))
            conn.commit()

        return {"status": "success", "message": f"Threat {request.flow_id} triaged as {new_status}."}
    except Exception as e:
        logger.error(f"Triage failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get(
    "/api/v1/report",
    summary="Export blocked attacks CSV for the last 24 hours.",
    tags=["Operational Excellence"],
)
async def get_report() -> Any:
    """Generates a CSV report of recent blocked threats."""
    import pandas as pd
    from fastapi.responses import StreamingResponse
    import io

    try:
        with sqlite3.connect(DB_PATH) as conn:
            query = "SELECT * FROM threat_logs WHERE is_threat = 1 AND status != 'false_positive'"
            df = pd.read_sql_query(query, conn)
        
        stream = io.StringIO()
        df.to_csv(stream, index=False)
        
        response = StreamingResponse(
            iter([stream.getvalue()]),
            media_type="text/csv"
        )
        response.initiate_headers()
        response.headers["Content-Disposition"] = "attachment; filename=sentinel_forensic_report.csv"
        return response
    except Exception as e:
        logger.error(f"Report generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
