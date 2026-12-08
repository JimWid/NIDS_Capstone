from pathlib import Path

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report

from train import FEATURES, clean, load_cic

d = Path("data/cic-ids2017")
ddos = clean(load_cic(d / "Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv"))
scan = clean(load_cic(d / "Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv"))

model = RandomForestClassifier(
    n_estimators=100, max_depth=20, class_weight="balanced", n_jobs=-1, random_state=42
)
model.fit(ddos[FEATURES], ddos["y"])  # train on DDoS + its benign traffic

print("Trained on DDoS, tested on PortScan:")
print(classification_report(scan["y"], model.predict(scan[FEATURES]),
                            target_names=["benign", "malicious"], digits=4))