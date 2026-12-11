"""Run with: python3 milestone3/test_direction.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from direction import stance, direction_score, OLD, NEW

CASES = [
    # queries (S3 and generic variants)
    ("original better", OLD),
    ("sequel worse", OLD),
    ("downgrade original", OLD),
    ("sequel better", NEW),
    ("original worse", NEW),
    # reviews
    ("The original was much better than this sequel.", OLD),
    ("This sequel is better than the original in every way.", NEW),
    ("Worse than the original, honestly.", OLD),
    ("The sequel is not better than the first game.", OLD),
    ("What a downgrade from the predecessor.", OLD),
    ("A sad and disappointing downgrade of a good first game.", OLD),
    ("The latest entry is a clear improvement.", NEW),
    # no signal / unrelated / mixed
    ("won't start", None),
    ("great soundtrack", None),
    ("The original is better. The sequel is better.", None),
    ("At first it was fun, and the sound is the best.", None),
    ("", None),
]

failed = 0
for text, expected in CASES:
    got = stance(text)
    ok = got == expected
    failed += not ok
    print(("ok  " if ok else "FAIL"), repr(text), "->", got, "" if ok else f"(expected {expected})")

assert direction_score(1.0, "original better", None) == 1.0
assert direction_score(1.0, "no stance here", OLD) == 1.0
assert direction_score(1.0, "the original is better", OLD) > 1.0
assert direction_score(1.0, "the sequel is better", OLD) < 1.0
sys.exit(1 if failed else 0)
