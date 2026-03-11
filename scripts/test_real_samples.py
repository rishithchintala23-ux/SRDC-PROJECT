import torch
import torch.nn as nn
import pandas as pd

print("="*50)
print("Testing with REAL dataset samples")
print("="*50)

# Load encoded features (real data)
data = torch.load('encoded/all_encoded.pt', map_location='cpu')
features     = data['features'].reshape(len(data['features']), -1)
labels       = data['labels']
family_names = data['family_names']

family_map = {
    0:'Goodware', 1:'Citroni', 2:'CryptLocker',
    3:'CryptoWall', 4:'KOLLAH', 5:'Kovter',
    6:'Locker', 7:'MATSNU', 8:'PGPCODER',
    9:'Reveton', 10:'TeslaCrypt', 11:'TrojanRansom'
}

# Load classifiers
class SRDCClassifier(nn.Module):
    def __init__(self, input_dim, num_classes):
        super().__init__()
        self.network = nn.Sequential(
            nn.Linear(input_dim, 1024),
            nn.BatchNorm1d(1024),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(1024, 512),
            nn.BatchNorm1d(512),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(512, num_classes)
        )
    def forward(self, x):
        return self.network(x)

classifier_t1 = SRDCClassifier(5376, 12)
classifier_t1.load_state_dict(torch.load('models/task1_classifier_best.pt', map_location='cpu'))
classifier_t1.eval()

classifier_t2 = SRDCClassifier(5376, 2)
classifier_t2.load_state_dict(torch.load('models/task2_fixed_best.pt', map_location='cpu'))
classifier_t2.eval()

print("Models loaded!")

def detect_from_encoded(sample_idx):
    encoded = features[sample_idx].unsqueeze(0)
    true_label = labels[sample_idx].item()
    true_family = family_names[sample_idx]

    with torch.no_grad():
        out_t2   = classifier_t2(encoded)
        probs_t2 = torch.softmax(out_t2, dim=1)
        pred_t2  = out_t2.argmax(dim=1).item()

    is_ransomware = pred_t2 == 1
    confidence_t2 = probs_t2[0][pred_t2].item()

    family_pred   = 'Goodware'
    confidence_t1 = 0.0
    if is_ransomware:
        with torch.no_grad():
            out_t1   = classifier_t1(encoded)
            probs_t1 = torch.softmax(out_t1, dim=1)
            pred_t1  = out_t1.argmax(dim=1).item()
        family_pred   = family_map.get(pred_t1, 'Unknown')
        confidence_t1 = probs_t1[0][pred_t1].item()

    correct = (
        (is_ransomware and true_label > 0) or
        (not is_ransomware and true_label == 0)
    )

    print(f"\nSample #{sample_idx}")
    print(f"  True:      {true_family}")
    print(f"  Predicted: {'RANSOMWARE - ' + family_pred if is_ransomware else 'GOODWARE'}")
    print(f"  Confidence:{confidence_t2*100:.1f}%")
    print(f"  Result:    {'CORRECT' if correct else 'WRONG'}")

# Test 5 goodware samples
print("\n--- GOODWARE SAMPLES ---")
goodware_indices = [i for i, f in enumerate(family_names) if f == 'Goodware'][:5]
for idx in goodware_indices:
    detect_from_encoded(idx)

# Test 5 ransomware samples
print("\n--- RANSOMWARE SAMPLES ---")
ransomware_indices = [i for i, f in enumerate(family_names) if f != 'Goodware'][:5]
for idx in ransomware_indices:
    detect_from_encoded(idx)