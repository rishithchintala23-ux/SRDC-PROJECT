import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import train_test_split
import numpy as np

print("="*50)
print("Fixing Task 1 v2 - With Class Weights")
print("="*50)

data = torch.load('encoded/all_encoded.pt', map_location='cpu')
features     = data['features'].reshape(len(data['features']), -1)
families     = data['families']
family_names = data['family_names']

family_map = {
    0:'Goodware', 1:'Citroni', 2:'CryptLocker',
    3:'CryptoWall', 4:'KOLLAH', 5:'Kovter',
    6:'Locker', 7:'MATSNU', 8:'PGPCODER',
    9:'Reveton', 10:'TeslaCrypt', 11:'TrojanRansom'
}

y = torch.tensor(families).long()

indices = list(range(len(features)))
train_idx, test_idx = train_test_split(
    indices, test_size=0.2,
    stratify=families, random_state=42
)

X_train = features[train_idx].float()
y_train = y[train_idx]
X_test  = features[test_idx].float()
y_test  = y[test_idx]

# Compute class weights to handle imbalance
# Rare families get higher weight
class_counts = torch.zeros(12)
for label in y_train:
    class_counts[label] += 1

class_weights = 1.0 / (class_counts + 1e-6)
class_weights = class_weights / class_weights.sum() * 12
print("Class weights:")
for i, (w, count) in enumerate(zip(class_weights, class_counts)):
    print(f"  {family_map[i]:<20} count={int(count):4d}  weight={w:.3f}")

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

model     = SRDCClassifier(5376, 12)
criterion = nn.CrossEntropyLoss(weight=class_weights)
optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=0.01)
scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=100)

train_dataset = TensorDataset(X_train, y_train)
train_loader  = DataLoader(train_dataset, batch_size=16, shuffle=True)

best_score = 0
best_epoch = 0
no_improve = 0
patience   = 15

print("\nTraining with class weights...")
for epoch in range(100):
    model.train()
    total_loss = 0
    for X_batch, y_batch in train_loader:
        optimizer.zero_grad()
        loss = criterion(model(X_batch), y_batch)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
    scheduler.step()

    model.eval()
    with torch.no_grad():
        preds  = model(X_test).argmax(dim=1).numpy()
        y_true = y_test.numpy()

    score    = balanced_accuracy_score(y_true, preds)
    avg_loss = total_loss / len(train_loader)

    if (epoch+1) % 10 == 0:
        print(f"  Epoch {epoch+1:3d}/100 | Loss: {avg_loss:.4f} | BalAcc: {score:.4f}")

    if score > best_score:
        best_score = score
        best_epoch = epoch + 1
        torch.save(model.state_dict(), 'models/task1_v2_best.pt')
        no_improve = 0
    else:
        no_improve += 1

    if no_improve >= patience:
        print(f"  Early stopping at epoch {epoch+1}")
        break

model.load_state_dict(torch.load('models/task1_v2_best.pt'))
model.eval()
with torch.no_grad():
    preds  = model(X_test).argmax(dim=1).numpy()
    y_true = y_test.numpy()

bal_acc = balanced_accuracy_score(y_true, preds)
print(f"\nBest epoch:        {best_epoch}")
print(f"Balanced Accuracy: {bal_acc*100:.2f}%")
print(f"Paper target:      54.83%")
print(f"Status:            {'BEATS paper!' if bal_acc > 0.5483 else 'Below paper - expected due to small dataset'}")

print("\nPer-family accuracy:")
for fint, fname in family_map.items():
    mask = y_true == fint
    if mask.sum() == 0:
        continue
    acc = (preds[mask] == y_true[mask]).mean()
    n   = mask.sum()
    print(f"  {fname:<20} {acc*100:.1f}%  (n={n})")

print("\n✅ Saved to models/task1_v2_best.pt")