# -*- coding: utf-8 -*-
"""Base de exportação compartilhada (lib/export_core.py).

Extraído do Exportar pranchas: janela de opções PDF, nomes de arquivo e
configuração DWG. Todas as funções recebem o doc, para servir também aos
arquivos abertos pelo Exportar todas.
"""
import os
import re

import clr
import System

from Autodesk.Revit.DB import (
    ACADVersion,
    BuiltInParameter,
    ColorDepthType,
    DWGExportOptions,
    ElementId,
    ExportColorMode,
    ExportPaperFormat,
    ExportUnit,
    PageOrientationType,
    PaperPlacementType,
    PDFExportOptions,
    PDFExportQualityType,
    RasterQualityType,
    SolidGeometry,
    ZoomType,
)
from System.Collections.Generic import List
from pyrevit import forms

import helpers

XAML_PATH = os.path.join(os.path.dirname(__file__), "export_window.xaml")

# combo name -> (PDFExportOptions property, enum type)
ENUM_COMBOS = {
    "cmb_paper_format": ("PaperFormat", ExportPaperFormat),
    "cmb_orientation": ("PaperOrientation", PageOrientationType),
    "cmb_placement": ("PaperPlacement", PaperPlacementType),
    "cmb_zoom_type": ("ZoomType", ZoomType),
    "cmb_color_depth": ("ColorDepth", ColorDepthType),
    "cmb_export_quality": ("ExportQuality", PDFExportQualityType),
    "cmb_raster_quality": ("RasterQuality", RasterQualityType),
}

ENUM_DEFAULTS = {
    "cmb_paper_format": "Default",
    "cmb_orientation": "Landscape",
    "cmb_placement": "Center",
    "cmb_zoom_type": "Zoom",
    "cmb_color_depth": "Color",
    "cmb_export_quality": "DPI4000",
    "cmb_raster_quality": "Presentation",
}

# enum name -> label shown in the dropdown
DISPLAY_NAMES = {
    "cmb_paper_format": {"Default": "Usar tamanho da prancha"},
}

# fields the API ignores when the paper format is "Use sheet size"
SHEET_SIZE_LOCKED = ("cmb_orientation", "cmb_placement", "cmb_zoom_type")

NAMING_PARTS = [
   # ("project", "Disciplina (Sigla)", "", ""),
    ("project", "Número do projeto", "-", ""),
    # ("project", "Etapa", "-", ""),
    ("sheet", BuiltInParameter.SHEET_NUMBER, "-", ""),
    ("sheet", BuiltInParameter.SHEET_NAME, "-", ""),
    ("sheet", BuiltInParameter.SHEET_CURRENT_REVISION, "-", ""),
]


class ExportWindow(forms.WPFWindow):
    def __init__(self, doc):
        forms.WPFWindow.__init__(self, XAML_PATH)
        self.doc = doc       # doc usado para validar a regra de nomes
        self.result = None   # PDFExportOptions, set on confirm
        self.folder = None   # destination folder, set on confirm

        self._ready = False

        # fill the enum dropdowns
        for combo_name, (_, enum_type) in ENUM_COMBOS.items():
            combo = getattr(self, combo_name)
            names = list(System.Enum.GetNames(clr.GetClrType(enum_type)))
            labels = DISPLAY_NAMES.get(combo_name, {})
            combo.ItemsSource = [labels.get(n, n) for n in names]
            default = ENUM_DEFAULTS.get(combo_name)
            combo.SelectedIndex = names.index(default) if default in names else 0

        self._ready = True
        self.on_combine_changed(None, None)
        self.update_page_fields()

    def enum_name(self, combo_name):
        """Selected enum member name (undoes the DISPLAY_NAMES label)."""
        selected = getattr(self, combo_name).SelectedItem
        for name, label in DISPLAY_NAMES.get(combo_name, {}).items():
            if selected == label:
                return name
        return selected

    # enable/disable dependent fields
    def on_combine_changed(self, sender, args):
        self.txt_filename.IsEnabled = bool(self.chk_combine.IsChecked)

    def on_paper_format_changed(self, sender, args):
        self.update_page_fields()

    def on_placement_changed(self, sender, args):
        self.update_page_fields()

    def on_zoom_type_changed(self, sender, args):
        self.update_page_fields()

    def update_page_fields(self):
        if not self._ready:
            return
        use_sheet_size = self.enum_name("cmb_paper_format") == "Default"
        if use_sheet_size and self.cmb_placement.SelectedItem != "Center":
            # Revit requires Center placement with "Use sheet size"
            self.cmb_placement.SelectedItem = "Center"
        for combo_name in SHEET_SIZE_LOCKED:
            getattr(self, combo_name).IsEnabled = not use_sheet_size

        offset = self.cmb_placement.SelectedItem not in (None, "Center")
        self.txt_offset_x.IsEnabled = offset
        self.txt_offset_y.IsEnabled = offset
        self.txt_zoom.IsEnabled = (
            not use_sheet_size and self.cmb_zoom_type.SelectedItem == "Zoom"
        )

    # buttons
    def on_browse(self, sender, args):
        folder = forms.pick_folder(title="Selecione a pasta de destino")
        if folder:
            self.txt_folder.Text = folder

    def on_cancel(self, sender, args):
        self.Close()

    def on_ok(self, sender, args):
        try:
            offset_x = float(self.txt_offset_x.Text.replace(",", "."))
            offset_y = float(self.txt_offset_y.Text.replace(",", "."))
            zoom = int(self.txt_zoom.Text)
        except ValueError:
            forms.alert("Deslocamentos e zoom devem ser numericos.")
            return
        if not self.txt_folder.Text:
            forms.alert("Selecione a pasta de destino.")
            return

        opts = PDFExportOptions()
        opts.Combine = bool(self.chk_combine.IsChecked)
        if opts.Combine:
            opts.FileName = self.txt_filename.Text

        opts.OriginOffsetX = offset_x / 304.8  # mm -> ft
        opts.OriginOffsetY = offset_y / 304.8
        opts.ZoomPercentage = zoom
        opts.AlwaysUseRaster = bool(self.chk_always_raster.IsChecked)
        opts.HideCropBoundaries = bool(self.chk_hide_crop.IsChecked)
        opts.HideReferencePlane = bool(self.chk_hide_refplane.IsChecked)
        opts.HideScopeBoxes = bool(self.chk_hide_scopebox.IsChecked)
        opts.HideUnreferencedViewTags = bool(self.chk_hide_unref_tags.IsChecked)
        opts.MaskCoincidentLines = bool(self.chk_mask_coincident.IsChecked)
        opts.ReplaceHalftoneWithThinLines = bool(self.chk_halftone_thin.IsChecked)
        opts.ViewLinksInBlue = bool(self.chk_view_links_blue.IsChecked)
        opts.StopOnError = bool(self.chk_stop_on_error.IsChecked)
        opts.SetExportInBackground(False)

        # enums: convert the selected name back to the enum member
        for combo_name, (prop, enum_type) in ENUM_COMBOS.items():
            setattr(opts, prop, getattr(enum_type, self.enum_name(combo_name)))

        self.folder = self.txt_folder.Text
        self.result = opts
        self.Close()


