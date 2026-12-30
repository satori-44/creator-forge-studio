"""Resumable, chunked downloader for the Kokoro-82M ONNX model.

Large single-stream downloads were stalling on the CDN. This script fetches
the file in parallel HTTP Range chunks and reassembles them, retrying each
chunk. Safe to re-run: completed chunks are cached.
"""
from __future__ import annotations

import concurrent.futures
import sys
import time
from pathlib import Path

import requests

URL = "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main/onnx/model_quantized.onnx"
OUT = Path(__file__).resolve().parent / "models" / "kokoro" / "onnx" / "model_quantized.onnx"
TOTAL = 92_361_116
CHUNK = 2 * 1024 * 1024
PARTS = (TOTAL + CHUNK - 1) // CHUNK


def fetch(index: int) -> tuple[int, bytes]:
    start = index * CHUNK
    end = min(start + CHUNK, TOTAL) - 1
    part_file = OUT.parent / f".part_{index:04d}"
    if part_file.exists() and part_file.stat().st_size == end - start + 1:
        return index, part_file.read_bytes()
    for attempt in range(6):
        try:
            r = requests.get(URL, headers={"Range": f"bytes={start}-{end}"}, timeout=90)
            r.raise_for_status()
            data = r.content
            if len(data) != end - start + 1:
                raise ValueError(f"chunk {index} got {len(data)} bytes, expected {end-start+1}")
            part_file.write_bytes(data)
            print(f"chunk {index+1}/{PARTS} ok", flush=True)
            return index, data
        except Exception as exc:
            print(f"chunk {index} attempt {attempt+1} failed: {exc}", flush=True)
            time.sleep(1 + attempt)
    raise RuntimeError(f"chunk {index} failed after retries")


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and OUT.stat().st_size == TOTAL:
        print("Model already complete.")
        return 0
    buffer = bytearray(TOTAL)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fetch, i) for i in range(PARTS)]
        for future in concurrent.futures.as_completed(futures):
            index, data = future.result()
            buffer[index * CHUNK: index * CHUNK + len(data)] = data
    tmp = OUT.with_suffix(".tmp")
    tmp.write_bytes(buffer)
    tmp.replace(OUT)
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
