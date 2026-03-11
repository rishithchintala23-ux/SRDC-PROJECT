# ================================================
# SRDC FINAL DETECTOR
# Binary:  OUR model     (98.36% accuracy)
# Family:  Paper model   (43.90% bal accuracy)
# ================================================

import torch
import torch.nn as nn
import re
import os
from transformers import AutoModel, GPT2Tokenizer

print("="*60)
print("SRDC RANSOMWARE DETECTOR - FINAL VERSION")
print("Binary Detection:      OUR model   (98.36%)")
print("Family Classification: Paper model (43.90%)")
print("="*60)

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

class SRDCClassifierV2(nn.Module):
    def __init__(self, input_dim, num_classes):
        super().__init__()
        self.network = nn.Sequential(
            nn.Linear(input_dim, 2048),
            nn.BatchNorm1d(2048),
            nn.ReLU(),
            nn.Dropout(0.4),
            nn.Linear(2048, 1024),
            nn.BatchNorm1d(1024),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(1024, 512),
            nn.BatchNorm1d(512),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(512, 256),
            nn.BatchNorm1d(256),
            nn.ReLU(),
            nn.Linear(256, num_classes)
        )
    def forward(self, x):
        return self.network(x)

# Load GPT models
print("\nLoading GPT models...")
tokenizer   = GPT2Tokenizer.from_pretrained('gpt2')
tokenizer.pad_token = tokenizer.eos_token

# YOUR model for binary detection
gpt_own   = AutoModel.from_pretrained('models/my_srdc_gpt')
gpt_own.eval()

# Paper model for family classification
gpt_paper = AutoModel.from_pretrained('zhouce/RDC-GPT')
gpt_paper.eval()

print("✅ Both GPT models loaded!")

# Load classifiers
clf_binary = SRDCClassifier(5376, 2)
clf_binary.load_state_dict(torch.load('models/task2_fixed_best.pt', map_location='cpu'))
clf_binary.eval()

clf_family = SRDCClassifierV2(5376, 12)
clf_family.load_state_dict(torch.load('models/task1_paper_v2_best.pt', map_location='cpu'))
clf_family.eval()

# Load normalization stats for family model
data_b   = torch.load('encoded/paper_encoded.pt', map_location='cpu')
feat_b   = data_b['features'].reshape(len(data_b['features']), -1).float()
from sklearn.model_selection import train_test_split
train_idx, _ = train_test_split(
    list(range(len(feat_b))),
    test_size=0.2,
    stratify=data_b['families'],
    random_state=42
)
norm_mean = feat_b[train_idx].mean(dim=0)
norm_std  = feat_b[train_idx].std(dim=0) + 1e-8

print("✅ All classifiers loaded!")

def remove_wa_suffix(name):
    if len(name) > 1:
        if name.endswith('W') and name[-2].islower():
            return name[:-1]
        if name.endswith('A') and name[-2].islower():
            return name[:-1]
    return name

def camel_to_words(name):
    words = re.sub('([A-Z][a-z]+)', r' \1', name)
    words = re.sub('([A-Z]+)', r' \1', words)
    return words.strip().lower()

def process_feature(feat_name):
    if feat_name.startswith('API:'):
        api = feat_name.replace('API:', '')
        api = remove_wa_suffix(api)
        api = camel_to_words(api)
        return ('api', api)
    elif 'FILES:OPENED:' in feat_name:
        return ('files', f"opened file {feat_name.replace('FILES:OPENED:','')}")
    elif 'REG:OPENED:' in feat_name:
        return ('reg', f"opened registry {feat_name.replace('REG:OPENED:','')}")
    elif 'REG:DELETED:' in feat_name:
        return ('reg', f"deleted registry {feat_name.replace('REG:DELETED:','')}")
    elif 'DIR:CREATED:' in feat_name:
        return ('dir', f"created directory {feat_name.replace('DIR:CREATED:','')}")
    elif 'DROP:' in feat_name:
        return ('drop', f"dropped file {feat_name.replace('DROP:','')}")
    else:
        return ('other', feat_name)

