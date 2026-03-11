import torch
import torch.nn as nn
import re
import os
from transformers import AutoModel, AutoTokenizer

family_map = {
    0:'Goodware', 1:'Citroni', 2:'CryptLocker',
    3:'CryptoWall', 4:'KOLLAH', 5:'Kovter',
    6:'Locker', 7:'MATSNU', 8:'PGPCODER',
    9:'Reveton', 10:'TeslaCrypt', 11:'TrojanRansom'
}

print("Loading models...")

tokenizer = AutoTokenizer.from_pretrained('models/my_srdc_gpt')
gpt_model = AutoModel.from_pretrained('models/my_srdc_gpt')
tokenizer.pad_token = tokenizer.eos_token
gpt_model.eval()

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

print("All models loaded!")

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

def encode_one_sample(feature_dict):
    feature_cols = [
        'apiFeatures', 'filesFeatures', 'filesExtFeatures',
        'regFeatures', 'dirFeatures', 'dropFeatures', 'strFeatures'
    ]
    all_vectors = []
    for col in feature_cols:
        text = feature_dict.get(col, 'no activity')
        if not text or len(str(text).strip()) == 0:
            text = 'no activity'
        inputs = tokenizer(
            text,
            return_tensors='pt',
            truncation=True,
            max_length=1024,
            padding=True
        )
        with torch.no_grad():
            outputs = gpt_model(**inputs)
            last_token = outputs.last_hidden_state[:, -1, :]
        all_vectors.append(last_token)
    return torch.cat(all_vectors, dim=1)

def detect(raw_features):
    print("\n" + "="*50)
    print("Analyzing program behavior...")

    feature_dict = {
        'apiFeatures': [], 'filesFeatures': [],
        'filesExtFeatures': [], 'regFeatures': [],
        'dirFeatures': [], 'dropFeatures': [], 'strFeatures': []
    }

    for feat in raw_features:
        category, converted = process_feature(feat)
        if category == 'api':
            feature_dict['apiFeatures'].append(converted)
        elif category == 'files':
            feature_dict['filesFeatures'].append(converted)
        elif category == 'reg':
            feature_dict['regFeatures'].append(converted)
        elif category == 'dir':
            feature_dict['dirFeatures'].append(converted)
        elif category == 'drop':
            feature_dict['dropFeatures'].append(converted)

    for key in feature_dict:
        feature_dict[key] = ' , '.join(feature_dict[key])

    encoded = encode_one_sample(feature_dict)

    with torch.no_grad():
        out_t2   = classifier_t2(encoded)
        probs_t2 = torch.softmax(out_t2, dim=1)
        pred_t2  = out_t2.argmax(dim=1).item()

    is_ransomware  = pred_t2 == 1
    confidence_t2  = probs_t2[0][pred_t2].item()
    family_name    = 'Goodware'
    confidence_t1  = 0.0

    if is_ransomware:
        with torch.no_grad():
            out_t1   = classifier_t1(encoded)
            probs_t1 = torch.softmax(out_t1, dim=1)
            pred_t1  = out_t1.argmax(dim=1).item()
        family_name   = family_map.get(pred_t1, 'Unknown')
        confidence_t1 = probs_t1[0][pred_t1].item()

    print("="*50)
    print("DETECTION RESULT")
    print("="*50)
    if is_ransomware:
        print(f"RANSOMWARE DETECTED")
        print(f"Confidence:  {confidence_t2*100:.1f}%")
        print(f"Family:      {family_name}")
        print(f"Fam Conf:    {confidence_t1*100:.1f}%")
        print(f"ACTION:      Isolate this machine immediately!")
    else:
        print(f"GOODWARE - No ransomware detected")
        print(f"Confidence:  {confidence_t2*100:.1f}%")
    print("="*50)

    return {
        'is_ransomware': is_ransomware,
        'confidence': confidence_t2,
        'family': family_name
    }

print("\nTEST 1: Ransomware-like program")
detect([
    'API:GetSystemInfoW',
    'API:CreateRemoteThread',
    'API:CryptEncrypt',
    'API:CryptAcquireContextW',
    'API:FindFirstFileW',
    'API:FindNextFileW',
    'API:DeleteFileW',
    'API:MoveFileExW',
    'API:OpenProcessToken',
    'API:AdjustTokenPrivileges',
    'API:RegOpenKeyExW',
    'API:RegSetValueExW',
    'FILES:OPENED:C:\\Users\\victim\\Documents\\report.docx',
    'FILES:OPENED:C:\\Users\\victim\\Pictures\\photo.jpg',
    'FILES:OPENED:C:\\Users\\victim\\Desktop\\taxes.xlsx',
    'REG:OPENED:HKEY_LOCAL_MACHINE\\SYSTEM\\CurrentControlSet\\Services',
    'REG:DELETED:HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Windows\\Backup',
    'REG:OPENED:HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\Run',
    'DIR:CREATED:C:\\Users\\victim\\Documents\\encrypted',
    'DROP:C:\\Users\\victim\\Desktop\\HOW_TO_DECRYPT.txt',
    'DROP:C:\\Users\\victim\\Documents\\HOW_TO_DECRYPT.txt',
])

print("\nTEST 2: Normal program (text editor)")
detect([
    'API:CreateWindowExW',
    'API:ShowWindow',
    'API:GetMessageW',
    'API:DispatchMessageW',
    'API:LoadLibraryW',
    'API:GetProcAddress',
    'API:RegOpenKeyExW',
    'API:RegQueryValueExW',
    'API:CreateFileW',
    'API:ReadFile',
    'API:WriteFile',
    'API:CloseHandle',
    'API:GetTempPathW',
    'API:GetModuleFileNameW',
    'FILES:OPENED:C:\\Users\\user\\Documents\\myfile.txt',
    'FILES:OPENED:C:\\Program Files\\MyEditor\\settings.ini',
    'REG:OPENED:HKEY_CURRENT_USER\\Software\\MyEditor\\Settings',
    'REG:OPENED:HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion',
])