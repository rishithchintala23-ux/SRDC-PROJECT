import torch
from sklearn.metrics import balanced_accuracy_score
import torch.nn as nn
from sklearn.model_selection import train_test_split

data = torch.load('encoded/all_encoded.pt', map_location='cpu')
features     = data['features'].reshape(len(data['features']), -1)
labels       = data['labels']
family_names = data['family_names']
families     = data['families']

indices = list(range(len(features)))
train_idx, test_idx = train_test_split(
    indices, test_size=0.2,
    stratify=families, random_state=42
)

X_train = features[train_idx].float()
y_train = labels[train_idx].long()
X_test  = features[test_idx].float()
y_test  = labels[test_idx].long()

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

model = SRDCClassifier(5376, 12)
model.load_state_dict(torch.load('models/task1_classifier_best.pt', map_location='cpu'))
model.eval()

with torch.no_grad():
    pred_train = model(X_train).argmax(dim=1).numpy()
    pred_test  = model(X_test).argmax(dim=1).numpy()

train_acc = balanced_accuracy_score(y_train.numpy(), pred_train)
test_acc  = balanced_accuracy_score(y_test.numpy(), pred_test)

print('='*50)
print('OVERFITTING CHECK')
print('='*50)
print(f'Train Balanced Accuracy: {train_acc*100:.2f}%')
print(f'Test  Balanced Accuracy: {test_acc*100:.2f}%')
print(f'Difference:              {(train_acc-test_acc)*100:.2f}%')
print()
if abs(train_acc - test_acc) < 0.05:
    print('NO OVERFITTING - Train and test are very close')
elif abs(train_acc - test_acc) < 0.10:
    print('SLIGHT OVERFITTING - Small gap between train and test')
else:
    print('OVERFITTING DETECTED - Big gap between train and test')
print('='*50)