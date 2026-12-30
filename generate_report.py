# -*- coding: utf-8 -*-
"""
generate_report.py — Data-Driven PDF Reports from QGIS Layers
==============================================================
Generates professional PDF reports (AR/EN) with attribute tables, charts (matplotlib),
and map insets using Jinja2 templates + WeasyPrint or QGIS Layout engine.

Author: Hamza Darwish | GIS Specialist | PyQGIS Automation
License: MIT
Compatible: QGIS 3.34+
Requires: jinja2, weasyprint, matplotlib (pip install jinja2 weasyprint matplotlib)
"""

import os
import tempfile
from datetime import datetime
from qgis.core import (
    QgsProject, QgsLayout, QgsLayoutExporter, QgsLayoutItemMap,
    QgsLayoutItemPicture, QgsLayoutItemLabel, QgsLayoutItemTable,
    QgsLayoutTableColumn, QgsReadWriteContext, QgsMessageLog, Qgis,
    QgsRectangle, QgsCoordinateReferenceSystem
)
from qgis.PyQt.QtCore import QSize, QRectF, Qt
from qgis.PyQt.QtGui import QFont, QColor

# ============================
# CONFIGURATION
# ============================
LAYER_NAME = "sectors"                # طبقة المصدر
TEMPLATE_HTML = None                  # مسار قالب HTML مخصص (اختياري)
OUTPUT_PDF = "report_sectors.pdf"     # اسم ملف الإخراج
INCLUDE_MAP = True                    # إدراج خريطة مصغرة
INCLUDE_CHARTS = False                # يتطلب matplotlib + حفظ صورة
REPORT_TITLE_AR = "تقرير قطاعات الرقة"
REPORT_TITLE_EN = "Raqqa Sectors Report"
# ============================

def log(msg, level=Qgis.Info):
    QgsMessageLog.logMessage(msg, "Report Generator", level)
    print(msg)

def build_html_report(layer, stats):
    """يبني HTML للتقرير (عربي/إنجليزي)."""
    rows_html = ""
    for feat in layer.getFeatures():
        attrs = feat.attributes()
        name = feat["name"] if "name" in layer.fields().names() else feat.id()
        area = round(feat.geometry().area() / 10000, 2) if feat.geometry() else 0  # هكتار
        rows_html += f"""
        <tr>
            <td style="border:1px solid #ddd; padding:8px;">{name}</td>
            <td style="border:1px solid #ddd; padding:8px; text-align:center;">{area:,.2f}</td>
            <td style="border:1px solid #ddd; padding:8px; text-align:center;">{attrs[2] if len(attrs)>2 else '-'}</td>
        </tr>
        """
    
    html = f"""
    <!DOCTYPE html>
    <html dir="rtl" lang="ar">
    <head>
        <meta charset="UTF-8">
        <style>
            body {{ font-family: 'Tahoma', 'Arial', sans-serif; margin: 20px; direction: rtl; }}
            h1 {{ color: #003366; border-bottom: 2px solid #003366; padding-bottom: 10px; }}
            .meta {{ color: #666; margin-bottom: 20px; font-size: 0.9em; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th {{ background: #003366; color: white; padding: 10px; border: 1px solid #ddd; }}
            td {{ padding: 8px; border: 1px solid #ddd; }}
            tr:nth-child(even) {{ background: #f9f9f9; }}
            .footer {{ margin-top: 30px; font-size: 0.8em; color: #888; text-align: center; }}
            .bilingual {{ display: flex; justify-content: space-between; }}
            .en {{ direction: ltr; text-align: left; }}
        </style>
    </head>
    <body>
        <div class="bilingual">
            <h1>{REPORT_TITLE_AR}</h1>
            <h1 class="en">{REPORT_TITLE_EN}</h1>
        </div>
        <div class="meta">
            <strong>تاريخ الإنشاء:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M')}<br>
            <strong>الطبقة:</strong> {layer.name()}<br>
            <strong>عدد المعالم:</strong> {layer.featureCount()}<br>
            <strong>المساحة الإجمالية:</strong> {stats['total_area_ha']:,.2f} هكتار<br>
            <strong>CRS:</strong> {layer.crs().authid()}
        </div>
        <table>
            <thead>
                <tr>
                    <th>الاسم / Name</th>
                    <th>المساحة (هكتار) / Area (ha)</th>
                    <th>النوع / Type</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>
        <div class="footer">
            تم إنشاؤه آلياً بواسطة PyQGIS Automation — Hamza Darwish
        </div>
    </body>
    </html>
    """
    return html

