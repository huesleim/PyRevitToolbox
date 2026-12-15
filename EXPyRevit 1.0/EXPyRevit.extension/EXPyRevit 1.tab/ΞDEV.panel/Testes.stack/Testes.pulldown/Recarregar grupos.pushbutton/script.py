# -*- coding: utf-8 -*-
from System import Guid
from pyrevit import forms
from Autodesk.Revit.DB import (
    Element,
    FailureProcessingResult,
    FilteredElementCollector,
    GroupLoadOptions,
    GroupType,
    IFailuresPreprocessor,
    ModelPathUtils,
    Transaction,
)

import helpers

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document

LINKED_IMPORT_WARNING = Guid("bddb95be-3daa-45ac-bde8-61a8030106f9")


class SwallowLinkedImportWarning(IFailuresPreprocessor):
    def PreprocessFailures(self, failures_accessor):
        for failure in failures_accessor.GetFailureMessages():
            if failure.GetFailureDefinitionId().Guid == LINKED_IMPORT_WARNING:
                failures_accessor.DeleteWarning(failure)
        return FailureProcessingResult.Continue


def reload_groups(selected_groups):
    reloaded = []
    group_options = GroupLoadOptions()
    group_options.IncludeAttachedDetails = False
    group_options.IncludeLevels = False

    for group in selected_groups:
        name = Element.Name.GetValue(group)
        if group.IsExternalFileReference():
            external_reference = group.GetExternalFileReference()
            path = external_reference.GetAbsolutePath()
            path = ModelPathUtils.ConvertModelPathToUserVisiblePath(path)

        else:
            wants_file = forms.alert(
                "Grupo '{}' ainda não possui referência externa. Deseja escolher um arquivo?".format(
                    name
                ),
                yes=True,
                no=True,
            )

            if not wants_file:
                continue

            path = forms.pick_file(file_ext="rvt")
            if not path:
                continue

        try:
            group.LoadFrom(path, group_options)
            reloaded.append(name)
        except Exception:
            helpers.print_error("Falha ao recarregar o grupo '{}'".format(name))
    return reloaded


selected_groups = helpers.pick_elements(
    doc, GroupType, "Selecione os grupos a serem recarregados"
)

if not selected_groups:
    forms.alert("Nenhum grupo selecionado. O script será encerrado.", exitscript=True)

t = Transaction(doc, "Recarregar grupos selecionados")
try:
    options = t.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(SwallowLinkedImportWarning())
    t.SetFailureHandlingOptions(options)

    t.Start()
    reloaded = reload_groups(selected_groups)
    t.Commit()
    forms.alert("{} grupo(s) recarregado(s).".format(len(reloaded)))

except Exception:
    t.RollBack()
    helpers.print_error("Falha ao recarregar grupos")
