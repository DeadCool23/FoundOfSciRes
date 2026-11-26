"""Установление и Монте-Карло для div(k grad u)=f на единичном квадрате."""

import math
import multiprocessing
import random
import time

from numerical_common import create_field, copy_field, solve_tridiagonal


def coefficients(n, k, intervals, conductivity):
    h = 1.0 / intervals
    x = k * h
    z = n * h
    left = conductivity(x - h / 2, z) / (h * h)
    right = conductivity(x + h / 2, z) / (h * h)
    down = conductivity(x, z - h / 2) / (h * h)
    up = conductivity(x, z + h / 2) / (h * h)
    if min(left, right, down, up) <= 0:
        raise ValueError("Теплопроводность должна быть положительной")
    return left, right, down, up


def build_coefficients(intervals, conductivity):
    table = []
    for n in range(intervals + 1):
        row = [None] * (intervals + 1)
        for k in range(1, intervals):
            if n > 0 and n < intervals:
                row[k] = coefficients(n, k, intervals, conductivity)
        table.append(row)
    return table


def residual(field, intervals, source_function, table):
    maximum = 0.0
    h = 1.0 / intervals
    for n in range(1, intervals):
        for k in range(1, intervals):
            left, right, down, up = table[n][k]
            value = left * (field[n][k - 1] - field[n][k])
            value = value + right * (field[n][k + 1] - field[n][k])
            value = value + down * (field[n - 1][k] - field[n][k])
            value = value + up * (field[n + 1][k] - field[n][k])
            error = abs(value - source_function(k * h, n * h))
            if error > maximum:
                maximum = error
    return maximum


def solve_settling(intervals, tau, tolerance, max_iterations,
                   source_function, boundary_function, conductivity,
                   initial_value=0.0, capacity=1.0):
    if capacity <= 0 or tau <= 0:
        raise ValueError("c и шаг времени должны быть положительными")
    start = time.perf_counter()
    table = build_coefficients(intervals, conductivity)
    field = create_field(intervals, boundary_function, initial_value)
    h = 1.0 / intervals
    theta = tau / (2 * capacity)
    history = []
    for iteration in range(1, max_iterations + 1):
        middle = copy_field(field)
        for n in range(1, intervals):
            a = []
            b = []
            c = []
            d = []
            for k in range(1, intervals):
                left, right, down, up = table[n][k]
                value = field[n][k] + theta * (
                    down * (field[n - 1][k] - field[n][k])
                    + up * (field[n + 1][k] - field[n][k])
                    - source_function(k * h, n * h))
                if k == 1:
                    value = value + theta * left * middle[n][0]
                if k == intervals - 1:
                    value = value + theta * right * middle[n][intervals]
                a.append(-theta * left)
                b.append(1 + theta * (left + right))
                c.append(-theta * right)
                d.append(value)
            a[0] = 0
            c[len(c) - 1] = 0
            solution = solve_tridiagonal(a, b, c, d)
            for k in range(1, intervals):
                middle[n][k] = solution[k - 1]

        new_field = copy_field(middle)
        for k in range(1, intervals):
            a = []
            b = []
            c = []
            d = []
            for n in range(1, intervals):
                left, right, down, up = table[n][k]
                value = middle[n][k] + theta * (
                    left * (middle[n][k - 1] - middle[n][k])
                    + right * (middle[n][k + 1] - middle[n][k])
                    - source_function(k * h, n * h))
                if n == 1:
                    value = value + theta * down * new_field[0][k]
                if n == intervals - 1:
                    value = value + theta * up * new_field[intervals][k]
                a.append(-theta * down)
                b.append(1 + theta * (down + up))
                c.append(-theta * up)
                d.append(value)
            a[0] = 0
            c[len(c) - 1] = 0
            solution = solve_tridiagonal(a, b, c, d)
            for n in range(1, intervals):
                new_field[n][k] = solution[n - 1]
        field = new_field
        current = residual(field, intervals, source_function, table)
        history.append(current)
        if current < tolerance:
            return field, iteration, time.perf_counter() - start, history
    raise RuntimeError("Метод установления не сошёлся")


def build_walk_table(intervals, conductivity, source_function):
    table = build_coefficients(intervals, conductivity)
    h = 1.0 / intervals
    for n in range(1, intervals):
        for k in range(1, intervals):
            left, right, down, up = table[n][k]
            total = left + right + down + up
            table[n][k] = (left / total, (left + right) / total,
                           (left + right + down) / total,
                           -source_function(k * h, n * h) / total)
    return table


def walk(n, k, intervals, generator, table, boundary_function):
    result = 0.0
    steps = 0
    while n > 0 and n < intervals and k > 0 and k < intervals:
        p1, p2, p3, addition = table[n][k]
        result = result + addition
        choice = generator.random()
        if choice < p1:
            k = k - 1
        elif choice < p2:
            k = k + 1
        elif choice < p3:
            n = n - 1
        else:
            n = n + 1
        steps = steps + 1
    result = result + boundary_function(k / intervals, n / intervals)
    return result, steps


def estimate_point(n, k, intervals, particles, generator, table, boundary_function):
    if particles < 2:
        raise ValueError("Нужно хотя бы две траектории")
    mean = 0.0
    squared_sum = 0.0
    total_steps = 0
    for particle in range(particles):
        value, steps = walk(n, k, intervals, generator, table, boundary_function)
        difference = value - mean
        mean = mean + difference / (particle + 1)
        squared_sum = squared_sum + difference * (value - mean)
        total_steps = total_steps + steps
    standard_error = math.sqrt(squared_sum / ((particles - 1) * particles))
    return mean, standard_error, total_steps


def calculate_point(task):
    n, k, intervals, particles, seed, table, boundary_function = task
    generator = random.Random(seed + n * (intervals + 1) + k)
    value, error, steps = estimate_point(
        n, k, intervals, particles, generator, table, boundary_function)
    return n, k, value, error, steps


def solve_monte_carlo(intervals, particles, seed, source_function,
                       boundary_function, conductivity, workers=1):
    """workers=1 — последовательно; workers>1 — пул процессов spawn.

    Передаваемые функции должны находиться в импортируемых .py-модулях.
    Для вызова из скрипта с пулом нужен блок if __name__ == '__main__'.
    """
    if particles < 2 or workers < 1:
        raise ValueError("Нужно N>=2 и хотя бы один процесс")
    start = time.perf_counter()
    table = build_walk_table(intervals, conductivity, source_function)
    field = create_field(intervals, boundary_function)
    errors = create_field(intervals, boundary_function)
    for n in range(intervals + 1):
        for k in range(intervals + 1):
            errors[n][k] = 0.0
    tasks = []
    for n in range(1, intervals):
        for k in range(1, intervals):
            tasks.append((n, k, intervals, particles, seed, table, boundary_function))
    if workers == 1:
        results = []
        for i in range(len(tasks)):
            results.append(calculate_point(tasks[i]))
    else:
        context = multiprocessing.get_context("spawn")
        with context.Pool(processes=workers) as pool:
            results = pool.map(calculate_point, tasks, chunksize=1)
    total_steps = 0
    for i in range(len(results)):
        n, k, value, error, steps = results[i]
        field[n][k] = value
        errors[n][k] = error
        total_steps = total_steps + steps
    return field, errors, time.perf_counter() - start, total_steps
