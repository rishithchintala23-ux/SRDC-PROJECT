# ================================================
# SRDC PROJECT - Step 3: Load and Understand Dataset
# ================================================

import pandas as pd
import os

print("="*60)
print("SRDC PROJECT - Step 3: Loading Dataset")
print("="*60)

# ─────────────────────────────────────────
# PART 1: Load the dataset
# ─────────────────────────────────────────
print("\n📂 Loading RansomwareData.csv...")

df = pd.read_csv(
    'data/ransomwaredataset2016-main/RansomwareData.csv',
    header=None,
    encoding='latin1'
)

print(f"✅ Loaded successfully!")
print(f"   Total rows (samples): {df.shape[0]}")
print(f"   Total columns: {df.shape[1]}")

# ─────────────────────────────────────────
# PART 2: Understand the columns
# The CSV has NO headers so we name them:
# Column 0 = sample ID
# Column 1 = label (1=ransomware, 0=goodware)
# Column 2 = family code (0-11)
# Column 3+ = behavior features (binary 0 or 1)
# ─────────────────────────────────────────
print("\n📋 Column Structure:")
print(f"   Column 0 = Sample ID")
print(f"   Column 1 = Label (1=ransomware, 0=goodware)")
print(f"   Column 2 = Family code (0-11)")
print(f"   Column 3 to {df.shape[1]-1} = Behavior features")

# ─────────────────────────────────────────
# PART 3: Load feature names
# VariableNames.txt tells us what each
# behavior feature column means
# ─────────────────────────────────────────
print("\n📂 Loading VariableNames.txt...")
with open('data/ransomwaredataset2016-main/VariableNames.txt',
          'r', encoding='latin1') as f:
    all_lines = f.read().splitlines()

# Skip first 3 lines (ID, Label, Family)
# These are already named manually
# Also clean the names by removing the number prefix
# Example: "4;API:GetSystemDirectoryA" → "API:GetSystemDirectoryA"
feature_names = []
for line in all_lines[3:]:
    # Each line looks like "4;API:GetSystemDirectoryA"
    # We only want the part after the semicolon
    if ';' in line:
        clean_name = line.split(';', 1)[1]
    else:
        clean_name = line
    feature_names.append(clean_name)

print(f"✅ Loaded {len(feature_names)} feature names")
print(f"\n   First 5 feature names:")
for name in feature_names[:5]:
    print(f"   - {name}")

print(f"✅ Loaded {len(feature_names)} feature names")
print(f"\n   First 5 feature names:")
for name in feature_names[:5]:
    print(f"   - {name}")

# ─────────────────────────────────────────
# PART 4: Give columns proper names
# ─────────────────────────────────────────
df.columns = ['sample_id', 'label', 'family'] + feature_names

print(f"\n✅ Columns named successfully")

# ─────────────────────────────────────────
# PART 5: Map family numbers to names
# 0=Goodware, 1=Citroni, etc.
# ─────────────────────────────────────────
family_map = {
    0:  'Goodware',
    1:  'Citroni',
    2:  'CryptLocker',
    3:  'CryptoWall',
    4:  'KOLLAH',
    5:  'Kovter',
    6:  'Locker',
    7:  'MATSNU',
    8:  'PGPCODER',
    9:  'Reveton',
    10: 'TeslaCrypt',
    11: 'TrojanRansom'
}

df['family_name'] = df['family'].map(family_map)

# ─────────────────────────────────────────
# PART 6: Show statistics
# ─────────────────────────────────────────
print("\n" + "="*60)
print("📊 DATASET STATISTICS")
print("="*60)

total = len(df)
ransomware = len(df[df['label'] == 1])
goodware = len(df[df['label'] == 0])

print(f"\n   Total samples:    {total}")
print(f"   Ransomware:       {ransomware}")
print(f"   Goodware:         {goodware}")

print(f"\n   Samples per family:")
print(f"   {'Family':<20} {'Count':>10} {'Type':>15}")
print(f"   {'-'*45}")

family_counts = df['family_name'].value_counts()
for family, count in family_counts.items():
    ftype = 'Goodware' if family == 'Goodware' else 'Ransomware'
    print(f"   {family:<20} {count:>10} {ftype:>15}")

# ─────────────────────────────────────────
# PART 7: Show sample rows
# ─────────────────────────────────────────
print(f"\n📋 First 3 samples preview:")
print(f"   {'ID':<10} {'Label':<10} {'Family':<15} {'Family Name':<15}")
print(f"   {'-'*50}")
for _, row in df.head(3).iterrows():
    print(f"   {row['sample_id']:<10} "
          f"{row['label']:<10} "
          f"{row['family']:<15} "
          f"{row['family_name']:<15}")

# ─────────────────────────────────────────
# PART 8: Save clean dataset
# ─────────────────────────────────────────
print(f"\n💾 Saving clean dataset...")

os.makedirs('data/processed', exist_ok=True)

# Save just the important columns for now
# (sample_id, label, family, family_name)
# We will add features in next step
df[['sample_id', 'label', 
    'family', 'family_name']].to_csv(
    'data/processed/dataset_info.csv',
    index=False
)

print(f"✅ Saved to data/processed/dataset_info.csv")

print("\n" + "="*60)
print("Step 3 COMPLETE!")
print("Next step: python scripts/step4_feature_processing.py")
print("="*60)