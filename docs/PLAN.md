# Implementation Plan: Sentinel AI 

## 📝 Overview & Execution Rules
* **Phased Approach:** The project is divided into 4 isolated phases. Each phase must be completed and tested before moving to the next.
* **Context Awareness:** Before starting any phase, read `ARCHITECTURE.md` to ensure API contracts and variable names are strictly followed.
* **Checklist Protocol:** Mark items as `[x]` when completed. Do not mark an item complete unless it has been fully tested and a Git commit has been made according to `RULES.md`.

---

## Phase 1: Environment Setup & The Simulator (Data Ingestion)
**Goal:** Establish the project structure and build the Python script that mimics live network traffic.
**Status:** 🔄 In Progress

- [x] **1.1 Project Scaffolding:** Create `backend/`, `frontend/`, `data/`, and `models/` directories.
- [ ] **1.2 Dependency Management:** Create a `requirements.txt` containing `fastapi`, `uvicorn`, `pydantic`, `pandas`, `scikit-learn`, `xgboost`, `shap`, `streamlit`, `plotly`, and `requests`.
- [ ] **1.3 Data Acquisition:** Place a sample of the CICIDS2017 dataset (`traffic_data.csv`) into the `data/` folder.
- [ ] **1.4 The Simulator Script:** Create `backend/simulator.py`. Write a class that reads the CSV file row by row.
- [ ] **1.5 JSON Packaging:** Implement logic in the simulator to map the CSV columns to the exact `features` dictionary defined in the `ARCHITECTURE.md` API contract.
- [ ] **1.6 Local Testing:** Ensure the simulator can print 5 consecutive JSON payloads to the console without error.

**Phase 1 Definition of Done:** A script exists that reads the CSV and successfully formats the rows into the strict JSON schema defined in the architecture.

---

## Phase 2: The ML Brain & FastAPI Backend
**Goal:** Train the threat detection model offline, save it, and expose it via a REST API.
**Status:** ⏳ Pending

- [ ] **2.1 Offline Model Training (Jupyter/Script):** Create `backend/train_model.py`. Load the CSV, scale the features, and handle class imbalance.
- [ ] **2.2 Algorithm Implementation:** Train an XGBoost or Random Forest model to classify the 5 target states (Normal, DoS, Port Scan, Brute Force, Botnet).
- [ ] **2.3 Model Serialization:** Save the trained model and the feature scaler as `.pkl` or `.json` files in the `models/` directory.
- [ ] **2.4 FastAPI Setup:** Create `backend/main.py`. Initialize the FastAPI application.
- [ ] **2.5 Pydantic Schemas:** Define the Request and Response Pydantic classes exactly matching the API Contract in `ARCHITECTURE.md`.
- [ ] **2.6 The Prediction Endpoint:** Implement `POST /api/v1/predict`. Load the saved model (on startup, not per request).
- [ ] **2.7 Explainable AI (XAI):** Integrate SHAP inside the prediction endpoint to calculate the top 3 contributing features for the incoming payload.
- [ ] **2.8 Endpoint Testing:** Start the `uvicorn` server and use the Phase 1 Simulator to send `POST` requests. Verify the backend returns the correct `prediction_class` and `top_shap_features`.

**Phase 2 Definition of Done:** The FastAPI server successfully receives simulated packets and returns JSON predictions with SHAP values in under 500ms.

---

## Phase 3: The SOC Dashboard (Frontend)
**Goal:** Build the Streamlit interface that visualizes the backend's threat analysis.
**Status:** ⏳ Pending

- [ ] **3.1 Frontend Setup:** Create `frontend/app.py`. Set the Streamlit page layout to "wide" mode with a dark theme.
- [ ] **3.2 API Polling Logic:** Write a function to fetch the latest analyzed flows from the backend. (Alternatively, if using a flat JSON log file, write logic to read the tail of that file).
- [ ] **3.3 The "Pulse" Chart:** Use `plotly` to create a live-updating line chart showing total traffic volume over time.
- [ ] **3.4 Threat Distribution Donut:** Create a donut chart showing the percentage breakdown of Normal traffic vs. specific Attack types.
- [ ] **3.5 Live Threat Feed:** Build a scrolling text area or dataframe component that instantly displays any packet where `is_threat` is `true`.
- [ ] **3.6 XAI Visualization:** Create a horizontal bar chart that binds to `top_shap_features` to show the user exactly why the current threat was flagged.

**Phase 3 Definition of Done:** The Streamlit app runs without crashing and updates its charts dynamically based on the data stream.

---

## Phase 4: Integration & Security Response Simulation
**Goal:** Connect the simulator, backend, and frontend together for the final "wow" factor.
**Status:** ⏳ Pending

- [ ] **4.1 End-to-End Orchestration:** Create a `run.sh` or `run.bat` script that simultaneously starts the FastAPI backend, the Streamlit frontend, and begins the Simulator script.
- [ ] **4.2 Mitigation UI:** Add a "Block Threat" button next to alerts in the Streamlit dashboard.
- [ ] **4.3 Mitigation Logic:** When the button is clicked, append the `src_ip` to a local `blocked_ips.txt` file.
- [ ] **4.4 Final Polish:** Review all UI elements for professional alignment and ensure no raw Python errors print to the dashboard during the simulation.

**Phase 4 Definition of Done:** The system launches with a single command, correctly simulates live traffic, detects threats accurately, and allows simulated mitigation.