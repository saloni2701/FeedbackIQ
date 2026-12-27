"""Measure how well the sentiment analysis agrees with comments you labelled by hand.

Usage (from the backend folder):
  python -m scripts.evaluate_sentiment data/sentiment_eval_sample.csv
  python -m scripts.evaluate_sentiment my_labels.csv --backends vader transformers --errors --out predictions.csv

The CSV needs two columns: text, label   (label is positive, neutral or negative).
"""
import argparse
import csv

from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support

LABELS = ["positive", "neutral", "negative"]


def load(path: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cols = [c.strip().lower() for c in (reader.fieldnames or [])]
        if "text" not in cols or "label" not in cols:
            raise SystemExit("The CSV needs columns named 'text' and 'label'.")
        for raw in reader:
            r = {k.strip().lower(): (v or "") for k, v in raw.items() if k}
            text, label = r.get("text", "").strip(), r.get("label", "").strip().lower()
            if not text:
                continue
            if label not in LABELS:
                raise SystemExit(f"Unknown label '{label}'. Use positive, neutral or negative.")
            rows.append((text, label))
    if not rows:
        raise SystemExit("No labelled comments found.")
    return rows


def predict(backend: str, texts: list[str]) -> list[str]:
    from app.config import get_settings
    from app.nlp.analyzer import analyze_sentiment

    get_settings().sentiment_backend = backend  # the analyzer reads this on every call
    return [label for label, _ in analyze_sentiment(texts)]


def report(name: str, truth: list[str], pred: list[str]) -> tuple[float, float]:
    acc = accuracy_score(truth, pred)
    p, r, f, support = precision_recall_fscore_support(truth, pred, labels=LABELS, zero_division=0)
    print(f"\n=== {name} ===")
    print(f"{'':<10}{'precision':>10}{'recall':>9}{'f1':>8}{'count':>8}")
    for i, label in enumerate(LABELS):
        print(f"{label:<10}{p[i]:>10.2f}{r[i]:>9.2f}{f[i]:>8.2f}{support[i]:>8d}")
    macro = float(f.mean())
    print(f"\naccuracy: {acc:.1%}    macro F1: {macro:.2f}")
    cm = confusion_matrix(truth, pred, labels=LABELS)
    print("\nconfusion matrix (rows = what you labelled, columns = what the model said)")
    print(f"{'':<10}" + "".join(f"{l:>10}" for l in LABELS))
    for i, label in enumerate(LABELS):
        print(f"{label:<10}" + "".join(f"{cm[i][j]:>10d}" for j in range(len(LABELS))))
    return float(acc), macro


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv_path", help="CSV with columns text,label")
    ap.add_argument("--backends", nargs="+", default=["vader"], choices=["vader", "transformers"])
    ap.add_argument("--errors", action="store_true", help="list the comments the model got wrong")
    ap.add_argument("--out", help="write every prediction to this CSV file")
    args = ap.parse_args()

    data = load(args.csv_path)
    texts, truth = [t for t, _ in data], [l for _, l in data]
    print(f"Loaded {len(data)} labelled comments: " + ", ".join(f"{truth.count(l)} {l}" for l in LABELS))

    results: dict[str, list[str]] = {}
    summary: list[tuple[str, float, float]] = []
    for backend in args.backends:
        try:
            results[backend] = predict(backend, texts)
        except Exception as exc:  # for example the model could not be downloaded
            print(f"\n=== {backend} ===\nSkipped: {exc}")
            continue
        acc, macro = report(backend, truth, results[backend])
        summary.append((backend, acc, macro))
        if args.errors:
            wrong = [(t, a, p) for t, a, p in zip(texts, truth, results[backend]) if a != p]
            print(f"\nmistakes ({len(wrong)}):")
            for t, a, p in wrong:
                print(f"  labelled {a:<8} model said {p:<8} | {t}")

    if len(summary) > 1:
        print("\n=== comparison ===")
        print(f"{'backend':<14}{'accuracy':>10}{'macro F1':>10}")
        for name, acc, macro in summary:
            print(f"{name:<14}{acc:>10.1%}{macro:>10.2f}")

    if args.out and results:
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["text", "label"] + [f"pred_{b}" for b in results])
            for i, (t, l) in enumerate(data):
                w.writerow([t, l] + [results[b][i] for b in results])
        print(f"\nPredictions written to {args.out}")

    print("\nNote: with only a few dozen comments these numbers are rough. Label 100 to 200 of your own real comments for a result you can report.")


if __name__ == "__main__":
    main()
