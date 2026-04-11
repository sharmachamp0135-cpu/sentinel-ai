"""
frontend/app.py

Node 3 of the Sentinel AI pipeline: SOC Dashboard (Streamlit Frontend).

RULES compliance:
  - This file NEVER imports backend modules. All communication via HTTP.
  - SRP: each function has exactly one responsibility.
  - Full type hints and docstrings throughout.
  - Error handling: backend unreachable → st.warning, not crash.
"""

import os
from typing import Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BACKEND_URL: str = os.getenv("BACKEND_URL", "http://localhost:8000")
LOGS_ENDPOINT: str = f"{BACKEND_URL}/api/v1/logs"
BLOCK_ENDPOINT: str = f"{BACKEND_URL}/api/v1/block"
UNBLOCK_ENDPOINT: str = f"{BACKEND_URL}/api/v1/unblock"
BLACKLIST_ENDPOINT: str = f"{BACKEND_URL}/api/v1/blacklist"
TRIAGE_ENDPOINT: str = f"{BACKEND_URL}/api/v1/triage"
REPORT_ENDPOINT: str = f"{BACKEND_URL}/api/v1/report"
HEALTH_ENDPOINT: str = f"{BACKEND_URL}/health"

# How often the @st.fragment polls the backend (seconds).
FRAGMENT_REFRESH_SECONDS: int = 2
REFRESH_INTERVAL_SECONDS: int = FRAGMENT_REFRESH_SECONDS

# Maximum number of threat rows rendered in the live feed table.
MAX_VISIBLE_ALERTS: int = 30


# ---------------------------------------------------------------------------
# API Polling — Step 3.2
# ---------------------------------------------------------------------------


def fetch_flow_logs() -> Optional[Dict]:
    """
    Poll the backend GET /api/v1/logs endpoint and return the JSON response.

    Handles all network failure modes gracefully — never raises an exception
    to the caller. Returns None on any error so the UI can display a warning
    instead of crashing (RULES.md §4.1).

    Returns:
        Parsed JSON dict with 'count' and 'flows' keys, or None on failure.
    """
    try:
        response = requests.get(LOGS_ENDPOINT, timeout=2)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError:
        # Backend is not running — expected during startup.
        return None
    except requests.exceptions.Timeout:
        return None
    except requests.exceptions.HTTPError as exc:
        st.error(f"Backend returned HTTP error: {exc}")
        return None
    except Exception as exc:
        st.error(f"Unexpected polling error: {exc}")
        return None


def check_backend_health() -> bool:
    """
    Perform a lightweight health check against the backend /health endpoint.

    Returns:
        True if the backend is reachable and reports status='ok', else False.
    """
    try:
        resp = requests.get(HEALTH_ENDPOINT, timeout=1)
        return resp.status_code == 200
    except Exception:
        return False


def block_ip_request(ip_address: str) -> bool:
    """
    Send a block request to the backend for the specified IP.

    Returns:
        True on successful block, else False.
    """
    try:
        response = requests.post(BLOCK_ENDPOINT, json={"ip_address": ip_address}, timeout=2)
        return response.status_code == 200
    except Exception as e:
        st.error(f"Failed to communicate with block endpoint: {e}")
        return False


def unblock_ip_request(ip_address: str) -> bool:
    """
    Send an unblock request to the backend for the specified IP.

    Returns:
        True on successful unblock, else False.
    """
    try:
        response = requests.post(UNBLOCK_ENDPOINT, json={"ip_address": ip_address}, timeout=2)
        return response.status_code == 200
    except Exception as e:
        st.error(f"Failed to communicate with unblock endpoint: {e}")
        return False


def fetch_blacklist() -> List[str]:
    """
    Fetch the list of currently blacklisted IPs from the backend.
    """
    try:
        response = requests.get(BLACKLIST_ENDPOINT, timeout=2)
        response.raise_for_status()
        return response.json()
    except Exception:
        return []


