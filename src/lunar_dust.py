"""Двумерная вакуумная модель заряженного теневого участка.

Координаты x,z — метры; z направлена вверх. Блуждания — вычислительные,
а не траектории пыли. Используются обычные циклы и стандартная библиотека.
"""

import math
import multiprocessing
import random
import time

from settling import solve_settling


def parameters():
    return {"length": 0.1, "width": 0.02, "sun": 5.0, "shadow": -100.0,
            "grain_radius": 1e-7, "grain_voltage": 10.0, "density": 2700.0,
            "gravity": 1.62, "epsilon0": 8.854e-12, "electron_charge": 1.602176634e-19,
            "A": (0.03, 1e-5), "B": (0.005, 0.01)}


def reference(x, z, p):
    """Точное гармоническое продолжение постоянного потенциала полосы."""
    a = p["width"] / 2
    if z == 0:
        # На разрыве задаём среднее односторонних пределов.
        # Допуск исключает смену стороны из-за округления координат узлов.
        if abs(abs(x) - a) <= 1e-12 * p["length"]:
            return (p["sun"] + p["shadow"]) / 2
        if -a < x < a:
            return p["shadow"]
        return p["sun"]
    weight = (math.atan2(x + a, z) - math.atan2(x - a, z)) / math.pi
    return p["sun"] + (p["shadow"] - p["sun"]) * weight


def zero_source(x, z):
    return 0.0


def smooth_reference(x, z, p, edge_width):
    """Гармоническая модель с линейным переходом вместо скачка.

    Усреднение решения полосы по её смещению в пределах edge_width.
    Это независимая проверка чувствительности, не новый измеренный профиль.
    """
    if edge_width <= 0:
        return reference(x, z, p)

    def primitive(u):
        if z == 0:
            return math.pi * abs(u) / 2
        return u * math.atan2(u, z) - z * math.log(u * u + z * z) / 2

    a = p["width"] / 2
    d = edge_width / 2
    weight = (primitive(x + a + d) - primitive(x + a - d)
              - primitive(x - a + d) + primitive(x - a - d)) / (math.pi * edge_width)
    return p["sun"] + (p["shadow"] - p["sun"]) * weight


def solve_grid(intervals, p, tolerance=1e-5):
    # Существующий решатель работает на единичном квадрате.
    # Для Лапласа равномерное масштабирование не меняет правую часть 0.
    def boundary(X, Z):
        return reference((X - 0.5) * p["length"], Z * p["length"], p)

    start = time.perf_counter()
    field, iterations, elapsed, history = solve_settling(
        intervals, 1.0 / intervals, tolerance, 20000,
        zero_source, boundary, p["sun"])
    return field, time.perf_counter() - start, iterations, history


def grid_value(field, x, z, p):
    """Билинейная интерполяция для точки, не обязательно совпадающей с узлом."""
    m = len(field) - 1
    X = (x / p["length"] + 0.5) * m
    Z = z / p["length"] * m
    k = min(int(X), m - 1)
    n = min(int(Z), m - 1)
    tx = X - k
    tz = Z - n
    return ((1 - tz) * ((1 - tx) * field[n][k] + tx * field[n][k + 1])
            + tz * ((1 - tx) * field[n + 1][k] + tx * field[n + 1][k + 1]))


def circle_walk(x, z, p, epsilon, generator):
    L = p["length"]
    steps = 0
    while True:
        distances = [x + L / 2, L / 2 - x, z, L - z]
        radius = min(distances)
        side = distances.index(radius)
        if radius <= epsilon:
            if side == 0:
                x = -L / 2
            elif side == 1:
                x = L / 2
            elif side == 2:
                z = 0.0
            else:
                z = L
            return reference(x, z, p), steps
        angle = 2 * math.pi * generator.random()
        x = x + radius * math.cos(angle)
        z = z + radius * math.sin(angle)
        steps = steps + 1


