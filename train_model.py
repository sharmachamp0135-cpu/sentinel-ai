import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, accuracy_score
import joblib

# 1. Load the Data
print("[*] Loading traffic_data.csv...")
try:
    df = pd.read_csv('traffic_data.csv')
except FileNotFoundError:
    print("[!] Error: Make sure 'traffic_data.csv' is in the same folder as this script.")
    exit()

# 2. Separate Features (X) and Labels (y)
# We drop the 'Label' column to get our inputs, and keep only 'Label' for our answers
X = df.drop(columns=['Label'])
y = df['Label']

# 3. Split into Training and Testing sets
# 80% of data to train the model, 20% to test it blindly
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# 4. Initialize and Train "The Brain"
print("[*] Training the Random Forest Classifier...")
model = RandomForestClassifier(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

# 5. Evaluate the Model
print("[*] Evaluating model against test data...")
predictions = model.predict(X_test)
accuracy = accuracy_score(y_test, predictions)

print("\n=== Model Performance Report ===")
print(f"Accuracy: {accuracy * 100:.2f}%\n")
print(classification_report(y_test, predictions))

# 6. Save the Trained Model to Disk
# This .pkl file is the actual "Brain" that our backend API will load later
model_filename = 'sentinel_brain.pkl'
joblib.dump(model, model_filename)
print(f"[*] Success! Model saved as '{model_filename}'")