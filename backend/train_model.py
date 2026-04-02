"""
backend/train_model.py

Offline ML Training Pipeline for Sentinel AI.

This script is run ONCE (or whenever the dataset is refreshed) to produce
three serialised artefacts in models/:
    - xgboost_model.pkl   : Trained XGBClassifier
    - scaler.pkl          : Fitted StandardScaler (must be applied at inference)
    - label_encoder.pkl   : Fitted LabelEncoder (maps class strings <-> integers)

IMPORTANT: This script must never be imported into or run from the FastAPI
server at runtime. It is a pure offline step (ARCHITECTURE.md Anti-Pattern §6).
"""

from pathlib import Path
from typing import List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DATA_PATH: Path = Path(__file__).parent.parent / "data" / "traffic_data.csv"
MODELS_DIR: Path = Path(__file__).parent.parent / "models"

MODEL_PATH: Path = MODELS_DIR / "xgboost_model.pkl"
SCALER_PATH: Path = MODELS_DIR / "scaler.pkl"
ENCODER_PATH: Path = MODELS_DIR / "label_encoder.pkl"

# The 13 behavioural features to use as ML inputs (DATA_DICTIONARY.md §3).
FEATURE_COLUMNS: List[str] = [
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Total Length of Fwd Packets",
    "Total Length of Bwd Packets",
    "Fwd Packet Length Max",
    "Fwd Packet Length Min",
    "Fwd Packet Length Mean",
    "Bwd Packet Length Max",
    "Bwd Packet Length Min",
    "Bwd Packet Length Mean",
    "Flow Bytes/s",
    "Flow Packets/s",
]

TARGET_COLUMN: str = "Label"


# ---------------------------------------------------------------------------
# Step functions (SRP: each function does exactly one thing)
# ---------------------------------------------------------------------------


