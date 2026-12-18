"""T0 environment check: verify models, time one embedding and one generation.

Run: ``python -m core.scripts.check_ollama``. Talks only to the configured loopback Ollama
host. Loads one model at a time and unloads each afterwards (``keep_alive=0``).
"""
from __future__ import annotations

import time

from core.config import EMBED_MODEL, LLM_MODEL, OLLAMA_HOST


def _free_ram_gb() -> float:
    """Return free physical RAM in GB (Windows via ctypes, otherwise /proc/meminfo)."""
    import ctypes

    if hasattr(ctypes, "windll"):

        class _Mem(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        mem = _Mem()
        mem.dwLength = ctypes.sizeof(_Mem)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
        return mem.ullAvailPhys / 1024**3
    with open("/proc/meminfo", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MemAvailable"):
                return int(line.split()[1]) / 1024**2
    return float("nan")


def main() -> None:
    """Print model availability, one embedding timing, one generation timing and RAM."""
    import ollama

    client = ollama.Client(host=OLLAMA_HOST, timeout=600)
    names = {m.model for m in client.list().models}
    for tag in (LLM_MODEL, EMBED_MODEL):
        print(f"model {tag}: {'present' if tag in names else 'MISSING'}")
    print(f"free RAM before: {_free_ram_gb():.2f} GB")

    start = time.perf_counter()
    emb = client.embed(model=EMBED_MODEL, input="[SAMPLE] short test query", keep_alive=0)
    print(f"embedding: dim={len(emb['embeddings'][0])} wall={time.perf_counter() - start:.2f}s")

    start = time.perf_counter()
    resp = client.chat(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": "Write two plain sentences about snow."}],
        think=False,
        options={"temperature": 0, "num_predict": 80},
        keep_alive="1m",
    )
    wall = time.perf_counter() - start
    count = resp.get("eval_count") or 0
    eval_s = (resp.get("eval_duration") or 0) / 1e9
    print(f"generation: wall={wall:.2f}s load={(resp.get('load_duration') or 0) / 1e9:.2f}s")
    print(f"  tokens={count} eval={eval_s:.2f}s rate={count / eval_s if eval_s else 0:.2f} tok/s")
    print(f"  prompt_tokens={resp.get('prompt_eval_count')}")
    print(f"  content={resp['message']['content']!r} thinking={resp['message'].get('thinking')!r}")
    print(f"free RAM with LLM loaded: {_free_ram_gb():.2f} GB")
    client.generate(model=LLM_MODEL, prompt="", keep_alive=0)
    time.sleep(2)
    print(f"free RAM after unload: {_free_ram_gb():.2f} GB")


if __name__ == "__main__":
    main()