def build_name_string(doc, parts, sheet):
    pieces = []
    for source, key, prefix, suffix in parts:
        param = (
            doc.ProjectInformation.LookupParameter(key)
            if source == "project"
            else sheet.get_Parameter(key)
        )
        if param is None:
            helpers.log("[{}] Parâmetro não encontrado: {}".format(doc.Title, key))
            return None
        value = param.AsString() or param.AsValueString()
        if value:  # empty values are skipped, with their prefix and suffix
            pieces.append((prefix if pieces else "") + value + suffix)
    return re.sub(r'[\\/:*?"<>|]', "_", "".join(pieces))


def export_sheets(doc, folder, sheets, pdf_settings=None, dwg_settings=None):
    """Exporta PDF e/ou DWG das pranchas, uma por arquivo. Sem combinar, o nome
    de cada PDF e DWG vem de build_name_string (o mesmo nos dois formatos).
    Devolve o número de falhas."""
    failed = 0

    if pdf_settings is not None:
        if pdf_settings.Combine:
            doc.Export(folder, List[ElementId]([s.Id for s in sheets]), pdf_settings)
        else:
            # Combine com uma prancha só: o Revit usa FileName como nome exato
            pdf_settings.Combine = True
            try:
                for sheet in sheets:
                    name = build_name_string(doc, NAMING_PARTS, sheet)
                    if name is None:
                        failed += 1
                        continue
                    pdf_settings.FileName = name
                    if not doc.Export(folder, List[ElementId]([sheet.Id]), pdf_settings):
                        helpers.log("[{}] Falha ao exportar PDF: {}".format(doc.Title, name))
                        failed += 1
            finally:
                pdf_settings.Combine = False

    if dwg_settings is not None:
        for sheet in sheets:
            name = build_name_string(doc, NAMING_PARTS, sheet)
            if name is None:
                failed += 1
                continue
            if not doc.Export(folder, name, List[ElementId]([sheet.Id]), dwg_settings):
                helpers.log("[{}] Falha ao exportar DWG: {}".format(doc.Title, name))
                failed += 1

    return failed


# ---------------------------------------------------------------------------- #
#                               DWG EXPORT CONFIG                              #
# ---------------------------------------------------------------------------- #

