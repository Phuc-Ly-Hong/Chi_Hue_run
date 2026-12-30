"""Unify the 32+4 pending cold cases per account in a single matrix."""
import json
import os
import sys
import milp_batch as main
import milp_extra as extra


def plan(repo):
    jobs = main.plan(repo) + extra.plan(repo)
    if len(jobs) != 36 or len({job["case"] for job in jobs}) != 36:
        raise ValueError("Unexpected case assignment")
    return jobs


if __name__ == "__main__":
    jobs = plan(os.environ["GITHUB_REPOSITORY"])
    if sys.argv[1] == "plan":
        print(json.dumps(jobs))
    elif sys.argv[1] == "collect":
        sys.exit(int(main.collect(jobs)))
    else:
        raise ValueError(sys.argv[1])
