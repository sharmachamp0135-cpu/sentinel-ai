# Data Dictionary & Preprocessing Guide (CICIDS2017)

## 1. Objective
The CICIDS2017 dataset contains over 70 features. To optimize memory, prevent data leakage, and ensure high model accuracy, the AI agent must strictly follow these data handling rules when building the `train_model.py` and `simulator.py` scripts.

## 2. Features to DROP (Leakage Prevention)
The following columns MUST be dropped before training the model. If the model learns these, it is memorizing the specific network rather than the attack behavior.
* `Flow ID`
* `Source IP`
* `Source Port`
* `Destination IP`
* `Destination Port`
* `Timestamp`

## 3. Features to KEEP (The ML Inputs)
The model should be trained on the behavioral flow metrics. Keep these continuous numerical features (ensure they are scaled using `StandardScaler`):
* `Flow Duration`
* `Total Fwd Packets`
* `Total Backward Packets`
* `Total Length of Fwd Packets`
* `Total Length of Bwd Packets`
* `Fwd Packet Length Max`
* `Fwd Packet Length Min`
* `Fwd Packet Length Mean`
* `Bwd Packet Length Max`
* `Bwd Packet Length Min`
* `Bwd Packet Length Mean`
* `Flow Bytes/s`
* `Flow Packets/s`

## 4. Target Variable Mapping (`Label` column)
The raw dataset contains many granular attack labels. Map them to our 5 core classes to simplify the prediction endpoint:
1. `BENIGN` -> **Normal**
2. `DoS Hulk`, `DoS GoldenEye`, `DoS slowloris`, `DoS Slowhttptest` -> **DoS**
3. `PortScan` -> **Port Scan**
4. `FTP-Patator`, `SSH-Patator` -> **Brute Force**
5. `Bot` -> **Botnet**
*(Drop any other minor classes like 'Web Attack' or 'Infiltration' for the scope of this demo).*

## 5. Mandatory Cleaning Steps
* **NaN Values:** Drop any rows containing `NaN` values.
* **Infinity Values:** Replace `np.inf` and `-np.inf` with `NaN`, then drop those rows. (The `Flow Bytes/s` column is notorious for this).