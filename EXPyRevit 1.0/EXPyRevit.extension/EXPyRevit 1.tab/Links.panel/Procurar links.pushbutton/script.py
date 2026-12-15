# -*- coding: utf-8 -*-
from Autodesk.Revit.DB import ModelPathUtils, Element
from pyrevit import forms
import os

import helpers
from helpers import log, print_error

FOLDER_BLACKLIST = ('obsoleto', 'backup', 'limpo', 'explodido')

uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document

# "V018-ARQ-AP-MD3D-..." -> os 2 digitos da fase ("AP", "EX") ficam sempre aqui
PHASE_START, PHASE_END = 9, 11

def phase_free_key(filename):
    """Nome do arquivo sem os 2 digitos de fase, para casar AP com EX."""
    name = filename.lower()
    if len(name) > PHASE_END and name[PHASE_START - 1] == '-' and name[PHASE_END] == '-':
        return name[:PHASE_START] + name[PHASE_END:]
    return name

def walk_folder(folder):
    files_path = {}
    files_by_key = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not any(term in d.lower() for term in FOLDER_BLACKLIST)]
        for filename in files:
            if filename.lower().endswith('.rvt'):
                full_path = os.path.join(root, filename)
                files_path[filename.lower()] = full_path
                files_by_key.setdefault(phase_free_key(filename), set()).add(full_path)
    return files_path, files_by_key

def reload_link(link, files_path, files_by_key):
    """Recarrega um vinculo. Devolve (situacao, detalhe)."""
    name = Element.Name.GetValue(link)
    full_path = files_path.get(name.lower())
    if not full_path:
        # mesmo nome com outra fase (ex.: AP no lugar de EX)
        candidates = files_by_key.get(phase_free_key(name), set())
        if len(candidates) == 1:
            full_path = next(iter(candidates))
            log('{}: usando {} (fase diferente)'.format(name, os.path.basename(full_path)))
        elif len(candidates) > 1:
            link.Reload()  # nao escolhe entre os arquivos: recarrega do caminho atual
            return 'ambiguous', ', '.join(sorted(candidates))
    if full_path:
        link.LoadFrom(ModelPathUtils.ConvertUserVisiblePathToModelPath(full_path), None)
        return 'found', full_path
    # sem arquivo na pasta: nao recarrega
    return 'notfound', 'NENHUM RVT ENCONTRADO PARA ESSE LINK'


def print_results(results):
    groups = (
        ('found', 'Recarregados a partir da pasta'),
        ('notfound', 'Nenhum RVT encontrado na pasta (nao recarregados)'),
        ('ambiguous', 'Mais de um arquivo ignorando a fase, recarregados do caminho atual'),
        ('error', 'Erro (nao recarregados)'),
    )
    log('\n===== RESUMO =====')
    for key, title in groups:
        items = [(name, detail) for name, status, detail in results if status == key]
        log('{} ({}):'.format(title, len(items)))
        for name, detail in items:
            log('  - {}: {}'.format(name, detail))
    log('==================')


try:
    folder = forms.pick_folder()
    if not folder:
        forms.alert('Nenhuma pasta selecionada.', exitscript=True)
    log('Pasta selecionada: {}'.format(folder))

    files_path, files_by_key = walk_folder(folder)
    links = helpers.collect_valid_links(doc)  # sem aninhados e sem instancia
    results = []

    for link in links:
        name = Element.Name.GetValue(link)
        log('Iniciando recarregamento do vínculo: {}'.format(name))
        try:
            status, detail = reload_link(link, files_path, files_by_key)
            log('{}: {}'.format(name, detail))
        except Exception as error:
            status, detail = 'error', str(error)
            print_error('Falha ao recarregar {}'.format(name))
        results.append((name, status, detail))

    print_results(results)
    counts = dict((key, sum(1 for r in results if r[1] == key)) for key in ('found', 'notfound', 'ambiguous', 'error'))
    forms.alert(
        '{} recarregado(s) da pasta, {} sem RVT encontrado, {} ambíguo(s), {} com erro.\n'
        'Resumo na janela de saída.'.format(counts['found'], counts['notfound'], counts['ambiguous'], counts['error'])
    )

except Exception:
    print_error('Falha ao procurar links')
