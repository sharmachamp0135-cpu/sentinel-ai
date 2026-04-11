from scapy.all import sniff, IP, TCP, UDP
import requests
import time
import threading

API_URL = "http://127.0.0.1:8000/api/v1/predict"
FLOW_TIMEOUT = 5.0 # seconds

active_flows = {} # (canonical_tuple) -> FlowState
flow_lock = threading.Lock()

class FlowState:
    def __init__(self, fwd_src, fwd_dst, start_time, proto):
        self.fwd_src = fwd_src
        self.fwd_dst = fwd_dst
        self.start_time = float(start_time)
        self.last_time = float(start_time)
        self.proto = proto
        
        self.fwd_packets = 0
        self.bwd_packets = 0
        self.fwd_bytes = 0
        self.bwd_bytes = 0
        
        self.fwd_lengths = []
        self.bwd_lengths = []

def get_canonical_tuple(pkt):
    src = pkt[IP].src
    dst = pkt[IP].dst
    proto = pkt[IP].proto
    sport = 0
    dport = 0
    
    if TCP in pkt:
        sport = pkt[TCP].sport
        dport = pkt[TCP].dport
    elif UDP in pkt:
        sport = pkt[UDP].sport
        dport = pkt[UDP].dport
        
    if src > dst:
        return (src, dst, sport, dport, proto)
    else:
        return (dst, src, dport, sport, proto)

def process_packet(packet):
    if IP not in packet:
        return
    
    # We only care about TCP and UDP
    if TCP not in packet and UDP not in packet:
        return
        
    flow_key = get_canonical_tuple(packet)
    timestamp = float(packet.time)
    length = len(packet)
    src_ip = packet[IP].src
        
    with flow_lock:
        if flow_key not in active_flows:
            # flow_key is (src, dst, sport, dport, proto)
            proto_val = flow_key[4]
            active_flows[flow_key] = FlowState(src_ip, packet[IP].dst, timestamp, proto_val)
            
        flow = active_flows[flow_key]
        flow.last_time = timestamp
        
        if src_ip == flow.fwd_src:
            flow.fwd_packets += 1
            flow.fwd_bytes += length
            flow.fwd_lengths.append(length)
        else:
            flow.bwd_packets += 1
            flow.bwd_bytes += length
            flow.bwd_lengths.append(length)

def send_to_api(flow):
    duration = flow.last_time - flow.start_time
    if duration <= 0:
        duration = 0.0001
        
    flow_bytes_s = (flow.fwd_bytes + flow.bwd_bytes) / duration
    flow_packets_s = (flow.fwd_packets + flow.bwd_packets) / duration
    
    proto = flow.proto
    
    payload = {
        "Source_IP": flow.fwd_src,
        "Dest_IP": flow.fwd_dst,
        "Protocol": "TCP" if proto == 6 else ("UDP" if proto == 17 else f"Proto-{proto}"),
        "Flow_Duration": duration,
        "Flow_Bytes_s": flow_bytes_s,
        "Flow_Packets_s": flow_packets_s,
        "Total_Fwd_Packets": flow.fwd_packets,
        "Total_Length_of_Fwd_Packets": flow.fwd_bytes,
        "Fwd_Packet_Length_Max": float(max(flow.fwd_lengths)) if flow.fwd_lengths else 0.0,
        "Fwd_Packet_Length_Min": float(min(flow.fwd_lengths)) if flow.fwd_lengths else 0.0,
        "Fwd_Packet_Length_Mean": float(sum(flow.fwd_lengths)/len(flow.fwd_lengths)) if flow.fwd_lengths else 0.0,
        "Total_Backward_Packets": flow.bwd_packets,
        "Total_Length_of_Bwd_Packets": flow.bwd_bytes,
        "Bwd_Packet_Length_Max": float(max(flow.bwd_lengths)) if flow.bwd_lengths else 0.0,
        "Bwd_Packet_Length_Min": float(min(flow.bwd_lengths)) if flow.bwd_lengths else 0.0,
        "Bwd_Packet_Length_Mean": float(sum(flow.bwd_lengths)/len(flow.bwd_lengths)) if flow.bwd_lengths else 0.0
    }
    
    try:
        response = requests.post(API_URL, json=payload).json()
        if response.get("is_threat"):
            print(f"[🚨 THREAT] {flow.fwd_src} -> {flow.fwd_dst} | {response['threat_type']}")
        else:
            print(f"[✅ NORMAL] {flow.fwd_src} -> {flow.fwd_dst} | {payload['Total_Fwd_Packets']} FWD | {payload['Total_Backward_Packets']} BWD")
    except requests.exceptions.ConnectionError:
        pass # Silently fail or it will spam since many flows timeout.

def flow_timeout_manager():
    print("[*] Flow Manager thread started.")
    while True:
        time.sleep(1)
        current_time = time.time()
        timeout_keys = []
        
        with flow_lock:
            for key, flow in active_flows.items():
                if (current_time - flow.last_time) > FLOW_TIMEOUT:
                    timeout_keys.append(key)
            
            for key in timeout_keys:
                flow = active_flows.pop(key)
                threading.Thread(target=send_to_api, args=(flow,)).start()

if __name__ == "__main__":
    print("[*] Starting Enterprise Stateful Tap (Scapy)...")
    print("[*] Tracking flows and exporting statistics.")
    
    threading.Thread(target=flow_timeout_manager, daemon=True).start()
    
    try:
        # store=False is critical to avoid eating all memory over time
        sniff(prn=process_packet, store=False, filter="ip") 
    except Exception as e:
        print(f"\n[!] Error sniffing: {e}")
        print("[!] On Windows, make sure you installed Npcap (via Wireshark).")
        print("[!] Also make sure to run this script as Administrator!")
