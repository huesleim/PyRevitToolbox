# -*- coding: utf-8 -*-
import os
import subprocess
from pyrevit import forms


panel_dir = os.path.dirname(__file__)
install_dir = os.path.abspath(os.path.join(panel_dir, "..", "..", "..", ".."))

candidates = [
    os.path.join(install_dir, "DWGMerger", "DWGMerger.exe"),
    os.path.join(panel_dir, "DWGMerger.exe"),
]
exe_path = next((path for path in candidates if os.path.exists(path)), None)


if exe_path is None:
    forms.alert("DWGMerger.exe não encontrado em:\n\n{}".format("\n".join(candidates)), exitscript=True)

subprocess.Popen([exe_path])