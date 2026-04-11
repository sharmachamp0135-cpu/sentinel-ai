"""
backend/simulator.py

Node 1 of the Sentinel AI pipeline: Traffic Simulator (Data Ingestion).
Reads the CICIDS2017 mock dataset row-by-row and packages each row into
the strict JSON API contract defined in docs/ARCHITECTURE.md.
"""

import os
import itertools
import json
import random
import time
import uuid
from pathlib import Path
from typing import Generator, Optional

import pandas as pd
import requests


# ---------------------------------------------------------------------------
# Constants (UPPER_SNAKE_CASE per RULES.md §2.1)
# ---------------------------------------------------------------------------

# Absolute path to the dataset, resolved relative to this file's location.
DATA_PATH: Path = Path(__file__).parent.parent / "data" / "traffic_data.csv"

# Absolute path to the IP blacklist file.
BLACKLIST_PATH: Path = Path(__file__).parent.parent / "data" / "blacklist.json"

# Protocols to randomly assign to each simulated flow.
PROTOCOLS: list[str] = ["TCP", "UDP", "ICMP"]

# Source / destination IP pools that mimic a real internal network segment.
SRC_IP_POOL: str = "192.168.1.{}"
DEST_IP_POOL: str = "10.0.0.{}"

# Realistic ephemeral port range (RFC 6335).
EPHEMERAL_PORT_MIN: int = 49152
EPHEMERAL_PORT_MAX: int = 65535

# Well-known destination ports to simulate realistic traffic targets.
DEST_PORTS: list[int] = [80, 443, 22, 21, 3389, 53, 8080]

# Mapping from CSV column names → snake_case keys used in the API contract.
# Defined here (SRP) so build_payload() stays readable.
FEATURE_COLUMN_MAP: dict[str, str] = {
    "Flow Duration":                "flow_duration",
    "Total Fwd Packets":            "total_fwd_packets",
    "Total Backward Packets":       "total_bwd_packets",
    "Total Length of Fwd Packets":  "total_length_fwd_packets",
    "Total Length of Bwd Packets":  "total_length_bwd_packets",
    "Fwd Packet Length Max":        "fwd_packet_length_max",
    "Fwd Packet Length Min":        "fwd_packet_length_min",
    "Fwd Packet Length Mean":       "fwd_packet_length_mean",
    "Bwd Packet Length Max":        "bwd_packet_length_max",
    "Bwd Packet Length Min":        "bwd_packet_length_min",
    "Bwd Packet Length Mean":       "bwd_packet_length_mean",
    "Flow Bytes/s":                 "flow_bytes_per_sec",
    "Flow Packets/s":               "flow_packets_per_sec",
}


