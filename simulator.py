import pandas as pd
import requests
import time
import random

API_URL = "http://127.0.0.1:8000/api/v1/predict"

print("[*] Initializing Sentinel AI Traffic Simulator...")

# 1. Load the mock data
try:
    df = pd.read_csv('traffic_data.csv')
except FileNotFoundError:
    print("[!] Error: traffic_data.csv not found.")
    exit()

print("[*] Commencing traffic injection. Press Ctrl+C to stop.\n")

# 2. Infinite loop to simulate a live network stream
while True:
    # Pick a random row from our dataset to simulate unpredictable traffic
    sample = df.sample(1).iloc[0]
    
    # Construct the JSON payload matching our FastAPI schema
    payload = {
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
    
    # Send the packet to our FastAPI Engine
    try:
        response = requests.post(API_URL, json=payload)
        result = response.json()
        
        # Grab the actual label so we can see if the AI guessed right
        actual_label = sample['Label']
        
        if result.get('status') == 'blocked':
            print(f"[🛑 BLOCKED] Connection Dropped (Blacklisted IP) | (Actual: {actual_label})")
        else:
            ai_verdict = result.get('threat_type', 'Unknown')
            # Print a cool terminal log
            if result.get('is_threat'):
                print(f"[🚨 THREAT] AI detected: {ai_verdict} | (Actual: {actual_label})")
            else:
                print(f"[✅ NORMAL] AI detected: {ai_verdict} | (Actual: {actual_label})")
            
    except requests.exceptions.ConnectionError:
        print("[!] Connection Refused: Is your FastAPI server running?")
        break

    # Pause for 1-2 seconds before sending the next packet to simulate real flow
    time.sleep(random.uniform(1.0, 2.0))