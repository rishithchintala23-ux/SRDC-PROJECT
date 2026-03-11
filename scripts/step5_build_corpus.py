# ================================================
# SRDC PROJECT - Step 5: Build Pre-training Corpus
# ================================================

import json
import os

print("="*60)
print("SRDC PROJECT - Step 5: Build Pre-training Corpus")
print("="*60)

# ─────────────────────────────────────────
# PART 1: Load and inspect the corpus
# ─────────────────────────────────────────
print("\n📂 Loading train_data.json...")

with open('corpus/train_data.json', 'r', 
          encoding='utf-8') as f:
    corpus_data = json.load(f)

print(f"✅ Loaded corpus")
print(f"   Type: {type(corpus_data)}")
print(f"   Total items: {len(corpus_data)}")

# ─────────────────────────────────────────
# PART 2: Inspect structure
# We need to understand what each item
# looks like before we process it
# ─────────────────────────────────────────
print("\n📋 Inspecting first 3 items:")
for i in range(min(3, len(corpus_data))):
    item = corpus_data[i]
    print(f"\n  Item {i+1}:")
    print(f"  Type: {type(item)}")
    if isinstance(item, dict):
        print(f"  Keys: {list(item.keys())}")
        for key, val in item.items():
            preview = str(val)[:100]
            print(f"  {key}: {preview}")
    elif isinstance(item, str):
        print(f"  Content: {item[:150]}")

# ─────────────────────────────────────────
# PART 3: Extract text from corpus
# Convert to plain text format
# GPT-2 training needs plain text
# ─────────────────────────────────────────
print("\n⚙️  Extracting text from corpus...")

corpus_texts = []

for item in corpus_data:
    if isinstance(item, dict):
        # Try common key names
        text = (item.get('text') or 
                item.get('content') or 
                item.get('description') or
                item.get('output') or
                item.get('input') or
                str(item))
    elif isinstance(item, str):
        text = item
    else:
        text = str(item)
    
    # Only add if text is meaningful
    text = text.strip()
    if len(text) > 20:
        corpus_texts.append(text)

print(f"✅ Extracted {len(corpus_texts)} text items")

# ─────────────────────────────────────────
# PART 4: Show statistics
# ─────────────────────────────────────────
lengths = [len(t) for t in corpus_texts]
avg_length = sum(lengths) / len(lengths)
min_length = min(lengths)
max_length = max(lengths)

print(f"\n📊 Corpus Statistics:")
print(f"   Total items:      {len(corpus_texts)}")
print(f"   Average length:   {avg_length:.0f} characters")
print(f"   Shortest item:    {min_length} characters")
print(f"   Longest item:     {max_length} characters")

# ─────────────────────────────────────────
# PART 5: Show sample texts
# ─────────────────────────────────────────
print(f"\n📋 Sample corpus texts:")
for i, text in enumerate(corpus_texts[:3]):
    print(f"\n  Sample {i+1}:")
    print(f"  {text[:300]}")
    print(f"  ...")

# ─────────────────────────────────────────
# PART 6: Save as plain text file
# This is what GPT-2 training will read
# Each item separated by blank line
# ─────────────────────────────────────────
print(f"\n💾 Saving corpus as plain text...")

os.makedirs('corpus', exist_ok=True)

with open('corpus/pretrain_corpus.txt', 
          'w', encoding='utf-8') as f:
    for text in corpus_texts:
        f.write(text.strip())
        f.write('\n\n')  # blank line between items

print(f"✅ Saved corpus/pretrain_corpus.txt")

# Check file size
size = os.path.getsize('corpus/pretrain_corpus.txt')
print(f"   File size: {size/1024/1024:.1f} MB")
print(f"   Total items: {len(corpus_texts)}")

print("\n" + "="*60)
print("Step 5 COMPLETE!")
print("Corpus is ready for GPT-2 training!")
print("Next step: python scripts/step6_train_gpt2.py")
print("But Step 6 runs on GOOGLE COLAB not here!")
print("="*60)