class TrafficSimulator:
    """
    Reads the CICIDS2017 mock dataset and yields structured JSON payloads
    that conform to the POST /api/v1/predict request contract in ARCHITECTURE.md.

    The CSV intentionally omits IP addresses and ports (leakage prevention).
    This class bridges that gap by generating realistic mock network metadata
    (flow_id, src_ip, dest_ip, src_port, dest_port, protocol) on the fly.
    """

    def __init__(self, data_path: Path = DATA_PATH) -> None:
        """
        Initialise the simulator by loading and validating the dataset.

        Args:
            data_path: Path to the mock CICIDS2017 CSV file.

        Raises:
            FileNotFoundError: If the CSV does not exist at the given path.
            ValueError: If required feature columns are missing from the CSV.
        """
        self._data_path: Path = data_path
        self._dataframe: pd.DataFrame = self._load_data()

    # ------------------------------------------------------------------
    # Private helpers (SRP: each method does exactly one thing)
    # ------------------------------------------------------------------

    def _load_data(self) -> pd.DataFrame:
        """
        Load the CSV dataset from disk and validate required columns.

        Returns:
            A pandas DataFrame containing the cleaned traffic data.

        Raises:
            FileNotFoundError: If the CSV path does not exist.
            ValueError: If expected feature columns are absent.
        """
        if not self._data_path.exists():
            raise FileNotFoundError(
                f"Dataset not found at '{self._data_path}'. "
                "Run the data acquisition step first."
            )

        df: pd.DataFrame = pd.read_csv(self._data_path)

        # Validate that every required feature column is present.
        missing: list[str] = [
            col for col in FEATURE_COLUMN_MAP.keys() if col not in df.columns
        ]
        if missing:
            raise ValueError(
                f"CSV is missing required feature columns: {missing}. "
                "Ensure the dataset matches DATA_DICTIONARY.md."
            )

        return df

    def _is_ip_blacklisted(self, ip: str) -> bool:
        """
        Check if an IP address is present in the blacklist. 
        Calls the backend API if configured, else checks local file.
        """
        try:
            blacklist_url = os.getenv("SIMULATOR_BLACKLIST_URL", "http://localhost:8000/api/v1/blacklist")
            response = requests.get(blacklist_url, timeout=2)
            if response.status_code == 200:
                return ip in response.json()
        except requests.exceptions.RequestException:
            pass # Fall back to local file if API is unreachable
        
        try:
            if not BLACKLIST_PATH.exists():
                return False
            
            with open(BLACKLIST_PATH, "r") as f:
                blacklist = json.load(f)
                return ip in blacklist
        except Exception as e:
            # Failure to read blacklist should not crash the simulator.
            # Default to not blacklisting on error.
            print(f"[ERROR] Failed to read blacklist: {e}")
            return False

    def _generate_mock_network_metadata(self) -> dict:
        """
        Generate randomised network wrapper metadata to satisfy the API contract.

        Because IPs and ports were intentionally excluded from the CSV to prevent
        ML data leakage, the simulator creates plausible mock values here.
        These values do NOT feed into the ML model — they are display-only fields
        used by the SOC dashboard to show source/destination context.

        Returns:
            A dict containing flow_id, src_ip, dest_ip, src_port, dest_port,
            and protocol.
        """
        return {
            # Unique identifier for this simulated flow (required by API contract).
            "flow_id": str(uuid.uuid4()),
            # Simulate traffic originating from a random host on the LAN.
            "src_ip": SRC_IP_POOL.format(random.randint(1, 254)),
            # Simulate traffic targeting a server on the DMZ/WAN.
            "dest_ip": DEST_IP_POOL.format(random.randint(1, 254)),
            # Random ephemeral source port (client-side).
            "src_port": random.randint(EPHEMERAL_PORT_MIN, EPHEMERAL_PORT_MAX),
            # Realistic service port (server-side).
            "dest_port": random.choice(DEST_PORTS),
            # Randomly assigned transport protocol.
            "protocol": random.choice(PROTOCOLS),
        }

    def _map_row_to_features(self, row: pd.Series) -> dict:
        """
        Map a single CSV row's behavioural columns to the API features dict.

        Applies the FEATURE_COLUMN_MAP translation so that CSV column headers
        become the snake_case keys required by the API contract.

        Args:
            row: A single row from the pandas DataFrame.

        Returns:
            A dict of {snake_case_feature_name: value} for all 13 ML features.
        """
        return {
            api_key: row[csv_col]
            for csv_col, api_key in FEATURE_COLUMN_MAP.items()
        }

    def _build_payload(self, row: pd.Series) -> dict:
        """
        Assemble the complete POST /api/v1/predict request payload for one row.

        Combines the mock network metadata with the mapped feature values to
        produce a dict that exactly matches the API contract in ARCHITECTURE.md.

        In Phase 7, this payload includes an "enable_webhook" flag that the 
        simulator reads from the environment or a local flag (hardcoded to True 
        for evaluation).

        Args:
            row: A single row from the pandas DataFrame.

        Returns:
            A dict ready to be serialised and sent to the FastAPI backend.
        """
        metadata: dict = self._generate_mock_network_metadata()
        features: dict = self._map_row_to_features(row)

        # Merge metadata (top-level fields) with the nested features dict.
        # enable_webhook=True by default for simulator traffic in Phase 7.
        payload: dict = {**metadata, "features": features, "enable_webhook": True}
        return payload

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def stream_payloads(self) -> Generator[dict, None, None]:
        """
        Yield one API-contract payload per CSV row, cycling indefinitely.

        The generator loops over the dataset so the simulator can run
        continuously without exhausting the mock data.

        Yields:
            A dict payload conforming to the ARCHITECTURE.md request contract.
        """
        for _, row in itertools.cycle(self._dataframe.iterrows()):
            yield self._build_payload(row)

    def get_payload_count(self) -> int:
        """
        Return the total number of rows available in the loaded dataset.

        Returns:
            Integer count of rows in the CSV.
        """
        return len(self._dataframe)


# ---------------------------------------------------------------------------
# Phase 4 — Live Network Tap Simulation
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("  Sentinel AI — Live Traffic Simulator (Phase 4)")
    print("=" * 60)

    try:
        simulator = TrafficSimulator()
        print(f"\n[INFO] Dataset loaded: {simulator.get_payload_count()} rows.\n")
    except Exception as e:
        print(f"[FATAL] Failed to initialise simulator: {e}")
        exit(1)

    API_URL = os.getenv("SIMULATOR_ENDPOINT", "http://localhost:8000/api/v1/predict")
    print(f"[INFO] Streaming live traffic to {API_URL} ...\n")

    generator = simulator.stream_payloads()

    for payload in generator:
        # Step 5: Check if the source IP is blacklisted before sending to the API.
        if simulator._is_ip_blacklisted(payload['src_ip']):
            print(f"[DROP] Blacklisted IP detected: {payload['src_ip']}. Flow {payload['flow_id']} dropped.")
            time.sleep(1) # Still throttle to maintain flow cadence.
            continue

        try:
            response = requests.post(API_URL, json=payload, timeout=2)
            if response.status_code == 200:
                resp_data = response.json()
                pred = resp_data.get("prediction_class", "UNKNOWN")
                print(f"[SENT] Flow ID: {payload['flow_id']} | STATUS: 200 OK | PREDICTION: {pred}")
            else:
                print(f"[SENT] Flow ID: {payload['flow_id']} | STATUS: {response.status_code} FAIL")
        except requests.exceptions.RequestException:
            # Backend is momentarily offline or unreachable. Do not crash.
            print(f"[ERROR] API ({API_URL}) is offline or unreachable. Retrying in 1s...")

        # Throttle packets to simulate steady flow and prevent CPU pegging.
        time.sleep(1)
