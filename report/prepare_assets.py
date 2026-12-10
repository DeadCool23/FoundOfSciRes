"""Экспорт уже измеренных данных и рисунков. Решатели повторно не запускаются."""

import base64
import hashlib
import json
import sys
import shutil
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GENERATED = HERE / "generated"
FIGURES = HERE / "figures"


def text(value):
    if isinstance(value, list):
        return "".join(value)
    return value


def find_table(notebook, title, benchmark=False):
    for cell in notebook["cells"]:
        source = text(cell["source"])
        if benchmark and source.startswith("## Физические задачи"):
            break
        for output in cell.get("outputs", []):
            content = text(output.get("data", {}).get("text/markdown", ""))
            if content.startswith("### " + title + "\n"):
                rows = []
                for line in content.splitlines():
                    if line.startswith("|"):
                        row = []
                        for item in line.strip("|").split("|"):
                            row.append(item.strip())
                        rows.append(row)
                if len(rows) < 3:
                    raise ValueError("Пустая таблица: " + title)
                return rows[0], rows[2:]
    raise ValueError("Не найден сохранённый результат: " + title)


def escape(value):
    value = str(value)
    for a, b in [("&", r"\&"), ("%", r"\%"), ("_", r"\_")]:
        value = value.replace(a, b)
    return value


def number(value):
    if value is None or value == "—":
        return "—"
    return r"\num{" + str(value) + "}"


