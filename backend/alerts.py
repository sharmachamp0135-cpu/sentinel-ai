"""
backend/alerts.py

Notification Node: Sentinel AI Alerting Module.
Handles outbound webhooks to Discord/Telegram for high-confidence threats.
Includes a persistent cooldown to prevent alert fatigue (spam protection).
"""

import json
import logging
import time
from datetime import datetime, timezone
from typing import Dict, Optional

import requests

logger = logging.getLogger("sentinel_ai.alerts")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# REPLACE with your actual Discord Webhook URL for live testing
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/YOUR_WEBHOOK_ID/YOUR_WEBHOOK_TOKEN"

# Persistence for Rate Limiting (Cooldown)
# Key: global or per-IP, Value: timestamp of last alert
_ALERT_COOLDOWN_SECONDS = 60
_LAST_ALERT_TIME = 0.0


def send_critical_alert(threat_data: Dict) -> bool:
    """
    Sends a formatted high-priority alert to Discord via Webhook.
    
    Implements a 60-second cooldown to prevent spam during sustained attacks.
    
    Args:
        threat_data: Dict containing prediction_class, origin_country, 
                     origin_flag, confidence_score, and src_ip.
                     
    Returns:
        True if alert was sent (or skipped due to cooldown), False on network error.
    """
    global _LAST_ALERT_TIME
    
    current_time = time.time()
    
    # --- Rate Limiting (Cooldown) ---
    if (current_time - _LAST_ALERT_TIME) < _ALERT_COOLDOWN_SECONDS:
        logger.debug("Alert suppressed: Cooldown active (%ds remaining)", 
                     int(_ALERT_COOLDOWN_SECONDS - (current_time - _LAST_ALERT_TIME)))
        return True

    # --- Payload Construction ---
    threat_type = threat_data.get("prediction_class", "Unknown")
    origin = f"{threat_data.get('origin_flag', '🌍')} {threat_data.get('origin_country', 'Unknown')}"
    confidence = f"{threat_data.get('confidence_score', 0.0) * 100:.1f}%"
    ip = threat_data.get("src_ip", "0.0.0.0")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    # Discord Embed Payload
    payload = {
        "username": "Sentinel AI - SOC Bot",
        "avatar_url": "https://i.imgur.com/4E19kGv.png", # Placeholder Cyber Icon
        "embeds": [{
            "title": f"🚨 CRITICAL THREAT: {threat_type}",
            "color": 16726628, # #FF3864 (Pink/Red)
            "fields": [
                {"name": "📍 ORIGIN", "value": origin, "inline": True},
                {"name": "🎯 CONFIDENCE", "value": confidence, "inline": True},
                {"name": "🌐 SOURCE IP", "value": f"`{ip}`", "inline": False},
                {"name": "⏰ TIMESTAMP", "value": timestamp, "inline": False}
            ],
            "footer": {"text": "Sentinel AI | Active Defense Node 01"}
        }]
    }

    # --- Dispatch ---
    try:
        # Check if URL is still placeholder
        if "YOUR_WEBHOOK_ID" in DISCORD_WEBHOOK_URL:
            logger.warning("Discord alert NOT sent: Webhook URL is still placeholder in backend/alerts.py")
            return True

        response = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=5)
        response.raise_for_status()
        
        # Update cooldown timestamp on success
        _LAST_ALERT_TIME = current_time
        logger.info("CRITICAL ALERT DISPATCHED | type=%s | ip=%s", threat_type, ip)
        return True
        
    except Exception as e:
        logger.error("Failed to send Discord alert: %s", e)
        return False