def load_raw_data(data_path: Path) -> pd.DataFrame:
    """
    Load the CICIDS2017 CSV from disk.

    Args:
        data_path: Path to the traffic_data.csv file.

    Returns:
        Raw pandas DataFrame before any cleaning.

    Raises:
        FileNotFoundError: If the CSV does not exist at the given path.
    """
    if not data_path.exists():
        raise FileNotFoundError(
            f"Dataset not found at '{data_path}'. "
            "Complete Step 1.3 (Data Acquisition) before running training."
        )
    return pd.read_csv(data_path)


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply mandatory cleaning steps from DATA_DICTIONARY.md §5.

    Steps performed (in order):
        1. Replace positive/negative infinity with NaN.
           (Flow Bytes/s is notorious for containing +inf values.)
        2. Drop any row that contains a NaN value.

    Args:
        df: Raw DataFrame loaded from CSV.

    Returns:
        Cleaned DataFrame with no NaN or infinite values.
    """
    initial_rows: int = len(df)

    # Replace ±inf with NaN so dropna() can remove them in a single pass.
    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.dropna()

    removed: int = initial_rows - len(df)
    if removed:
        print(f"[CLEAN] Removed {removed} rows containing NaN or Inf values.")
    else:
        print("[CLEAN] No NaN or Inf values found. Dataset is clean.")

    return df.reset_index(drop=True)


def split_features_and_target(
    df: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.Series]:
    """
    Separate the feature matrix (X) from the target vector (y).

    Args:
        df: Cleaned DataFrame containing both features and the Label column.

    Returns:
        A tuple of (X, y) where X contains the 13 ML input columns and
        y contains the raw string class labels.

    Raises:
        KeyError: If any expected column is missing from the DataFrame.
    """
    missing_cols: List[str] = [
        col for col in FEATURE_COLUMNS + [TARGET_COLUMN] if col not in df.columns
    ]
    if missing_cols:
        raise KeyError(
            f"Missing required columns: {missing_cols}. "
            "Ensure the CSV matches DATA_DICTIONARY.md."
        )

    X: pd.DataFrame = df[FEATURE_COLUMNS]
    y: pd.Series = df[TARGET_COLUMN]
    return X, y


def scale_features(X: pd.DataFrame) -> Tuple[np.ndarray, StandardScaler]:
    """
    Fit a StandardScaler on the feature matrix and transform it.

    The fitted scaler must be saved and reused at inference time. Fitting a
    new scaler during prediction would produce different scaling coefficients,
    breaking the pipeline.

    Args:
        X: Feature DataFrame with the 13 CICIDS2017 behavioural columns.

    Returns:
        A tuple of (X_scaled, fitted_scaler).
    """
    scaler = StandardScaler()
    X_scaled: np.ndarray = scaler.fit_transform(X)
    print(f"[SCALE] StandardScaler fitted on {X_scaled.shape[1]} features.")
    return X_scaled, scaler


def encode_labels(y: pd.Series) -> Tuple[np.ndarray, LabelEncoder]:
    """
    Fit a LabelEncoder on the raw string class labels and transform them.

    The encoder allows the FastAPI backend to map integer predictions back to
    human-readable class names (e.g., 0 -> 'Botnet', 3 -> 'Normal').
    The fitted encoder MUST be saved alongside the model.

    Args:
        y: Series of raw string class labels from the Label column.

    Returns:
        A tuple of (y_encoded, fitted_label_encoder).
    """
    le = LabelEncoder()
    y_encoded: np.ndarray = le.fit_transform(y)
    print(f"[ENCODE] LabelEncoder classes: {list(le.classes_)}")
    return y_encoded, le


def compute_class_weights(y_encoded: np.ndarray) -> np.ndarray:
    """
    Compute per-sample weights using sklearn's compute_sample_weight.

    Using SMOTE is explicitly forbidden on this mock dataset because minority
    classes may have fewer than k_neighbors=5 samples, causing a ValueError.
    XGBoost's sample_weight argument achieves equivalent imbalance correction
    without that constraint.

    Args:
        y_encoded: Integer-encoded target array.

    Returns:
        A numpy array of per-sample weights (shape: [n_samples]).
    """
    weights: np.ndarray = compute_sample_weight(class_weight="balanced", y=y_encoded)
    print(f"[WEIGHT] Sample weights computed (min={weights.min():.3f}, max={weights.max():.3f}).")
    return weights


def train_classifier(
    X_scaled: np.ndarray,
    y_encoded: np.ndarray,
    sample_weights: np.ndarray,
    num_classes: int,
) -> XGBClassifier:
    """
    Train an XGBClassifier on the scaled, encoded data.

    Uses eval_metric='mlogloss' for multi-class classification and
    sample_weight to correct for class imbalance without needing SMOTE.

    Args:
        X_scaled:       Scaled feature matrix (output of StandardScaler).
        y_encoded:      Integer-encoded target vector (output of LabelEncoder).
        sample_weights: Per-sample weights (output of compute_class_weights).
        num_classes:    Total number of unique target classes.

    Returns:
        A fitted XGBClassifier.
    """
    model = XGBClassifier(
        n_estimators=100,
        max_depth=4,
        learning_rate=0.1,
        objective="multi:softprob",
        num_class=num_classes,
        eval_metric="mlogloss",
        random_state=42,
        verbosity=0,            # Suppress XGBoost's internal training logs.
    )
    model.fit(X_scaled, y_encoded, sample_weight=sample_weights)
    print("[TRAIN] XGBClassifier training complete.")
    return model


def save_artifacts(
    model: XGBClassifier,
    scaler: StandardScaler,
    label_encoder: LabelEncoder,
    models_dir: Path,
) -> None:
    """
    Serialise and persist the three model artefacts to the models/ directory.

    All three files must always be deployed together — the scaler and
    label_encoder are inseparable from the model at inference time.

    Args:
        model:          Fitted XGBClassifier.
        scaler:         Fitted StandardScaler.
        label_encoder:  Fitted LabelEncoder.
        models_dir:     Directory in which to write the .pkl files.
    """
    models_dir.mkdir(parents=True, exist_ok=True)

    joblib.dump(model, models_dir / "xgboost_model.pkl")
    joblib.dump(scaler, models_dir / "scaler.pkl")
    joblib.dump(label_encoder, models_dir / "label_encoder.pkl")

    print(f"[SAVE] Artefacts written to '{models_dir}':")
    print(f"         - xgboost_model.pkl")
    print(f"         - scaler.pkl")
    print(f"         - label_encoder.pkl")


def evaluate_training_accuracy(
    model: XGBClassifier,
    X_scaled: np.ndarray,
    y_encoded: np.ndarray,
) -> float:
    """
    Compute and return the model's accuracy on the training set.

    NOTE: Training accuracy on 100 mock rows is expected to be very high
    (close to 1.0) and is not a meaningful generalisation metric. This is
    intentional — the purpose here is solely to confirm the pipeline ran
    without silent failures.

    Args:
        model:     Fitted XGBClassifier.
        X_scaled:  The same scaled feature matrix used for training.
        y_encoded: The same encoded target vector used for training.

    Returns:
        Training accuracy as a float between 0.0 and 1.0.
    """
    predictions: np.ndarray = model.predict(X_scaled)
    accuracy: float = float((predictions == y_encoded).mean())
    return accuracy


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("  Sentinel AI — Offline ML Training Pipeline (Step 2.1)")
    print("=" * 60)

    # 1. Load
    raw_df: pd.DataFrame = load_raw_data(DATA_PATH)
    print(f"\n[LOAD] Loaded {len(raw_df)} rows from '{DATA_PATH}'.\n")

    # 2. Clean
    clean_df: pd.DataFrame = clean_data(raw_df)

    # 3. Split
    X, y = split_features_and_target(clean_df)
    print(f"[SPLIT] X shape: {X.shape} | y unique classes: {sorted(y.unique())}\n")

    # 4. Scale + Encode
    X_scaled, scaler = scale_features(X)
    y_encoded, label_encoder = encode_labels(y)

    # 5. Class weights (SMOTE-free imbalance handling)
    sample_weights = compute_class_weights(y_encoded)

    # 6. Train
    print()
    model = train_classifier(
        X_scaled, y_encoded, sample_weights, num_classes=len(label_encoder.classes_)
    )

    # 7. Save artefacts
    print()
    save_artifacts(model, scaler, label_encoder, MODELS_DIR)

    # 8. Verify
    training_accuracy: float = evaluate_training_accuracy(model, X_scaled, y_encoded)
    print(f"\n[RESULT] Training Accuracy on mock dataset: {training_accuracy * 100:.2f}%")
    print("\n[SUCCESS] All artefacts saved. Pipeline is ready for Phase 2, Step 2.4 (FastAPI setup).")
    print("=" * 60)
