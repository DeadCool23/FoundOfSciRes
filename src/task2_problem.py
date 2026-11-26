"""Стационарный тест второй задачи: переменная теплопроводность."""

from task1_problem import exact_temperature, boundary_temperature


def conductivity(x, z):
    return 1 + x


def source(x, z):
    return -60 - 120 * x
