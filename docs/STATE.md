# Agent Scratchpad & Current State

**[AGENT INSTRUCTION: You must update this file at the end of every work session or before asking the user for clarification. This acts as your short-term memory.]**

## Current Status
* **Active Phase:** PROJECT COMPLETE
* **Active Step:** System Integration Finished (Feature Complete)

## Last Completed Action
* **[perf(dashboard)]** — UI Performance & Stability Patch applied to `frontend/app.py`: (1) `MAX_VISIBLE_ALERTS=30` constant defined, (2) alert table capped to 30 rows with fixed `height=350` to prevent full React DOM repaint every 2s, (3) `isolation:isolate` + `pointer-events:none!important` added to JS CSS block, (4) `text-shadow` injected for legibility over WebGL smoke, (5) shader opacity reduced from 0.30 → 0.25, (6) `pixelRatio` conditional on `devicePixelRatio>1` instead of fixed 0.75.

## Current Blocker / Roadblock (If Any)
* ⚠️ **Shell environment does not execute commands.** Git commits must be run manually by user.

## Next Immediate Action
* **Enjoy the Dashboard:** The end-to-end pipeline is fully operational.
* Run the API: `uvicorn backend.main:app --reload`
* Run the Dashboard: `streamlit run frontend/app.py`
* Start the Traffic: `python backend/simulator.py`



## Working Notes
* FastAPI backend will run on port **8000** (uvicorn default).
* Streamlit frontend will run on port **8501** (streamlit default).
* CICIDS2017 dataset CSV is at `data/traffic_data.csv`.
* Model artifacts will be saved to `models/` as `.pkl` files.
* `TrafficSimulator.stream_payloads()` is a generator that cycles indefinitely — it does not stop after 100 rows.
* Feature column mapping lives in `FEATURE_COLUMN_MAP` constant in `simulator.py` for easy maintenance.
* Git shell background output is not surfaced in this environment — user should verify commits with `git log --oneline`.