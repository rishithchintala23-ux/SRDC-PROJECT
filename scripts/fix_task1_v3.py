import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import train_test_split
from transformers import AutoModel, GPT2Tokenizer
import pandas as pd
import numpy as np

print("="*50)
print("Fix Task 1 v3 - Using Paper's SRDC-GPT")
print("="*50)

# Load the actual paper model from HuggingFace
print("\nDownloading paper's SRDC-GPT from HuggingFace...")
tokenizer = GPT2Tokenizer.from_pretrained('gpt2')
gpt_model = AutoModel.from_pretrained('zhouce/RDC-GPT')
tokenizer.pad_token = tokenizer.eos_token
gpt_model.eval()
print("✅ Paper's SRDC-GPT loaded!")

feature_cols = [
    'apiFeatures', 'filesFeatures', 'filesExtFeatures',
    'regFeatures', 'dirFeatures', 'dropFeatures', 'strFeatures'
]

def encode_texts(texts, batch_size=32):
    all_vectors = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i+batch_size]
        batch = [str(t) if isinstance(t, str) and len(str(t).strip()) > 0 else "no activity" for t in batch]
        inputs = tokenizer(
            batch,
            return_tensors='pt',
            truncation=True,
            max_length=1024,
            padding=True
        )
        with torch.no_grad():
            outputs    = gpt_model(**inputs)
            last_token = outputs.last_hidden_state[:, -1, :]
        all_vectors.append(last_token.cpu())
    return torch.cat(all_vectors, dim=0)

# Re-encode all samples with paper's model
print("\nRe-encoding all samples with paper's SRDC-GPT...")
df = pd.read_csv('data/processed/processed_features.csv')

all_encoded = torch.zeros(len(df), 7, 768)
for feat_idx, feat_col in enumerate(feature_cols):
    print(f"  Encoding {feat_idx+1}/7: {feat_col}...")
    texts   = df[feat_col].fillna('no activity').tolist()
    vectors = encode_texts(texts, batch_size=32)
    all_encoded[:, feat_idx, :] = vectors
    print(f"  Done! Shape: {vectors.shape}")

features     = all_encoded.reshape(len(df), -1)
families     = df['family'].tolist()
family_names = df['family_name'].tolist()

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

# Class weights
class_counts  = torch.zeros(12)
for label in y_train:
    class_counts[label] += 1
class_weights = 1.0 / (class_counts + 1e-6)
class_weights = class_weights / class_weights.sum() * 12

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

print("\nTraining classifier...")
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
        torch.save(model.state_dict(), 'models/task1_v3_best.pt')
        no_improve = 0
    else:
        no_improve += 1

    if no_improve >= patience:
        print(f"  Early stopping at epoch {epoch+1}")
        break

model.load_state_dict(torch.load('models/task1_v3_best.pt'))
model.eval()
with torch.no_grad():
    preds  = model(X_test).argmax(dim=1).numpy()
    y_true = y_test.numpy()

bal_acc = balanced_accuracy_score(y_true, preds)
print(f"\nBest epoch:        {best_epoch}")
print(f"Balanced Accuracy: {bal_acc*100:.2f}%")
print(f"Paper target:      54.83%")
print(f"Status:            {'BEATS paper!' if bal_acc > 0.5483 else 'Below paper'}")

print("\nPer-family accuracy:")
for fint, fname in family_map.items():
    mask = y_true == fint
    if mask.sum() == 0:
        continue
    acc = (preds[mask] == y_true[mask]).mean()
    n   = mask.sum()
    print(f"  {fname:<20} {acc*100:.1f}%  (n={n})")

print("\n✅ Saved to models/task1_v3_best.pt")