def triage_threat_request(flow_id: str, action: str) -> bool:
    """
    Send a triage request to the backend.

    Returns:
        True on successful triage, else False.
    """
    try:
        response = requests.post(
            TRIAGE_ENDPOINT, 
            json={"flow_id": flow_id, "action": action}, 
            timeout=2
        )
        return response.status_code == 200
    except Exception as e:
        st.error(f"Failed to triage threat: {e}")
        return False


def get_report_download():
    """Download the forensic CSV report from the backend."""
    try:
        response = requests.get(REPORT_ENDPOINT, timeout=5)
        if response.status_code == 200:
            return response.content
        return None
    except Exception as e:
        st.error(f"Report fetch failed: {e}")
        return None


# ---------------------------------------------------------------------------
# UI Rendering helpers (SRP)
# ---------------------------------------------------------------------------


def render_header() -> None:
    """
    Render the Sentinel AI dashboard header with status indicator.

    Displays the dashboard title, subtitle, and a live/offline badge
    depending on backend reachability.
    """
    backend_alive: bool = check_backend_health()

    status_color: str = "#00FF9F" if backend_alive else "#FF4B4B"
    status_label: str = "● LIVE" if backend_alive else "● OFFLINE"

    st.markdown(
        f"""
        <div style="
            padding: 1.5rem 0 1rem 0;
            border-bottom: 1px solid #2A2A3A;
            margin-bottom: 1.5rem;
        ">
            <div style="display:flex; align-items:center; gap:1.2rem;">
                <div>
                    <h1 style="
                        margin:0; padding:0;
                        font-size:2.2rem;
                        font-weight:700;
                        letter-spacing:0.08em;
                        color:#E0E0FF;
                        text-transform:uppercase;
                    ">
                        ⬡ SENTINEL <span style="color:#B19EEF;">AI</span>
                    </h1>
                    <p style="
                        margin:0.2rem 0 0 0;
                        font-size:0.85rem;
                        color:#7070A0;
                        letter-spacing:0.15em;
                        text-transform:uppercase;
                    ">
                        Security Operations Center · Network Intrusion Detection
                    </p>
                </div>
                <div style="margin-left:auto;">
                    <span style="
                        color:{status_color};
                        font-size:0.8rem;
                        font-weight:600;
                        letter-spacing:0.12em;
                        border: 1px solid {status_color}44;
                        padding: 0.3rem 0.8rem;
                        border-radius: 4px;
                        background: {status_color}11;
                    ">{status_label}</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_backend_offline_warning() -> None:
    """
    Display a styled warning block when the FastAPI backend is unreachable.
    Provides the exact command the user needs to start the server.
    """
    st.warning(
        f"⚠️ **Backend Offline** — Ensure the FastAPI server is running and accessible at `{BACKEND_URL}`.\n\n"
        "**Local Development:**\n```\nuvicorn backend.main:app --reload\n```\n\n"
        "**Cloud Deployment (Vercel):**\n"
        "Add a `BACKEND_URL` Environment Variable in your Vercel Project Settings pointing to your live backend (e.g., Render/Railway).",
        icon="🔌",
    )


def render_metric_row(df: pd.DataFrame) -> None:
    """
    Render the three top-level KPI metric tiles from live flow data.

    Metrics:
        - Total Traffic: total number of analysed flows in the rolling log.
        - Threats Blocked: count of flows where is_threat is True.
        - System Confidence: mean confidence_score across all flows (%).

    Args:
        df: DataFrame built from the backend /api/v1/logs response.
    """
    total_traffic: int       = len(df)
    threats_blocked: int     = int(df["is_threat"].sum()) if "is_threat" in df.columns else 0
    avg_confidence: float    = float(df["confidence_score"].mean()) if "confidence_score" in df.columns and total_traffic > 0 else 0.0

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric(
            label="📡 Total Traffic",
            value=f"{total_traffic:,}",
            delta=None,
        )
    with col2:
        threat_delta: Optional[str] = f"+{threats_blocked}" if threats_blocked else None
        st.metric(
            label="🚨 Threats Blocked",
            value=str(threats_blocked),
            delta=threat_delta,
            delta_color="inverse",
        )
    with col3:
        st.metric(
            label="🎯 System Confidence",
            value=f"{avg_confidence * 100:.1f}%",
            delta=None,
        )


# ---------------------------------------------------------------------------
# Chart Renderers (SRP: one chart per function, Plotly config enforced)
# ---------------------------------------------------------------------------

# Colour palette — locked to ARCHITECTURE.md primary purple.
_PALETTE: Dict[str, str] = {
    "Normal":      "#4A6FA5",
    "DoS":         "#C94FD8",
    "Port Scan":   "#8B5CF6",
    "Brute Force": "#F059A5",
    "Botnet":      "#FF3864",
}
_LINE_COLOR: str = "#B19EEF"
_PLOTLY_CONFIG: Dict = {"displayModeBar": False, "staticPlot": True}
_PLOTLY_DARK: Dict = {
    "template":        "plotly_dark",
    "paper_bgcolor":   "rgba(0,0,0,0)",
    "plot_bgcolor":    "rgba(0,0,0,0)",
    "font":            {"color": "#E0E0FF", "family": "JetBrains Mono, Fira Code, monospace"},
    "margin":          {"l": 12, "r": 12, "t": 32, "b": 12},
}


def render_pulse_chart(df: pd.DataFrame) -> None:
    """
    Render a Plotly line chart (Step 3.3) showing cumulative traffic over time.

    The x-axis is the ordinal row index (simulating time). The y-axis shows
    a rolling count of flows, giving the "heartbeat pulse" SOC aesthetic.
    Each prediction_class gets its own colour trace so operators can spot
    attack surges at a glance.

    Args:
        df: DataFrame of flow log entries from the backend.
    """
    if df.empty:
        st.caption("Waiting for traffic data…")
        return

    fig = go.Figure()

    # One trace per prediction class so attack spikes are visually distinct.
    for cls, colour in _PALETTE.items():
        mask = df["prediction_class"] == cls
        if mask.any():
            subset = df[mask].reset_index(drop=True)
            fig.add_trace(
                go.Scatter(
                    x=subset.index,
                    y=[i + 1 for i in range(len(subset))],
                    mode="lines",
                    name=cls,
                    line={"color": colour, "width": 2},
                    hovertemplate=(
                        f"<b>{cls}</b><br>"
                        "Flow #%{x}<br>"
                        "Count: %{y}<extra></extra>"
                    ),
                )
            )

    fig.update_layout(
        **_PLOTLY_DARK,
        title={"text": "Traffic Pulse", "font": {"size": 14, "color": "#B19EEF"}},
        xaxis={"title": "Flow Sequence", "showgrid": False, "zeroline": False},
        yaxis={"title": "Count",         "showgrid": True,  "gridcolor": "#2A2A3A"},
        showlegend=True,
        legend={"orientation": "h", "y": -0.2, "font": {"size": 10}},
        height=300,
        uirevision="constant",  # 🚨 Prevents Plotly from destroying the DOM every 2 seconds
    )
    st.plotly_chart(fig, use_container_width=True, config=_PLOTLY_CONFIG)


def render_threat_donut(df: pd.DataFrame) -> None:
    """
    Render a Plotly donut chart (Step 3.4) of prediction class distribution.

    "Normal" is rendered in muted blue-grey. The four attack classes are
    rendered in high-saturation purple/magenta to immediately draw the
    operator's eye to any anomalous proportion.

    Args:
        df: DataFrame of flow log entries from the backend.
    """
    if df.empty or "prediction_class" not in df.columns:
        st.caption("Waiting for data…")
        return

    class_counts = df["prediction_class"].value_counts()

    fig = go.Figure(
        go.Pie(
            labels=class_counts.index.tolist(),
            values=class_counts.values.tolist(),
            hole=0.58,
            marker={
                "colors": [_PALETTE.get(c, "#888") for c in class_counts.index],
                "line":   {"color": "#0A0A0F", "width": 2},
            },
            textinfo="percent+label",
            textfont={"size": 11},
            hovertemplate="<b>%{label}</b><br>%{value} flows (%{percent})<extra></extra>",
        )
    )
    fig.update_layout(
        **_PLOTLY_DARK,
        title={"text": "Threat Distribution", "font": {"size": 14, "color": "#B19EEF"}},
        showlegend=False,
        height=300,
        uirevision="constant",  # 🚨 Prevents Plotly from destroying the DOM every 2 seconds
    )
    st.plotly_chart(fig, use_container_width=True, config=_PLOTLY_CONFIG)


def render_historical_bar_chart(df: pd.DataFrame) -> None:
    """
    Render a Plotly bar chart (Phase 6) aggregating the last 100 logs by threat type.
    """
    if df.empty:
        return

    # Aggregate by prediction_class
    counts = df["prediction_class"].value_counts().reset_index()
    counts.columns = ["Threat Type", "Count"]

    fig = go.Figure(
        go.Bar(
            x=counts["Threat Type"],
            y=counts["Count"],
            marker={
                "color": [_PALETTE.get(t, "#888") for t in counts["Threat Type"]],
                "line": {"color": "#B19EEF", "width": 1}
            },
            hovertemplate="<b>%{x}</b><br>Total: %{y}<extra></extra>"
        )
    )

    fig.update_layout(
        **_PLOTLY_DARK,
        title={"text": "Historical Threat Aggregation (Last 100 Logs)", "font": {"size": 14, "color": "#B19EEF"}},
        xaxis={"title": "Threat Type", "showgrid": False},
        yaxis={"title": "Accumulated Hits", "showgrid": True, "gridcolor": "#2A2A3A"},
        height=300,
    )
    st.plotly_chart(fig, use_container_width=True, config=_PLOTLY_CONFIG)


def render_blacklist_sidebar() -> None:
    """
    Render a sidebar section (Phase 6) that lists all IPs in blacklist.json with an Unblock button.
    """
    st.sidebar.markdown(
        """
        <div style="border-top: 1px solid rgba(177, 158, 239, 0.2); margin: 1rem 0; padding-top: 1rem;">
            <h3 style="color:#B19EEF; font-size:1rem; letter-spacing:0.05em;">� REPORTING</h3>
        </div>
        """, 
        unsafe_allow_html=True
    )
    
    report_data = get_report_download()
    if report_data:
        st.sidebar.download_button(
            label="📄 Export Forensic Report",
            data=report_data,
            file_name=f"sentinel_forensic_report.csv",
            mime="text/csv",
            use_container_width=True
        )

    st.sidebar.markdown(
        """
        <div style="border-top: 1px solid rgba(177, 158, 239, 0.2); margin: 1rem 0; padding-top: 1rem;">
            <h3 style="color:#B19EEF; font-size:1rem; letter-spacing:0.05em;">�🔔 NOTIFICATIONS</h3>
        </div>
        """, 
        unsafe_allow_html=True
    )
    
    st.sidebar.toggle(
        "Enable High-Confidence Alerts", 
        value=True, 
        key="enable_hc_alerts",
        help="Sends Discord/Telegram notifications for threats with >95% confidence."
    )

    st.sidebar.markdown(
        """
        <div style="border-top: 1px solid rgba(177, 158, 239, 0.2); margin: 1rem 0; padding-top: 1rem;">
            <h3 style="color:#FF3864; font-size:1rem; letter-spacing:0.05em;">🛑 SYSTEM BLACKLIST</h3>
        </div>
        """, 
        unsafe_allow_html=True
    )
    
    blacklist = fetch_blacklist()
    
    if not blacklist:
        st.sidebar.info("No IPs currently blocked.")
        return

    for ip in blacklist:
        col1, col2 = st.sidebar.columns([3, 1])
        col1.markdown(f"**{ip}**")
        if col2.button("🔓", key=f"unblock_{ip}"):
            if unblock_ip_request(ip):
                st.toast(f"Unlocked {ip}", icon="🔓")
                st.rerun()


# ---------------------------------------------------------------------------
# Live Data Fragment — polls backend and re-renders every 2s
# ---------------------------------------------------------------------------


@st.fragment(run_every=FRAGMENT_REFRESH_SECONDS)
def live_data_panel() -> None:
    """
    Streamlit fragment that auto-re-runs every FRAGMENT_REFRESH_SECONDS.

    Renders the full production SOC dashboard UI:
      - 3 KPI metric tiles (Step 3.6)
      - Pulse line chart + Threat donut chart (Steps 3.3 & 3.4)
      - Live threat feed dataframe showing is_threat=True rows (Step 3.5)

    Only this subtree re-renders on each tick; the GhostCursor, CSS, and
    header remain completely static between refreshes.
    All Plotly charts use config={'displayModeBar': False} and
    transition duration 0 for zero-overhead rendering.
    """
    log_data: Optional[Dict] = fetch_flow_logs()

    if log_data is None:
        render_backend_offline_warning()
        return

    flows: List[Dict] = log_data.get("flows", [])

    if not flows:
        st.info("No flows analysed yet — ensure the simulator is running.", icon="📶")
        return

    # Build a flat DataFrame for metrics and charts.
    # Flatten the nested 'analysis' dict into top-level columns.
    rows: List[Dict] = []
    for f in flows:
        analysis: Dict = f.get("analysis", {})
        # Phase 8: Filter out false positives from metrics/charts if possible
        # However, threat_log contains what was processed at that time.
        # We will assume the backend's threat_log remains a 'live stream'.
        rows.append({
            "flow_id":          f.get("flow_id", ""),
            "timestamp":        f.get("timestamp", ""),
            "src_ip":           f.get("src_ip", ""),
            "dest_ip":          f.get("dest_ip", ""),
            "protocol":         f.get("protocol", ""),
            "prediction_class": analysis.get("prediction_class", "Unknown"),
            "confidence_score": analysis.get("confidence_score", 0.0),
            "is_threat":        analysis.get("is_threat", False),
            "origin_country":   f"{analysis.get('origin_flag', '🌍')} {analysis.get('origin_country', 'Unknown')}",
            "top_shap":         analysis.get("top_shap_features", {}),
        })

    df: pd.DataFrame = pd.DataFrame(rows)

    # ── Step 3.6: KPI Metric Row ───────────────────────────────────────────────
    render_metric_row(df)
    st.markdown("")

    # ── Steps 3.3 & 3.4: Chart Row [Pulse | Donut] ───────────────────────────
    left_col, right_col = st.columns([2, 1])
    with left_col:
        render_pulse_chart(df)
    with right_col:
        render_threat_donut(df)

    # ── Phase 6: Historical Analytics Row ──────────────────────────────────
    render_historical_bar_chart(df)

    # ── Step 3.5: Live Threat Feed ──────────────────────────────────────────
    # Cap to MAX_VISIBLE_ALERTS rows so the React table never renders 1,000
    # records every ~2 seconds — the primary cause of the reported UI lag.
    threats_df: pd.DataFrame = df[df["is_threat"] == True].copy()

    # Apply Neon Thread styling
    st.markdown('<div class="neon-thread-header"></div>', unsafe_allow_html=True)
    st.subheader("🚨 Live Threat Feed")

    if threats_df.empty:
        st.success("All clear — no active threats detected.", icon="✅")
    else:
        display_cols: List[str] = [
            "timestamp", "src_ip", "origin_country", "dest_ip", "protocol",
            "prediction_class", "confidence_score",
        ]
        available_cols: List[str] = [c for c in display_cols if c in threats_df.columns]
        
        # Add column for Action button
        threats_df["Action"] = "Block IP"

        display_df = (
            threats_df[available_cols + ["Action"]]
            .sort_values("timestamp", ascending=False)
            .head(MAX_VISIBLE_ALERTS)
            .reset_index(drop=True)
        )
        
        event = st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            height=350,
            on_select="rerun", # Ensure selection is captured for the action
            selection_mode="single-row",
            column_config={
                "timestamp":        st.column_config.TextColumn("Time",            width="medium"),
                "src_ip":           st.column_config.TextColumn("Source IP",       width="small"),
                "origin_country":   st.column_config.TextColumn("Origin",          width="small"),
                "dest_ip":          st.column_config.TextColumn("Dest IP",         width="small"),
                "protocol":         st.column_config.TextColumn("Proto",           width="small"),
                "prediction_class": st.column_config.TextColumn("Threat Type",     width="small"),
                "confidence_score": st.column_config.NumberColumn(
                    "Confidence", format="%.2f", width="small"
                ),
                "Action": st.column_config.LinkColumn(
                    "Action",
                    help="Click the IP address in the Source IP column to select, then click Block.",
                    width="small"
                )
            },
        )

        # Active Defense / Phase 8 Forensic Side-Panel & Triage
        selected_rows = event.selection.get("rows", [])
        if selected_rows:
            idx = selected_rows[0]
            row = display_df.iloc[idx]
            ip_to_block = row["src_ip"]
            flow_id = row["flow_id"]
            
            # Forensic Explorer Sidebar
            with st.sidebar:
                st.markdown(
                    """
                    <div style="border-top: 2px solid #B19EEF; margin: 1.5rem 0; padding-top: 1rem;">
                        <h2 style="color:#B19EEF; font-size:1.2rem;">🔍 FORENSIC DRILL-DOWN</h2>
                    </div>
                    """, 
                    unsafe_allow_html=True
                )
                
                # SHAP Explanation in Plain English
                shap_data = row["top_shap"]
                if shap_data:
                    st.markdown("**Core Evidence (AI Reasoning):**")
                    top_feature = list(shap_data.keys())[0]
                    st.info(f"The primary driver for this detection was the **{top_feature.replace('_', ' ')}** metric.")
                    
                    st.markdown("**Top Indicators:**")
                    for feature, value in shap_data.items():
                        st.write(f"- {feature.replace('_', ' ').title()}: `{value:+.4f}`")
                
                st.markdown("---")
                # Triage Actions
                col_v, col_fp = st.columns(2)
                if col_v.button("✅ Validate", use_container_width=True):
                    if triage_threat_request(flow_id, "validate"):
                        st.toast("Threat validated for investigation.", icon="🛡️")
                        st.rerun()
                if col_fp.button("❌ False Positive", use_container_width=True):
                    if triage_threat_request(flow_id, "false_positive"):
                        st.toast("Marked as False Positive. Logged for retraining.", icon="♻️")
                        st.rerun()

                st.markdown("---")
                # Blocking Action
                if st.button(f"☣️ CONFIRM BLOCK: {ip_to_block}", type="primary", use_container_width=True):
                    if block_ip_request(ip_to_block):
                        st.toast(f"IP {ip_to_block} successfully blacklisted!", icon="🛡️")
                        st.rerun()

        st.markdown(
            """
            <style>
            @keyframes border-pulse {
                0% { box-shadow: 0 0 5px rgba(255, 56, 100, 0.1); border-color: rgba(255, 56, 100, 0.3); }
                50% { box-shadow: 0 0 15px rgba(255, 56, 100, 0.5); border-color: rgba(255, 56, 100, 1.0); }
                100% { box-shadow: 0 0 5px rgba(255, 56, 100, 0.1); border-color: rgba(255, 56, 100, 0.3); }
            }
            [data-testid="stDataFrame"] {
                animation: border-pulse 1.5s infinite !important;
            }
            </style>
            """,
            unsafe_allow_html=True
        )


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------


def main() -> None:
    """
    Main dashboard entrypoint.

    Architecture:
      - set_page_config and static style blocks represent the UI framework.
      - live_data_panel() is a @st.fragment that re-runs every 2 seconds
        independently, refreshing charts and data tables without page layout thrashing.
    """
    st.set_page_config(
        page_title="Sentinel AI SOC",
        page_icon="⬡",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    if "global_css_v5" not in st.session_state:
        st.markdown(
            """
            <style>
            /* Sentinel Premium UI - Deep Background */
            .stApp {
                background: radial-gradient(circle at 50% 50%, #1a1a2e 0%, #050508 100%) !important;
                background-attachment: fixed !important;
                font-family: 'JetBrains Mono', 'Fira Code', 'Courier New', monospace !important;
                color: #FFFFFF !important;
            }

            /* Cyber Texture - Scanline Overlay */
            .stApp::before {
                content: " ";
                display: block;
                position: fixed;
                top: 0; left: 0; bottom: 0; right: 0;
                background: linear-gradient(rgba(18, 16, 16, 0) 50%, rgba(0, 0, 0, 0.1) 50%), 
                            linear-gradient(90deg, rgba(255, 0, 0, 0.02), rgba(0, 255, 0, 0.01), rgba(0, 0, 255, 0.02));
                z-index: 9999;
                background-size: 100% 2px, 3px 100%;
                pointer-events: none;
                opacity: 0.03;
            }

            /* Premium Glass Cards */
            [data-testid="stMetric"], 
            [data-testid="stPlotlyChart"], 
            [data-testid="stDataFrame"] {
                background: rgba(10, 10, 15, 0.7) !important;
                backdrop-filter: blur(10px);
                border: 1px solid rgba(177, 158, 239, 0.15) !important;
                border-radius: 12px !important;
                box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.8) !important;
                padding: 1.2rem !important;
                transition: transform 0.3s ease, border-color 0.3s ease;
            }

            [data-testid="stMetric"]:hover, 
            [data-testid="stPlotlyChart"]:hover {
                border-color: rgba(177, 158, 239, 0.4) !important;
                transform: translateY(-2px);
            }

            /* The "Neon Thread" for Live Threat Feed */
            .neon-thread-header {
                border-top: 2px solid;
                border-image: linear-gradient(90deg, transparent, #B19EEF, transparent) 1;
                padding-top: 1rem;
                margin-top: 2rem;
            }

            div[data-testid="stMetricLabel"], 
            div[data-testid="stMetricValue"], 
            h1, h2, h3, p {
                color: #E0E0FF !important;
                text-shadow: 0 0 10px rgba(177, 158, 239, 0.2);
            }

            div[data-testid="stMetricValue"] {
                color: #B19EEF !important;
                font-weight: 800 !important;
            }

            /* Customizing the Dataframe for the Theme */
            [data-testid="stDataFrame"] {
                border-radius: 12px !important;
                overflow: hidden;
            }

            [data-testid="stStatusWidget"] { visibility: hidden !important; }
            </style>
            """,
            unsafe_allow_html=True
        )
        st.session_state["global_css_v5"] = True

    # ── Static Header (renders once, stays frozen between fragment ticks) ────
    render_header()

    # ── Phase 6: Blacklist Sidebar ───────────────────────────────────────────
    render_blacklist_sidebar()

    # ── Live Data Panel (fragment — self-refreshing, isolated subtree) ───────
    live_data_panel()


if __name__ == "__main__":
    main()
