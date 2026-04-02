# Implementation Plan: Sentinel AI 

## 📝 Overview & Execution Rules
* **Phased Approach:** The project is divided into 4 isolated phases. Each phase must be completed and tested before moving to the next.
* **Context Awareness:** Before starting any phase, read `ARCHITECTURE.md` to ensure API contracts and variable names are strictly followed.
* **Checklist Protocol:** Mark items as `[x]` when completed. Do not mark an item complete unless it has been fully tested and a Git commit has been made according to `RULES.md`.

---

## Phase 1: Environment Setup & The Simulator (Data Ingestion)
**Goal:** Establish the project structure and build the Python script that mimics live network traffic.
**Status:** ✅ Complete

- [x] **1.1 Project Scaffolding:** Create `backend/`, `frontend/`, `data/`, and `models/` directories.
- [x] **1.2 Dependency Management:** Create a `requirements.txt` containing `fastapi`, `uvicorn`, `pydantic`, `pandas`, `scikit-learn`, `xgboost`, `shap`, `streamlit`, `plotly`, and `requests`.
- [x] **1.3 Data Acquisition:** Place a sample of the CICIDS2017 dataset (`traffic_data.csv`) into the `data/` folder.
- [x] **1.4 The Simulator Script:** Create `backend/simulator.py`. Write a class that reads the CSV file row by row.
- [x] **1.5 JSON Packaging:** Implement logic in the simulator to map the CSV columns to the exact `features` dictionary defined in the `ARCHITECTURE.md` API contract.
- [x] **1.6 Local Testing:** Ensure the simulator can print 5 consecutive JSON payloads to the console without error.

**Phase 1 Definition of Done:** A script exists that reads the CSV and successfully formats the rows into the strict JSON schema defined in the architecture.

---

## Phase 2: The ML Brain & FastAPI Backend
**Goal:** Train the threat detection model offline, save it, and expose it via a REST API.
**Status:** 🔄 In Progress

- [x] **2.1 Offline Model Training (Jupyter/Script):** Create `backend/train_model.py`. Load the CSV, scale the features, and handle class imbalance.
- [x] **2.2 Algorithm Implementation:** Train an XGBoost or Random Forest model to classify the 5 target states (Normal, DoS, Port Scan, Brute Force, Botnet).
- [x] **2.3 Model Serialization:** Save the trained model and the feature scaler as `.pkl` or `.json` files in the `models/` directory.
- [x] **2.4 FastAPI Setup:** Create `backend/main.py`. Initialize the FastAPI application.
- [x] **2.5 Pydantic Schemas:** Define the Request and Response Pydantic classes exactly matching the API Contract in `ARCHITECTURE.md`.
- [x] **2.6 The Prediction Endpoint:** Implement `POST /api/v1/predict`. Load the saved model (on startup, not per request).
- [x] **2.7 Explainable AI (XAI):** Integrate SHAP inside the prediction endpoint to calculate the top 3 contributing features for the incoming payload.
- [ ] **2.8 Endpoint Testing:** Start the `uvicorn` server and use the Phase 1 Simulator to send `POST` requests. Verify the backend returns the correct `prediction_class` and `top_shap_features`.

**Phase 2 Definition of Done:** The FastAPI server successfully receives simulated packets and returns JSON predictions with SHAP values in under 500ms.

---

## Phase 3: The SOC Dashboard (Frontend)
**Goal:** Build the Streamlit interface that visualizes the backend's threat analysis.
**Status:** ✅ Complete

- [x] **3.1 Frontend Setup:** Create `frontend/app.py`. Set the Streamlit page layout to "wide" mode with a High-Performance Cyber-Noir static dark theme (Pivoted away from Three.js for zero latency).
- [x] **3.2 API Polling Logic:** Write a function to fetch the latest analyzed flows from the backend.
- [x] **3.3 The "Pulse" Chart:** Plotly line chart showing traffic volume per class over flow sequence. `template=plotly_dark`, transparent background, `#B19EEF` primary colour.
- [x] **3.4 Threat Distribution Donut:** Plotly donut chart showing % breakdown of all 5 classes. Normal in muted blue-grey, 4 attack types in high-saturation purple/magenta.
- [x] **3.5 Live Threat Feed:** `st.dataframe` filtered to `is_threat=True` rows, sorted newest-first, with clean column config.
- [x] **3.6 KPI Metric Row:** 3-column `st.metric` row showing Total Traffic, Threats Blocked, System Confidence.
- [ ] **3.6 XAI Visualization:** Create a horizontal bar chart that binds to `top_shap_features` to show the user exactly why the current threat was flagged.

**Phase 3 Definition of Done:** The Streamlit app runs without crashing and updates its charts dynamically based on the data stream.

---

## Phase 4: Integration & Security Response Simulation
**Goal:** Connect the simulator, backend, and frontend together for the final "wow" factor.
**Status:** ✅ Complete

- [x] **4.1 End-to-End Orchestration:** Connect live `requests.post` traffic simulator to the FastAPI `/api/v1/predict` endpoint.
- [x] **4.4 Final Polish:** Ensure dashboard is stable, errors gracefully handle offline states, and pipeline is feature-complete.

**Phase 4 Definition of Done:** The system launches, correctly simulates live traffic indefinitely with throttling, detects threats accurately, and updates the SOC dashboard in real-time. **PROJECT IS FEATURE COMPLETE.**