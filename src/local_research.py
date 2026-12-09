"""Локальные физические запросы: сетка и блуждание по окружностям."""

import math
import random
import time

from settling import solve_settling


def heat_exact(x, z):
    return 20 + 20 * (x * (1 - x) + z * (1 - z))


def heat_boundary(x, z):
    return heat_exact(x, z)


def heat_source(x, z):
    return -80


def zero_source(x, z):
    return 0


def voltage_exact(x, z):
    return 100 * math.sin(math.pi * x) * math.sinh(math.pi * z) / math.sinh(math.pi)


def voltage_boundary(x, z):
    if z == 1:
        return 100 * math.sin(math.pi * x)
    return 0


def exit_boundary(x, z):
    if x == 1:
        return 1
    return 0


def exit_exact(x, z):
    # Ряд решения Лапласа: p=1 справа и p=0 на остальных сторонах.
    # Устойчивая форма sinh(m*pi*x)/sinh(m*pi), без переполнения.
    result = 0.0
    for i in range(200):
        m = 2 * i + 1
        a = m * math.pi
        ratio = math.exp(-a * (1 - x)) * (-math.expm1(-2 * a * x))
        ratio = ratio / (-math.expm1(-2 * a))
        result = result + 4 * ratio * math.sin(a * z) / a
    return result


def project_boundary(x, z):
    # Ближайшая точка границы единичного квадрата.
    distance = min(x, 1 - x, z, 1 - z)
    if distance == x:
        return 0.0, z
    if distance == 1 - x:
        return 1.0, z
    if distance == z:
        return x, 0.0
    return x, 1.0


def walk_on_circles(x, z, source_value, boundary_function, epsilon, generator):
    result = 0.0
    steps = 0
    while True:
        radius = min(x, 1 - x, z, 1 - z)
        if radius <= epsilon:
            bx, bz = project_boundary(x, z)
            return result + boundary_function(bx, bz), steps
        # Формула среднего для Пуассона в круге при постоянном f.
        result = result - source_value * radius * radius / 4
        angle = 2 * math.pi * generator.random()
        x = x + radius * math.cos(angle)
        z = z + radius * math.sin(angle)
        steps = steps + 1


def estimate_local(case, particles, epsilon, seed):
    """Одна точка либо непрерывное среднее по D=[0.4,0.6]^2."""
    generator = random.Random(seed)
    source_value = 0
    boundary_function = exit_boundary
    if case == "heat" or case == "area":
        source_value = -80
        boundary_function = heat_boundary
    elif case == "voltage":
        boundary_function = voltage_boundary
    mean = 0.0
    squared_sum = 0.0
    total_steps = 0
    start = time.perf_counter()
    for i in range(particles):
        if case == "area":
            x = 0.4 + 0.2 * generator.random()
            z = 0.4 + 0.2 * generator.random()
        elif case == "exit":
            x = 0.75
            z = 0.5
        else:
            x = 0.5
            z = 0.5
        value, steps = walk_on_circles(
            x, z, source_value, boundary_function, epsilon, generator)
        difference = value - mean
        mean = mean + difference / (i + 1)
        squared_sum = squared_sum + difference * (value - mean)
        total_steps = total_steps + steps
    elapsed = time.perf_counter() - start
    standard_error = math.sqrt(squared_sum / ((particles - 1) * particles))
    return mean, standard_error, elapsed, total_steps


def area_mean(field, intervals):
    # Интеграл билинейного интерполянта, даже если край D проходит внутри ячейки.
    h = 1.0 / intervals
    weights = [0.0] * (intervals + 1)
    for k in range(intervals):
        left = max(0.4, k * h)
        right = min(0.6, (k + 1) * h)
        if right > left:
            fraction = ((left + right) / 2 - k * h) / h
            weights[k] = weights[k] + (right - left) * (1 - fraction)
            weights[k + 1] = weights[k + 1] + (right - left) * fraction
    total = 0.0
    for n in range(intervals + 1):
        for k in range(intervals + 1):
            total = total + weights[n] * weights[k] * field[n][k]
    return total / 0.04


