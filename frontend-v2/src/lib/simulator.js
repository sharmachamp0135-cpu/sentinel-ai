/**
 * simulator.js — Mock Network Packet Generator
 *
 * Generates realistic network flow payloads matching the backend's
 * PredictRequest schema (13 behavioural features).
 * Each generated packet is a plausible network flow with randomised
 * but statistically plausible feature distributions.
 */

/** Random float in [min, max) */
const rand = (min, max) => Math.random() * (max - min) + min;

/** Random int in [min, max] */
const randInt = (min, max) => Math.floor(rand(min, max + 1));

/** Random IP address */
const randomIP = () =>
  `${randInt(1, 223)}.${randInt(0, 255)}.${randInt(0, 255)}.${randInt(1, 254)}`;

/** Random private IP */
const randomPrivateIP = () =>
  `192.168.${randInt(1, 10)}.${randInt(1, 254)}`;

/** Random UUID v4 (simplified) */
const uuid = () =>
  'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });

const PROTOCOLS = ['TCP', 'UDP', 'ICMP', 'TCP', 'TCP', 'UDP']; // weighted toward TCP

/**
 * Generate a single mock network packet payload matching PredictRequest.
 *
 * Feature ranges are based on real-world CICIDS2017-like distributions:
 *   - Normal traffic: moderate durations, moderate packet counts
 *   - Attack-like traffic: sometimes extreme values to trigger model classification
 */
export function generatePacket() {
  // Occasionally generate attack-like patterns (30% chance)
  const isAttackLike = Math.random() < 0.3;

  let features;

  if (isAttackLike) {
    // Generate anomalous features more likely to trigger threat classification
    const attackType = randInt(0, 3);

    switch (attackType) {
      case 0: // DoS-like: high packet counts, high byte rates
        features = {
          flow_duration: rand(100, 5000),
          total_fwd_packets: rand(500, 10000),
          total_bwd_packets: rand(10, 100),
          total_length_fwd_packets: rand(50000, 500000),
          total_length_bwd_packets: rand(100, 2000),
          fwd_packet_length_max: rand(1000, 1500),
          fwd_packet_length_min: rand(0, 10),
          fwd_packet_length_mean: rand(400, 1200),
          bwd_packet_length_max: rand(0, 100),
          bwd_packet_length_min: rand(0, 10),
          bwd_packet_length_mean: rand(10, 80),
          flow_bytes_per_sec: rand(500000, 5000000),
          flow_packets_per_sec: rand(5000, 50000),
        };
        break;

      case 1: // Port Scan-like: many small packets, short durations
        features = {
          flow_duration: rand(1, 500),
          total_fwd_packets: rand(1, 5),
          total_bwd_packets: rand(0, 2),
          total_length_fwd_packets: rand(40, 200),
          total_length_bwd_packets: rand(0, 100),
          fwd_packet_length_max: rand(40, 80),
          fwd_packet_length_min: rand(40, 60),
          fwd_packet_length_mean: rand(40, 70),
          bwd_packet_length_max: rand(0, 60),
          bwd_packet_length_min: rand(0, 40),
          bwd_packet_length_mean: rand(0, 50),
          flow_bytes_per_sec: rand(100, 5000),
          flow_packets_per_sec: rand(10, 500),
        };
        break;

      case 2: // Brute Force-like: repeated similar-sized packets
        features = {
          flow_duration: rand(5000, 30000),
          total_fwd_packets: rand(50, 500),
          total_bwd_packets: rand(50, 500),
          total_length_fwd_packets: rand(5000, 50000),
          total_length_bwd_packets: rand(5000, 50000),
          fwd_packet_length_max: rand(100, 200),
          fwd_packet_length_min: rand(80, 120),
          fwd_packet_length_mean: rand(90, 150),
          bwd_packet_length_max: rand(100, 200),
          bwd_packet_length_min: rand(80, 120),
          bwd_packet_length_mean: rand(90, 150),
          flow_bytes_per_sec: rand(1000, 50000),
          flow_packets_per_sec: rand(10, 500),
        };
        break;

      default: // Botnet-like: long duration, periodic communication
        features = {
          flow_duration: rand(100000, 1000000),
          total_fwd_packets: rand(10, 100),
          total_bwd_packets: rand(10, 100),
          total_length_fwd_packets: rand(1000, 10000),
          total_length_bwd_packets: rand(1000, 10000),
          fwd_packet_length_max: rand(100, 500),
          fwd_packet_length_min: rand(50, 100),
          fwd_packet_length_mean: rand(80, 300),
          bwd_packet_length_max: rand(100, 500),
          bwd_packet_length_min: rand(50, 100),
          bwd_packet_length_mean: rand(80, 300),
          flow_bytes_per_sec: rand(10, 1000),
          flow_packets_per_sec: rand(0.1, 10),
        };
    }
  } else {
    // Normal traffic patterns
    features = {
      flow_duration: rand(10000, 500000),
      total_fwd_packets: rand(1, 50),
      total_bwd_packets: rand(1, 30),
      total_length_fwd_packets: rand(100, 10000),
      total_length_bwd_packets: rand(100, 8000),
      fwd_packet_length_max: rand(100, 1460),
      fwd_packet_length_min: rand(0, 100),
      fwd_packet_length_mean: rand(50, 600),
      bwd_packet_length_max: rand(100, 1460),
      bwd_packet_length_min: rand(0, 100),
      bwd_packet_length_mean: rand(50, 500),
      flow_bytes_per_sec: rand(100, 100000),
      flow_packets_per_sec: rand(1, 500),
    };
  }

  // Round all feature values to 4 decimal places
  Object.keys(features).forEach((key) => {
    features[key] = Math.round(features[key] * 10000) / 10000;
  });

  return {
    flow_id: uuid(),
    src_ip: isAttackLike ? randomIP() : randomPrivateIP(),
    dest_ip: randomIP(),
    src_port: randInt(1024, 65535),
    dest_port: randInt(1, 1024),
    protocol: PROTOCOLS[randInt(0, PROTOCOLS.length - 1)],
    features,
    enable_webhook: false,
  };
}

