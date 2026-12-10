"""Сравнение методов на всех узлах расчётной сетки."""

import json
import math
import platform
from pathlib import Path

from lunar_dust import mc_points, parameters, reference, solve_grid
from monte_carlo import solve_monte_carlo, walk, walk_circles
from monte_carlo_parallel import solve_monte_carlo_parallel
from settling import solve_settling
from task1_problem import boundary_temperature, exact_temperature, source


def errors(values, exact):
    differences = [actual - expected for actual, expected in zip(values, exact, strict=True)]
    return {
        "max_error": max(map(abs, differences)),
        "rmse": math.sqrt(math.fsum(value ** 2 for value in differences) / len(differences)),
    }


def compare_plate(k, workers):
    nodes = [(n, j) for n in range(1, k) for j in range(1, k)]
    exact = [exact_temperature(j / k, n / k) for n, j in nodes]
    field, _, seconds, _ = solve_settling(k, 0.02, 1e-6, 20000, source, boundary_temperature, 20)
    rows = [{"method": "settling", "sequential": seconds,
             **errors([field[n][j] for n, j in nodes], exact)}]
    for particles in (100, 1000, 10000, 100000):
        for name, trajectory in (("mesh", walk), ("circles", walk_circles)):
            args = (k, particles, 19000, source, boundary_temperature)
            field, se, sequential, steps = solve_monte_carlo(*args, walk_function=trajectory)
            parallel_field, parallel_se, parallel, parallel_steps = solve_monte_carlo_parallel(
                *args, workers=workers, walk_function=trajectory
            )
            assert (field, se, steps) == (parallel_field, parallel_se, parallel_steps)
            rows.append({"method": name, "particles": particles, "sequential": sequential,
                         "parallel": parallel, "steps": steps,
                         **errors([field[n][j] for n, j in nodes], exact)})
            print("plate", rows[-1], flush=True)
    return rows


def compare_lunar(k, workers):
    p = parameters()
    length = p["length"]
    nodes = [(n, j) for n in range(1, k) for j in range(1, k)]
    points = [((j / k - 0.5) * length, n / k * length) for n, j in nodes]
    exact = [reference(x, z, p) for x, z in points]
    field, seconds, _, _ = solve_grid(k, p)
    rows = [{"method": "settling", "sequential": seconds,
             **errors([field[n][j] for n, j in nodes], exact)}]
    particles = 1000
    for method in ("mesh", "circles"):
        estimates, sequential = mc_points(points, p, particles, method=method, intervals=k)
        parallel_estimates, parallel = mc_points(
            points, p, particles, workers=workers, method=method, intervals=k
        )
        assert estimates == parallel_estimates
        rows.append({"method": method, "particles": particles, "sequential": sequential,
                     "parallel": parallel, **errors([row[0] for row in estimates], exact)})
    return rows


if __name__ == "__main__":
    k, workers = 10, 20
    results = {
        "k": k, "workers": workers,
        "python": platform.python_version(), "platform": platform.platform(),
        "plate": compare_plate(k, workers),
        "lunar": compare_lunar(k, workers),
    }
    Path(__file__).with_name("full_grid_results.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8"
    )