def write_table(name, columns, headers, rows):
    lines = [r"\begin{tabular}{" + columns + "}", r"\toprule"]
    lines.append(" & ".join(headers) + r" \\")
    lines.append(r"\midrule")
    for row in rows:
        lines.append(" & ".join(row).replace("---", "—") + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}"])
    (GENERATED / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_pngs(notebook, prefix):
    paths = []
    for cell in notebook["cells"]:
        for output in cell.get("outputs", []):
            data = output.get("data", {})
            if "image/png" in data:
                path = FIGURES / (prefix + "-%02d.png" % (len(paths) + 1))
                path.write_bytes(base64.b64decode(text(data["image/png"])))
                paths.append(path.name)
    return paths


def write_full_grid(results):
    names = {"settling": "Установление", "mesh": "Сеточный МК", "circles": "МК по окружностям"}
    rows = []
    for result in results["plate"]:
        rows.append([
            names[result["method"]], number(result.get("particles")),
            number("%.6g" % result["max_error"]), number("%.6g" % result["rmse"]),
            number("%.4f" % result["sequential"]),
            number("%.4f" % result["parallel"]) if "parallel" in result else "--",
        ])
    write_table("full_grid_plate.tex", "lrrrrr",
                ["Метод", "$N$", r"$E_\infty$, $^{\circ}$C", r"RMSE, $^{\circ}$C",
                 "$t_1$, с", "$t_{20}$, с"], rows)


def main():
    GENERATED.mkdir(exist_ok=True)
    FIGURES.mkdir(exist_ok=True)
    first_path = ROOT / "src/task1.ipynb"
    lunar_path = ROOT / "src/lunar_dust.ipynb"
    results_path = ROOT / "src/lunar_dust_results.json"
    full_grid_path = ROOT / "src/full_grid_results.json"
    first = json.loads(first_path.read_text(encoding="utf-8"))
    lunar = json.loads(lunar_path.read_text(encoding="utf-8"))
    results = json.loads(results_path.read_text(encoding="utf-8"))
    write_full_grid(json.loads(full_grid_path.read_text(encoding="utf-8")))

    headers, benchmark = find_table(first, "Сравнение методов и время расчёта", True)
    headers, parallel = find_table(first, "Последовательный и параллельный Монте-Карло", True)
    headers, repeated = find_table(first, "Повторные опыты в центре", True)
    headers, settling = find_table(first, "Результат метода установления", True)
    headers, center = find_table(first, "Результаты в центре сетки", True)
    rows = []
    for row in benchmark:
        rendered = [escape(row[0])]
        for value in row[1:]:
            rendered.append(number(value))
        rows.append(rendered)
    write_table("benchmark.tex", "lrrrrr", ["Метод", "$N$", "$t$, с", r"$E_\infty$", "RMSE", "Шаги"], rows)
    plate_rows = []
    parallel_time = {row[0]: number(row[2]) for row in parallel}
    for source, row in zip(benchmark, rows):
        plate_rows.append([row[0], row[1], row[3], row[4], row[2],
                           parallel_time.get(source[1], "--"), row[5]])
    write_table("benchmark_details.tex", "lrrrrrr",
                ["Метод", "$N$", r"$E_\infty$, $^{\circ}$C", r"RMSE, $^{\circ}$C",
                 "$t_1$, с", "$t_{20}$, с", "Шаги МК"], plate_rows)

    rows = []
    for row in parallel:
        rendered = []
        for value in row:
            rendered.append(number(value))
        rows.append(rendered)
    write_table("benchmark_parallel.tex", "rrrrr",
                ["$N$", "$t_1$, с", "$t_{20}$, с", "$S_{20}$", r"$\eta_{20}$"], rows)
    rows = []
    for row in repeated:
        rendered = []
        for value in row:
            rendered.append(number(value))
        rows.append(rendered)
    write_table("benchmark_repeats.tex", "rrr", ["$N$", "Повторы", "RMSE в центре"], rows)

    # Числовой файл для векторных графиков pgfplots по тем же таблицам.
    lines = ["N seq par Emax RMSE centerRMSE speed efficiency referenceRMSE"]
    for i in range(len(parallel)):
        b = benchmark[i + 1]
        p = parallel[i]
        r = repeated[i]
        if b[1] != p[0] or r[0] != p[0]:
            raise ValueError("Не совпадают N в сохранённых таблицах первой серии")
        reference_rmse = float(repeated[0][2]) * (int(repeated[0][0]) / int(r[0])) ** 0.5
        lines.append(" ".join([p[0], p[1], p[2], b[3], b[4], r[2], p[3], p[4], str(reference_rmse)]))
    (GENERATED / "benchmark.dat").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = []
    for row in results["grid"]:
        rows.append([number(row[0]), number("%.8f" % row[1]), number("%.6g" % row[2]),
                     number("%.4f" % row[3]), number(row[4]), number("%.4g" % row[5])])
    write_table("lunar_grid.tex", "rrrrrr",
                ["$K$", r"$\varphi_h(B)$, В", "Ошибка, В", "$t$, с", "Итерации", "$R$"], rows)

    point_rows = [
        ["Установление", number(row[0]), "--", number("%.5f" % row[1]), number("%.6g" % row[2]), "--", "--",
         number("%.4f" % row[3]), "--"]
        for row in results["grid"]
    ]
    for method in ["mesh", "circles"]:
        for particles in sorted({trial[1] for trial in results["local_mc"] if trial[0] == method}):
            trials = []
            for trial in results["local_mc"]:
                if trial[0] == method and trial[1] == particles:
                    trials.append(trial)
            seq = []
            par = []
            ses = []
            squared = 0.0
            maximum = 0.0
            for trial in trials:
                seq.append(trial[4])
                par.append(trial[5])
                ses.append(trial[3][1])
                error = abs(trial[3][0] - results["reference_B"])
                squared += error * error
                maximum = max(maximum, error)
            seq.sort()
            par.sort()
            rmse = (squared / len(trials)) ** 0.5
            name = "Сеточный МК" if method == "mesh" else "МК по окружностям"
            point_rows.append([name, "40" if method == "mesh" else "--",
                               number(particles), number("%.5f" % trials[0][3][0]), number("%.5f" % maximum),
                               number("%.5f" % rmse), number("%.5f" % max(ses)),
                               number("%.4f" % seq[1]), number("%.4f" % par[1])])
    write_table("lunar_point_comparison.tex", "lrrrrrrrr",
                ["Метод", "$K$", "$N$", r"$\varphi(B)$, В", r"$E_{\max}$, В", "RMSE, В",
                 r"$SE_{\max}$, В", "$t_1$, с", "$t_{20}$, с"], point_rows)

    lunar_figures = export_pngs(lunar, "lunar")
    if len(lunar_figures) != 6:
        raise ValueError("Ожидались 6 сохранённых фигур лунного исследования")
    # Не используем старые векторные графики после изменения исходных данных.
    newest_source = max(lunar_path.stat().st_mtime, results_path.stat().st_mtime,
                        (HERE / "render_figures.py").stat().st_mtime,
                        (ROOT / "src/lunar_dust.py").stat().st_mtime)
    extension = "pdf"
    for i in range(1, 7):
        path = FIGURES / ("lunar-%02d.pdf" % i)
        if not path.exists() or path.stat().st_mtime < newest_source:
            extension = "png"
    # Cropped source PDFs contain invisible pieces of earlier article pages.
    # Cairo re-exports only the visible figure, preserving vector paths and text.
    prefix = ""
    if extension == "pdf" and shutil.which("pdftocairo"):
        print_dir = FIGURES / "print"
        print_dir.mkdir(exist_ok=True)
        for i in range(1, 7):
            name = "lunar-%02d.pdf" % i
            subprocess.run(["pdftocairo", "-pdf", str(FIGURES / name),
                            str(print_dir / name)], check=True)
        prefix = "print/"
    elif extension == "pdf":
        extension = "png"
    (GENERATED / "figure_format.tex").write_text(
        r"\newcommand{\LunarFigureExtension}{" + extension + "}\n"
        + r"\newcommand{\LunarFigurePrefix}{" + prefix + "}\n", encoding="utf-8")
    # Берём карту ошибок и профили из основной серии первой задачи.
    for cell in first["cells"]:
        source = text(cell["source"])
        if source.startswith("settling_error_map =") or 'set_title("Сечение z = 0,5")' in source:
            figure_name = "benchmark-errors.png" if source.startswith("settling_error_map =") else "benchmark-profile.png"
            for output in cell.get("outputs", []):
                data = output.get("data", {})
                if "image/png" in data:
                    (FIGURES / figure_name).write_bytes(base64.b64decode(text(data["image/png"])))

    provenance = {"benchmark": benchmark, "parallel": parallel, "center": center,
                  "settling": settling, "lunar_python": results.get("python"),
                  "lunar_platform": results.get("platform"),
                  "benchmark_kernel_metadata": first.get("metadata", {}).get("language_info", {}),
                  "note": "Замеры не перезапускались; CPU измерительных машин не установлен.",
                  "sha256": {}}
    for path in [first_path, lunar_path, results_path, full_grid_path]:
        provenance["sha256"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (GENERATED / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Подготовлены таблицы, числовые данные и 8 рисунков из сохранённых результатов.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--clean"]:
        names = ["article.aux", "article.log", "article.out", "article.toc", "article.pdf"]
        for name in names:
            path = HERE / "build" / name
            if path.is_file():
                path.unlink()
    else:
        main()
