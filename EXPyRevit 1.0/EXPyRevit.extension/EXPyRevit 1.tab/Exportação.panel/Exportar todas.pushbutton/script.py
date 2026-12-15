# -*- coding: utf-8 -*-
"""Exportar todas: Exportar pranchas (base) + fila de vínculos.

Exporta as pranchas do modelo ativo (implantação) e de cada vínculo de
primeiro nível (pavimentos, edículas). Entram as pranchas com número de 4
dígitos (SHEET_NUMBER_PATTERN), sem abrir os arquivos duas vezes.
"""
import os
import re

import helpers
import export_core

from Autodesk.Revit.DB import FilteredElementCollector, ViewSheet
from pyrevit import forms, script

# ---------------------------------------------------------------------------- #
#                                 PLACEHOLDERS                                 #
# ---------------------------------------------------------------------------- #

# Padrão de numeração das pranchas exportáveis: 4 dígitos (0000, 0001...)
SHEET_NUMBER_PATTERN = r"^\d{4}$"

# ---------------------------------------------------------------------------- #
#                                   FUNCTIONS                                  #
# ---------------------------------------------------------------------------- #

def pick_sheets(target_doc):
    pattern = re.compile(SHEET_NUMBER_PATTERN)
    sheets = []
    for sheet in FilteredElementCollector(target_doc).OfClass(ViewSheet).ToElements():
        if sheet.IsPlaceholder:
            continue
        if not pattern.match(sheet.SheetNumber):
            continue
        sheets.append(sheet)
    return sorted(sheets, key=lambda s: s.SheetNumber)


def export_doc(target_doc):
    """Função principal executada no modelo ativo e em cada vínculo aberto."""
    title = target_doc.Title
    sheets = pick_sheets(target_doc)
    if not sheets:
        helpers.log("[{}] Nenhuma prancha com número de 4 dígitos".format(title))
        summary[title] = 0
        return

    folder = os.path.join(base_folder, re.sub(r'[\\/:*?"<>|]', "_", title))
    if not os.path.isdir(folder):
        os.makedirs(folder)

    failed = export_core.export_sheets(
        target_doc, folder, sheets,
        pdf_settings if export_pdf else None,
        dwg_settings,
    )

    summary[title] = len(sheets)
    helpers.log("[{}] {} prancha(s) exportada(s), {} falha(s)".format(title, len(sheets), failed))

# ---------------------------------------------------------------------------- #
#                                   VARIABLES                                  #
# ---------------------------------------------------------------------------- #

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
app = __revit__.Application
summary = {}

result = forms.CommandSwitchWindow.show(
    ["Exportar"],
    switches=["PDF", "DWG"],
    message="Selecione os formatos a exportar",
)
if not result or not result[0]:
    script.exit()

selection, switches = result
export_pdf = switches["PDF"]
export_dwg = switches["DWG"]

window = export_core.ExportWindow(doc)
window.show_dialog()
if window.result is None:
    script.exit()
pdf_settings = window.result
base_folder = window.folder

dwg_settings = export_core.build_dwg_options() if export_dwg else None

# ---------------------------------------------------------------------------- #
#                                     MAIN                                     #
# ---------------------------------------------------------------------------- #

links = helpers.collect_valid_links(doc)
unloaded = []

try:
    export_doc(doc)

    queue = helpers.VisitQueue()
    queue.add(helpers.entries_from_links(links))
    unloaded = helpers.unload_links(links)
    helpers.process_queue(app, queue, export_doc)

except Exception:
    helpers.print_error("Falha na exportação em lote")

finally:
    helpers.reload_links(unloaded)

helpers.log("===== RESUMO =====")
for title, count in summary.items():
    helpers.log("{}: {} prancha(s)".format(title, count))

forms.alert("Exportação concluída! Ver resumo na saída.")
os.startfile(base_folder)