# Padrao de layers ASBEA (antigo ASBEA-EXPORTACAO-DWG.txt), sem as camadas de
# importacoes especificas de projeto. Colunas separadas por TAB.
DWG_LAYER_MAPPING = u"""# Revit Export Layers
# Maps Categories and Subcategories to layer names and color numbers
# Category <tab> Subcategory <tab> Layer name <tab> Color number <tab>
# Cut layer name <tab> Cut color number
# Do not remove the colon (:) after certain category names.
# -----------------------------------------------------
Air Terminal Tags		MEC-ANO-TXT	2		
Air Terminals		MEC-GRE	3		
Area Load Tags		Area Load Tags			
Area Polylines		ARQ-ARE-CNT	1		
Area Tags		ARQ-ARE-IDE	2		
Areas		ARQ-ARE			
Areas	Color Fill	Color Fill			
Areas	Interior Fill	Interior Fill			
Areas	Reference	Reference			
Boundary Conditions		SCO-BCON	2		
Brace in Plan View Symbols		Brace in Plan View Symbols			
Callouts		ARQ-ANO-SMB	6		
Casework		ARQ-PIS-ARM	3	ARQ-PIS-ARM	3
Casework	Counter Top	ARQ-PIS-ARM	3	ARQ-PIS-ARM	3
Casework	Hidden Lines	ARQ-PIS-ARM	3	ARQ-PIS-ARM	3
Casework	Sink Opening	ARQ-PIS-ARM	3	ARQ-PIS-ARM	3
Casework Tags		AIT-ELV-IDE	5		
Ceiling Tags		ARQ-FOR-IDE	6		
Ceilings		ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Common Edges	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Cut Pattern	ARQ-FOR-HTC	5	ARQ-FOR-HTC	5
Ceilings	Finish 1 [4]	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Finish 2 [5]	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Hidden Lines	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Membrane Layer	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Structure [1]	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Substrate [2]	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Ceilings	Surface Pattern	ARQ-FOR-EXO	1	ARQ-FOR-EXO	1
Ceilings	Thermal/Air Layer [3]	ARQ-FOR-SUSP	5	ARQ-FOR-SUSP	5
Color Fill		ARQ-ARE-IDE	2	ARQ-ARE-IDE	2
Color Fill Legends		G-ANO	5		
Columns		ARQ-PIL	4	ARQ-PIL	4
Columns	Hidden Lines	ARQ-PIL	4	ARQ-PIL	4
Communication Device Tags		COMM-DEVICES	2		
Communication Devices		COMM-DEVICES	2		
Connection Symbols		Connection Symbols			
Constraints		ARQ-ANO-NOTE	2		
Contour Labels		CVL-TOPO-MAID	2		
Curtain Panel Tags		ARQ-VDR-IDE	6		
Curtain Panels		ARQ-VDR	6	ARQ-VDR	6
Curtain Panels	Glass	ARQ-VDR	6	ARQ-VDR	6
Curtain Panels	Hidden Lines	ARQ-VDR	6	ARQ-VDR	6
Curtain System Tags		Curtain System Tags			
Curtain Systems		Curtain Systems		Curtain Systems	
Curtain Systems	Curtain System Grids	Curtain System Grids		Curtain System Grids	
Curtain Systems	Hidden Lines	Hidden Lines		Hidden Lines	
Curtain Wall Mullions		ARQ-VDR-CWMG	3	ARQ-VDR-CWMG	3
Curtain Wall Mullions	Hidden Lines	ARQ-VDR-CWMG	3	ARQ-VDR-CWMG	3
Data Device Tags		DATA-DEVICES	2		
Data Devices		DATA-DEVICES	2		
Demolished		-DEM	3	-DEM	3
Detail Item Tags		ARQ-DET-IDE	3		
Detail Items		ARQ-DET-GENF	3		
Detail Items	Heavy Lines	ARQ-DET-GENF	3		
Detail Items	Hidden Lines	ARQ-DET-GENF	3		
Detail Items	Light Lines	ARQ-DET-GENF	3		
Detail Items	Medium Lines	ARQ-DET-GENF	3		
Dimensions		ARQ-ANO-CTA	1		
Dimensions	Automatic Sketch Dimensions	ARQ-ANO-CTA	1		
Door Tags		ARQ-POR-IDE	6		
Door Tags	Enter new name here				
Door Tags	Medium Line	ARQ-POR-IDE	6		
Door Tags	North Line	ARQ-POR-IDE	6		
Door Tags	Thin Line	ARQ-POR-IDE	6		
Doors		ARQ-POR	1	ARQ-POR	1
Doors	Architrave	ARQ-POR	1	ARQ-POR	1
Doors	Elevation Swing	ARQ-POR	1	ARQ-POR	1
Doors	Frame/Mullion	ARQ-POR-FRAM	1	ARQ-POR-FRAM	1
Doors	Glass	ARQ-POR-VDR	1	ARQ-POR-VDR	1
Doors	Hidden Lines	ARQ-POR	1	ARQ-POR	1
Doors	Ironmongery	ARQ-POR	1	ARQ-POR	1
Doors	Moulding/Architrave	ARQ-POR	1	ARQ-POR	1
Doors	Opening	ARQ-POR-CNT	6	ARQ-POR-CNT	6
Doors	Panel	ARQ-POR	1	ARQ-POR	1
Doors	Plan Swing	ARQ-POR	1	ARQ-POR	1
Doors	Structural Opening	ARQ-POR	1	ARQ-POR	1
Duct Accessories		MEC-HVAC-DUCT	1		
Duct Accessory Tags		MEC-ANO-TXT	2		
Duct Color Fill		MEC-HVAC-HTC	2		
Duct Color Fill Legends		MEC-ANO	5		
Duct Fitting Tags		ELE-ANO-TXT	2		
Duct Fittings		MEC-HVAC-DUCT	1		
Duct Fittings	Center line	MEC-HVAC-DUCT	1		
Duct Fittings	Insulation	MEC-HVAC-DUCT	1		
Duct Fittings	Lining	MEC-HVAC-DUCT	1		
Duct Tags		MEC-ANO-TXT	2		
Ducts		MEC-HVAC-DUCT	1		
Ducts	Center line	MEC-HVAC-DUCT	1		
Ducts	Drop	MEC-HVAC-DUCT	1		
Ducts	Insulation	MEC-HVAC-DUCT	1		
Ducts	Lining	MEC-HVAC-DUCT	1		
Ducts	Rise	MEC-HVAC-DUCT	1		
Electrical Circuit Tag		ELE-ANO-TXT	2		
Electrical Equipment		ELE-EQP	4		
Electrical Equipment	Hidden Lines	ELE-EQP	4		
Electrical Equipment Tags		ELE-EQP-IDE	2		
Electrical Fixture Tags		ELE-FIXT-IDE	2		
Electrical Fixtures		ELE-FIXT	2		
Electrical Fixtures	Hidden Lines	ELE-FIXT	2		
Elevations		ARQ-ANO-SMB	6		
Entourage		ARQ-DET-GENF	3		
Entourage	Hidden Lines	ARQ-DET-GENF	3		
Existing		-EXST	3	-EXST	3
Fire Alarm Device Tags		FIRE-ALARM-DEVICES	2		
Fire Alarm Devices		FIRE-ALARM-DEVICES	2		
Flex Duct Tags		MEC-ANO-TXT	2		
Flex Ducts		MEC-HVAC-DUCT	1		
Flex Ducts	Center line	MEC-HVAC-DUCT	1		
Flex Ducts	Insulation	MEC-HVAC-DUCT	1		
Flex Ducts	Pattern	MEC-HVAC-DUCT	1		
Flex Pipe Tags		MEC-ANO-TXT	2		
Flex Pipes		MEC-PIPE	3		
Flex Pipes	Center Line	MEC-PIPE	3		
Flex Pipes	Insulation	MEC-PIPE	3		
Flex Pipes	Pattern	MEC-PIPE	3		
Floor Tags		Floor Tags			
Floors		ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Analytical Model	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Common Edges	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Cut Pattern	ARQ-PIS-HTC	8	ARQ-PIS-HTC	8
Floors	Finish 1 [4]	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Finish 2 [5]	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Hidden Lines	ARQ-PIS-HIDN	5	ARQ-PIS-HIDN	5
Floors	Membrane Layer	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Slab Edges	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Structure [1]	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Substrate [2]	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Floors	Surface Pattern	ARQ-PIS-HTC	8	ARQ-PIS-HTC	8
Floors	Thermal/Air Layer [3]	ARQ-PIS-CNT	6	ARQ-PIS-CNT	6
Furniture		AIT-MOB	2		
Furniture	Hidden Lines	AIT-MOB	2		
Furniture	Overhead Lines	AIT-MOB	2		
Furniture System Tags		AIT-MOB-IDE	3		
Furniture Systems		AIT-MOB-PNL	2		
Furniture Systems	Hidden Lines	AIT-MOB-PNL	2		
Furniture Tags		AIT-MOB-IDE	3		
Generic Annotations		ARQ-ANO-NOTE	2		
Generic Annotations	Centerline	ARQ-ANO-NOTE	2		
Generic Model Tags		ARQ-GENM-IDE	2		
Generic Models		ARQ-GENM	6	ARQ-GENM	6
Generic Models	Brise	ARQ-GENM	6	ARQ-GENM	6
Generic Models	Estrutura Brise	ARQ-GENM	6	ARQ-GENM	6
Generic Models	Hidden Lines	ARQ-GENM	6	ARQ-GENM	6
Generic Models	Lift	ARQ-GENM	6	ARQ-GENM	6
Generic Models	Lift Door Lines	ARQ-GENM	6	ARQ-GENM	6
Generic Models	Lift Plan Cross	ARQ-GENM	6	ARQ-GENM	6
Grid Heads		STR-EXO	1		
Grids		STR-EXO	1		
Imports in Families		G-IMPT	1		
Internal Area Load Tags		Internal Area Load Tags			
Internal Line Load Tags		Internal Line Load Tags			
Internal Point Load Tags		Internal Point Load Tags			
Keynote Tags		ARQ-ANO-NOTE	2		
Level Heads		ARQ-PIS-LEVL	6		
Levels		ARQ-PIS-LEVL	6		
Lighting Device Tags		LIGHTING-DEVICES	2		
Lighting Devices		LIGHTING-DEVICES	2		
Lighting Fixture Tags		ELE-LITE-IDE	1		
Lighting Fixtures		ELE-LITE-EQP	4		
Lighting Fixtures	Hidden Lines	ELE-LITE-EQP	4		
Line Load Tags		Line Load Tags			
Lines		ARQ-DET	5		
Lines	<Area Boundary>	ARQ-ARE-LINE	4		
Lines	<Beyond>	ARQ-DET-MBND	5		
Lines	<Centerline>	ARQ-ANO-NPLT	5		
Lines	<Demolished>	ARQ-DET-DEM	6		
Lines	<Hidden>	ARQ-DET-MBND	5		
Lines	<Overhead>	ARQ-PIS-OVHD	8		
Lines	<Revision Cloud>	ARQ-ANO-RVSN	5		
Lines	<Room Separation>	ARQ-ARE-LINE	4		
Lines	<Sketch>	ARQ-ANO-NPLT	5		
Lines	Axis of Rotation	ARQ-ANO-NPLT	5		
Lines	Hidden Lines	ARQ-DET	5		
Lines	Insulation Batting Lines	ARQ-DET-INSL	8		
Lines	Lines	ARQ-DET	5		
Lines	Medium Lines	ARQ-DET-MLIN	3		
Lines	Thin Lines	ARQ-DET-LLIN	3		
Lines	Wide Lines	ARQ-DET-HLIN	3		
Mass		ARQ-MASS	5	ARQ-MASS	5
Mass	Floor Area Face	ARQ-MASS	5	ARQ-MASS	5
Mass	Form	ARQ-MASS	5	ARQ-MASS	5
Mass	Hidden Lines	ARQ-MASS	5	ARQ-MASS	5
Mass Tags		ARQ-MASSTR-IDE	5		
Massing		ARQ-MASS	5	ARQ-MASS	5
Material Tags		ARQ-ANO-IDE	2		
Mechanical Equipment		MEC-EQP	2		
Mechanical Equipment	Hidden Lines	MEC-EQP	2		
Mechanical Equipment Tags		MEC-EQP-IDE	2		
Multi-Category Tags		ARQ-ANO-IDE	2		
New		-NEWW	2	-NEWW	2
Nurse Call Device Tags		NIRSE-CALL-DEVICES	2		
Nurse Call Devices		NIRSE-CALL-DEVICES	2		
Parking		CVL-VGA	1		
Parking	Hidden Lines	CVL-VGA	1		
Parking	Parking Layout	CVL-VGA	1		
Parking	Reference Line	CVL-VGA	1		
Parking	Stripe	CVL-VGA	1		
Parking Tags		CVL-VGA-IDE	1		
Pipe Accessories		MEC-PIPE	3		
Pipe Accessory Tags		MEC-ANO-TXT	2		
Pipe Color Fill		MEC-PIPE-HTC	2		
Pipe Color Fill Legends		MEC-ANO	5		
Pipe Fitting Tags		ELE-ANO-TXT	2		
Pipe Fittings		MEC-PIPE	3		
Pipe Fittings	Center line	MEC-PIPE	3		
Pipe Fittings	Insulation	MEC-PIPE	3		
Pipe Tags		MEC-ANO-TXT	2		
Pipes		MEC-PIPE	3		
Pipes	Center Line	MEC-PIPE	3		
Pipes	Drop	MEC-PIPE	3		
Pipes	Insulation	MEC-PIPE	3		
Pipes	Rise	MEC-PIPE	3		
Planting		PSG-PLT-BEDS	3		
Planting	Hidden Lines	PSG-PLT-BEDS	3		
Planting Tags		PSG-PLT-IDE	3		
Plumbing Fixture Tags		HID-ANO-IDE	2		
Plumbing Fixtures		HID-SAN-FIXT	6		
Plumbing Fixtures	Hidden Lines	HID-SAN-FIXT	6		
Point Load Tags		Point Load Tags			
Property Line Segment Tags		CVL-PROP-IDE	6		
Property Tags		CVL-ANO-IDE			
Railings		ARQ-PIS-COR	1	ARQ-PIS-COR	1
Railings	Balusters	ARQ-PIS-COR	1	ARQ-PIS-COR	1
Railings	Hidden Lines	ARQ-PIS-COR	1	ARQ-PIS-COR	1
Railings	Railings Beyond Cut Line	ARQ-CRT-MBND	5	ARQ-CRT-MBND	5
Railings	Rails	ARQ-PIS-COR	1	ARQ-PIS-COR	1
Ramps		ARQ-PIS-RMP	2	ARQ-PIS-RMP	2
Ramps	Down Arrow	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Ramps	DOWN text	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Ramps	Hidden Lines	ARQ-PIS-RMP	2	ARQ-PIS-RMP	2
Ramps	Incomplete ramps	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Ramps	Ramps Beyond Cut Line	ARQ-CRT-MBND	5	ARQ-CRT-MBND	5
Ramps	Stringers	ARQ-PIS-RMP	2	ARQ-PIS-RMP	2
Ramps	Stringers Beyond Cut Line	ARQ-CRT-MBND	5	ARQ-CRT-MBND	5
Ramps	Up Arrow	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Ramps	UP text	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Raster Images		G-ANO-HTC	8		
Reference Lines		Reference Lines			
Reference Planes		G-ANO-NPLT	5		
Revision Cloud Tags		G-ANO-REVS	5		
Revision Clouds		G-ANO-REVS	5		
Roads		CVL-ROAD	4	CVL-ROAD	4
Roads	Hidden Lines	CVL-ROAD	4	CVL-ROAD	4
Roofs		ARQ-COB	4	ARQ-COB	4
Roofs	Common Edges	ARQ-COB	4	ARQ-COB	4
Roofs	Curtain Roof Grids	ARQ-COB	4	ARQ-COB	4
Roofs	Cut Pattern	ARQ-COB-HTC	8	ARQ-COB-HTC	8
Roofs	Fascias	ARQ-COB-CNT	4	ARQ-COB-CNT	4
Roofs	Finish 1 [4]	ARQ-COB	4	ARQ-COB	4
Roofs	Finish 2 [5]	ARQ-COB	4	ARQ-COB	4
Roofs	Gutters	ARQ-COB-CNT	4	ARQ-COB-CNT	4
Roofs	Hidden Lines	ARQ-COB	4	ARQ-COB	4
Roofs	Membrane Layer	ARQ-COB	4	ARQ-COB	4
Roofs	Roof Soffits	ARQ-COB-CNT	4	ARQ-COB-CNT	4
Roofs	Structure [1]	ARQ-COB	4	ARQ-COB	4
Roofs	Substrate [2]	ARQ-COB	4	ARQ-COB	4
Roofs	Surface Pattern	ARQ-COB-HTC	8	ARQ-COB-HTC	8
Roofs	Thermal/Air Layer [3]	ARQ-COB	4	ARQ-COB	4
Room Polylines		ARQ-ARE-CNT	1		
Room Tags		ARQ-ARE-IDE	2		
Rooms		Rooms			
Rooms	Color Fill	Color Fill			
Rooms	Interior Fill	Interior Fill			
Rooms	Reference	Reference			
Schedule Graphics		ARQ-ANO-NPLT	5		
Scope Boxes		G-ANO-NPLT	5		
Sections		ARQ-ANO-SMB	6		
Security Device Tags		SECUTITY-DEVICES	2		
Security Devices		SECUTITY-DEVICES	2		
Shaft Openings		Shaft Openings			
Shaft Openings	Hidden Lines	Hidden Lines			
Site		PSG-SITE	6	PSG-SITE	6
Site	Graphics	PSG-SITE	6	PSG-SITE	6
Site	Hidden Lines	PSG-SITE	6	PSG-SITE	6
Site	Landscape	PSG-SITE	6	PSG-SITE	6
Site	Pads	CVL-BLDG	6	CVL-BLDG	6
Site	Property	CVL-PROP	6	CVL-PROP	6
Site	Property Lines	PSG-SITE	6	PSG-SITE	6
Site	Stripe	PSG-SITE	6	PSG-SITE	6
Site	Utilities	PSG-SITE	6	PSG-SITE	6
Site Tags		PSG-ANO-IDE	6		
Span Direction Symbol		STR-PIS-SMB	2		
Specialty Equipment		ARQ-EQP	6		
Specialty Equipment	Hidden Lines	ARQ-EQP	6		
Specialty Equipment Tags		ARQ-EQP-IDE	2		
Spot Coordinates		Spot Coordinates			
Spot Elevations		ARQ-ANO-CTA	1		
Stair Tags		ARQ-PIS-IDE	2		
Stairs		ARQ-PIS-ESC	2	ARQ-PIS-ESC	2
Stairs	Down Arrow	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Stairs	DOWN Text	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Stairs	Hidden Lines	ARQ-PIS-ESC	2	ARQ-PIS-ESC	2
Stairs	Incomplete Stairs	ARQ-PIS-ESC	2	ARQ-PIS-ESC	2
Stairs	Stairs Beyond Cut Line	ARQ-CRT-MBND	5	ARQ-CRT-MBND	5
Stairs	Stringers	ARQ-PIS-ESC	2	ARQ-PIS-ESC	2
Stairs	Stringers Beyond Cut Line	ARQ-CRT-MBND	5	ARQ-CRT-MBND	5
Stairs	Up Arrow	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Stairs	UP Text	ARQ-ANO-TXT	2	ARQ-ANO-TXT	2
Structural Annotations		STR-IDE	2		
Structural Area Reinforcement		STR-RBAR-CNT	2	STR-RBAR-CNT	2
Structural Area Reinforcement	Boundary	STR-RBAR-CNT	2	STR-RBAR-CNT	2
Structural Area Reinforcement	Cross Symbol	STR-RBAR-CNT	2	STR-RBAR-CNT	2
Structural Area Reinforcement Symbols		STR-RBAR-SMB	2		
Structural Area Reinforcement Tags		STR-RBAR-IDE	2		
Structural Beam System Tags		STR-VIG-IDE	2		
Structural Beam Systems		STR-ANO-SYM	2		
Structural Beam Systems	Hidden Lines	STR-ANO-SYM	2		
Structural Column Tags		STR-PIL-IDE	2		
Structural Columns		STR-PIL	6	STR-PIL	6
Structural Columns	Analytical Model	STR-PIL	6	STR-PIL	6
Structural Columns	Hidden Faces	STR-PIL	6	STR-PIL	6
Structural Columns	Hidden Lines	STR-PIL-HIDN	5	STR-PIL-HIDN	5
Structural Columns	Rigid Links	STR-PIL	6	STR-PIL	6
Structural Columns	Stick Symbols	STR-PIL	6	STR-PIL	6
Structural Connection Tags		STR-PIL-ANLY	2		
Structural Connections		STR-PIL-ANLY	2		
Structural Foundation Tags		STR-FNDN-IDE	2		
Structural Foundations		STR-FNDN-FTNG	4	STR-FNDN-FTNG	4
Structural Foundations	Analytical Model	STR-FNDN-FTNG	4	STR-FNDN-FTNG	4
Structural Foundations	Hidden Lines	STR-FNDN-HIDN	4	STR-FNDN-HIDN	4
Structural Framing		STR-VIG	4	STR-VIG	4
Structural Framing	Analytical Model	STR-VIG	4	STR-VIG	4
Structural Framing	Girder	STR-VIG	4	STR-VIG	4
Structural Framing	Hidden Faces	STR-VIG	4	STR-VIG	4
Structural Framing	Hidden Lines	STR-VIG-HIDN	4	STR-VIG-HIDN	4
Structural Framing	Horizontal Bracing	STR-VIG	4	STR-VIG	4
Structural Framing	Joist	STR-VIG	4	STR-VIG	4
Structural Framing	Kicker Bracing	STR-VIG	4	STR-VIG	4
Structural Framing	Other	STR-VIG	4	STR-VIG	4
Structural Framing	Purlin	STR-VIG	4	STR-VIG	4
Structural Framing	Rigid Links	STR-VIG	4	STR-VIG	4
Structural Framing	Stick Symbols	STR-VIG	4	STR-VIG	4
Structural Framing	Vertical Bracing	STR-VIG	4	STR-VIG	4
Structural Framing Tags		STR-VIG-IDE	2		
Structural Internal Loads		Structural Internal Loads			
Structural Internal Loads	Internal Area Loads	Internal Area Loads			
Structural Internal Loads	Internal Line Loads	Internal Line Loads			
Structural Internal Loads	Internal Point Loads	Internal Point Loads			
Structural Load Cases		STR-LOAD-CASE	2		
Structural Load Cases	Accidental Loads	STR-LOAD-ACCI	2		
Structural Load Cases	Dead Loads	STR-LOAD-DEAD	2		
Structural Load Cases	Live Loads	STR-LOAD-LIVE	2		
Structural Load Cases	Roof Live Loads	STR-LOAD-COB	2		
Structural Load Cases	Seismic Loads	STR-LOAD-SEIS	2		
Structural Load Cases	Snow Loads	STR-LOAD-SNOW	2		
Structural Load Cases	Temperature Loads	STR-LOAD-TMP	2		
Structural Load Cases	Wind Loads	STR-LOAD-WIND	2		
Structural Loads		STR-LOAD	2		
Structural Loads	Area Loads	STR-LOAD-ARE	2		
Structural Loads	Line Loads	STR-LOAD-LINE	2		
Structural Loads	Point Loads	STR-LOAD-POIN	2		
Structural Path Reinforcement		STR-RBAR-CNT	2	STR-RBAR-CNT	2
Structural Path Reinforcement	Boundary	STR-RBAR-CNT	2	STR-RBAR-CNT	2
Structural Path Reinforcement Symbols		STR-RBAR-SMB	2		
Structural Path Reinforcement Tags		STR-RBAR-IDE	2		
Structural Rebar		STR-RBAR	2	STR-RBAR	2
Structural Rebar Tags		STR-RBAR-IDE	2		
Telephone Device Tags		PHONE-DEVICES	2		
Telephone Devices		PHONE-DEVICES	2		
Temporary		-TMP	2	-TMP	2
Text Notes		ARQ-ANO-TXT	2		
Title Blocks		G-ANO-TIT	6		
Title Blocks	0	G-ANO-TIT	6		
Title Blocks	Medium Lines	G-ANO-MLIN	4		
Title Blocks	Thin Lines	G-ANO-LLIN	2		
Title Blocks	Thin Lines Gray	G-ANO-TIT	6		
Title Blocks	Wide Lines	G-ANO-HLIN	6		
Topography		CVL-TOPO	2	CVL-TOPO	2
Topography	Boundary Point	CVL-TOPO-BKLN	3	CVL-TOPO-BKLN	3
Topography	Hidden Lines	CVL-TOPO	2	CVL-TOPO	2
Topography	Interior Point	CVL-TOPO-SPOT	2	CVL-TOPO-SPOT	2
Topography	Primary Contours	CVL-TOPO-MAJR	2	CVL-TOPO-MAJR	2
Topography	Secondary Contours	CVL-TOPO-MINR	3	CVL-TOPO-MINR	3
Topography	Triangulation Edges	CVL-TOPO-EDGE	3	CVL-TOPO-EDGE	3
View Titles		G-ANO-TIT	6		
Viewports		ARQ-ANO-NPLT	5		
Wall Tags		ARQ-ALV-IDE	4		
Walls		ARQ-ALV	2	ARQ-ALV	2
Walls	Analytical Model	ARQ-ALV	2	ARQ-ALV	2
Walls	Common Edges	ARQ-ALV	2	ARQ-ALV	2
Walls	Curtain Wall Grids	ARQ-VDR-EXO	2	ARQ-VDR-EXO	2
Walls	Cut Pattern	ARQ-ALV-HTC	253	ARQ-ALV-HTC	253
Walls	Finish 1 [4]	ARQ-ALV	2	ARQ-ALV	2
Walls	Finish 2 [5]	ARQ-ALV	2	ARQ-ALV	2
Walls	Hidden Lines	ARQ-ALV-HIDN	2	ARQ-ALV-HIDN	2
Walls	Membrane Layer	ARQ-ALV	2	ARQ-ALV	2
Walls	Structure [1]	ARQ-ALV	2	ARQ-ALV	2
Walls	Substrate [2]	ARQ-ALV	2	ARQ-ALV	2
Walls	Surface Pattern	ARQ-ALV-HTC	253	ARQ-ALV-HTC	253
Walls	Thermal/Air Layer [3]	ARQ-ALV	2	ARQ-ALV	2
Walls	Wall Sweep - Cornice	ARQ-ALV	2	ARQ-ALV	2
Walls/Interior:1		AIT-ALV	2	AIT-ALV	2
Walls/Exterior:2		ARQ-ALV	2	ARQ-ALV	2
Walls/Foundation:3		STR-FNDN	2	STR-FNDN	2
Walls/Retaining:4		SITE-ALV	2	SITE-ALV	2
Window Tags		ARQ-VDR-IDE	6		
Windows		ARQ-VDR	6	ARQ-VDR	6
Windows	Elevation Swing	ARQ-VDR	6	ARQ-VDR	6
Windows	Frame/Mullion	ARQ-VDR-FRAM	6	ARQ-VDR-FRAM	6
Windows	Glass	ARQ-VDR-GLAS	6	ARQ-VDR-GLAS	6
Windows	Hidden Lines	ARQ-VDR	6	ARQ-VDR	6
Windows	Moulding	ARQ-VDR	6	ARQ-VDR	6
Windows	Opening	ARQ-VDR	6	ARQ-VDR	6
Windows	Plan Swing	ARQ-VDR	6	ARQ-VDR	6
Windows	Sill/Head	ARQ-VDR-SILL	1	ARQ-VDR-SILL	1
Windows	Trim	ARQ-VDR	6	ARQ-VDR	6
Wire Tag		ELE-ANO-TXT	2		
Wire Tick Marks		ELE-ANO-TXT	2		
Wires		ELE-POWR-WIRE	3		
Wires	Home Run Arrows	ELE-POWR-WIRE	3
"""

