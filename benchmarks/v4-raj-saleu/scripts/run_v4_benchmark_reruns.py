"""Run the eight disputed Raj and Saleu configurations with the tuned V4 search."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from dataclasses import dataclass
from datetime import datetime
import json
import math
from pathlib import Path
from statistics import mean, stdev
import subprocess


V4 = Path(__file__).resolve().parents[1]
CONFIG = V4 / "experiments/tables678_irace_v4/full_20261123/bundle/selected_configuration.json"


@dataclass(frozen=True)
class Case:
    family: str
    name: str
    trucks: int
    drones: int
    paper_best: float
    best_ref: float


CASES = (
    Case("raj", "gr120", 3, 2, 567.09, 597),
    Case("saleu", "CMT2", 5, 5, 128, 130.23),
    Case("saleu", "CMT3", 4, 4, 184, 184),
    Case("saleu", "M-n151-k12", 6, 6, 150, 152),
    Case("saleu", "M-n200-k16", 8, 8, 134, 138),
    Case("saleu", "P-n101-k4", 2, 2, 336, 339.18),
    Case("saleu", "P-n70-k10", 5, 5, 126, 128),
    Case("saleu", "X-n139-k10", 5, 5, 2544, 2492),
)


def load_instance(case, data_root):
    if case.family == "raj":
        source = data_root / "pdstsp-upload/instances/tsplib" / f"{case.name}-80-2-1-1.txt"
        lines = source.read_text().splitlines()
        header = dict(line.split(",", 1) for line in lines if "," in line)
        points, eligible = {}, set()
        for line in lines:
            if not line.strip() or "," in line:
                continue
            node, x, y, flag = line.split()
            points[int(node)] = (float(x), float(y))
            if int(node) and flag == "0":
                eligible.add(int(node))
        if set(points) != set(range(len(points))):
            raise ValueError(f"Unexpected Raj node IDs in {source}")
        return source, [points[i] for i in range(len(points))], eligible, (
            float(header["TRUCK SPEED"]), float(header["DRONE SPEED"])
        )

    source = data_root / "saleu-2022/saleu-2022" / f"{case.name}.vrp"
    vrp = source.read_text()
    points = {
        int(node): (float(x), float(y))
        for node, x, y in (
            line.split() for line in
            vrp.split("NODE_COORD_SECTION", 1)[1].split("DEMAND_SECTION", 1)[0].splitlines()
            if line.strip()
        )
    }
    depot = int(vrp.split("DEPOT_SECTION", 1)[1].split()[0])
    ordered = [points[depot]] + [points[i] for i in sorted(points) if i != depot]
    return source, ordered, set(range(1, len(ordered))), (1.0, 1.0)


def write_instance(path, case, points, eligible, speeds):
    x, y = points[0]
    span = sum(max(axis) - min(axis) for axis in zip(*points))
    # Nonbinding bound on any trip. Unit demand encodes the single-customer
    # drone constraint without adding a parcel-weight restriction.
    bound = 1 + 2 * len(points) * span / min(speeds)
    lines = [
        f"trucks_count {case.trucks}", f"drones_count {case.drones}",
        f"customers {len(points) - 1}", f"depot {x} {y}",
        "benchmark_customer_data", "x y dronable demand drone_service truck_service deadline",
    ]
    lines.extend(
        f"{x} {y} {int(i in eligible)} 1 0 0 {bound}"
        for i, (x, y) in enumerate(points[1:], 1)
    )
    path.write_text("\n".join(lines) + "\n")


def verify_solution(result, case, points, eligible, speeds):
    trucks, drones = result["truck_routes"], result["drone_routes"]
    if (len(trucks), len(drones)) != (case.trucks, case.drones):
        raise ValueError("Wrong fleet size")
    customers = []
    for index, route in enumerate(trucks + drones):
        is_truck = index < case.trucks
        if not route or route[0] != 0 or route[-1] != 0:
            raise ValueError("Route must start and end at the depot")
        if is_truck and 0 in route[1:-1]:
            raise ValueError("Truck uses more than one tour")
        if not is_truck:
            if any(a and b for a, b in zip(route, route[1:])):
                raise ValueError("Drone sortie has more than one customer")
            if any(node and node not in eligible for node in route):
                raise ValueError("Drone serves an ineligible customer")
        customers.extend(node for node in route if node)
    if sorted(customers) != list(range(1, len(points))):
        raise ValueError("Customers must each be served exactly once")
    truck_times = [
        sum(sum(abs(a - b) for a, b in zip(points[i], points[j])) for i, j in zip(route, route[1:]))
        / speeds[0] for route in trucks
    ]
    drone_times = [
        sum(2 * math.dist(points[0], points[i]) for i in route if i) / speeds[1] for route in drones
    ]
    if not math.isclose(max(truck_times + drone_times), result["makespan"], rel_tol=1e-10, abs_tol=1e-8):
        raise ValueError("Reported makespan does not match the routes")


def run_seed(case, seed, output, binary, prepared, parameters, args):
    instance_file, points, eligible, speeds = prepared
    work = output / case.name / f"seed-{seed}"
    work.mkdir(parents=True)
    result_file = work / "solution.json"
    truck_speed, drone_speed = speeds
    command = [
        str(binary), str(instance_file), f"--benchmark-speeds={truck_speed},{drone_speed}",
        "--attempts=1", f"--seed={seed}", f"--result-json={result_file}",
        f"--truck-capacity={len(points) - 1}", "--drone-capacity=1",
        *(f"--{key.replace('_', '-')}={value}" for key, value in parameters.items()),
    ]
    if args.iterations is not None:
        command.append(f"--iters={args.iterations}")
    if args.process_time_limit is not None:
        command.append(f"--process-time-limit={args.process_time_limit}")
    if args.time_only:
        command.append("--benchmark-time-only")
    (work / "command.json").write_text(json.dumps(command, indent=2) + "\n")
    with (work / "solver.log").open("w") as log:
        subprocess.run(command, cwd=work, stdout=log, stderr=subprocess.STDOUT, check=True,
                       timeout=args.process_time_limit + 2 if args.time_only else None)
    return read_result(case, seed, output, prepared, args)


def read_result(case, seed, output, prepared, args):
    _, points, eligible, speeds = prepared
    result_file = output / case.name / f"seed-{seed}" / "solution.json"
    result = json.loads(result_file.read_text())
    if not result["feasible"] or (result["seed"], result["n"]) != (seed, len(points) - 1):
        raise ValueError("Unexpected seed, instance size or feasibility")
    if (result["benchmark_truck_speed"], result["benchmark_drone_speed"]) != speeds:
        raise ValueError("Unexpected benchmark speeds")
    for component in ("adaptive_selection", "mode_switching", "simulated_annealing", "destroy_repair"):
        if not result["enabled_components"][component]:
            raise ValueError(f"Missing V4 component: {component}")
    if args.process_time_limit is None and result["completed_iterations"] != result["iteration_budget"]:
        raise ValueError("Solver stopped before completing the iteration budget")
    if result["stop_reason"] == "incumbent_checkpoint":
        raise ValueError("Run stopped before writing a final result")
    if args.time_only and (result["stop_reason"] != "process_time_limit" or result["iteration_budget"] is not None):
        raise ValueError("Timed run did not end at its time limit")
    verify_solution(result, case, points, eligible, speeds)
    return {
        "instance": case.name, "seed": seed, "objective": result["makespan"],
        "cpu_seconds": result["benchmark_cpu_seconds"], "wall_seconds": result["elapsed_seconds"],
        "iterations": result["completed_iterations"], "stop_reason": result["stop_reason"],
        "solution": str(result_file.relative_to(output)),
        "truck_routes": json.dumps(result["truck_routes"], separators=(",", ":")),
        "drone_routes": json.dumps(result["drone_routes"], separators=(",", ":")),
    }


def write_csv(path, rows):
    with path.open("w", newline="") as file:
        if rows:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=("raj", "saleu", "all"), default="all")
    parser.add_argument("--instance", choices=[c.name for c in CASES], help="Run only this instance")
    parser.add_argument("--seed", type=int, choices=range(42, 47), help="Run only this seed")
    parser.add_argument("--jobs", type=int, default=7)
    parser.add_argument("--data-root", type=Path, default=V4.parent)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--compiler", default="c++")
    parser.add_argument("--iterations", type=int, help="Override the V4 budget for a test")
    parser.add_argument("--process-time-limit", type=float, help="Optional wall-clock cap per run in seconds")
    parser.add_argument("--time-only", action="store_true", help="Use time rather than iterations as the stop condition")
    parser.add_argument("--resume", action="store_true", help="Reuse completed runs in an existing --output")
    args = parser.parse_args()
    if args.jobs < 1 or (args.iterations is not None and args.iterations < 1):
        parser.error("Jobs and iterations must be positive")
    if args.process_time_limit is not None and not (math.isfinite(args.process_time_limit) and args.process_time_limit > 0):
        parser.error("Process time limit must be finite and positive")
    if args.time_only and (args.process_time_limit is None or args.iterations is not None):
        parser.error("--time-only requires --process-time-limit without --iterations")
    selected = [case for case in CASES if args.family in ("all", case.family) and args.instance in (None, case.name)]
    if not selected:
        parser.error("The instance does not belong to the requested benchmark family")
    seeds = range(42, 47) if args.seed is None else [args.seed]
    if args.resume and args.output is None:
        parser.error("--resume requires --output")
    output = (args.output or V4.parent / "outputs" /
              f"v4-benchmarks-{datetime.now().strftime('%Y%m%d-%H%M%S')}").resolve()
    if not args.resume and output.exists() and any(output.iterdir()):
        parser.error(f"Output directory already contains files: {output}")
    output.mkdir(parents=True, exist_ok=True)
    data = output / "instances"
    binary = output / "v4_benchmark"
    if args.resume:
        if not data.is_dir() or not binary.is_file():
            parser.error("Resume requires the original converted inputs and solver binary")
    else:
        data.mkdir()
    prepared = {}
    for case in selected:
        source, points, eligible, speeds = load_instance(case, args.data_root.resolve())
        instance_file = data / f"{case.name}.txt"
        source_snapshot = data / f"{case.name}.source"
        if args.resume:
            if not instance_file.is_file() or source_snapshot.read_bytes() != source.read_bytes():
                raise ValueError(f"Original input differs for {case.name}")
        else:
            write_instance(instance_file, case, points, eligible, speeds)
            source_snapshot.write_bytes(source.read_bytes())
        prepared[case] = instance_file, points, eligible, speeds
    parameters = json.loads(CONFIG.read_text())["parameters"]
    if parameters["h_mode"] + parameters.pop("h_gap") != parameters["h_div"]:
        raise ValueError("Inconsistent V4 mode and diversification thresholds")
    if not args.resume:
        subprocess.run([args.compiler, "-O3", "-std=c++20", str(V4 / "src_v4/tabubu_TimeDependent_v4.cpp"),
                        "-o", str(binary)], check=True)
    runs = {case: [] for case in selected}
    pending = []
    archive = output / "interrupted" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for case in selected:
        for seed in seeds:
            work = output / case.name / f"seed-{seed}"
            if args.resume and work.exists():
                try:
                    row = read_result(case, seed, output, prepared[case], args)
                except (OSError, ValueError, KeyError):
                    target = archive / case.name / work.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    work.rename(target)
                else:
                    runs[case].append(row)
                    continue
            pending.append((case, seed))
    if args.resume:
        print(f"Reused {sum(map(len, runs.values()))} completed runs. Scheduling {len(pending)}.", flush=True)
    errors = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {
            pool.submit(run_seed, case, seed, output, binary, prepared[case], parameters, args): (case, seed)
            for case, seed in pending
        }
        for future in as_completed(futures):
            case, seed = futures[future]
            try:
                row = future.result()
                runs[case].append(row)
                print(f"{case.name} seed {seed}: {row['objective']:.6f}", flush=True)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                errors.append({"instance": case.name, "seed": seed, "error": str(error)})
                print(f"{case.name} seed {seed}: FAILED (see solver.log)", flush=True)
    write_csv(output / "per_run.csv", [r for rows in runs.values() for r in sorted(rows, key=lambda r: r["seed"])])
    summaries = []
    for case, rows in runs.items():
        objectives = [r["objective"] for r in rows]
        best_run = min(rows, key=lambda r: (r["objective"], r["seed"])) if rows else None
        best = best_run["objective"] if best_run else None
        summaries.append({
            "benchmark": case.family, "instance": case.name, "trucks": case.trucks, "drones": case.drones,
            "successful_runs": len(rows), "expected_runs": len(seeds), "best": best,
            "avg": mean(objectives) if objectives else None, "std": stdev(objectives) if len(rows) > 1 else None,
            "mean_cpu_seconds": mean(r["cpu_seconds"] for r in rows) if rows else None,
            "paper_best": case.paper_best, "best_ref": case.best_ref,
            "delta_vs_paper": best - case.paper_best if best_run else None,
            "gap_vs_best_ref_pct": 100 * (best / case.best_ref - 1) if best_run else None,
            "best_solution": best_run["solution"] if best_run else None,
        })
    write_csv(output / "summary.csv", summaries)
    if errors:
        write_csv(output / "errors.csv", errors)
    print(f"Results: {output}", flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
