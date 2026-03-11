# ================================================
# SRDC PROJECT - Step 4: Feature Processing
# Convert raw feature names to readable English
# ================================================

import pandas as pd
import numpy as np
import re
import os
from tqdm import tqdm

print("="*60)
print("SRDC PROJECT - Step 4: Feature Processing")
print("="*60)

# ─────────────────────────────────────────
# PART 1: Load the full dataset
# ─────────────────────────────────────────
print("\n📂 Loading dataset...")

df = pd.read_csv(
    'data/ransomwaredataset2016-main/RansomwareData.csv',
    header=None,
    encoding='latin1'
)

# Load and clean feature names
with open('data/ransomwaredataset2016-main/VariableNames.txt',
          'r', encoding='latin1') as f:
    all_lines = f.read().splitlines()

feature_names = []
for line in all_lines[3:]:
    if ';' in line:
        clean_name = line.split(';', 1)[1]
    else:
        clean_name = line
    feature_names.append(clean_name)

# Name the columns
df.columns = ['sample_id', 'label', 'family'] + feature_names

# Add family names
family_map = {
    0:'Goodware', 1:'Citroni', 2:'CryptLocker',
    3:'CryptoWall', 4:'KOLLAH', 5:'Kovter',
    6:'Locker', 7:'MATSNU', 8:'PGPCODER',
    9:'Reveton', 10:'TeslaCrypt', 11:'TrojanRansom'
}
df['family_name'] = df['family'].map(family_map)

print(f"✅ Loaded {len(df)} samples")
print(f"✅ Found {len(feature_names)} features")

# ─────────────────────────────────────────
# PART 2: Define conversion functions
# ─────────────────────────────────────────
print("\n🔧 Setting up feature converters...")

def remove_wa_suffix(name):
    """
    Remove W or A suffix from API names
    These just mean encoding type, not functionality
    OpenServiceW → OpenService
    WriteConsoleA → WriteConsole
    """
    if len(name) > 1:
        if name.endswith('W') and name[-2].islower():
            return name[:-1]
        if name.endswith('A') and name[-2].islower():
            return name[:-1]
    return name

def camel_to_words(name):
    """
    Convert CamelCase to readable words
    GetSystemInfo → get system info
    CreateRemoteThread → create remote thread
    """
    # Insert space before capital letters
    words = re.sub('([A-Z][a-z]+)', r' \1', name)
    words = re.sub('([A-Z]+)', r' \1', words)
    return words.strip().lower()

def process_feature_name(feat_name):
    """
    Convert a raw feature name to readable English
    
    Examples:
    API:GetSystemInfoW    → get system info
    FILES:OPENED:C:\...  → Opened file C:\...
    REG:OPENED:HKEY_...  → Opened registry HKEY_...
    DIR:CREATED:C:\...   → Created directory C:\...
    """
    
    # ── API features ──
    if feat_name.startswith('API:'):
        api_name = feat_name.replace('API:', '')
        api_name = remove_wa_suffix(api_name)
        api_name = camel_to_words(api_name)
        return ('api', api_name)
    
    # ── FILE features ──
    elif 'FILES:OPENED:' in feat_name:
        path = feat_name.replace('FILES:OPENED:', '')
        return ('files', f'Opened file {path}')
    
    elif 'FILES:READ:' in feat_name:
        path = feat_name.replace('FILES:READ:', '')
        return ('files', f'Read file {path}')
    
    elif 'FILES:WRITE:' in feat_name:
        path = feat_name.replace('FILES:WRITE:', '')
        return ('files', f'Wrote file {path}')
    
    elif 'FILES:DELETE:' in feat_name:
        path = feat_name.replace('FILES:DELETE:', '')
        return ('files', f'Deleted file {path}')
    
    elif 'FILES:' in feat_name and 'EXT:' not in feat_name:
        rest = feat_name.replace('FILES:', '')
        return ('files', f'File operation {rest}')
    
    # ── FILE EXTENSION features ──
    elif 'FILES_EXT:' in feat_name or 'EXT:' in feat_name:
        ext = feat_name.split(':')[-1]
        return ('files_ext', f'File extension {ext}')
    
    # ── REGISTRY features ──
    elif 'REG:OPENED:' in feat_name:
        path = feat_name.replace('REG:OPENED:', '')
        return ('reg', f'Opened registry {path}')
    
    elif 'REG:DELETED:' in feat_name:
        path = feat_name.replace('REG:DELETED:', '')
        return ('reg', f'Deleted registry {path}')
    
    elif 'REG:WRITE:' in feat_name:
        path = feat_name.replace('REG:WRITE:', '')
        return ('reg', f'Modified registry {path}')
    
    elif 'REG:' in feat_name:
        rest = feat_name.replace('REG:', '')
        return ('reg', f'Registry operation {rest}')
    
    # ── DIRECTORY features ──
    elif 'DIR:CREATED:' in feat_name:
        path = feat_name.replace('DIR:CREATED:', '')
        return ('dir', f'Created directory {path}')
    
    elif 'DIR:ENUMERATED:' in feat_name:
        path = feat_name.replace('DIR:ENUMERATED:', '')
        return ('dir', f'Enumerated directory {path}')
    
    elif 'DIR:' in feat_name:
        rest = feat_name.replace('DIR:', '')
        return ('dir', f'Directory operation {rest}')
    
    # ── DROP features ──
    elif 'DROP:' in feat_name:
        path = feat_name.replace('DROP:', '')
        return ('drop', f'Dropped file {path}')
    
    # ── STRING features ──
    elif 'STR:' in feat_name:
        value = feat_name.replace('STR:', '')
        return ('str', f'String value {value}')
    
    # ── Unknown features ──
    else:
        return ('other', feat_name)

