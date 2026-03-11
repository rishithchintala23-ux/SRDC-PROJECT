import torch
import torch.nn as nn
from collections import Counter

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

# Run all samples through classifier
all_preds = []
all_true  = []

with torch.no_grad():
    for i in range(len(features)):
        encoded = features[i].unsqueeze(0)
        out     = classifier_t1(encoded)
        pred    = out.argmax(dim=1).item()
        all_preds.append(family_map[pred])
        all_true.append(family_names[i])

# Count predictions
print("="*50)
print("What families is the model predicting?")
print("="*50)
pred_counts = Counter(all_preds)
for family, count in pred_counts.most_common():
    print(f"  {family:<20} predicted {count} times")

print("\n" + "="*50)
print("What are the true family counts?")
print("="*50)
true_counts = Counter(all_true)
for family, count in true_counts.most_common():
    print(f"  {family:<20} true count: {count}")

print("\n" + "="*50)
print("Per family accuracy:")
print("="*50)
for family in family_map.values():
    true_indices = [i for i, f in enumerate(all_true) if f == family]
    if len(true_indices) == 0:
        continue
    correct = sum(1 for i in true_indices if all_preds[i] == family)
    print(f"  {family:<20} {correct}/{len(true_indices)} = {correct/len(true_indices)*100:.1f}%")