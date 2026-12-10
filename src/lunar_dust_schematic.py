"""Интерактивная схема лунной теневой полосы. Требуется Plotly."""

import argparse
import math
from pathlib import Path

import plotly.graph_objects as go


def patch(figure, vertices, color):
    """Добавить четырёхугольник из двух треугольников."""
    x, y, z = zip(*vertices)
    figure.add_trace(go.Mesh3d(
        x=x, y=y, z=z, i=[0, 0], j=[1, 2], k=[2, 3],
        color=color, lighting={"ambient": 1, "diffuse": 0},
        hoverinfo="skip", showlegend=False,
    ))


def taper(figure, center, bottom, top, color, sides=32):
    """Добавить усечённый конус с закрытым верхом и низом."""
    cx, cy = center
    angles = [2 * math.pi * index / sides for index in range(sides)]
    vertices = [
        (cx + radius * math.cos(angle), cy + radius * math.sin(angle), height)
        for height, radius in (bottom, top)
        for angle in angles
    ]
    triangles = []
    for index in range(sides):
        following = (index + 1) % sides
        triangles.extend([
            (index, following, index + sides),
            (following, following + sides, index + sides),
        ])
    for index in range(1, sides - 1):
        triangles.extend([(0, index + 1, index), (sides, sides + index, sides + index + 1)])
    x, y, z = zip(*vertices)
    i, j, k = zip(*triangles)
    figure.add_trace(go.Mesh3d(
        x=x, y=y, z=z, i=i, j=j, k=k, color=color,
        lighting={"ambient": 0.62, "diffuse": 0.86, "specular": 0.22, "roughness": 0.48},
        lightposition={"x": -6, "y": -8, "z": 12},
        hoverinfo="skip", showlegend=False,
    ))


def line(figure, points, color, width, dash="solid"):
    x, y, z = zip(*points)
    figure.add_trace(go.Scatter3d(
        x=x, y=y, z=z, mode="lines", line={"color": color, "width": width, "dash": dash},
        hoverinfo="skip", showlegend=False,
    ))


def arrow(figure, origin, tip, color):
    line(figure, [origin, tip], color, 5)
    x, y, z = tip
    dx, dy, dz = (end - start for start, end in zip(origin, tip))
    length = math.hypot(dx, dy, dz)
    figure.add_trace(go.Cone(
        x=[x], y=[y], z=[z], u=[dx / length], v=[dy / length], w=[dz / length],
        anchor="tip", sizemode="absolute", sizeref=0.38, showscale=False,
        colorscale=[[0, color], [1, color]], hoverinfo="skip",
    ))


def label(figure, point, text, color="#263345", size=14):
    x, y, z = point
    figure.add_trace(go.Scatter3d(
        x=[x], y=[y], z=[z], mode="text", text=[text],
        textfont={"size": size, "color": color}, hoverinfo="skip", showlegend=False,
    ))


def build_figure():
    # Все координаты в сантиметрах. В расчёте полоса однородна вдоль y.
    figure = go.Figure()
    front, back = -4, 4
    for left, right, color in [(-5, -1, "#b8b2a7"), (-1, 1, "#354359"), (1, 5, "#b8b2a7")]:
        patch(figure, [(left, front, 0), (right, front, 0),
                       (right, back, 0), (left, back, 0)], color)
        patch(figure, [(left, front, -0.22), (right, front, -0.22),
                       (right, front, 0), (left, front, 0)], "#88857e")
    patch(figure, [(5, front, -0.22), (5, back, -0.22),
                   (5, back, 0), (5, front, 0)], "#97938a")
    for x in (-1, 1):
        line(figure, [(x, front, 0.015), (x, back, 0.015)], "#edf0f4", 2)

    foot = (3.15, 1.65)
    taper(figure, foot, (0.01, 0.91), (0.23, 0.69), "#77889b")
    taper(figure, foot, (0.23, 0.31), (0.54, 0.27), "#b1bdc9")
    taper(figure, foot, (0.54, 0.18), (3.75, 0.22), "#8494a7")
    taper(figure, foot, (3.75, 0.37), (4.12, 0.37), "#aab7c5")
    label(figure, (foot[0], foot[1], 4.52), "Ножка аппарата")

    axis_color = "#122539"
    arrow(figure, (0, 0, 0.035), (5.75, 0, 0.035), axis_color)
    arrow(figure, (0, 0, 0.035), (0, 0, 5.65), axis_color)
    label(figure, (6.02, 0, 0.10), "x", axis_color, 19)
    label(figure, (0, 0, 5.97), "z", axis_color, 19)

    # Точка B находится в плоскости y=0 на высоте 1 см.
    point_color = "#da9819"
    line(figure, [(0.5, 0, 0.035), (0.5, 0, 1)], point_color, 4, "dash")
    figure.add_trace(go.Scatter3d(
        x=[0.5], y=[0], z=[1], mode="markers", marker={"size": 6, "color": point_color},
        text=["B: x = 0,5 см; z = 1 см"], hovertemplate="%{text}<extra></extra>",
        showlegend=False,
    ))
    label(figure, (0.95, 0, 1.15), "B", "#805500", 18)
    label(figure, (0, -3.2, 0.09), "Тень, 2 см", "#ffffff")
    label(figure, (-3, -2.6, 0.1), "Освещённая поверхность")

    hidden_axis = {"visible": False}
    figure.update_layout(
        title={"text": "Расчётная схема лунной теневой полосы",
               "subtitle": {"text": "Координаты в сантиметрах. Ножка аппарата показана схематично."}},
        template="plotly_white", height=720, margin={"l": 8, "r": 8, "b": 8, "t": 84},
        scene={
            "xaxis": {**hidden_axis, "range": [-5.6, 6.35]},
            "yaxis": {**hidden_axis, "range": [-4.3, 4.3]},
            "zaxis": {**hidden_axis, "range": [-0.4, 6.3]},
            "aspectmode": "data",
            "camera": {"eye": {"x": 1.15, "y": -1.85, "z": 1.15},
                       "projection": {"type": "orthographic"}},
        },
    )
    return figure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="Сохранить автономную HTML-схему.")
    args = parser.parse_args()
    figure = build_figure()
    if args.html:
        figure.write_html(args.html)
    else:
        figure.show()


if __name__ == "__main__":
    main()
