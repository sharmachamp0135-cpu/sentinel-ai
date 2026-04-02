import random
import csv
import os

def generate_mock_data():
    random.seed(42)
    num_rows = 100
    
    features = [
        'Flow Duration',
        'Total Fwd Packets',
        'Total Backward Packets',
        'Total Length of Fwd Packets',
        'Total Length of Bwd Packets',
        'Fwd Packet Length Max',
        'Fwd Packet Length Min',
        'Fwd Packet Length Mean',
        'Bwd Packet Length Max',
        'Bwd Packet Length Min',
        'Bwd Packet Length Mean',
        'Flow Bytes/s',
        'Flow Packets/s',
        'Label'
    ]
    
    labels = ['Normal', 'DoS', 'Port Scan', 'Brute Force', 'Botnet']
    
    with open('data/traffic_data.csv', 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(features)
        
        # Ensure all classes are represented at least once
        assigned_labels = labels + [random.choice(labels) for _ in range(num_rows - len(labels))]
        random.shuffle(assigned_labels)
        
        for i in range(num_rows):
            row = [
                round(random.uniform(10.0, 10000000.0), 2),
                random.randint(1, 1000),
                random.randint(0, 1000),
                round(random.uniform(0.0, 50000.0), 2),
                round(random.uniform(0.0, 50000.0), 2),
                round(random.uniform(0.0, 1500.0), 2),
                round(random.uniform(0.0, 100.0), 2),
                round(random.uniform(0.0, 500.0), 2),
                round(random.uniform(0.0, 1500.0), 2),
                round(random.uniform(0.0, 100.0), 2),
                round(random.uniform(0.0, 500.0), 2),
                round(random.uniform(0.0, 100000.0), 2),
                round(random.uniform(0.0, 10000.0), 2),
                assigned_labels[i]
            ]
            writer.writerow(row)
            
    print("Mock data generated successfully at data/traffic_data.csv")

if __name__ == '__main__':
    generate_mock_data()
