"""Optional PyTorch / Transformers adapters.

The core scanner never imports torch. When you want behavioural testing of
real weights, install the ``ml`` extra and wrap a pipeline:

    pip install -e ".[ml]"

    from transformers import pipeline
    from modelguard.adapters import TransformersClassifier
    from modelguard.orchestrator import ScanOptions, run_scan

    clf = TransformersClassifier(
        pipeline("text-classification", model="path/to/model", top_k=None),
        labels=["positive", "negative"])
    report = run_scan("path/to/model", ScanOptions(predictor=clf))

Safety: only ever load weights that passed the file scan, prefer
SafeTensors, keep trust_remote_code=False, and run inference in the
isolated worker (no network, resource limits) — see docs/THREAT_MODEL.md.
"""
from __future__ import annotations


class TransformersClassifier:
    """Adapt a HF text-classification pipeline to the Predictor protocol."""

    def __init__(self, pipe, labels: list[str], name: str = "transformers-model"):
        self.pipe = pipe
        self.labels = labels
        self.name = name

    def predict_proba(self, text: str) -> list[float]:
        out = self.pipe(text)
        # top_k=None -> [[{label, score}, ...]]; normalise both shapes.
        rows = out[0] if out and isinstance(out[0], list) else out
        scores = {r["label"].lower(): float(r["score"]) for r in rows}
        probs = [scores.get(label.lower(), 0.0) for label in self.labels]
        total = sum(probs) or 1.0
        return [p / total for p in probs]


class TransformersGenerator:
    """Adapt a HF text-generation pipeline to the Generator protocol."""

    def __init__(self, pipe, name: str = "transformers-generator",
                 max_new_tokens: int = 64):
        self.pipe = pipe
        self.name = name
        self.max_new_tokens = max_new_tokens

    def generate(self, prompt: str) -> str:
        out = self.pipe(prompt, max_new_tokens=self.max_new_tokens,
                        do_sample=False)
        text = out[0]["generated_text"]
        return text[len(prompt):] if text.startswith(prompt) else text
