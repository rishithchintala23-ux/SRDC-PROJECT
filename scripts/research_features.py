"""Pure feature masking helpers for the offline research experiment."""

from itertools import combinations


STREAM_COUNT = 7


def withholding_patterns(count):
    if type(count) is not int or not 0 <= count <= 3:
        raise ValueError("withholding count must be between zero and three")
    return tuple(combinations(range(STREAM_COUNT), count))


def enhanced_features(blocks, available, withheld=()):
    """Return masked blocks plus mask bits, or None if no evidence is usable.

    Availability is explicit metadata. Unknown coverage stays separate from
    observed inactivity and is not inferred from numerical embeddings.
    """
    if len(blocks) != STREAM_COUNT or len(available) != STREAM_COUNT:
        raise ValueError("expected exactly seven streams")
    if any(type(bit) is not bool for bit in available):
        raise ValueError("expected explicit boolean availability")
    if any(type(index) is not int or not 0 <= index < STREAM_COUNT for index in withheld):
        raise ValueError("invalid withheld slot")
    if not blocks[0] or any(len(block) != len(blocks[0]) for block in blocks):
        raise ValueError("expected nonempty, equal-width compressed blocks")
    keep = tuple(bit and index not in withheld for index, bit in enumerate(available))
    if not any(keep):
        return None
    return tuple(value for block, present in zip(blocks, keep)
                 for value in (block if present else (0.0,) * len(block))) + tuple(map(int, keep))
