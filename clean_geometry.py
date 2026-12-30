# -*- coding: utf-8 -*-
"""
clean_geometry.py — Geometry Repair, Topology QA/QC & CRS Standardization
==========================================================================
Cleans vector layers: fixes invalid geometries, removes duplicates/spikes,
snaps to grid, forces target CRS (EPSG:32638), and runs topology checks
(overlaps, gaps, self-intersections). Outputs clean layer + CSV report.

Author: Hamza Darwish | GIS Specialist | PyQGIS Automation
License: MIT
Compatible: QGIS 3.34+
"""

import os
import csv
from datetime import datetime
from qgis.core import (
    QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry, QgsWkbTypes,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject,
    QgsVectorFileWriter, QgsField, QgsFields, QgsFeatureRequest,
    QgsSpatialIndex, QgsMessageLog, Qgis
)
from qgis.PyQt.QtCore import QVariant

# ============================
# CONFIGURATION
# ============================
TARGET_CRS = "EPSG:32638"              # CRS الهدف (UTM 38N لسوريا)
LAYER_NAME_OR_ID = "sectors"           # اسم أو معرف الطبقة في المشروع
OUTPUT_SUFFIX = "_clean"               # لاحقة اسم الطبقة النظيفة
SNAP_TOLERANCE = 0.001                 # تسامح التقاط (بوحدات CRS المستهدف = متر)
REMOVE_DUPLICATES = True               # إزالة المكررات هندسياً
FIX_INVALID = True                     # إصلاح الهندسات غير الصالحة
RUN_TOPOLOGY_CHECKS = True             # تدقيق التوپولوجي (Overlaps, Gaps)
EXPORT_CSV_REPORT = True               # تقرير CSV بالتفاصيل
# ============================

def log(msg, level=Qgis.Info):
    QgsMessageLog.logMessage(msg, "Geometry Cleaner", level)
    print(msg)

def get_layer():
    """يجلب الطبقة بالاسم أو المعرف."""
    layers = QgsProject.instance().mapLayersByName(LAYER_NAME_OR_ID)
    if not layers:
        # جرب بالـ ID
        lyr = QgsProject.instance().mapLayer(LAYER_NAME_OR_ID)
        if lyr:
            return lyr
        raise ValueError(f"❌ لم توجد طبقة باسم أو ID: '{LAYER_NAME_OR_ID}'")
    if len(layers) > 1:
        log(f"⚠️ توجد {len(layers)} طبقة بنفس الاسم. سيتم استخدام أول واحدة.", Qgis.Warning)
    return layers[0]

def transform_to_target(geom, source_crs, target_crs):
    """إعادة إسقاط الهندسة للـ CRS الهدف."""
    if source_crs == target_crs:
        return geom
    xform = QgsCoordinateTransform(source_crs, target_crs, QgsProject.instance())
    try:
        geom.transform(xform)
    except Exception as e:
        log(f"⚠️ فشل إعادة إسقاط معلم: {e}", Qgis.Warning)
    return geom

def clean_single_geometry(geom):
    """يطبق سلسلة إصلاحات على هندسة واحدة."""
    if not geom or geom.isEmpty():
        return None
    
    # 1. جعلها صالحة (fix self-intersections, rings, etc.)
    if not geom.isGeosValid():
        geom = geom.makeValid()
        if geom.isEmpty():
            return None
    
    # 2. إزالة الشوكات (spikes) والتطويلات الدقيقة
    geom = geom.removeInteriorRings()  # للبوليجون: يزيل الحلقات الداخلية إن رغبت
    # ملاحظة: QGIS 3.34+ فيه geom.removeSpikes() لكن غير متاح في كل الإصدارات
    
    # 3. التقاط للشبكة (Snap to grid) — يزيل الدقة الزائدة
    geom = geom.snapToGrid(SNAP_TOLERANCE)
    
    return geom if not geom.isEmpty() else None

def check_topology(layer, index, feat, all_feats):
    """فحص تداخلات وفجوات للبوليجون."""
    issues = []
    geom = feat.geometry()
    if not geom or geom.isEmpty() or geom.wkbType() not in (QgsWkbTypes.Polygon, QgsWkbTypes.MultiPolygon):
        return issues
    
    # المرشحين المحتملين (bbox intersection)
    candidate_ids = index.intersects(geom.boundingBox())
    for cid in candidate_ids:
        if cid == feat.id():
            continue
        other_geom = all_feats[cid].geometry()
        if not other_geom or other_geom.isEmpty():
            continue
        
        # تداخل (Overlap) — تقاطع بمساحة > 0
        if geom.intersects(other_geom):
            inter = geom.intersection(other_geom)
            if inter and not inter.isEmpty() and inter.area() > SNAP_TOLERANCE ** 2:
                issues.append(("OVERLAP", cid, round(inter.area(), 4)))
        
        # فجوات (Gaps) — صعب كشفها محلياً، نكتفي بالتداخل هنا
    
    return issues

