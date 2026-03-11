import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import train_test_split
from collections import Counter

print("="*50)
print("Fixing Task 1 - Family Classification")
print("="*50)

data = torch.load('encoded/all_encoded.pt', map_location='cpu')
features     = data['features'].reshape(len(data['features']), -1)
families     = data['families']  # correct 0-11 integers
family_names = data['family_names']

family_map = {
    0:'Goodware', 1:'Citroni', 2:'CryptLocker',
    3:'CryptoWall', 4:'KOLLAH', 5:'Kovter',
    6:'Locker', 7:'MATSNU', 8:'PGPCODER',
    9:'Reveton', 10:'TeslaCrypt', 11:'TrojanRansom'
}

# Convert families to tensor
y = torch.tensor(families).long()

print("Family distribution:")
for fint, name in family_map.items():
    count = (y == fint).sum().item()
    print(f"  {name:<20} {count}")

# Stratified split using correct family labels
indices = list(range(len(features)))
train_idx, test_idx = train_test_split(
    indices,
    test_size=0.2,
    stratify=families,
    random_state=42
)

X_train = features[train_idx].float()
y_train = y[train_idx]
X_test  = features[test_idx].float()
y_test  = y[test_idx]

print(f"\nTrain: {len(X_train)} | Test: {len(X_test)}")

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
criterion = nn.CrossEntropyLoss()
optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=0.01)
scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=50)

train_dataset = TensorDataset(X_train, y_train)
train_loader  = DataLoader(train_dataset, batch_size=32, shuffle=True)

best_score = 0
best_epoch = 0
no_improve = 0
patience   = 10

print("\nTraining...")
for epoch in range(50):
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
        print(f"  Epoch {epoch+1}/50 | Loss: {avg_loss:.4f} | BalAcc: {score:.4f}")

    if score > best_score:
        best_score = score
        best_epoch = epoch + 1
        torch.save(model.state_dict(), 'models/task1_fixed_best.pt')
        no_improve = 0
    else:
        no_improve += 1

    if no_improve >= patience:
        print(f"  Early stopping at epoch {epoch+1}")
        break

# Final evaluation
model.load_state_dict(torch.load('models/task1_fixed_best.pt'))
model.eval()
with torch.no_grad():
    preds  = model(X_test).argmax(dim=1).numpy()
    y_true = y_test.numpy()

bal_acc = balanced_accuracy_score(y_true, preds)
print(f"\nBest epoch: {best_epoch}")
print(f"Balanced Accuracy: {bal_acc*100:.2f}%")

print("\nPer-family accuracy:")
for fint, fname in family_map.items():
    mask = y_true == fint
    if mask.sum() == 0:
        continue
    acc = (preds[mask] == y_true[mask]).mean()
    print(f"  {fname:<20} {acc*100:.1f}%")

print("\n✅ Fixed model saved to models/task1_fixed_best.pt")