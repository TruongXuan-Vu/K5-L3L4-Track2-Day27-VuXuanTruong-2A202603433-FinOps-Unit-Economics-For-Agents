"""Thí nghiệm tuỳ chọn Bài 4 · Prefix cache trên llama.cpp.

Đo ảnh hưởng của thứ tự segment tới cache hit và time-to-first-token (TTFT)
bằng endpoint /completion của llama-server (cache_prompt=true).

Cần một llama-server đang chạy, ví dụ:

    llama-server -m model.gguf --host 127.0.0.1 --port 11435 \
        -c 2048 -np 1 --no-warmup

    python ex04_prompt_caching/llama_prefix_experiment.py

Đổi địa chỉ qua biến môi trường LLAMA_SERVER_URL nếu cần. Kết quả ghi ra
llama_prefix_results.csv cạnh script này.
"""

from __future__ import annotations

import csv
import json
import os
import statistics
import time
import urllib.request
from pathlib import Path

URL = os.environ.get("LLAMA_SERVER_URL", "http://127.0.0.1:11435/completion")

SYSTEM = ("You are a careful customer support agent for an online store. "
          "Always follow the refund and shipping policy exactly. ") * 8
POLICY = ("Refunds are accepted within seven days of delivery when the item is damaged. "
          "Shipping fees are covered by the shop for defective products. ") * 8
TOOLS = ("Tool lookup_order(order_id) returns the current status. "
         "Tool refund(order_id) creates a refund request. ") * 5
QUESTION = "\nQuestion: what is the status of this order? Answer in one word.\nAnswer:"

ORDERS = ["A1", "B2", "C3", "A1", "B2", "D4", "E5", "F6", "G7", "H8"]


def build_prompt(order_id: str, stable_first: bool) -> str:
    if stable_first:
        return SYSTEM + POLICY + TOOLS + f"\nOrder ID: {order_id}" + QUESTION
    return f"Order ID: {order_id}\n" + SYSTEM + POLICY + TOOLS + QUESTION


def stream_request(prompt: str) -> dict:
    body = {
        "prompt": prompt,
        "n_predict": 1,
        "temperature": 0,
        "stream": True,
        "cache_prompt": True,
    }
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    start = time.perf_counter()
    ttft_ms = None
    timings: dict = {}
    with urllib.request.urlopen(req, timeout=300) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                break
            data = json.loads(payload)
            if ttft_ms is None and data.get("content"):
                ttft_ms = (time.perf_counter() - start) * 1000
            if data.get("stop") or "timings" in data:
                timings = data.get("timings") or timings
                if data.get("stop"):
                    break
    return {
        "ttft_ms": ttft_ms,
        "cache_n": timings.get("cache_n", 0),
        "prompt_n": timings.get("prompt_n", 0),
        "prompt_ms": timings.get("prompt_ms", 0.0),
    }


def run_layout(stable_first: bool) -> list[dict]:
    rows = []
    for i, order_id in enumerate(ORDERS):
        result = stream_request(build_prompt(order_id, stable_first))
        result.update(layout="stable_first" if stable_first else "order_first",
                      index=i, order=order_id)
        rows.append(result)
        print(f"  {i:>2} {order_id:<3} cache_n={result['cache_n']:>4} "
              f"prompt_n={result['prompt_n']:>4} prompt_ms={result['prompt_ms']:>8.1f} "
              f"ttft_ms={result['ttft_ms']:>8.1f}")
    return rows


def is_hit(row: dict) -> bool:
    """Hit khi ít nhất 50% prompt token được tái dùng từ cache."""
    total = row["cache_n"] + row["prompt_n"]
    return bool(total) and row["cache_n"] / total >= 0.5


def summarize(name: str, rows: list[dict]) -> dict:
    hits = [r for r in rows if is_hit(r)]
    ttfts = [r["ttft_ms"] for r in rows if r["ttft_ms"] is not None]
    return {
        "layout": name,
        "hits": len(hits),
        "total": len(rows),
        "mean_cache_n": round(statistics.mean(r["cache_n"] for r in rows), 1),
        "median_ttft_ms": round(statistics.median(ttfts), 1) if ttfts else None,
        "median_prompt_ms": round(statistics.median(r["prompt_ms"] for r in rows), 1),
    }


if __name__ == "__main__":
    print("Warmup...")
    stream_request(build_prompt("W0", True))
    stream_request(build_prompt("W1", False))

    print("\nStable first (system/policy/tools trước):")
    stable = run_layout(True)
    print("\nOrder first (order ID lên đầu):")
    order_first = run_layout(False)

    print("\n=== TỔNG HỢP ===")
    summary = [summarize("stable_first", stable), summarize("order_first", order_first)]
    for row in summary:
        print(row)

    out = Path(__file__).with_name("llama_prefix_results.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["layout", "index", "order", "cache_n", "prompt_n", "prompt_ms", "ttft_ms"]
        )
        writer.writeheader()
        writer.writerows(stable + order_first)
    print(f"\nĐã ghi {out}")