print("✅ Converters ready")

# ─────────────────────────────────────────
# PART 3: Show some examples
# so we can see what conversion looks like
# ─────────────────────────────────────────
print("\n📋 Conversion examples:")
print(f"{'Original':<40} {'Converted':<40}")
print("-"*80)

examples = feature_names[:10]
for feat in examples:
    category, converted = process_feature_name(feat)
    print(f"{feat:<40} {converted:<40}")

# ─────────────────────────────────────────
# PART 4: Process ALL samples
# For each sample, collect only the features
# that are active (value = 1)
# Group them by type
# Convert to readable English
# ─────────────────────────────────────────
print(f"\n⚙️  Processing all {len(df)} samples...")
print("This groups features by type and converts to English")
print("Please wait...\n")

processed_samples = []

for idx, row in tqdm(df.iterrows(), 
                      total=len(df),
                      desc="Processing"):
    
    # Start with basic info
    sample = {
        'sample_id':     row['sample_id'],
        'label':         row['label'],
        'family':        row['family'],
        'family_name':   row['family_name'],
        'apiFeatures':      [],
        'filesFeatures':    [],
        'filesExtFeatures': [],
        'regFeatures':      [],
        'dirFeatures':      [],
        'dropFeatures':     [],
        'strFeatures':      []
    }
    
    # Go through ALL 30967 feature columns
    # Only collect features where value = 1
    # (meaning this program DID this behavior)
    for feat_name in feature_names:
        if row[feat_name] == 1:
            category, converted = process_feature_name(feat_name)
            
            if category == 'api':
                sample['apiFeatures'].append(converted)
            elif category == 'files':
                sample['filesFeatures'].append(converted)
            elif category == 'files_ext':
                sample['filesExtFeatures'].append(converted)
            elif category == 'reg':
                sample['regFeatures'].append(converted)
            elif category == 'dir':
                sample['dirFeatures'].append(converted)
            elif category == 'drop':
                sample['dropFeatures'].append(converted)
            elif category == 'str':
                sample['strFeatures'].append(converted)
    
    # Join each feature list into one text string
    # This is what GPT-2 will read
    sample['apiFeatures']      = ' , '.join(sample['apiFeatures'])
    sample['filesFeatures']    = ' , '.join(sample['filesFeatures'])
    sample['filesExtFeatures'] = ' , '.join(sample['filesExtFeatures'])
    sample['regFeatures']      = ' , '.join(sample['regFeatures'])
    sample['dirFeatures']      = ' , '.join(sample['dirFeatures'])
    sample['dropFeatures']     = ' , '.join(sample['dropFeatures'])
    sample['strFeatures']      = ' , '.join(sample['strFeatures'])
    
    processed_samples.append(sample)

# ─────────────────────────────────────────
# PART 5: Save processed data
# ─────────────────────────────────────────
print("\n💾 Saving processed features...")

processed_df = pd.DataFrame(processed_samples)
processed_df.to_csv(
    'data/processed/processed_features.csv',
    index=False,
    encoding='utf-8'
)

print(f"✅ Saved {len(processed_df)} samples")

# ─────────────────────────────────────────
# PART 6: Show what the output looks like
# ─────────────────────────────────────────
print("\n📋 Sample output (first ransomware sample):")
ransomware_sample = processed_df[
    processed_df['label']==1
].iloc[0]

print(f"\n  Family: {ransomware_sample['family_name']}")
print(f"\n  API Features (first 200 chars):")
print(f"  {ransomware_sample['apiFeatures'][:200]}")
print(f"\n  REG Features (first 200 chars):")
print(f"  {ransomware_sample['regFeatures'][:200]}")
print(f"\n  FILE Features (first 200 chars):")
print(f"  {ransomware_sample['filesFeatures'][:200]}")

print("\n" + "="*60)
print("Step 4 COMPLETE!")
print("Output saved: data/processed/processed_features.csv")
print("Next step: python scripts/step5_build_corpus.py")
print("="*60)