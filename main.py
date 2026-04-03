from fastapi import FastAPI
from pydantic import BaseModel
import joblib
import pandas as pd
import requests

# --- CONFIGURATION ---
# If you have a Discord Webhook, paste it here. Otherwise, it will just log to terminal.
DISCORD_WEBHOOK_URL = "" 

app = FastAPI(title="Sentinel AI Engine")

print("[*] Waking up Sentinel AI Brain...")
try:
    model = joblib.load("sentinel_brain.pkl")
    print("[*] Brain loaded successfully.")
except FileNotFoundError:
    print("[!] Error: sentinel_brain.pkl not found.")

# In-memory blacklist for Active Defense
blacklist = set()

class TrafficFlow(BaseModel):
    # Added a mock IP address field so we know WHO to block
    Source_IP: str = "192.168.1.100" 
    Flow_Duration: float
    Flow_Bytes_s: float
    Flow_Packets_s: float
    Total_Fwd_Packets: float
    Total_Length_of_Fwd_Packets: float
    Fwd_Packet_Length_Max: float
    Fwd_Packet_Length_Min: float
    Fwd_Packet_Length_Mean: float
    Total_Backward_Packets: float
    Total_Length_of_Bwd_Packets: float
    Bwd_Packet_Length_Max: float
    Bwd_Packet_Length_Min: float
    Bwd_Packet_Length_Mean: float

def send_alert(threat_type, ip):
    """Sends a push notification to Discord/Telegram"""
    message = f"🚨 **SENTINEL AI ALERT** 🚨\n**Threat:** {threat_type}\n**Action:** IP {ip} has been BLACKLISTED."
    print(f"\n[PAGER] {message}\n")
    
    if DISCORD_WEBHOOK_URL:
        try:
            requests.post(DISCORD_WEBHOOK_URL, json={"content": message})
        except:
            pass

@app.post("/api/v1/predict")
async def predict_threat(flow: TrafficFlow):
    # 1. Active Defense: Check Blacklist FIRST
    if flow.Source_IP in blacklist:
        return {"status": "blocked", "message": f"Connection dropped. {flow.Source_IP} is blacklisted."}

    # 2. Map data for the AI
    data = {
        'Flow Duration': [flow.Flow_Duration],
        'Flow Bytes/s': [flow.Flow_Bytes_s],
        'Flow Packets/s': [flow.Flow_Packets_s],
        'Total Fwd Packets': [flow.Total_Fwd_Packets],
        'Total Length of Fwd Packets': [flow.Total_Length_of_Fwd_Packets],
        'Fwd Packet Length Max': [flow.Fwd_Packet_Length_Max],
        'Fwd Packet Length Min': [flow.Fwd_Packet_Length_Min],
        'Fwd Packet Length Mean': [flow.Fwd_Packet_Length_Mean],
        'Total Backward Packets': [flow.Total_Backward_Packets],
        'Total Length of Bwd Packets': [flow.Total_Length_of_Bwd_Packets],
        'Bwd Packet Length Max': [flow.Bwd_Packet_Length_Max],
        'Bwd Packet Length Min': [flow.Bwd_Packet_Length_Min],
        'Bwd Packet Length Mean': [flow.Bwd_Packet_Length_Mean]
    }
    
    # 3. Get AI Verdict
    prediction = model.predict(pd.DataFrame(data))[0]
    is_threat = prediction != "Normal"
    
    # 4. Trigger Defense if Threat Detected
    if is_threat:
        blacklist.add(flow.Source_IP) # Add to blacklist
        send_alert(prediction, flow.Source_IP) # Fire the pager

    return {
        "status": "success",
        "is_threat": is_threat,
        "threat_type": prediction,
        "action": "blacklisted" if is_threat else "allowed"
    }