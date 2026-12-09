"""Необязательный экспорт векторных рисунков из лунного ноутбука.

Нужны matplotlib, numpy и IPython. Основные серии экспериментов не
пересчитываются: RECOMPUTE=False. Исполняются доверенные ячейки своего
ноутбука, включая его небольшие диагностические проверки окна и константы.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("MPLCONFIGDIR", str(HERE / "build" / "matplotlib"))
sys.path.insert(0, str(ROOT / "src"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import notebook_output


def discard(value):
    pass


figure_count = 0


def save_figures():
    global figure_count
    for number in plt.get_fignums():
        figure_count = figure_count + 1
        figure = plt.figure(number)
        filename = HERE / "figures" / ("lunar-%02d.pdf" % figure_count)
        figure.savefig(filename, bbox_inches="tight")
    plt.close("all")


def main():
    (HERE / "figures").mkdir(exist_ok=True)
    os.chdir(ROOT)
    plt.rcParams.update({"font.size": 19, "axes.titlesize": 20,
                         "axes.labelsize": 19, "legend.fontsize": 17,
                         "xtick.labelsize": 16, "ytick.labelsize": 16,
                         "pdf.fonttype": 42})
    notebook_output.display = discard
    plt.show = save_figures
    notebook = json.loads((ROOT / "src/lunar_dust.ipynb").read_text(encoding="utf-8"))
    scope = {"__name__": "__report_figure_export__"}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            source = "".join(cell["source"])
            # Не позволяем настройке повторного запуска инициировать всю серию.
            source = source.replace("RECOMPUTE = True", "RECOMPUTE = False")
            exec(source, scope)
    if figure_count != 10:
        raise ValueError("Изменился состав рисунков: проверьте подписи статьи")
    import prepare_assets
    prepare_assets.main()
    print("Подготовлены 10 векторных рисунков с увеличенными подписями.")


if __name__ == "__main__":
    main()
