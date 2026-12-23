# PyRevitToolbox

[![tests](https://github.com/huesleim/PyRevitToolbox/actions/workflows/tests.yml/badge.svg)](https://github.com/huesleim/PyRevitToolbox/actions/workflows/tests.yml)

Revit automation tools written in Python with the Autodesk Revit API, packaged as the **EXPyRevit** pyRevit extension. They were built for the day-to-day work of the architecture office I work at, so some rules (file names, parameters, layers) follow that office's standards.

Developed for Revit 2025 with pyRevit (IronPython).

## Contents

- [Tools](#tools)
- [Installation](#installation)
- [Repository layout](#repository-layout)
- [Tests](#tests)
- [License](#license)

## Tools

| Tool | What it does | Panel |
| --- | --- | --- |
| [Cotar níveis](#cotar-níveis) | Adds spot elevations to every tagged room | Annotation |
| [Piso para área](#piso-para-área) | Turns floor outlines into area boundaries | Annotation |
| [Renumerar pranchas](#renumerar-pranchas) | Renumbers sheets in sequence | Annotation |
| [Revestir ambientes](#revestir-ambientes) | Creates finish walls and floors in rooms | Modelling |
| [Separar croqui](#separar-croqui) | Splits a floor or ceiling into independent elements | Modelling |
| [Atualizar NC](#atualizar-nc) | Updates keynotes in the model and its links | Links |
| [Procurar links](#procurar-links) | Reloads Revit links from a folder | Links |
| [Exportar pranchas](#exportar-pranchas) | Exports chosen sheets to PDF and DWG | Export |
| [Exportar todas](#exportar-todas) | Exports the sheets of the model and its links | Export |
| [Unir DWGs](#unir-dwgs) | Joins sheet DWGs into one file | Export |
| [Classificar IFC](#classificar-ifc) | Fills IFC class and type | Parameters |

The animations below illustrate what each tool does. They are not screen recordings.

### Annotation (Anotação)

#### Cotar níveis

Adds spot elevations to the floor of every tagged room in the current view. Uses a leader when there is no space below the tag.

<img src="docs/gifs/cotar-niveis.gif" alt="Spot elevations placed under the room tags" width="640">

#### Piso para área

Draws area boundary lines from the outline of the selected floors. Run it in an area plan.

<img src="docs/gifs/piso-para-area.gif" alt="Area boundary lines drawn around two floors" width="640">

#### Renumerar pranchas

Renumbers the chosen sheets in sequence from a starting number. Shows a preview first and blocks numbers already used by other sheets.

<img src="docs/gifs/renumerar-pranchas.gif" alt="Four sheets renumbered from 0001 to 0004" width="640">

### Modelling (Modelagem)

#### Revestir ambientes

Creates finish walls and/or floors in the rooms whose tags you pick.

<img src="docs/gifs/revestir-ambientes.gif" alt="Finish walls and floors created in two rooms" width="640">

#### Separar croqui

Splits a floor or ceiling with several outlines into independent elements. Holes stay with the outline that contains them. Type, level and height are kept; other parameters are not copied.

<img src="docs/gifs/separar-croqui.gif" alt="One floor split into four independent floors" width="640">

### Links

#### Atualizar NC

Reloads the keynote table, then writes the keynote text to the type description and the keynote code to the type mark, in the open model and all its links. The links are opened, saved and closed, so this cannot be undone in them.

<img src="docs/gifs/atualizar-nc.gif" alt="Descriptions and type marks filled from the keynote table" width="640">

#### Procurar links

Reloads the Revit links from a chosen folder, searching for each file name in its subfolders.

<img src="docs/gifs/procurar-links.gif" alt="Three missing links found in a folder and reloaded" width="640">

### Export (Exportação)

#### Exportar pranchas

Exports the chosen sheets to PDF and/or DWG. File names follow the pattern project number, sheet number, sheet name and revision.

<img src="docs/gifs/exportar-pranchas.gif" alt="Chosen sheets exported to PDF and DWG" width="640">

#### Exportar todas

Exports every sheet with a 4-digit number (0000, 0001...) in the open model and its links to PDF and/or DWG, one folder per model.

<img src="docs/gifs/exportar-todas.gif" alt="Sheets of the model and its links exported to one folder each" width="640">

#### Unir DWGs

Opens DWG Merger, which joins a folder of DWGs into one file with one layout per sheet. See [dwg_merger](dwg_merger/README.md).

<img src="docs/gifs/unir-dwgs.gif" alt="Four DWGs joined into one file with four layouts" width="640">

### Parameters (Parâmetros)

#### Classificar IFC

Fills the IFC export class and predefined type of the elements in the active schedule, based on category, family and type names.

<img src="docs/gifs/classificar-ifc.gif" alt="IFC class and predefined type filled in a schedule" width="640">

### ΞDEV

This panel holds the updater and tools that are still being tested or were retired.

## Installation

1. Install [pyRevit](https://github.com/pyrevitlabs/pyRevit).
2. Clone or download this repository.
3. In Revit, open the pyRevit settings and add the `EXPyRevit 1.0` folder to the custom extension directories.
4. Save the settings and reload pyRevit. The **EXPyRevit 1** tab appears in the ribbon.

**Unir DWGs** needs an extra step: download `DWGMerger.zip` from the [Releases](https://github.com/huesleim/PyRevitToolbox/releases) page and extract it into `EXPyRevit 1.0/DWGMerger`, next to the extension. Then install the free [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter), which is not distributed here.

**Atualizar** is only for offices that install the extension from a network folder: the installer records that folder in `origem.txt`.

## Repository layout

- `EXPyRevit 1.0/EXPyRevit.extension`: the pyRevit extension
- `EXPyRevit 1.0/EXPyRevit.extension/lib`: code shared by the tools
- `dwg_merger`: source code of DWG Merger
- `icon`: icon sources
- `docs/gifs`: tool animations
- `tests`: tests of the code that does not depend on Revit

## Tests

The geometry behind **Separar croqui** lives in `lib/sketch_geometry.py`, with no Revit imports, so it can be tested on any computer:

```
pip install pytest
pytest
```

GitHub Actions runs the same tests on every push.

## License

[MIT](LICENSE)
