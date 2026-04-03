from scapy.all import sniff, IP, TCP, UDP
import requests
import time

API_URL = "http://127.0.0.1:8000/api/v1/predict"
print("[*] Sentinel AI Real Network Tap Initialized...")
print("[*] Sniffing live network traffic. Press Ctrl+C to stop.")

def process_packet(packet):
    # We only care about IP packets (TCP/UDP)
    if IP in packet:
        src_ip = packet[IP].src
        dst_ip = packet[IP].dst
        packet_size = len(packet)
        
        # 1. Extract Real Features (Simplified for this example)
        # In a full deployment, you would track time between packets to calculate Bytes/s
        payload = {
            "Source_IP": src_ip,
            "Flow_Duration": 100.0, # Placeholder: requires stateful tracking
            "Flow_Bytes_s": packet_size * 10, 
            "Flow_Packets_s": 10.0,
            "Total_Fwd_Packets": 1 if packet.haslayer(TCP) else 0,
            "Total_Length_of_Fwd_Packets": packet_size,
            "Fwd_Packet_Length_Max": packet_size,
            "Fwd_Packet_Length_Min": packet_size,
            "Fwd_Packet_Length_Mean": packet_size,
            "Total_Backward_Packets": 0,
            "Total_Length_of_Bwd_Packets": 0,
            "Bwd_Packet_Length_Max": 0,
            "Bwd_Packet_Length_Min": 0,
            "Bwd_Packet_Length_Mean": 0
        }
        
        # 2. Send the REAL packet data to your FastAPI Engine
        try:
            response = requests.post(API_URL, json=payload).json()
            
            if response.get("is_threat"):
                print(f"[🚨 THREAT BLOCKED] IP: {src_ip} -> {dst_ip} | Type: {response['threat_type']}")
            else:
                print(f"[✅ NORMAL] IP: {src_ip} -> {dst_ip}")
                
        except requests.exceptions.ConnectionError:
            print("[!] API offline. Start FastAPI first.")

# 3. Start sniffing the network interface!
# store=False ensures we don't run out of RAM
sniff(prn=process_packet, store=False, filter="ip")