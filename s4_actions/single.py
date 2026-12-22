"""Additional paired S4 runs on data_0.95. One solver at a time."""
import csv
import hashlib
import json
import math
import os
import sys
import zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
MAP = dict(zip("ABCDE", ("A", "C", "B", "D_paper", "E")))


def read(path):
    return json.loads(path.read_text())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def plan(part):
    assert 1 <= part <= 10
    cases = {}
    for manifest in sorted((KIT / "inputs").glob("batch*.json")):
        with zipfile.ZipFile(manifest.with_suffix(".zip")) as archive:
            for name, item in read(manifest).items():
                if item["n"] == 200:
                    continue
                assert name not in cases and item["n"] in (6, 10, 12, 20, 50, 100)
                if item["n"] == 20:
                    assert item["fleet"] == [1, 1]
                cases[name] = item
                for file, expected in item["files"].items():
                    data = archive.read(file)
                    assert Path(file).name == file and digest(data) == expected
                    (KIT / file).write_bytes(data)
    names = sorted(cases, key=lambda k: tuple(map(int, k.split("."))), reverse=True)
    pairs = [f"{name}-{seed}" for name in names
             for seed in range(55, 56 if cases[name]["n"] == 100 else 62)]
    assert len(names) == 80 and len(set(pairs)) == len(pairs) == 464
    selected = pairs[part - 1::10]
    info = dict(part=part, pairs=selected, cases=cases, mapping=MAP,
                commit=os.getenv("GITHUB_SHA"), run=os.getenv("GITHUB_RUN_ID"),
                solver_sha256=digest((KIT / "solver").read_bytes()),
                settings=read(KIT / "parameters.json"))
    (KIT / "info.json").write_text(json.dumps(info, indent=2))
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        print("pairs=" + json.dumps(selected, separators=(",", ":")), file=f)


def evaluate(pair, folder, target=None):
    info = read(KIT / "info.json")
    assert pair in info["pairs"]
    name, seed = pair.split("-")
    case = info["cases"][name]
    n = case["n"]
    params = info["settings"]["parameters"] | info["settings"]["vehicle_parameters"]
    binary = KIT / "solver"
    if target:
        binary.chmod(0o755)
        assert digest(binary.read_bytes()) == info["solver_sha256"]
        for filename, expected in case["files"].items():
            assert digest((KIT / filename).read_bytes()) == expected
    base = str(KIT / name)
    lines = Path(base + ".txt").read_text().splitlines()
    blocked = {j for j, line in enumerate(lines[6:], 1) if float(line.split()[2]) == 0}
    iterations = 9 * n * math.ceil(math.sqrt(n))
    budget = None
    if target and target != "A":
        a = read(Path("baseline") / f"{pair}-A.json")
        assert (a["scenario"], a["seed"], a["n"]) == ("A", int(seed), n)
        assert a["feasible"] and a["stop_reason"] == "iteration_budget"
        assert a["completed_iterations"] == iterations
        budget = a["cpu_seconds"]
        assert budget > 0
    for letter, scenario in MAP.items():
        if target and letter != target:
            continue
        path = folder / f"{pair}-{letter}.json"
        if target:
            args = [str(binary), base + ".txt", "--attempts=1", "--seed=" + seed,
                    "--scenario=" + scenario, f"--segment-iters={n}",
                    "--truck-vmax-file=" + base + ".vmax_ij.txt",
                    "--truck-theta-file=" + base + ".theta_ijl.txt",
                    "--result-json=" + str(path)]
            args.extend("--" + k.replace("_", "-") + "=" + str(v) for k, v in params.items())
            args.append(f"--iters={iterations}" if letter == "A" else f"--process-time-limit={budget}")
            os.execv(str(binary), args)
        z = read(path)
        assert (z["scenario"], z["n"], z["seed"]) == (scenario, n, int(seed))
        assert z["parameters"]["truck_capacity"] == 40 and z["parameters"]["drone_capacity"] == 2.27
        assert z["feasible"] and math.isfinite(z["makespan"]) and z["makespan"] > 0
        assert z["makespan_fleet_neighborhoods"] == (list(range(9)) if letter == "B" else [7, 8])
        assert z.get("workload_fleet_neighborhoods") == {"C": [7, 8], "D": list(range(9))}.get(letter)
        if letter == "A":
            assert z["stop_reason"] == "iteration_budget"
            assert z["completed_iterations"] == z["iteration_budget"] == iterations
            budget = z["cpu_seconds"]
            assert budget > 0
        else:
            assert z["iteration_budget"] is None and z["stop_reason"] == "process_cpu_limit"
            assert abs(z["process_time_limit_seconds"] - budget) < 1e-8
            assert z["cpu_seconds"] >= budget - 1e-8
        trucks, drones = z["truck_routes"], z["drone_routes"]
        assert [len(trucks), len(drones)] == case["fleet"]
        assert not blocked.intersection(v for r in drones for v in r)
        assert sorted(v for r in trucks + drones for v in r if v) == list(range(1, n + 1))
        yield [name, n, seed, letter, scenario, budget, z["cpu_seconds"], z["elapsed_seconds"],
               z["completed_iterations"], z["stop_reason"], z["feasible"], z["makespan"]]


def collect():
    pairs = read(KIT / "info.json")["pairs"]
    folder = Path("raw")
    rows = [r for pair in pairs for r in evaluate(pair, folder)]
    assert len(rows) == 5 * len(pairs) == len(list(folder.glob("*.json")))
    with open("runs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow("name n seed paper solver budget_s cpu_s elapsed_s iterations stop feasible makespan_s".split())
        w.writerows(rows)
    print(f"{len(pairs)} pairs, {len(rows)} feasible results")


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        plan(int(sys.argv[2]))
    elif sys.argv[1] == "run":
        Path("out").mkdir(exist_ok=True)
        assert sys.argv[3] in MAP
        next(evaluate(sys.argv[2], Path("out"), sys.argv[3]))
    elif sys.argv[1] == "collect":
        collect()
    else:
        raise SystemExit("Expected plan, run or collect")