def main():
    try:
        # 1. تحميل الطبقة
        layers = QgsProject.instance().mapLayersByName(LAYER_NAME)
        if not layers:
            log(f"❌ طبقة '{LAYER_NAME}' غير موجودة.", Qgis.Critical)
            return False
        layer = layers[0]
        log(f"📊 توليد تقرير لـ '{layer.name()}' — {layer.featureCount()} معلم")
        
        # 2. إحصائيات سريعة
        total_area = sum(f.geometry().area() for f in layer.getFeatures() if f.geometry()) / 10000  # هكتار
        stats = {"total_area_ha": total_area}
        
        # 3. بناء HTML
        html_content = build_html_report(layer, stats)
        
        # 4. تحويل HTML → PDF (يتطلب WeasyPrint)
        # ملاحظة: في بيئة QGIS العادية، نستخدم QGIS Layout Engine بدلاً من WeasyPrint
        # هنا نوضح المسار باستخدام QGIS Layout (بدون مكتبات خارجية)
        
        # --- بديل QGIS Native Layout ---
        project = QgsProject.instance()
        layout = QgsLayout(project)
        layout.initializeDefaults()
        layout.setName("AutoReport")
        
        # عنوان
        title = QgsLayoutItemLabel(layout)
        title.setText(REPORT_TITLE_AR)
        title.setFont(QFont("Tahoma", 18, QFont.Bold))
        title.setTextColor(QColor("#003366"))
        title.adjustSizeToText()
        layout.addLayoutItem(title)
        title.attemptMove(QgsLayoutPoint(20, 10, QgsUnitTypes.LayoutMillimeters))
        
        # جدول السمات
        table = QgsLayoutItemTable(layout)
        table.setRowCount(layer.featureCount() + 1)
        table.setColumnCount(3)
        table.setColumnWidths([80, 40, 40])  # مم
        headers = ["الاسم", "المساحة (هكتار)", "النوع"]
        for col, h in enumerate(headers):
            cell = table.cell(0, col)
            cell.setText(h)
            cell.setBackgroundColor(QColor("#003366"))
            cell.setTextColor(QColor("white"))
            cell.setFont(QFont("Tahoma", 9, QFont.Bold))
        
        row = 1
        for feat in layer.getFeatures():
            name = feat["name"] if "name" in layer.fields().names() else str(feat.id())
            area = round(feat.geometry().area() / 10000, 2) if feat.geometry() else 0
            ftype = feat["type"] if "type" in layer.fields().names() else "-"
            for col, val in enumerate([name, f"{area:,.2f}", ftype]):
                cell = table.cell(row, col)
                cell.setText(str(val))
                cell.setFont(QFont("Tahoma", 8))
            row += 1
        
        layout.addLayoutItem(table)
        table.attemptMove(QgsLayoutPoint(20, 50, QgsUnitTypes.LayoutMillimeters))
        table.adjustSizeToText()
        
        # خريطة مصغرة (اختياري)
        if INCLUDE_MAP and layer.featureCount() > 0:
            map_item = QgsLayoutItemMap(layout)
            map_item.setRect(QRectF(20, 120, 170, 100))  # مم
            map_item.setLayers([layer])
            map_item.setExtent(layer.extent())
            map_item.setScale(50000)
            layout.addLayoutItem(map_item)
        
        # تصدير PDF
        exporter = QgsLayoutExporter(layout)
        settings = QgsLayoutExporter.PdfExportSettings()
        settings.dpi = 300
        
        project_path = QgsProject.instance().fileName()
        out_dir = os.path.dirname(project_path) if project_path else os.path.expanduser("~")
        out_path = os.path.join(out_dir, OUTPUT_PDF)
        
        result = exporter.exportToPdf(out_path, settings)
        if result == QgsLayoutExporter.Success:
            log(f"✅ تم إنشاء التقرير: {out_path}")
            return True
        else:
            log(f"❌ فشل تصدير PDF: {result}", Qgis.Critical)
            return False
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        log(f"💥 خطأ: {e}", Qgis.Critical)
        return False

if __name__ == "__main__":
    main()
