# -*- coding: utf-8 -*-
"""Exportar pranchas: PDF e/ou DWG das pranchas escolhidas do modelo ativo.

Janela de opções, nomes de arquivo e configuração DWG ficam no lib
(export_core.py), compartilhados com o Exportar todas.
"""
import os

import export_core
import helpers

from Autodesk.Revit.DB import Element, FilteredElementCollector, ViewSheet
from pyrevit import forms, script

# ---------------------------------------------------------------------------- #
#                                   VARIABLES                                  #
# ---------------------------------------------------------------------------- #

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document

target_sheets = FilteredElementCollector(doc).OfClass(ViewSheet).ToElements()
name_to_elem = {
    "{} - {}".format(e.SheetNumber, Element.Name.GetValue(e)): e for e in target_sheets
}
selected_elements = forms.SelectFromList.show(
    sorted(name_to_elem.keys()),
    title="Escolha as pranchas a serem exportadas",
    multiselect=True,
)
if not selected_elements:
    forms.alert("Nenhuma vista selecionada", exitscript=True)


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

dwg_settings = export_core.build_dwg_options() if export_dwg else None
sheets = [name_to_elem[name] for name in selected_elements]

# ---------------------------------------------------------------------------- #
#                                     MAIN                                     #
# ---------------------------------------------------------------------------- #
failed = 0
try:
    failed = export_core.export_sheets(
        doc, window.folder, sheets,
        pdf_settings if export_pdf else None,
        dwg_settings,
    )
except Exception:
    helpers.print_error("Falha na exportação")

if failed:
    forms.alert("Exportação concluída com {} falha(s). Ver saída.".format(failed))
else:
    forms.alert("Exportação concluída!")
os.startfile(window.folder)
