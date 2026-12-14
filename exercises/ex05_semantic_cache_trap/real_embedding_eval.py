"""Thí nghiệm tuỳ chọn Bài 5 · Đo near-miss bằng embedding Gemini thật.

Cần biến môi trường GEMINI_API_KEY và package google-genai:

    pip install google-genai
    GEMINI_API_KEY=... python ex05_semantic_cache_trap/real_embedding_eval.py

So sánh với embedding offline (character trigram) trong trap.py. Kết quả ghi ra
gemini_embedding_results.csv cạnh script này. Không lưu API key vào file.
"""

from __future__ import annotations

import csv
import os
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from google import genai

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import trap as t  # noqa: E402  (trap.py tự thêm exercises/ vào sys.path)

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
_cache: dict[str, np.ndarray] = {}


def embed(text: str) -> np.ndarray:
    if text not in _cache:
        last_error = None
        for attempt in range(6):
            try:
                response = client.models.embed_content(
                    model="gemini-embedding-001", contents=text
                )
                _cache[text] = np.array(response.embeddings[0].values, dtype=float)
                break
            except Exception as error:  # rate limit hoặc lỗi tạm thời
                last_error = error
                time.sleep(2 ** attempt)
        else:
            raise last_error
    return _cache[text]


def main() -> None:
    scored = t.score_pairs(t.load_pairs(), embed_fn=embed)

    print(f"{'similarity':>10}  {'nhãn':<12} cached || incoming")
    for item in sorted(scored, key=lambda x: -x["similarity"]):
        label = "cùng đáp án" if item["same_answer"] else "KHÁC đáp án"
        print(f"{item['similarity']:>10.4f}  {label:<12} {item['cached']} || {item['incoming']}")

    print("\n=== Theo ngưỡng (không guard / entity guard) ===")
    for threshold in (0.80, 0.85, 0.90, 0.95):
        plain = t.evaluate_threshold(scored, threshold)
        guarded = t.evaluate_threshold(scored, threshold, guard=t.entity_guard)
        print(f"{threshold:.2f}: plain hits={plain['hits']} false={plain['false_hits']} "
              f"fhr={plain['false_hit_rate']:.0%} | guard hits={guarded['hits']} "
              f"false={guarded['false_hits']}")

    near = [s["similarity"] for s in scored if not s["same_answer"]]
    para = [s["similarity"] for s in scored if s["same_answer"]]
    print("\n=== Phân bố điểm ===")
    print(f"near-miss:  n={len(near)} mean={statistics.mean(near):.4f} "
          f"min={min(near):.4f} max={max(near):.4f}")
    print(f"paraphrase: n={len(para)} mean={statistics.mean(para):.4f} "
          f"min={min(para):.4f} max={max(para):.4f}")

    out = HERE / "gemini_embedding_results.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["cached", "incoming", "same_answer", "similarity"]
        )
        writer.writeheader()
        for item in scored:
            writer.writerow({
                "cached": item["cached"],
                "incoming": item["incoming"],
                "same_answer": item["same_answer"],
                "similarity": round(item["similarity"], 4),
            })
    print(f"\nĐã ghi {out}")


if __name__ == "__main__":
    main()