DWG_LAYER_FILE = os.path.join(
    System.IO.Path.GetTempPath(), "EXPyRevit_ASBEA_layers.txt"
)


def build_dwg_options():
    """Configuracao DWG do escritorio, sem depender do setup 'DWG' do arquivo."""
    with open(DWG_LAYER_FILE, "w") as f:
        f.write(DWG_LAYER_MAPPING)  # so ASCII

    opts = DWGExportOptions()
    # Camadas
    opts.LayerMapping = DWG_LAYER_FILE
    # Cores: especificado na vista (True Color)
    opts.Colors = ExportColorMode.TrueColorPerView
    # Solidos (so vistas 3D): polimalha
    opts.ExportOfSolids = SolidGeometry.Polymesh
    # Coordenadas e unidades: metro, origem interna
    opts.TargetUnit = ExportUnit.Meter
    opts.SharedCoords = False
    # Geral
    opts.ExportingAreas = False
    opts.MarkNonplotLayers = True
    opts.NonplotSuffix = "NPLT"
    opts.HideScopeBox = True
    opts.HideReferencePlane = True
    opts.HideUnreferenceViewTags = True
    opts.PreserveCoincidentLines = False
    opts.MergedViews = True  # vistas nao exportadas como referencias externas
    opts.FileVersion = ACADVersion.R2018
    return opts
