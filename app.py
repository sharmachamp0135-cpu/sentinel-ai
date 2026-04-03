import streamlit as st
import pandas as pd
import requests
import time
import plotly.express as px

# --- CONFIGURATION ---
API_URL = "http://127.0.0.1:8000/api/v1/predict"
st.set_page_config(page_title="Sentinel AI SOC", page_icon="🛡️", layout="wide")

# --- UI HEADER ---
st.title("🛡️ Sentinel AI | Security Operations Center")
st.markdown("Real-time network traffic analysis powered by Random Forest ML.")
st.divider()

# --- INITIALIZE MEMORY ---
if 'logs' not in st.session_state:
    st.session_state.logs = []
    st.session_state.threat_count = 0
    st.session_state.total_count = 0

# --- LOAD DATA ---
@st.cache_data
def load_data():
    try:
        return pd.read_csv('traffic_data.csv')
    except FileNotFoundError:
        return None

df = load_data()

if df is None:
    st.error("⚠️ traffic_data.csv not found! Please run generate_data.py first.")
    st.stop()

# --- DASHBOARD LAYOUT ---
col1, col2, col3 = st.columns(3)
metric_traffic = col1.empty()
metric_threats = col2.empty()
metric_status = col3.empty()

st.divider()
chart_col1, chart_col2 = st.columns(2)
line_chart_placeholder = chart_col1.empty()
pie_chart_placeholder = chart_col2.empty()
st.divider()

st.subheader("📡 Live Threat Feed")
log_table = st.empty()

# --- THE SIMULATION ENGINE ---
if st.button("▶️ Start Live Network Monitoring", type="primary"):
    metric_status.metric("System Status", "🟢 ACTIVE SCANNING")
    
    # Run a continuous loop of 50 packets for the simulation
    for i in range(50):
        # Grab a random packet
        sample = df.sample(1).iloc[0]
        
        # Format payload with a random Source IP to simulate real multi-user traffic
        import random
        payload = {
            "Source_IP": f"{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}",
            "Flow_Duration": float(sample['Flow Duration']),
            "Flow_Bytes_s": float(sample['Flow Bytes/s']),
            "Flow_Packets_s": float(sample['Flow Packets/s']),
            "Total_Fwd_Packets": float(sample['Total Fwd Packets']),
            "Total_Length_of_Fwd_Packets": float(sample['Total Length of Fwd Packets']),
            "Fwd_Packet_Length_Max": float(sample['Fwd Packet Length Max']),
            "Fwd_Packet_Length_Min": float(sample['Fwd Packet Length Min']),
            "Fwd_Packet_Length_Mean": float(sample['Fwd Packet Length Mean']),
            "Total_Backward_Packets": float(sample['Total Backward Packets']),
            "Total_Length_of_Bwd_Packets": float(sample['Total Length of Bwd Packets']),
            "Bwd_Packet_Length_Max": float(sample['Bwd Packet Length Max']),
            "Bwd_Packet_Length_Min": float(sample['Bwd Packet Length Min']),
            "Bwd_Packet_Length_Mean": float(sample['Bwd Packet Length Mean'])
        }
        
        try:
            # Ping the FastAPI Server
            res = requests.post(API_URL, json=payload).json()
            
            # Update Stats
            st.session_state.total_count += 1
            
            if res.get("status") == "blocked":
                st.session_state.threat_count += 1 # A blocked attack is a threat detected!
                
                # Create a log entry for blocked connections
                log_entry = {
                    "Alert Level": "🛑 BLOCKED",
                    "AI Verdict": "Connection Dropped (Blacklisted IP)",
                    "Actual Type": sample['Label'],
                    "Duration (ms)": sample['Flow Duration'],
                    "Fwd Packets": sample['Total Fwd Packets'],
                    "Bwd Packets": sample['Total Backward Packets'],
                }
            else:
                is_threat = res.get('is_threat', False)
                if is_threat:
                    st.session_state.threat_count += 1
                
                # Create a log entry
                log_entry = {
                    "Alert Level": "🚨 THREAT" if is_threat else "✅ NORMAL",
                    "AI Verdict": res.get('threat_type', 'Unknown'),
                    "Actual Type": sample['Label'],
                    "Duration (ms)": sample['Flow Duration'],
                    "Fwd Packets": sample['Total Fwd Packets'],
                    "Bwd Packets": sample['Total Backward Packets'],
                }
            
            # Insert at the top of the list so newest is first
            st.session_state.logs.insert(0, log_entry)
            
            # Cap the UI to the last 100 logs to prevent memory leaks over time
            st.session_state.logs = st.session_state.logs[:100]
            display_logs = st.session_state.logs[:20]
            
            # Update UI Elements Live
            metric_traffic.metric("Total Packets Scanned", st.session_state.total_count)
            metric_threats.metric("Threats Detected", st.session_state.threat_count)
            log_table.dataframe(pd.DataFrame(display_logs), use_container_width=True)
            
            # Data visualization
            df_logs = pd.DataFrame(st.session_state.logs)
            
            # Line Chart: Network Traffic over time (Reversed for chronological left-to-right)
            df_logs_rev = df_logs.iloc[::-1].reset_index(drop=True)
            fig_line = px.line(df_logs_rev, y='Duration (ms)', title='Flow Duration Over Time', markers=True, template='plotly_dark')
            fig_line.update_layout(margin=dict(l=20, r=20, t=40, b=20), height=300)
            
            # Pie Chart: Verdict Distribution
            verdict_counts = df_logs['Actual Type'].value_counts().reset_index()
            verdict_counts.columns = ['Actual Type', 'Count']
            fig_pie = px.pie(verdict_counts, values='Count', names='Actual Type', title='Actual Threat Distribution', hole=0.4, template='plotly_dark')
            fig_pie.update_layout(margin=dict(l=20, r=20, t=40, b=20), height=300)
            
            line_chart_placeholder.plotly_chart(fig_line, use_container_width=True, key=f"line_{i}")
            pie_chart_placeholder.plotly_chart(fig_pie, use_container_width=True, key=f"pie_{i}")
            
            # Wait 1 second between packets
            time.sleep(1)
            
        except requests.exceptions.ConnectionError:
            st.error("[!] Connection Refused: Is your FastAPI server running? (uvicorn main:app --reload)")
            break
            
    metric_status.metric("System Status", "⏸️ PAUSED")
    