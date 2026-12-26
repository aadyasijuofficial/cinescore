"""Shared DistilBERT inference + sentiment -> 1-5 star mapping."""
from pathlib import Path
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

MODEL_DIR = Path(__file__).parent / "distilbert-final"
MAX_LEN = 512
UNSURE_BELOW = 0.60  # top probability under this -> "Mixed"

_tok = _model = None

def _load():
    global _tok, _model
    if _model is None:
        _tok = AutoTokenizer.from_pretrained(MODEL_DIR)
        _model = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR).eval()
    return _tok, _model

def analyze(text: str) -> dict:
    """Returns sentiment label, probabilities and an ESTIMATED 1-5 star rating.
    The model is binary (0=neg, 1=pos); stars = 1 + 4*P(positive), rounded."""
    tok, model = _load()
    text = text.replace("<br />", " ")
    inputs = tok(text, return_tensors="pt", truncation=True, max_length=MAX_LEN)
    with torch.no_grad():
        probs = torch.softmax(model(**inputs).logits, dim=-1)[0]
    neg, pos = float(probs[0]), float(probs[1])
    stars = max(1, min(5, round(1 + 4 * pos)))
    if max(neg, pos) < UNSURE_BELOW:
        sentiment = "Mixed"
    else:
        sentiment = "Positive" if pos > neg else "Negative"
    return {"sentiment": sentiment, "positive": pos, "negative": neg, "stars": stars}
