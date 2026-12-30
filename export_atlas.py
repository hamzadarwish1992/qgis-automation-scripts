# -*- coding: utf-8 -*-
"""
export_atlas.py — Automated QGIS Atlas Map Series Export
=========================================================
Exports Atlas-controlled layouts to PDF/PNG/SVG with custom naming, DPI, logging, and error handling.

Author: Hamza Darwish | GIS Specialist | PyQGIS Automation
License: MIT
Compatible: QGIS 3.34+ (LTR)

Usage:
    1. Open QGIS Project with a Layout containing an enabled Atlas.
    2. Run this script in QGIS Python Console (Plugins > Python Console).
    3. Outputs saved to 'atlas_exports/' next to project file.

Features:
- Batch export with progress feedback
- Custom filename per feature (e.g., "Map_Sector_01.pdf")
- Multi-format support (PDF, PNG, SVG)
- Detailed logging (success, skipped, errors) to console + log file
- CRS-aware extent handling
"""

import os
import sys
import traceback
from datetime import datetime
from qgis.core import (
    QgsProject, QgsLayoutExporter, QgsLayout, QgsReadWriteContext,
    QgsMessageLog, Qgis
)
from qgis.PyQt.QtCore import QFileInfo

# ============================
# CONFIGURATION — عدل هنا فقط
# ============================
LAYOUT_NAME = "Atlas_Layout"          # اسم الـ Layout في المشروع
OUTPUT_FORMAT = "PDF"                 # "PDF" | "PNG" | "SVG"
DPI = 300                             # دقة التصدير (للصور)
OUTPUT_SUBFOLDER = "atlas_exports"    # مجلد فرعي بجانب ملف المشروع
FILENAME_FIELD = "name"               # حقل التسمية في طبقة الأطلس (مثلاً: "name", "sector_name")
PREFIX = "Map_"                       # بادئة اسم الملف
LOG_TO_FILE = True                    # حفظ لوج بملف نصي بجانب المخرجات
# ============================

def log(msg, level=Qgis.Info):
    """يطبع في لوج QGIS والكونسول."""
    QgsMessageLog.logMessage(msg, "Atlas Export", level)
    print(msg)

def get_timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def main():
    project = QgsProject.instance()
    project_path = project.fileName()
    
    if not project_path:
        log("❌ المشروع غير محفوظ. احفظ المشروع أولاً (.qgs/.qgz).", Qgis.Critical)
        return False

    # 1. تحميل الـ Layout
    manager = project.layoutManager()
    layout = manager.layoutByName(LAYOUT_NAME)
    if not layout:
        log(f"❌ لم يتم إيجاد Layout باسم: '{LAYOUT_NAME}'", Qgis.Critical)
        log(f"الـ Layouts المتاحة: {[l.name() for l in manager.layouts()]}", Qgis.Warning)
        return False

    atlas = layout.atlas()
    if not atlas.enabled():
        log("❌ الأطلس غير مفعل في هذا الـ Layout. فعل 'Generate an atlas' في إعدادات الأطلس.", Qgis.Critical)
        return False

    coverage_layer = atlas.coverageLayer()
    if not coverage_layer:
        log("❌ لا توجد طبقة تغطية (Coverage Layer) محددة في الأطلس.", Qgis.Critical)
        return False

    # 2. إعداد المجلد
    base_dir = os.path.dirname(project_path)
    out_dir = os.path.join(base_dir, OUTPUT_SUBFOLDER)
    os.makedirs(out_dir, exist_ok=True)

    # 3. ملف اللوج
    log_file = None
    if LOG_TO_FILE:
        log_path = os.path.join(out_dir, f"atlas_export_log_{get_timestamp()}.txt")
        log_file = open(log_path, "w", encoding="utf-8")
        log_file.write(f"Atlas Export Log — {datetime.now().isoformat()}\n")
        log_file.write(f"Project: {project_path}\n")
        log_file.write(f"Layout: {LAYOUT_NAME}\n")
        log_file.write(f"Coverage Layer: {coverage_layer.name()}\n")
        log_file.write(f"Features: {coverage_layer.featureCount()}\n")
        log_file.write("-" * 60 + "\n")

    def write_log(line):
        log(line)
        if log_file:
            log_file.write(line + "\n")

    # 4. إعدادات التصدير
    exporter = QgsLayoutExporter(layout)
    if OUTPUT_FORMAT.upper() == "PDF":
        settings = QgsLayoutExporter.PdfExportSettings()
        settings.dpi = DPI
        ext = ".pdf"
    elif OUTPUT_FORMAT.upper() == "PNG":
        settings = QgsLayoutExporter.ImageExportSettings()
        settings.dpi = DPI
        ext = ".png"
    elif OUTPUT_FORMAT.upper() == "SVG":
        settings = QgsLayoutExporter.SvgExportSettings()
        ext = ".svg"
    else:
        write_log(f"❌ صيغة غير مدعومة: {OUTPUT_FORMAT}")
        return False

    # 5. تنفيذ التصدير
    write_log(f"🚀 بدء التصدير — {coverage_layer.featureCount()} معلم — صيغة: {OUTPUT_FORMAT}")
    atlas.beginRender()
    
    success = 0
    skipped = 0
    errors = 0

    for i in range(atlas.featureCount()):
        feature = atlas.feature(i)
        atlas.prepareForFeature(feature)
        
        # تسمية الملف
        raw_name = feature[FILENAME_FIELD] if FILENAME_FIELD in feature.fields().names() else f"feature_{i+1}"
        safe_name = "".join(c for c in str(raw_name) if c.isalnum() or c in (" ", "_", "-")).strip()
        safe_name = safe_name.replace(" ", "_")
        filename = f"{PREFIX}{safe_name}{ext}"
        output_path = os.path.join(out_dir, filename)

        try:
            result = exporter.exportToPdf(output_path, settings) if OUTPUT_FORMAT == "PDF" else \
                     exporter.exportToImage(output_path, settings) if OUTPUT_FORMAT == "PNG" else \
                     exporter.exportToSvg(output_path, settings)
            
            if result == QgsLayoutExporter.Success:
                write_log(f"✅ [{i+1}/{atlas.featureCount()}] {filename}")
                success += 1
            else:
                write_log(f"⚠️ [{i+1}] تخطي — خطأ تصدير: {result}")
                skipped += 1
                
        except Exception as e:
            write_log(f"❌ [{i+1}] خطأ غير متوقع: {e}")
            errors += 1

    atlas.endRender()
    
    # 6. ملخص
    summary = (
        f"\n{'='*60}\n"
        f"📊 ملخص التصدير:\n"
        f"   ✅ نجح: {success}\n"
        f"   ⚠️ تخطي: {skipped}\n"
        f"   ❌ أخطاء: {errors}\n"
        f"   📁 المجلد: {out_dir}\n"
        f"{'='*60}"
    )
    write_log(summary)
    
    if log_file:
        log_file.close()
        write_log(f"📝 ملف اللوج محفوظ: {log_path}")

    return success > 0

if __name__ == "__main__":
    try:
        ok = main()
        if ok:
            print("\n🎉 تم التصدير بنجاح.")
        else:
            print("\n⚠️ لم يتم تصدير أي خرائط. راجع اللوج أعلاه.")
    except Exception as e:
        traceback.print_exc()
        log(f"💥 خطأ فادح: {e}", Qgis.Critical)