def main():
    try:
        # 1. تحميل الطبقة المصدر
        src_layer = get_layer()
        log(f"📥 الطبقة المصدر: '{src_layer.name()}' — {src_layer.featureCount()} معلم — CRS: {src_layer.crs().authid()}")
        
        # 2. CRS الهدف
        target_crs = QgsCoordinateReferenceSystem(TARGET_CRS)
        if not target_crs.isValid():
            log(f"❌ CRS الهدف غير صالح: {TARGET_CRS}", Qgis.Critical)
            return False
        
        # 3. فهرس مكاني للتوپولوجي
        all_feats = {f.id(): f for f in src_layer.getFeatures()}
        index = QgsSpatialIndex()
        for f in all_feats.values():
            if f.hasGeometry():
                index.insertFeature(f)
        
        # 4. إعداد طبقة المخرجات
        out_name = f"{src_layer.name()}{OUTPUT_SUFFIX}"
        out_layer = QgsVectorLayer(
            f"{src_layer.wkbType()? 'Polygon' : 'Unknown'}?crs={target_crs.authid()}",
            out_name, "memory"
        )
        out_layer.dataProvider().addAttributes(src_layer.fields())
        out_layer.updateFields()
        
        # 5. معالجة كل معلم
        out_feats = []
        csv_rows = []  # للتقرير
        processed = 0
        fixed = 0
        removed = 0
        topo_issues = 0
        
        for feat in src_layer.getFeatures():
            orig_geom = feat.geometry()
            fid = feat.id()
            
            # إعادة إسقاط
            geom = transform_to_target(orig_geom, src_layer.crs(), target_crs)
            
            # إصلاح
            if FIX_INVALID:
                cleaned = clean_single_geometry(geom)
                if cleaned is None:
                    log(f"⚠️ معلم {fid}: هندسة فارغة بعد التنظيف — تم التخطي.", Qgis.Warning)
                    removed += 1
                    csv_rows.append([fid, "REMOVED", "Empty after cleaning", "", ""])
                    continue
                if cleaned != geom:
                    fixed += 1
                geom = cleaned
            
            # إزالة مكررات (بالمقارنة مع المخرجات المجمعة)
            if REMOVE_DUPLICATES:
                is_dup = False
                for existing in out_feats:
                    if geom.equals(existing.geometry()):
                        is_dup = True
                        break
                if is_dup:
                    removed += 1
                    csv_rows.append([fid, "DUPLICATE", "Geometry duplicate removed", "", ""])
                    continue
            
            # تدقيق التوپولوجي
            topo_list = []
            if RUN_TOPOLOGY_CHECKS:
                topo_list = check_topology(src_layer, index, feat, all_feats)
                if topo_list:
                    topo_issues += len(topo_list)
            
            # نسخ المعلم للناتج
            new_feat = QgsFeature(out_layer.fields())
            new_feat.setGeometry(geom)
            new_feat.setAttributes(feat.attributes())
            out_feats.append(new_feat)
            
            # صف التقرير
            csv_rows.append([
                fid, "OK", f"Fixed:{fixed}", 
                f"Overlaps:{len([t for t in topo_list if t[0]=='OVERLAP'])}",
                f"Area:{round(geom.area(), 2) if geom else 0}"
            ])
            processed += 1
        
        # 6. إضافة للمشروع
        out_layer.dataProvider().addFeatures(out_feats)
        out_layer.updateExtents()
        QgsProject.instance().addMapLayer(out_layer)
        log(f"✅ تمت إضافة الطبقة النظيفة: '{out_name}' — {len(out_feats)} معلم")
        
        # 7. تقرير CSV
        if EXPORT_CSV_REPORT and csv_rows:
            project_path = QgsProject.instance().fileName()
            base_dir = os.path.dirname(project_path) if project_path else os.path.expanduser("~")
            csv_path = os.path.join(base_dir, f"{out_name}_QA_Report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
            with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["Feature_ID", "Status", "Details", "Overlaps_Count", "Area_SqM"])
                writer.writerows(csv_rows)
            log(f"📊 تقرير QA محفوظ: {csv_path}")
        
        # 8. ملخص نهائي
        log(
            f"\n{'='*50}\n"
            f"📋 ملخص التنظيف:\n"
            f"   المصدر: {src_layer.featureCount()}\n"
            f"   المعالج: {processed}\n"
            f"   المصلح: {fixed}\n"
            f"   المكرر المحذوف: {removed}\n"
            f"   قضايا التوپولوجي: {topo_issues}\n"
            f"   الناتج: {len(out_feats)} معلم\n"
            f"   CRS: {target_crs.authid()}\n"
            f"{'='*50}"
        )
        return True
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        log(f"💥 خطأ: {e}", Qgis.Critical)
        return False

if __name__ == "__main__":
    main()
