"""Refresh the standalone Actions inputs from the local 0.95 sources."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

here = Path(__file__).resolve().parent
root = here.parent
starts = json.loads((root/'result_0.95/Table_IV/Table_IV_7_starts.json').read_text())
params = json.loads((root/'fixed-v4_paper/.github/v4-table8-irace.json').read_text())['parameters']
(here/'starts.json').write_text(json.dumps(starts, indent=2, ensure_ascii=False))
(here/'parameters.json').write_text(json.dumps(params, indent=2))
with ZipFile(here/'inputs.zip', 'w', ZIP_DEFLATED, compresslevel=5) as z:
    for row in starts:
        for suffix in ('.txt', '.theta_ijl.txt', '.vmax_ij.txt'):
            name = row['instance'] + suffix
            z.write(root/'data_0.95/instance_time_dependent/big_instance/normal'/name, name)
for name in ('tabubu_TimeDependent_v4.cpp', 'paper_neighborhoods.hpp'):
    code = (root/'fixed-v4_paper/src_v4'/name).read_text()
    if name.endswith('.hpp'):
        code = code.replace('!parallel_benchmark || !truck ||', '(!iv_single && !parallel_benchmark) || !truck ||')
    else:
        code = code.replace('static bool parallel_benchmark = false;', '''static const bool iv_single = getenv("IV_SINGLE") != nullptr;
static bool parallel_benchmark = false;''')
        code = code.replace('if (!parallel_benchmark) return true;', 'if (!parallel_benchmark && !(iv_single && is_truck)) return true;')
        old = 'Solution initial_solution = generate_initial_solution_v3(ablation_seed + attempt);'
        assert code.count(old) == 1
        code = code.replace(old, '''// Table IV: one verified warm start supplied via stdin per process.
        Solution initial_solution{};
        auto read_fleet = [](vvi& routes, int count) {
            routes.resize(count);
            for (auto& route : routes) {
                int length;
                if (!(cin >> length) || length < 1 || length > 2*n+2)
                    throw runtime_error("Bad warm-start length");
                route.resize(length);
                for (int& node : route)
                    if (!(cin >> node)) throw runtime_error("Missing warm-start node");
            }
        };
        read_fleet(initial_solution.truck_routes,h);
        read_fleet(initial_solution.drone_routes,d);
        if (!check_solution_integrity(initial_solution)) throw runtime_error("Invalid warm start");
        initial_solution = recalculate_solution(initial_solution);
        double expected;
        if (!(cin >> expected) || !is_feasible_solution(initial_solution) ||
            abs(initial_solution.total_makespan-expected)>1e-5)
            throw runtime_error("Warm-start replay failed");''')
    (here/name).write_text(code)
