# -*- coding: utf-8 -*-
import glob
import io
import os

from System.Diagnostics import Process, ProcessStartInfo
from pyrevit import forms, script
from pyrevit.loader import sessionmgr

INSTALLER = "INSTALAR.bat"
VERSION_FILE = "versao.txt"
EXTENSION_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SOURCE_FILE = os.path.join(EXTENSION_DIR, "origem.txt")


def read_text(path):
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            return f.read().strip() or None
    except (IOError, OSError):
        return None


SOURCE_DIR = read_text(SOURCE_FILE)


def find_source_version_file():
    patterns = [
        os.path.join(SOURCE_DIR, VERSION_FILE),
        os.path.join(SOURCE_DIR, "*.extension", VERSION_FILE),
        os.path.join(SOURCE_DIR, "*", "*.extension", VERSION_FILE),
        os.path.join(SOURCE_DIR, "*", "*", "*.extension", VERSION_FILE),
    ]
    for pattern in patterns:
        matches = glob.glob(pattern)
        if matches:
            return matches[0]
    return None


def run_installer(bat_path):
    info = ProcessStartInfo(bat_path)
    info.WorkingDirectory = SOURCE_DIR
    info.UseShellExecute = True
    process = Process.Start(info)
    process.WaitForExit()


if not SOURCE_DIR:
    forms.alert(
        "Não sei de onde atualizar.\n\nRode uma vez o {} que está na pasta do servidor.".format(INSTALLER),
        exitscript=True,
    )

if not os.path.isdir(SOURCE_DIR):
    forms.alert(
        "Pasta de origem indisponível. O H: está conectado?\n\n{}".format(SOURCE_DIR),
        exitscript=True,
    )

source_version_file = find_source_version_file()
available = read_text(source_version_file) if source_version_file else None
if available is None:
    forms.alert(
        "Não achei o {} na pasta de origem.\n\n{}".format(VERSION_FILE, SOURCE_DIR),
        exitscript=True,
    )

local_version_file = os.path.join(EXTENSION_DIR, VERSION_FILE)
installed = read_text(local_version_file)
if installed == available:
    forms.alert("Você já está na versão {}.".format(installed), exitscript=True)

if not forms.alert(
    "Instalada: {}\nDisponível: {}\n\nAtualizar agora?".format(installed or "desconhecida", available),
    yes=True,
    no=True,
):
    script.exit()

bat_path = os.path.join(SOURCE_DIR, INSTALLER)
if not os.path.isfile(bat_path):
    forms.alert("Não achei o {} na pasta de origem.\n\n{}".format(INSTALLER, SOURCE_DIR), exitscript=True)

run_installer(bat_path)

if read_text(local_version_file) != available:
    forms.alert(
        "A atualização não terminou: a versão instalada continua {}.\n\n"
        "Se o DWGMerger estiver aberto, feche e clique de novo em Atualizar.".format(
            read_text(local_version_file) or "desconhecida"
        ),
        exitscript=True,
    )

if forms.alert(
    "EXPyRevit atualizado para a versão {}.\n\nRecarregar o pyRevit agora?".format(available),
    yes=True,
    no=True,
):
    sessionmgr.reload_pyrevit()