def encode_features(raw_features, gpt_model):
    feature_dict = {
        'apiFeatures':[], 'filesFeatures':[],
        'filesExtFeatures':[], 'regFeatures':[],
        'dirFeatures':[], 'dropFeatures':[], 'strFeatures':[]
    }
    for feat in raw_features:
        cat, converted = process_feature(feat)
        if cat == 'api':
            feature_dict['apiFeatures'].append(converted)
        elif cat == 'files':
            feature_dict['filesFeatures'].append(converted)
        elif cat == 'reg':
            feature_dict['regFeatures'].append(converted)
        elif cat == 'dir':
            feature_dict['dirFeatures'].append(converted)
        elif cat == 'drop':
            feature_dict['dropFeatures'].append(converted)

    for key in feature_dict:
        feature_dict[key] = ' , '.join(feature_dict[key]) or 'no activity'

    feature_cols = [
        'apiFeatures', 'filesFeatures', 'filesExtFeatures',
        'regFeatures', 'dirFeatures', 'dropFeatures', 'strFeatures'
    ]

    all_vectors = []
    for col in feature_cols:
        text   = feature_dict[col]
        inputs = tokenizer(
            text, return_tensors='pt',
            truncation=True, max_length=1024, padding=True
        )
        with torch.no_grad():
            out        = gpt_model(**inputs)
            last_token = out.last_hidden_state[:, -1, :]
        all_vectors.append(last_token)

    return torch.cat(all_vectors, dim=1)

def detect(raw_features, sample_name="Unknown"):
    print(f"\n{'='*60}")
    print(f"Analyzing: {sample_name}")
    print(f"{'='*60}")

    # Step 1: Binary detection with OUR model
    encoded_own = encode_features(raw_features, gpt_own)
    with torch.no_grad():
        out_bin   = clf_binary(encoded_own)
        probs_bin = torch.softmax(out_bin, dim=1)
        pred_bin  = out_bin.argmax(dim=1).item()

    is_ransomware = pred_bin == 1
    conf_binary   = probs_bin[0][pred_bin].item()

    if not is_ransomware:
        print(f"VERDICT:    GOODWARE ✅")
        print(f"Confidence: {conf_binary*100:.1f}%")
        print(f"Action:     Program appears safe")
        return {'verdict': 'GOODWARE', 'confidence': conf_binary, 'family': 'N/A'}

    # Step 2: Family classification with Paper model
    encoded_paper = encode_features(raw_features, gpt_paper)
    encoded_norm  = (encoded_paper - norm_mean) / norm_std

    with torch.no_grad():
        out_fam   = clf_family(encoded_norm)
        probs_fam = torch.softmax(out_fam, dim=1)
        pred_fam  = out_fam.argmax(dim=1).item()

    family_name = family_map.get(pred_fam, 'Unknown')
    conf_family = probs_fam[0][pred_fam].item()

    print(f"VERDICT:    RANSOMWARE DETECTED 🚨")
    print(f"Confidence: {conf_binary*100:.1f}%")
    print(f"Family:     {family_name} ({conf_family*100:.1f}% confidence)")
    print(f"Action:     ISOLATE THIS MACHINE IMMEDIATELY!")
    print(f"            Do not pay ransom.")
    print(f"            Restore from clean backup.")

    return {
        'verdict':    'RANSOMWARE',
        'confidence': conf_binary,
        'family':     family_name
    }

# ─────────────────────────────────────────
# TEST WITH REAL DATASET SAMPLES
# ─────────────────────────────────────────
print("\n" + "="*60)
print("TESTING WITH REAL DATASET SAMPLES")
print("="*60)

data     = torch.load('encoded/all_encoded.pt', map_location='cpu')
features = data['features'].reshape(len(data['features']), -1)
labels   = data['labels']
fnames   = data['family_names']

def detect_from_encoded_own(idx):
    encoded = features[idx].unsqueeze(0).float()
    true_family = fnames[idx]
    true_binary = labels[idx].item()

    with torch.no_grad():
        out_bin   = clf_binary(encoded)
        probs_bin = torch.softmax(out_bin, dim=1)
        pred_bin  = out_bin.argmax(dim=1).item()

    is_ransomware = pred_bin == 1
    conf          = probs_bin[0][pred_bin].item()
    correct       = (is_ransomware == (true_binary > 0))

    print(f"  Sample #{idx:<4} True: {true_family:<15} "
          f"Pred: {'RANSOMWARE' if is_ransomware else 'GOODWARE':<10} "
          f"Conf: {conf*100:.1f}%  "
          f"{'✅' if correct else '❌'}")

print("\nGoodware samples:")
good_idx = [i for i, f in enumerate(fnames) if f == 'Goodware'][:5]
for idx in good_idx:
    detect_from_encoded_own(idx)

print("\nRansomware samples:")
ransom_idx = [i for i, f in enumerate(fnames) if f != 'Goodware'][:5]
for idx in ransom_idx:
    detect_from_encoded_own(idx)