def mesh_walk(n, k, intervals, p, generator):
    steps = 0
    while 0 < n < intervals and 0 < k < intervals:
        direction = generator.randrange(4)
        if direction == 0:
            k = k - 1
        elif direction == 1:
            k = k + 1
        elif direction == 2:
            n = n - 1
        else:
            n = n + 1
        steps = steps + 1
    x = (k / intervals - 0.5) * p["length"]
    z = n / intervals * p["length"]
    return reference(x, z, p), steps


def batch_task(task):
    index, point, count, seed, method, intervals, p, epsilon = task
    generator = random.Random(seed)
    x, z = point
    if method == "mesh":
        raw_k = (x / p["length"] + 0.5) * intervals
        raw_n = z / p["length"] * intervals
        k = round(raw_k)
        n = round(raw_n)
        if abs(raw_k - k) > 1e-8 or abs(raw_n - n) > 1e-8:
            raise ValueError("Начало сеточной траектории должно совпадать с узлом")
    mean = 0.0
    squared_sum = 0.0
    total_steps = 0
    for i in range(count):
        if method == "mesh":
            value, steps = mesh_walk(n, k, intervals, p, generator)
        else:
            value, steps = circle_walk(x, z, p, epsilon, generator)
        difference = value - mean
        mean = mean + difference / (i + 1)
        squared_sum = squared_sum + difference * (value - mean)
        total_steps = total_steps + steps
    return index, count, mean, squared_sum, total_steps


def mc_points(points, p, particles, seed=19000, workers=1, method="circles",
              intervals=40, epsilon=1e-8, batch_size=500):
    """Оценки в заданных точках: mean, SE, средняя длина пути, полное время.

    Блоки и их seed одинаковы в последовательном и параллельном запуске.
    workers=20 работает и для одной точки: её траектории делятся на блоки.
    Пул spawn пригоден для Jupyter; из скрипта нужен __main__ guard.
    """
    if particles < 2 or workers < 1 or batch_size < 1:
        raise ValueError("Нужно N>=2, workers>=1, batch_size>=1")
    if method not in ["circles", "mesh"]:
        raise ValueError("Неизвестный метод")
    start = time.perf_counter()
    tasks = []
    for i in range(len(points)):
        remaining = particles
        batch = 0
        while remaining > 0:
            count = min(batch_size, remaining)
            batch_seed = seed + i * 1000003 + batch
            tasks.append((i, points[i], count, batch_seed, method, intervals, p, epsilon))
            remaining = remaining - count
            batch = batch + 1
    if workers == 1:
        results = []
        for task in tasks:
            results.append(batch_task(task))
    else:
        context = multiprocessing.get_context("spawn")
        with context.Pool(processes=workers) as pool:
            results = pool.map(batch_task, tasks, chunksize=1)
    counts = [0] * len(points)
    means = [0.0] * len(points)
    sums = [0.0] * len(points)
    steps = [0] * len(points)
    for result in results:
        i, count, mean, squared_sum, step_count = result
        old_count = counts[i]
        total = old_count + count
        difference = mean - means[i]
        means[i] = means[i] + difference * count / total
        sums[i] = sums[i] + squared_sum + difference * difference * old_count * count / total
        counts[i] = total
        steps[i] = steps[i] + step_count
    estimates = []
    for i in range(len(points)):
        se = math.sqrt(sums[i] / ((particles - 1) * particles))
        estimates.append([means[i], se, steps[i] / particles])
    return estimates, time.perf_counter() - start


def dust_energy(phi_B, p, radius=None):
    if radius is None:
        radius = p["grain_radius"]
    charge = 4 * math.pi * p["epsilon0"] * radius * p["grain_voltage"]
    mass = 4 * math.pi * radius ** 3 * p["density"] / 3
    phi_A = reference(p["A"][0], p["A"][1], p)
    work = charge * (phi_A - phi_B)
    height = p["B"][1] - p["A"][1]
    energy = work - mass * p["gravity"] * height
    speed = None
    if energy >= 0:
        speed = math.sqrt(2 * energy / mass)
    return {"charge": charge, "mass": mass, "work_J": work,
            "work_eV": work / p["electron_charge"], "gravity_J": mass * p["gravity"] * height,
            "conditional_speed": speed}


