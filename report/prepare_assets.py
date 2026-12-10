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
    # Natural widths match the accepted sample; long energy labels wrap at 4.4 cm.
    if name == "lunar_energy.tex":
        columns = r"p{4.4cm}" + columns[1:]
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


def main():
    GENERATED.mkdir(exist_ok=True)
    FIGURES.mkdir(exist_ok=True)
    first_path = ROOT / "src/task1.ipynb"
    lunar_path = ROOT / "src/lunar_dust.ipynb"
    results_path = ROOT / "src/lunar_dust_results.json"
    first = json.loads(first_path.read_text(encoding="utf-8"))
    lunar = json.loads(lunar_path.read_text(encoding="utf-8"))
    results = json.loads(results_path.read_text(encoding="utf-8"))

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
    write_table("benchmark_details.tex", "lrrr",
                ["Метод", "$N$", r"$E_\infty$, $^{\circ}$C", "Число шагов МК"],
                [[row[i] for i in [0, 1, 3, 5]] for row in rows])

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
    lines = ["N seq par Emax RMSE centerRMSE speed efficiency"]
    for i in range(len(parallel)):
        b = benchmark[i + 1]
        p = parallel[i]
        r = repeated[i]
        if b[1] != p[0] or r[0] != p[0]:
            raise ValueError("Не совпадают N в сохранённых таблицах первой серии")
        lines.append(" ".join([p[0], p[1], p[2], b[3], b[4], r[2], p[3], p[4]]))
    (GENERATED / "benchmark.dat").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = []
    for row in results["grid"]:
        rows.append([number(row[0]), number("%.8f" % row[1]), number("%.6g" % row[2]),
                     number("%.4f" % row[3]), number(row[4]), number("%.4g" % row[5])])
    write_table("lunar_grid.tex", "rrrrrr",
                ["$K$", r"$\varphi_h(B)$, В", "Ошибка, В", "$t$, с", "Итерации", "$R$"], rows)

    summaries = []
    rows = []
    for method in ["mesh", "circles"]:
        for particles in [1000, 10000]:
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
            name = "Сетка" if method == "mesh" else "Окружности"
            rows.append([name, number(particles), number("%.5f" % trials[0][3][0]),
                         number("%.5f" % max(ses)), number("%.5f" % rmse),
                         number("%.4f" % seq[1]), number("%.4f" % par[1]),
                         number("%.3f" % (seq[1] / par[1]))])
            summaries.append([method, particles, min(seq[1], par[1]), maximum, 1.96 * max(ses)])
    write_table("lunar_mc.tex", "lrrrrrrr",
                ["Блуждание", "$N$", "Ответ, В", r"$SE_{\max}$, В", "RMSE, В", "$t_1$, с", "$t_{20}$, с", "$S_{20}$"], rows)
    write_table("lunar_local_estimates.tex", "lrrr",
                ["Блуждание", "$N$", "Первая оценка, В", r"$SE_{\max}$, В"],
                [[row[i] for i in [0, 1, 2, 3]] for row in rows])

    rows = []
    for tolerance in [0.5, 1.0, 2.0, 5.0]:
        best_grid = None
        best_mc = None
        for row in results["grid"]:
            if row[2] <= tolerance and (best_grid is None or row[3] < best_grid[3]):
                best_grid = row
        for row in summaries:
            if row[3] <= tolerance and row[4] <= tolerance:
                if best_mc is None or row[2] < best_mc[2]:
                    best_mc = row
        if best_mc is None:
            rows.append([number(tolerance), number(best_grid[0]), "---", "---", number("%.4f" % best_grid[3]), "---", "---"])
        else:
            name = "Окружности" if best_mc[0] == "circles" else "Сетка"
            rows.append([number(tolerance), number(best_grid[0]), name, number(best_mc[1]),
                         number("%.4f" % best_grid[3]), number("%.4f" % best_mc[2]),
                         number("%.3f" % (best_grid[3] / best_mc[2]))])
    write_table("lunar_equal.tex", "rrlrrrr",
                ["Допуск, В", "$K$", "Вариант МК", "$N$", "$t_h$, с", "$t_{MC}$, с", "$t_h/t_{MC}$"], rows)

    rows = []
    for row in results["width_sweep"]:
        rows.append([number(1000 * row[0]), number("%.5f" % row[1]), number("%.5f" % row[2]),
                     number("%.5f" % row[3][0]), number("%.5f" % row[3][1])])
    write_table("lunar_width.tex", "rrrrr",
                ["$w$, мм", "Эталон, В", "Сетка, В", "МК, В", "$SE$, В"], rows)
    rows = []
    for row in results["height_sweep"]:
        rows.append([number(1000 * row[0]), number("%.5f" % row[1]), number("%.5f" % row[2]),
                     number("%.5f" % row[3][0]), number("%.5f" % row[3][1])])
    write_table("lunar_height.tex", "rrrrr",
                ["$z$, мм", "Эталон, В", "Сетка, В", "МК, В", "$SE$, В"], rows)
    rows = []
    for row in results["epsilon"]:
        rows.append([number(row[0]), number("%.5f" % row[1][0]),
                     number("%.5f" % row[1][1]), number("%.4f" % row[2])])
    write_table("lunar_epsilon.tex", "rrrr",
                [r"$\varepsilon$, м", "Оценка B, В", "$SE$, В", "$t$, с"], rows)

    # Дополнительные измерения находятся только в выводах ноутбука.
    for title, filename, columns, labels in [
        ("Энергетический показатель", "lunar_energy.tex", "lrrrr",
         ["Оценка", r"$\varphi(B)$, В", "$W_e$, Дж", "$W_e$, эВ", "$v_{cond}$, м/с"]),
        ("Окно при постоянном физическом шаге", "lunar_window.tex", "rrrrr",
         ["$L$, м", "$K$", r"$\varphi(B)$, В", "Ошибка, В", "$t$, с"]),
    ]:
        headers, saved = find_table(lunar, title)
        rows = []
        for row in saved:
            rendered = []
            for value in row:
                try:
                    float(value)
                    rendered.append(number("%.6g" % float(value)))
                except ValueError:
                    rendered.append(escape(value))
            rows.append(rendered)
        write_table(filename, columns, labels, rows)

    lunar_figures = export_pngs(lunar, "lunar")
    if len(lunar_figures) != 10:
        raise ValueError("Ожидались 10 сохранённых фигур лунного исследования")
    # Не используем старые векторные графики после изменения исходных данных.
    newest_source = max(lunar_path.stat().st_mtime, results_path.stat().st_mtime,
                        (HERE / "render_figures.py").stat().st_mtime,
                        (ROOT / "src/lunar_dust.py").stat().st_mtime)
    extension = "pdf"
    for i in range(1, 11):
        path = FIGURES / ("lunar-%02d.pdf" % i)
        if not path.exists() or path.stat().st_mtime < newest_source:
            extension = "png"
    # Cropped source PDFs contain invisible pieces of earlier article pages.
    # Cairo re-exports only the visible figure, preserving vector paths and text.
    prefix = ""
    if extension == "pdf" and shutil.which("pdftocairo"):
        print_dir = FIGURES / "print"
        print_dir.mkdir(exist_ok=True)
        for i in range(1, 11):
            name = "lunar-%02d.pdf" % i
            subprocess.run(["pdftocairo", "-pdf", str(FIGURES / name),
                            str(print_dir / name)], check=True)
        prefix = "print/"
    elif extension == "pdf":
        extension = "png"
    (GENERATED / "figure_format.tex").write_text(
        r"\newcommand{\LunarFigureExtension}{" + extension + "}\n"
        + r"\newcommand{\LunarFigurePrefix}{" + prefix + "}\n", encoding="utf-8")
    # Из первой задачи берём только карту ошибок до прикладных разделов.
    for cell in first["cells"]:
        source = text(cell["source"])
        if source.startswith("settling_error_map ="):
            for output in cell.get("outputs", []):
                data = output.get("data", {})
                if "image/png" in data:
                    (FIGURES / "benchmark-errors.png").write_bytes(base64.b64decode(text(data["image/png"])))

    provenance = {"benchmark": benchmark, "parallel": parallel, "center": center,
                  "settling": settling, "lunar_python": results.get("python"),
                  "lunar_platform": results.get("platform"),
                  "benchmark_kernel_metadata": first.get("metadata", {}).get("language_info", {}),
                  "note": "Замеры не перезапускались; CPU измерительных машин не установлен.",
                  "sha256": {}}
    for path in [first_path, lunar_path, results_path]:
        provenance["sha256"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (GENERATED / "provenance.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Подготовлены таблицы, числовые данные и 11 рисунков из сохранённых результатов.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--clean"]:
        names = ["article.aux", "article.log", "article.out", "article.toc", "article.pdf"]
        for name in names:
            path = HERE / "build" / name
            if path.is_file():
                path.unlink()
    else:
        main()
