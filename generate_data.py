import pandas as pd

# The 5 distinct network traffic profiles
data_profiles = [
    # Normal: Standard browsing
    [1000, 5000, 10, 5, 2500, 500, 100, 500, 5, 2500, 500, 100, 500, 'Normal'],
    # DoS: Medium duration, tiny packets
    [500, 10000, 50, 25, 500, 20, 20, 20, 25, 500, 20, 20, 20, 'DoS'],
    # Port Scan: Very short, no payload
    [150, 0, 2, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 'Port Scan'],
    # Brute Force: Long duration, balanced steady packets
    [5000, 2000, 12, 30, 6000, 200, 200, 200, 30, 6000, 200, 200, 200, 'Brute Force'],
    # Botnet: Fast, highly asymmetrical (more Fwd than Bwd)
    [200, 50000, 60, 100, 8000, 80, 80, 80, 20, 2000, 100, 100, 100, 'Botnet']
]

# Multiply the 5 profiles by 20 to create a 100-row dataset
mock_data = data_profiles * 20 

columns = [
    'Flow Duration', 'Flow Bytes/s', 'Flow Packets/s',
    'Total Fwd Packets', 'Total Length of Fwd Packets', 'Fwd Packet Length Max', 'Fwd Packet Length Min', 'Fwd Packet Length Mean',
    'Total Backward Packets', 'Total Length of Bwd Packets', 'Bwd Packet Length Max', 'Bwd Packet Length Min', 'Bwd Packet Length Mean',
    'Label'
]

# Create the DataFrame and save to CSV
df = pd.DataFrame(mock_data, columns=columns)
df.to_csv('traffic_data.csv', index=False)
print("[*] Success! 'traffic_data.csv' has been generated in your folder.")