def sample_path(point, p, seed, epsilon=1e-8):
    # Только иллюстрация вычислительной траектории, не движения пыли.
    generator = random.Random(seed)
    x, z = point
    xs = [x]
    zs = [z]
    L = p["length"]
    while True:
        radius = min(x + L / 2, L / 2 - x, z, L - z)
        if radius <= epsilon:
            return xs, zs
        angle = 2 * math.pi * generator.random()
        x = x + radius * math.cos(angle)
        z = z + radius * math.sin(angle)
        xs.append(x)
        zs.append(z)


def run_experiment():
    p = parameters()
    result = {"parameters": p, "reference_B": reference(p["B"][0], p["B"][1], p),
              "grid": [], "local_mc": [], "repeated_B": [], "epsilon": [],
              "width_sweep": [], "height_sweep": []}
    for m in [10, 20, 40, 80]:
        times = []
        for repeat in range(3):
            field, elapsed, iterations, history = solve_grid(m, p)
            times.append(elapsed)
        times.sort()
        value = grid_value(field, p["B"][0], p["B"][1], p)
        result["grid"].append([m, value, abs(value - result["reference_B"]),
                               times[1], iterations, history[-1]])
        if m == 40:
            result["field"] = field
            result["history"] = history
    # Качественное поле МК на отдельной грубой сетке.
    m = 10
    points = []
    for n in range(1, m):
        for k in range(1, m):
            points.append(((k / m - 0.5) * p["length"], n / m * p["length"]))
    coarse, elapsed = mc_points(points, p, 1000, workers=20, method="mesh", intervals=m)
    coarse_grid, grid_time, iterations, history = solve_grid(m, p)
    result["coarse"] = {"intervals": m, "estimates": coarse, "points": points,
                        "time": elapsed, "grid": coarse_grid, "grid_time": grid_time}
    for method in ["mesh", "circles"]:
        for particles in [1000, 10000]:
            times = []
            ptimes = []
            for repeat in range(3):
                estimates, elapsed = mc_points([p["B"]], p, particles, 19000 + 1000 * repeat,
                                               method=method)
                parallel, pelapsed = mc_points([p["B"]], p, particles, 19000 + 1000 * repeat,
                                               workers=20, method=method)
                assert estimates == parallel
                times.append(elapsed)
                ptimes.append(pelapsed)
                result["local_mc"].append([method, particles, repeat, estimates[0], elapsed, pelapsed])
    for repeat in range(20):
        values, elapsed = mc_points([p["B"]], p, 1000, 90000 + repeat)
        result["repeated_B"].append(values[0][0])
    for epsilon in [1e-5, 1e-7, 1e-9]:
        values, elapsed = mc_points([p["B"]], p, 10000, epsilon=epsilon)
        result["epsilon"].append([epsilon, values[0], elapsed])
    for width in [0.01, 0.02, 0.04]:
        pp = dict(p)
        pp["width"] = width
        field, elapsed, iterations, history = solve_grid(40, pp)
        values, mc_time = mc_points([pp["B"]], pp, 10000)
        result["width_sweep"].append([width, reference(pp["B"][0], pp["B"][1], pp),
                                       grid_value(field, pp["B"][0], pp["B"][1], pp), values[0]])
    points = []
    for height in [0.0025, 0.005, 0.01, 0.02, 0.04]:
        points.append((0.0, height))
    values, elapsed = mc_points(points, p, 10000, workers=20)
    for i in range(len(points)):
        result["height_sweep"].append([points[i][1], reference(points[i][0], points[i][1], p),
                                       grid_value(result["field"], points[i][0], points[i][1], p), values[i]])
    result["energy"] = dust_energy(result["reference_B"], p)
    return result
