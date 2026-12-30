"""Resumable chunked download of the official Kokoro voices-v1.0.bin (numpy)."""
import concurrent.futures
import sys
from pathlib import Path
import requests

URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
OUT = Path(__file__).resolve().parent / "models" / "kokoro" / "voices-v1.0.bin"
TOTAL = 28_214_398
CHUNK = 512 * 1024
PARTS = (TOTAL + CHUNK - 1) // CHUNK


def fetch(i: int):
    s = i * CHUNK
    e = min(s + CHUNK, TOTAL) - 1
    pf = OUT.parent / f".vp_{i:03d}"
    want = e - s + 1
    if pf.exists() and pf.stat().st_size == want:
        return i, pf.read_bytes()
    for a in range(8):
        try:
            r = requests.get(URL, headers={"Range": f"bytes={s}-{e}"}, timeout=60, allow_redirects=True)
            r.raise_for_status()
            if len(r.content) != want:
                raise ValueError(f"got {len(r.content)} want {want}")
            pf.write_bytes(r.content)
            print(f"chunk {i+1}/{PARTS} ok", flush=True)
            return i, r.content
        except Exception as exc:
            print(f"chunk {i} retry {a+1}: {exc}", flush=True)
    raise RuntimeError(f"chunk {i} failed")


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and OUT.stat().st_size == TOTAL:
        print("already complete")
        return 0
    buf = bytearray(TOTAL)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for f in concurrent.futures.as_completed([ex.submit(fetch, i) for i in range(PARTS)]):
            i, d = f.result()
            buf[i * CHUNK:i * CHUNK + len(d)] = d
    OUT.write_bytes(buf)
    print(f"wrote {OUT} {OUT.stat().st_size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
