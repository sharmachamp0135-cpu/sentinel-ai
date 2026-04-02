# System Architecture & Technical Specification: Sentinel AI

## 1. System Design & Overall Workflow
The system operates on a unidirectional, three-node pipeline to simulate a real-time Security Operations Center (SOC) environment. 

* **Node 1: Traffic Simulator (Data Ingestion)**
    * Reads `CICIDS2017` dataset (CSV format) line by line.
    * Packages each row into a JSON payload.
    * Sends a `POST` request to the backend API at a defined interval (e.g., every 0.5 seconds).
* **Node 2: AI Brain (FastAPI Backend)**
    * Receives the JSON payload via the `/api/v1/predict` endpoint.
    * Preprocesses the data (scaling, encoding).
    * Passes the data to the pre-trained Machine Learning model (XGBoost/Random Forest).
    * Calculates SHAP values for explainability.
    * Returns a structured JSON response containing the prediction, confidence, and SHAP reasoning.
* **Node 3: SOC Dashboard (Streamlit Frontend)**
    * Acts as the presentation layer.
    * Displays real-time metrics, attack distributions (Plotly charts), and an active threat feed based on the backend's API responses.

## 2. Technology Stack (Strict Requirements)
The AI agent must exclusively use the following libraries. Do not introduce alternatives unless explicitly authorized.
* **Backend Framework:** `FastAPI`, `uvicorn`, `pydantic`
* **Machine Learning:** `scikit-learn`, `xgboost`, `shap`
* **Data Manipulation:** `pandas`, `numpy`
* **Frontend UI:** `streamlit`, `plotly`
* **Networking:** `requests` (for the simulator to hit the API)

## 3. System Variable Schema (Source of Truth)
To prevent variable name conflicts between the frontend, backend, and machine learning models, the following exact naming conventions **MUST** be used across the entire codebase.

| Variable Name | Data Type | Description |
| :--- | :--- | :--- |
| `flow_id` | `string` | Unique UUID generated for each simulated network flow. |
| `src_ip` | `string` | Source IP Address (Simulated). |
| `dest_ip` | `string` | Destination IP Address (Simulated). |
| `src_port` | `integer` | Source Port number. |
| `dest_port` | `integer` | Destination Port number. |
| `protocol` | `string` | Network protocol (e.g., TCP, UDP). |
| `flow_duration` | `float` | Duration of the network flow in microseconds. |
| `total_fwd_packets` | `integer` | Total forward packets in the flow. |
| `total_bwd_packets` | `integer` | Total backward packets in the flow. |
| `prediction_class` | `string` | The model's output (Enum: `Normal`, `DoS`, `Port Scan`, `Brute Force`, `Botnet`). |
| `confidence_score` | `float` | Probability of the prediction (Range: 0.00 to 1.00). |
| `top_shap_features` | `dict` | Key-value pairs of the top 3 features that influenced the prediction and their SHAP values. |

## 4. API Contracts
All communication between the Simulator, Backend, and Frontend must adhere strictly to these JSON structures. 

### 4.1. Threat Prediction Endpoint
* **Endpoint:** `POST /api/v1/predict`
* **Purpose:** Receives raw flow data, returns classification and XAI metrics.

**Request Payload (Simulator -> Backend):**
```json
{
  "flow_id": "550e8400-e29b-41d4-a716-446655440000",
  "src_ip": "192.168.1.105",
  "dest_ip": "10.0.0.50",
  "src_port": 49152,
  "dest_port": 80,
  "protocol": "TCP",
  "features": {
    "flow_duration": 5000000.0,
    "total_fwd_packets": 15,
    "total_bwd_packets": 12
    // ... remaining CICIDS2017 numeric features
  }
}
```


**Response Payload (Backend -> Frontend/Simulator):**
```json
{
  "flow_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "success",
  "analysis": {
    "prediction_class": "DoS",
    "confidence_score": 0.965,
    "is_threat": true,
    "top_shap_features": {
      "flow_duration": 0.45,
      "total_fwd_packets": 0.32,
      "packet_length_variance": 0.15
    }
  },
  "timestamp": "2026-03-31T22:59:05Z"
}
```

## 5. State Management & Database Scheme

* **No Relational Database:** Do not implement SQLite, PostgreSQL, or MySQL.

* **In-Memory/Flat-File:** The backend will maintain a rolling in-memory list (or write to a local threat_log.json file) of the last 1,000 processed flows to serve historical data to the dashboard.

* **Simulated Mitigation State:** Blocked IPs will be appended to a simple blocked_ips.txt file.

## 6. Strict Anti-Patterns (Avoid at all costs)

* **DO NOT rename variables defined in the System Variable Schema** (e.g., using source_ip instead of src_ip will break the pipeline).

* **DO NOT attempt to train the ML model inside the FastAPI server at runtime.** The model must be trained offline, saved as a .pkl or .json (XGBoost) file, and loaded into memory when the FastAPI server starts.

* **DO NOT mix backend processing and frontend rendering in the same file.** FastAPI logic lives in backend/, Streamlit logic lives in frontend/.
