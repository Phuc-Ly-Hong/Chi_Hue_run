"""Partition S6/S7 across repositories and check each shard's artifacts."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import s8

ROOT = Path(__file__).resolve().parent
REPOS = ("huetran1611/Tu_paper_HueRepo", "Phuc-Ly-Hong/Chi_Hue_run", "quazkim/hue_tran")
HASHES = {
    "instances.zip": "8eb853799560e892619201cdeb54d66285a048549ce388cd6d9d7dd65fa6e131",
    "config.json": "68f52e357bc99e0e7520e6967fe02a80a763896abe923747a936693a4a6c3f20",
    "mssvtde_solver_edge_time.py": "42557ddea9b51fb994a751ce59c9beaa40b08fa7fe07951a9d92ac24974ae398",
}


def plan(repo):
    shard = [r.lower() for r in REPOS].index(repo.lower())
    s8.validate()
    expected = {"20.10.4-1", "20.20.1-1", "20.20.2-1", "20.20.3-1",
                "20.5.2-2", "20.10.3-2", "20.20.1-2", "20.20.3-2", "20.20.4-2"}
    if set(s8.STARTS) != expected:
        raise ValueError("S0 list differs from S6/S7 None rows")
    for name, digest in HASHES.items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected input {name}")
    jobs = []
    for case in json.loads((ROOT / "cases.json").read_text()):
        instance, fleet = case.split("-")
        n, grid, rep = map(int, instance.split("."))
        # Keep fleets together. Split large cases evenly across the first two accounts.
        owner = (rep - 1) % 2 if n >= 12 else ((5, 10, 20).index(grid) + rep - 1) % 3
        if owner == shard:
            jobs.append(dict(case=case, kind="warm" if case in s8.STARTS else "cold"))
    if len(jobs) != (40, 40, 16)[shard]:
        raise ValueError("Unexpected job count")
    return jobs


def collect(jobs):
    summary = {"repository": os.environ["GITHUB_REPOSITORY"], "commit": os.environ["GITHUB_SHA"],
               "inputs": HASHES, "cold": [], "warm": [], "errors": []}
    for job in jobs:
        folder = Path("raw") / f"{job['kind']}-{job['case']}"
        try:
            protocol = json.loads((folder / "protocol.json").read_text())
            result = json.loads((folder / "result.json").read_text())
            warm = job["kind"] == "warm"
            expected = dict(case=job["case"], seed=42, start="AMSTS_S0" if warm else "cold",
                            limit_s=18000, threads=1, mip_starts=int(warm), commit=summary["commit"],
                            solver_sha256=HASHES["mssvtde_solver_edge_time.py"])
            if not expected.items() <= protocol.items() or any(
                    result[k] != expected[k] for k in ("case", "commit")):
                raise ValueError("Protocol mismatch")
            details = result["solve_details"]
            if warm:
                start = s8.STARTS[job["case"]]
                if json.loads((folder / "S0.json").read_text()) != start:
                    raise ValueError("Incorrect AMSTS initial solution")
                s8.check_result(result, start)
                status = details["status"].lower()
                label = ("OptimalTolerance" if "tolerance" in status else "Optimal") if "optimal" in status else "Feasible"
            else:
                label = result["label"]
            seconds = result["solver_seconds"]
            if label not in ("Optimal", "OptimalTolerance", "Feasible", "None", "Infeasible") or result.get("extraction_warnings"):
                raise ValueError(f"Review {label}")
            if not math.isfinite(seconds) or seconds < 0 or seconds != details["time"]:
                raise ValueError("Missing or invalid solver time")
            summary[job["kind"]].append(dict(case=job["case"], seed=42, start=protocol["start"], S0=result.get("S0"), status=label,
                objective=result.get("objective_Cmax"), lb=details.get("best_bound"),
                relative_gap=details.get("mip_relative_gap"), solver_seconds=seconds))
        except (AssertionError, OSError, ValueError, KeyError, TypeError) as exc:
            summary["errors"].append(dict(job=job, error=str(exc)))
    Path("summary.json").write_text(json.dumps(summary, indent=2))
    print({key: len(summary[key]) for key in ("cold", "warm", "errors")})
    return bool(summary["errors"])


if __name__ == "__main__":
    jobs = plan(os.environ["GITHUB_REPOSITORY"])
    if sys.argv[1] == "plan":
        print(json.dumps(jobs))
    elif sys.argv[1] == "collect":
        sys.exit(int(collect(jobs)))
    else:
        raise ValueError(sys.argv[1])
