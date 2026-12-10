PYTHON ?= python3
LATEX ?= xelatex
PLOT_PYTHON ?= $(PYTHON)
BUILD := build
PDF := article.pdf
SOURCES := ../src/task1.ipynb ../src/lunar_dust.ipynb ../src/lunar_dust_results.json ../src/full_grid_results.json

.PHONY: all pdf assets figures clean
all: pdf

pdf: $(PDF)

assets: generated/.stamp

# Необязательно: перерисовать лунные графики в векторный PDF.
# Нужны matplotlib, numpy, IPython; основные измерения не повторяются.
figures: assets
	$(PLOT_PYTHON) render_figures.py

generated/.stamp: prepare_assets.py $(SOURCES)
	$(PYTHON) prepare_assets.py
	touch $@

$(PDF): article.tex metadata.tex references.tex generated/.stamp $(wildcard figures/*.pdf)
	mkdir -p $(BUILD)
	$(LATEX) -interaction=nonstopmode -halt-on-error -file-line-error -output-directory=$(BUILD) article.tex
	$(LATEX) -interaction=nonstopmode -halt-on-error -file-line-error -output-directory=$(BUILD) article.tex
	cp $(BUILD)/article.pdf $(PDF)

# Удаляется только список воспроизводимых служебных файлов этой сборки.
# Исходники, рисунки, таблицы и итоговый PDF сохраняются.
clean:
	$(PYTHON) prepare_assets.py --clean
