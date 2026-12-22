import re
import string
from collections import Counter


def normalize(text):
    """Normalisasi jawaban mengikuti praktik SQuAD."""
    text = str(text).lower()
    text = "".join(ch for ch in text if ch not in string.punctuation)
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    return " ".join(text.split())


def exact_match(answer, golds):
    return int(normalize(answer) in {normalize(g) for g in golds})


def hit_at_1(answer, golds):
    """Hanya jawaban pertama yang dinilai; pemisahnya titik koma."""
    return exact_match(str(answer).split(";")[0], golds)


def f1_score(answer, golds):
    """F1 tertinggi terhadap semua jawaban emas."""
    return max(_f1(answer, gold) for gold in golds)


def _f1(answer, gold):
    predicted, expected = normalize(answer).split(), normalize(gold).split()
    common = sum((Counter(predicted) & Counter(expected)).values())
    if common == 0:
        return 0.0
    precision = common / len(predicted)
    recall = common / len(expected)
    return 2 * precision * recall / (precision + recall)
