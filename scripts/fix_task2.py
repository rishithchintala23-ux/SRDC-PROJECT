import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import accuracy_score, f1_score, classification_report
from sklearn.model_selection import train_test_split

print("="*50)
print("Fixing Task 2 - Binary Detection")
print("="*50)

# Load data
data = torch.load('encoded/all_encoded.pt', map_location='cpu')
features     = data['features'].reshape(len(data['features']), -1)
labels       = data['labels']
family_names = data['family_names']

# Binary labels: 0=goodware, 1=ransomware
binary_labels = (labels > 0).long()

# THIS TIME: proper stratified split
# Include ALL families in both train and test
# so model sees goodware in both splits
indices = list(range(len(features)))
train_idx, test_idx = train_test_split(
    indices,
    test_size=0.2,
    stratify=binary_labels.numpy(),
    random_state=42
)

X_train = features[train_idx].float()
y_train = binary_labels[train_idx].long()
X_test  = features[test_idx].float()
y_test  = binary_labels[test_idx].long()

print(f"Train: {len(X_train)} samples")
print(f"Test:  {len(X_test)} samples")
print(f"Train goodware:   {(y_train==0).sum().item()}")
print(f"Train ransomware: {(y_train==1).sum().item()}")
print(f"Test  goodware:   {(y_test==0).sum().item()}")
print(f"Test  ransomware: {(y_test==1).sum().item()}")

# Build classifier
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

model = SRDCClassifier(5376, 2)
criterion = nn.CrossEntropyLoss()
optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=0.01)
scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=50)

train_dataset = TensorDataset(X_train, y_train)
train_loader  = DataLoader(train_dataset, batch_size=32, shuffle=True)

best_f1    = 0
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

    f1 = f1_score(y_true, preds, average='weighted')

    if (epoch+1) % 10 == 0:
        avg_loss = total_loss / len(train_loader)
        print(f"  Epoch {epoch+1}/50 | Loss: {avg_loss:.4f} | F1: {f1:.4f}")

    if f1 > best_f1:
        best_f1    = f1
        best_epoch = epoch + 1
        torch.save(model.state_dict(), 'models/task2_fixed_best.pt')
        no_improve = 0
    else:
        no_improve += 1

    if no_improve >= patience:
        print(f"  Early stopping at epoch {epoch+1}")
        break

# Final evaluation
model.load_state_dict(torch.load('models/task2_fixed_best.pt'))
model.eval()
with torch.no_grad():
    preds  = model(X_test).argmax(dim=1).numpy()
    y_true = y_test.numpy()

acc = accuracy_score(y_true, preds)
f1  = f1_score(y_true, preds, average='weighted')

print(f"\nBest epoch: {best_epoch}")
print(f"Accuracy:   {acc:.4f}")
print(f"F1 Score:   {f1:.4f}")
print("\nClassification Report:")
print(classification_report(y_true, preds,
      target_names=['Goodware', 'Ransomware']))

print("✅ Fixed model saved to models/task2_fixed_best.pt")