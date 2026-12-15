"""Read-only reconciliation for interrupted sweeps. Never dispatch jobs."""
import argparse
import hashlib
import json
import math
from pathlib import Path

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()

def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError("duplicate field: " + k)
        result[k] = v
    return result

def ids(values, empty=False):
    if not isinstance(values, list) or not (values or empty) or any(
        not isinstance(v, str) or not v.strip() for v in values
    ) or len(set(values)) != len(values):
        raise ValueError("Expected unique nonblank names")
    return values

def reconcile(data, root):
    root = Path(root).resolve(strict=True)
    basis, receipts = data["basis"], data["receipts"]
    expected = ids(data["expected"])
    metrics = ids(data.get("required_metrics", []), True)
    if not isinstance(basis, str) or not basis.strip() or not isinstance(receipts, dict):
        raise ValueError("Invalid basis or receipts")
    out = {"verified": [], "pending": [], "review": {}, "extra": sorted(set(receipts)-set(expected))}
    for case in expected:
        r = receipts.get(case)
        if not isinstance(r, dict):
            out["review"][case] = "no usable receipt"
        elif r.get("status") in ("running", "queued", "submitted", "unknown"):
            out["pending"].append(case)
        elif r.get("basis") != basis or r.get("status") != "complete":
            out["review"][case] = "changed inputs or incomplete"
        else:
            try:
                rel = Path(r["artifact"])
                if rel.anchor or ".." in rel.parts:
                    raise ValueError("expected a local relative artifact")
                path = (root/rel).resolve(strict=True)
                path.relative_to(root)
                if not path.is_file() or not path.stat().st_size or digest(path) != r["artifact_sha256"]:
                    raise ValueError("empty or different artifact")
                for name in metrics:
                    if not isinstance(r.get('metrics'), dict) or name not in r['metrics']:
                        raise ValueError('missing metric ' + name)
                    v = r['metrics'][name]
                    if type(v) not in (float, int) or not math.isfinite(v):
                        raise ValueError("invalid metric " + name)
            except (KeyError, ValueError, TypeError, OSError, OverflowError, RuntimeError) as exc:
                out["review"][case] = str(exc)
            else:
                out["verified"].append(case)
    return out

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    p = cli.parse_args().manifest.resolve(strict=True)
    result = reconcile(json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique), p.parent)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    raise SystemExit(2 if result["pending"] or result["review"] or result["extra"] else 0)
