# Product Requirements Document (PRD): Sentinel AI (AI-Powered NIDS)

## 1. Problem Statement
Modern computer networks are under constant siege from evolving cyber threats such as Denial-of-Service (DoS) attacks, port scanning, and brute-force intrusions. Network administrators, Security Operations Center (SOC) analysts, and organizations of all sizes are heavily affected by the sheer volume and complexity of these attacks, which can lead to severe data breaches, system downtime, and financial loss.

## 2. Existing Solutions & Their Failures
Existing network security relies heavily on traditional firewalls and signature-based Intrusion Detection Systems (IDS).
* **The Reason for Failure:** These systems operate on predefined, static rules and known threat signatures (like a digital "Wanted Poster"). They are completely blind to new, mutating, or zero-day attacks. If an attacker slightly alters their method, the traditional system fails to detect it because no matching rule exists. 

## 3. Why Our Solution Solves It
Our AI-Powered Network Intrusion Detection System shifts the security paradigm from *signature-based* to *behavior-based* detection. By leveraging machine learning models (XGBoost, Random Forest) trained on the CICIDS2017 dataset, our system learns the underlying behavioral characteristics of network flow (e.g., packet size anomalies, abnormal flow durations). It identifies the *behavior* of an attack, allowing it to catch new, unseen threats that easily bypass traditional firewalls.

## 4. What Makes Us Unique 
* **Full SOC Dashboard Experience:** We are not just building a background classifier script. We are delivering a professional, web-based (Streamlit) Security Operations Center dashboard that visualizes active threats, traffic flow, and confidence metrics in real-time.
* **Explainable AI (XAI):** Analysts do not trust "black box" algorithms. Our system will feature Attack Analytics that explain *why* traffic was flagged (e.g., highlighting which network features, like packet count, influenced the AI's decision).
* **Self-Contained Simulation Engine:** To make this a robust portfolio piece, it includes a built-in traffic simulator that mimics live network activity, allowing for flawless, repeatable demonstrations of threat detection without needing exposure to a live, vulnerable network.

## 5. Freezing Protocol
**STATUS: FROZEN.** The core idea, problem statement, and scope defined in this document are final. The AI agent is strictly forbidden from altering the fundamental goals, adding unrequested features (feature creep), or modifying the target audience of this project without explicit manual authorization and an update to the `changelog.md`.