def solve_grid(case, intervals):
    source_function = zero_source
    boundary_function = exit_boundary
    initial = 0.0
    if case == "heat":
        source_function = heat_source
        boundary_function = heat_boundary
        initial = 20.0
    elif case == "voltage":
        boundary_function = voltage_boundary
    start = time.perf_counter()
    field, iterations, elapsed, history = solve_settling(
        intervals, 1.0 / intervals, 0.00001, 20000,
        source_function, boundary_function, initial)
    if case == "exit":
        value = field[intervals // 2][3 * intervals // 4]
    else:
        value = field[intervals // 2][intervals // 2]
    region_value = None
    if case == "heat":
        region_value = area_mean(field, intervals)
    elapsed = time.perf_counter() - start
    return value, region_value, elapsed, iterations


def references():
    return {
        "heat": 30.0,
        "area": 30 - 40 * (0.2 ** 2 / 12),
        "voltage": voltage_exact(0.5, 0.5),
        "exit": exit_exact(0.75, 0.5),
    }


def run_research(grid_sizes, particle_counts, repeats, epsilon):
    """Возвращает только измеренные результаты, без графиков и печати."""
    exact = references()
    grid_rows = []
    mc_rows = []
    for intervals in grid_sizes:
        if intervals % 4 != 0:
            raise ValueError("Для контрольных точек число интервалов кратно 4")
        for case in ["heat", "voltage", "exit"]:
            times = []
            for repeat in range(repeats):
                value, area, elapsed, iterations = solve_grid(case, intervals)
                times.append(elapsed)
            times.sort()
            median = times[len(times) // 2]
            grid_rows.append([case, intervals, value, abs(value - exact[case]), median, iterations])
            if case == "heat":
                grid_rows.append(["area", intervals, area, abs(area - exact["area"]), median, iterations])
    for case in ["heat", "area", "voltage", "exit"]:
        for particles in particle_counts:
            squared_sum = 0.0
            values = []
            errors = []
            times = []
            steps = 0
            for repeat in range(repeats):
                value, se, elapsed, count = estimate_local(
                    case, particles, epsilon, 19000 + 1000 * repeat)
                values.append(value)
                errors.append(se)
                times.append(elapsed)
                steps = steps + count
                squared_sum = squared_sum + (value - exact[case]) ** 2
            times.sort()
            mc_rows.append([case, particles, values[0], errors[0],
                            math.sqrt(squared_sum / repeats), times[len(times) // 2],
                            steps / (particles * repeats),
                            max(abs(min(values) - exact[case]), abs(max(values) - exact[case])),
                            max(errors)])
    return {"grid": grid_rows, "mc": mc_rows, "repeats": repeats,
            "epsilon": epsilon, "references": exact}


def epsilon_study(particles, repeats):
    rows = []
    exact = references()
    for case in ["heat", "area", "voltage", "exit"]:
        for epsilon in [0.0001, 0.000001, 0.00000001]:
            squared_sum = 0.0
            mean = 0.0
            for repeat in range(repeats):
                value, se, elapsed, steps = estimate_local(
                    case, particles, epsilon, 19000 + 1000 * repeat)
                mean = mean + value / repeats
                squared_sum = squared_sum + (value - exact[case]) ** 2
            rows.append([case, epsilon, mean, math.sqrt(squared_sum / repeats)])
    return rows


def gridwalk_study():
    # Контроль: локальный запрос со старым блужданием по соседним узлам.
    from monte_carlo import estimate_point

    rows = []
    exact = references()
    for intervals in [20, 80]:
        for case in ["heat", "voltage", "exit"]:
            source_function = zero_source
            boundary_function = exit_boundary
            k = intervals // 2
            if case == "heat":
                source_function = heat_source
                boundary_function = heat_boundary
            elif case == "voltage":
                boundary_function = voltage_boundary
            else:
                k = 3 * intervals // 4
            generator = random.Random(19000)
            start = time.perf_counter()
            value, se, steps = estimate_point(
                intervals // 2, k, intervals, 1000, generator,
                source_function, boundary_function)
            elapsed = time.perf_counter() - start
            rows.append([case, intervals, 1000, value, abs(value - exact[case]),
                         se, elapsed, steps / 1000])
    return rows


def show_case_study(results, case, title, tolerances):
    """Таблицы и графики строго одной физической задачи."""
    from notebook_output import show_table, show_note
    import matplotlib.pyplot as plt

    rows = []
    grid_times = []
    grid_errors = []
    mc_times = []
    mc_errors = []
    exact = results["references"][case]
    for row in results["grid"]:
        if row[0] == case:
            rows.append(["Сетка", "K=" + str(row[1]), "%.8f" % row[2],
                         "%.6g" % row[3], "—", "—", "%.6f" % row[4]])
            grid_times.append(row[4])
            grid_errors.append(max(row[3], 1e-14))
    for row in results["mc"]:
        if row[0] == case:
            rows.append(["Локальный МК", "N=" + str(row[1]), "%.8f" % row[2],
                         "%.6g" % abs(row[2] - exact), "%.6g" % row[4],
                         "%.6g" % (1.96 * row[8]), "%.6f" % row[5]])
            mc_times.append(row[5])
            mc_errors.append(row[4])
    show_table(title + ": результаты", ["Метод", "Настройка", "Ответ",
               "Абс. ошибка ответа", "RMSE повторов", "Макс. 1.96 SE", "Время, с"], rows)

    fair_rows = []
    speedups = []
    plot_tolerances = []
    for tolerance in tolerances:
        best_grid = None
        best_mc = None
        for row in results["grid"]:
            if row[0] == case and row[3] <= tolerance:
                if best_grid is None or row[4] < best_grid[4]:
                    best_grid = row
        for row in results["mc"]:
            if row[0] == case and row[7] <= tolerance and 1.96 * row[8] <= tolerance:
                if best_mc is None or row[5] < best_mc[5]:
                    best_mc = row
        if best_grid is not None and best_mc is not None:
            speedup = best_grid[4] / best_mc[5]
            winner = "Монте-Карло"
            if speedup < 1:
                winner = "Сетка"
            fair_rows.append([tolerance, best_grid[1], best_mc[1],
                              "%.6f" % best_grid[4], "%.6f" % best_mc[5],
                              "%.3f" % speedup, winner])
            speedups.append(speedup)
            plot_tolerances.append(tolerance)
        else:
            fair_rows.append([tolerance, "—", "—", "—", "—", "—", "Нет настройки"])
    show_table(title + ": одинаковый допуск", ["Допуск", "K", "N", "Сетка, с",
               "МК, с", "t сетки / t МК", "Быстрее"], fair_rows)

    figure, axes = plt.subplots(1, 2, figsize=(13, 4.5), layout="constrained")
    axes[0].loglog(grid_times, grid_errors, "o-", label="Сетка: абс. ошибка")
    axes[0].loglog(mc_times, mc_errors, "s-", label="МК: RMSE повторов")
    axes[0].set_title(title)
    axes[0].set_xlabel("Медианное время, с")
    axes[0].set_ylabel("Ошибка")
    axes[0].legend()
    axes[1].plot(plot_tolerances, speedups, "o-")
    axes[1].axhline(1, color="gray", linestyle="--")
    axes[1].set_title("Сравнение при одинаковом допуске")
    axes[1].set_xlabel("Допустимая абсолютная ошибка")
    axes[1].set_ylabel("t сетки / t МК")
    for i in range(2):
        axes[i].grid(True)
    plt.show()
    show_note("Значение отношения меньше 1 означает, что сеточный метод быстрее.")
