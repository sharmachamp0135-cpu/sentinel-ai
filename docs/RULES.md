# Core Coding & Operational Rules: Sentinel AI

## 1. The Prime Directives (Immutable)
* **Rule 1.1: Obey the PRD.** You must strictly follow `PRD.md`. Do not invent new features, UI components, or database structures that are not explicitly defined in the PRD.
* **Rule 1.2: Obey the Architecture.** You must strictly follow `ARCHITECTURE.md`. Use the exact variable names defined in the System Variable Schema. Do not deviate from the defined API contracts.
* **Rule 1.3: No Stealth Changes.** First instinct: DO NOT change `PRD.md` or `ARCHITECTURE.md`. They are frozen. If you hit a roadblock that absolutely requires an architectural pivot, you must halt, ask the user for permission, and log the exact pivot in `changelog.md` before proceeding.

## 2. Python Coding Standards
* **Rule 2.1: Naming Conventions.** * Variables and Functions: Strictly use `snake_case` (e.g., `calculate_shap_values`, `flow_duration`).
    * Classes: Strictly use `PascalCase` (e.g., `ThreatPredictor`, `TrafficSimulator`).
    * Constants: Strictly use `UPPER_SNAKE_CASE` (e.g., `MAX_RETRIES`, `MODEL_PATH`).
* **Rule 2.2: Mandatory Type Hinting.** Every Python function and method must have type hints for both parameters and return values to prevent silent data type errors.
    * *Correct:* `def process_packet(packet_data: dict) -> bool:`
    * *Incorrect:* `def process_packet(packet_data):`
* **Rule 2.3: Pydantic Enforcement.** All data entering or leaving the FastAPI backend must be validated using Pydantic models. Never parse raw JSON directly into the ML model without validation.

## 3. Function & Architecture Design
* **Rule 3.1: Single Responsibility Principle (SRP).** A function must do exactly one thing. 
    * Do not write a function that reads a CSV, scales the data, *and* makes a prediction. 
    * Break it down: `load_data()`, `preprocess_features()`, `generate_prediction()`.
* **Rule 3.2: Strict Separation of Concerns.** * Frontend (`streamlit` code) must NEVER import or run backend logic. It only communicates via HTTP `requests`.
    * Backend (`FastAPI` code) must NEVER generate HTML, CSS, or UI components. It only returns JSON.

## 4. Error Handling & Security Logic
* **Rule 4.1: No Silent Failures.** Never use empty `except:` blocks or `pass` when catching errors. 
    * If a network packet is malformed, log the error clearly and return a structured HTTP 400 response.
* **Rule 4.2: Graceful Degradation.** If the ML model fails to load, the FastAPI server must not crash silently. It must log a critical error on startup and gracefully exit.

## 5. Documentation & Commenting
* **Rule 5.1: Docstrings.** Every class and function must have a brief docstring explaining its purpose, arguments, and return value.
* **Rule 5.2: "Why, Not What" Inline Comments.** Do not comment obvious code (e.g., `# adds 1 to x`). Use inline comments to explain *complex logic*, specifically within the Data Preprocessing and SHAP generation steps.

## 6. Git & Version Control Protocol
* **Rule 6.1: Atomic Commits.** Make a clean Git commit after every single successful micro-task. Do not bundle UI changes, backend API creation, and ML training into one massive commit.
* **Rule 6.2: Semantic Commit Messages.** Commit messages must be human-readable and follow standard semantic prefixes:
    * `feat:` (New feature from the plan)
    * `fix:` (Bug fix)
    * `docs:` (Changes to this docs folder)
    * `refactor:` (Code changes that neither fix a bug nor add a feature)
    * *Example:* `feat: implement /predict FastAPI endpoint with Pydantic validation`

## 7. Operational Workflow
* **Rule 7.1: Consult Before Execution.** Before beginning a new phase from `PLAN.md`, briefly read the required outputs and confirm understanding.
* **Rule 7.2: Verify API Contracts.** When building the Streamlit dashboard, check the API payload structure in `ARCHITECTURE.md` before attempting to parse the JSON response.