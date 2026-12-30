"""Partition S6/S7 across repositories and check each shard's artifacts."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from gap_policy import TARGET, report_status


ROOT = Path(__file__).resolve().parent
REPOS = ("huetran1611/Tu_paper_HueRepo", "Phuc-Ly-Hong/Chi_Hue_run")
HASHES = {
    "completed_51000760649.json": "61b866da2f2e3be7f378690965636dc8582ef8d7f3f3af01e131f19df34b9431",
    "instances.zip": "8eb853799560e892619201cdeb54d66285a048549ce388cd6d9d7dd65fa6e131",
    "config.json": "68f52e357bc99e0e7520e6967fe02a80a763896abe923747a936693a4a6c3f20",
    "mssvtde_solver_edge_time.py": "42557ddea9b51fb994a751ce59c9beaa40b08fa7fe07951a9d92ac24974ae398",
}


def plan(repo):
    shard = [r.lower() for r in REPOS].index(repo.lower())
    for name, digest in HASHES.items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected input {name}")
    done = set(json.loads((ROOT / "completed_51000760649.json").read_text()))
    cases = json.loads((ROOT / "cases.json").read_text())
    pending = [c for c in cases if c not in done]
    if len(pending) != 72 or len(set(pending)) != 72:
        raise ValueError("Invalid pending cases")
    # Each block of nine gives four cases to each primary account and reserves one for milp_extra.
    owners = (0, 1, 0, 1, 2, 0, 1, 0, 1)
    return [dict(case=c, kind="cold") for i, c in enumerate(pending) if owners[i % 9] == shard]


def collect(jobs):
    summary = {"repository": os.environ["GITHUB_REPOSITORY"], "commit": os.environ["GITHUB_SHA"],
               "inputs": HASHES, "cold": [], "errors": []}
    for job in jobs:
        folder = Path("raw") / f"{job['kind']}-{job['case']}"
        try:
            protocol = json.loads((folder / "protocol.json").read_text())
            result = json.loads((folder / "result.json").read_text())
            expected = dict(case=job["case"], seed=42, start="cold", phase=1,
                            relative_gap=TARGET, absolute_gap=0.0, limit_s=18000, threads=1, mip_starts=0, commit=summary["commit"],
                            solver_sha256=HASHES["mssvtde_solver_edge_time.py"])
            if not expected.items() <= protocol.items() or any(
                    result[k] != expected[k] for k in ("case", "commit")):
                raise ValueError("Protocol mismatch")
            details = result["solve_details"]
            label = result["label"]
            seconds = result["solver_seconds"]
            if label not in ("Optimal", "OptimalTolerance", "Feasible", "None", "Infeasible") or result.get("extraction_warnings"):
                raise ValueError(f"Review {label}")
            if not math.isfinite(seconds) or seconds < 0 or seconds != details["time"]:
                raise ValueError("Missing or invalid solver time")
            gap = details.get("mip_relative_gap") if result["solution_available"] else None
            status = report_status(label, gap)
            if result["report_status"] != status:
                raise ValueError("Incorrect report status")
            summary[job["kind"]].append(dict(case=job["case"], seed=42, start=protocol["start"], S0=result.get("S0"), status=status, solver_label=label, target=TARGET,
                objective=result.get("objective_Cmax"), lb=details.get("best_bound"),
                relative_gap=gap, solver_seconds=seconds))
        except (AssertionError, OSError, ValueError, KeyError, TypeError) as exc:
            summary["errors"].append(dict(job=job, error=str(exc)))
    Path("summary.json").write_text(json.dumps(summary, indent=2))
    print({key: len(summary[key]) for key in ("cold", "errors")})
    return bool(summary["errors"])


if __name__ == "__main__":
    jobs = plan(os.environ["GITHUB_REPOSITORY"])
    if sys.argv[1] == "plan":
        print(json.dumps(jobs))
    elif sys.argv[1] == "collect":
        sys.exit(int(collect(jobs)))
    else:
        raise ValueError(sys.argv[1])