export async function sendPacket(packet) {
  try {
    // 1. Adapter: Map simulator fields to exactly what the FastAPI brain expects
    const payload = {
      Source_IP: packet.src_ip,
      Flow_Duration: packet.features.flow_duration,
      Flow_Bytes_s: packet.features.flow_bytes_per_sec,
      Flow_Packets_s: packet.features.flow_packets_per_sec,
      Total_Fwd_Packets: packet.features.total_fwd_packets,
      Total_Length_of_Fwd_Packets: packet.features.total_length_fwd_packets,
      Fwd_Packet_Length_Max: packet.features.fwd_packet_length_max,
      Fwd_Packet_Length_Min: packet.features.fwd_packet_length_min,
      Fwd_Packet_Length_Mean: packet.features.fwd_packet_length_mean,
      Total_Backward_Packets: packet.features.total_bwd_packets,
      Total_Length_of_Bwd_Packets: packet.features.total_length_bwd_packets,
      Bwd_Packet_Length_Max: packet.features.bwd_packet_length_max,
      Bwd_Packet_Length_Min: packet.features.bwd_packet_length_min,
      Bwd_Packet_Length_Mean: packet.features.bwd_packet_length_mean
    };

    const res = await fetch('/api/v1/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      console.warn(`[Sentinel] Backend returned ${res.status}`);
      return null;
    }

    const data = await res.json();
    
    // 2. Adapter: Map backend response back to what React's LiveFeed expects
    return {
      status: data.status,
      analysis: {
        is_threat: data.is_threat,
        threat_type: data.threat_type,
        confidence_score: 0.95 // Model doesn't expose confidence yet, static proxy
      }
    };
  } catch (err) {
    console.warn('[Sentinel] Backend unreachable:', err.message);
    return null;
  }
}
