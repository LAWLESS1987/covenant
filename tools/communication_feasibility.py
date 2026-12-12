#!/usr/bin/env python3
"""Read-only local metadata for the communication design; no model/server run.

Does not read weight bodies, credentials, host identifiers or model-server state.
Never installs packages, allocates a model, stops a process or trains a policy.
Output is a new file; previously captured snapshots are never overwritten.
"""
import argparse
import datetime
from importlib import metadata
import json
from pathlib import Path
import subprocess
import sys


def capture(model_dir, runtime):
    if not model_dir.is_dir():
        raise FileNotFoundError("model directory does not exist; no empty inventory inferred")
    packages = {}
    for name in ("torch", "numpy", "transformers", "peft", "accelerate", "trl",
                 "llama-cpp-python", "safetensors"):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    memory = {"status": "UNDETERMINED"}
    if sys.platform == "win32":
        script = ("$s=Get-CimInstance Win32_OperatingSystem; "
                  "@{total_mib=[math]::Round($s.TotalVisibleMemorySize/1024); "
                  "free_mib=[math]::Round($s.FreePhysicalMemory/1024)} | ConvertTo-Json -Compress")
        result = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                                capture_output=True, text=True, timeout=20)
        if result.returncode == 0:
            memory = dict(json.loads(result.stdout), status="observed point-in-time")
    torch_state = {"status": "not installed"}
    if packages["torch"] is not None:
        import torch
        torch_state = {"version": str(torch.__version__), "cuda_build": torch.version.cuda,
                       "cuda_available": torch.cuda.is_available(),
                       "cuda_device_count": torch.cuda.device_count()}
    weights = [{"filename": p.name, "bytes": p.stat().st_size,
                "weight_body_sha256": "UNDETERMINED; no weight bodies read"}
               for p in sorted(model_dir.rglob("*.gguf")) if p.is_file()]
    return {"captured_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "scope": "this interpreter, supplied model directory and runtime path; not all environments or machines",
            "python_version": sys.version.split()[0], "packages": packages,
            "memory": memory, "torch": torch_state,
            "runtime_binary_present": runtime.is_file(), "gguf_file_count": len(weights), "gguf_files": weights,
            "not_measured": ["inference latency", "training throughput/peak memory", "checkpoint identity hashes",
                             "model license/provenance", "live slot availability", "other environments/hosts",
                             "cross-model latent/cache compatibility"],
            "actions_performed": "filesystem metadata, package metadata, memory query and Torch capability query only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = capture(args.model_dir, args.runtime)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
