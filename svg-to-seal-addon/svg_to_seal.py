bl_info = {
    "name": "SVG to Seal Generator (with Validation)",
    "author": "Moritz + Copilot",
    "version": (1, 4),
    "blender": (5, 0, 0),
    "location": "File > Import > SVG to Seal",
    "description": "Validates SVG, imports, extrudes, converts to mesh, cleans up",
    "category": "Import-Export",
}
import bpy
import xml.etree.ElementTree as ET

def make_tube(obj, radius=0.05):
    """Erzeugt geschlossene Tubes aus offenen Kurven (mit Bevel)"""
    curve = obj.data
    curve.dimensions = '3D'
    curve.fill_mode = 'FULL'  # Wichtig: für geschlossene Tubes
    curve.bevel_depth = radius
    curve.bevel_resolution = 8  # Mehr = glatter
    curve.resolution_u = 12  # Kurven-Auflösung


def cleanup_mesh(obj, threshold=0.0001):
    """Aggressive Mesh-Bereinigung: Remove Doubles mit kleinem Threshold + Dissolve"""
    print(f"  - Aggressive Mesh-Bereinigung (Threshold: {threshold})")
    
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    
    # Remove Doubles mit kleinerem Threshold für aggressivere Zusammenführung
    bpy.ops.mesh.remove_doubles(threshold=threshold)
    
    # Dissolve Limited für weitere Cleanup
    bpy.ops.mesh.dissolve_limited(angle_limit=0.0873)  # ~5 Grad
    
    # Normalen reparieren
    bpy.ops.mesh.recalculate_normals(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    print("  - Mesh-Bereinigung abgeschlossen")


def make_solid_sweep(obj, radius=0.05):
    """Erzeugt geschlossene Tubes aus offenen Linien - besser als Voxel!"""
    print("  - Erzeuge geschlossene Tube mit Bevel")

    # Kurve vorbereiten
    curve = obj.data
    curve.dimensions = '3D'
    curve.fill_mode = 'FULL'
    curve.bevel_depth = radius
    curve.bevel_resolution = 8  # Glatte Rundheit
    curve.resolution_u = 12     # Bessere Kurven-Auflösung
    
    # In Mesh konvertieren
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.convert(target='MESH')

    mesh = obj

    # Smooth Shading für besseres Aussehen
    bpy.ops.object.shade_smooth()
    
    # Sanfter Subdiv für Rundheit (nicht aggressiv wie Voxel!)
    sub = mesh.modifiers.new("Subdiv", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 3
    
    # Normalen reparieren
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.recalculate_normals(inside=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    
    # Subdiv anwenden
    bpy.ops.object.modifier_apply(modifier=sub.name)

    print("  - Tube fertig: Closed, smooth, boolean-ready")

# ------------------------------------------------------------
# 1) Überschneidungs-Erkennung
# ------------------------------------------------------------
def check_objects_overlap(obj1, obj2):
    """Prüft ob zwei Mesh-Objekte sich räumlich überschneiden (Bounding Box Check)"""
    bbox1 = [obj1.matrix_world @ v.co for v in obj1.data.vertices]
    bbox2 = [obj2.matrix_world @ v.co for v in obj2.data.vertices]
    
    if not bbox1 or not bbox2:
        return False
    
    # Bounding Box extents
    min1 = [min(v[i] for v in bbox1) for i in range(3)]
    max1 = [max(v[i] for v in bbox1) for i in range(3)]
    min2 = [min(v[i] for v in bbox2) for i in range(3)]
    max2 = [max(v[i] for v in bbox2) for i in range(3)]
    
    # Prüfen ob BBoxes sich überschneiden
    overlap = all(min1[i] <= max2[i] and min2[i] <= max1[i] for i in range(3))
    return overlap


def find_overlapping_groups(objects):
    """Gruppiert Objekte nach Überschneidungen - gibt Liste von Gruppen zurück"""
    if not objects:
        return []
    
    groups = []
    used = set()
    
    for i, obj1 in enumerate(objects):
        if i in used:
            continue
        
        group = {obj1}
        used.add(i)
        
        # Finde alle Objekte die mit obj1 überschneiden
        for j, obj2 in enumerate(objects[i+1:], start=i+1):
            if j in used:
                continue
            
            if check_objects_overlap(obj1, obj2):
                group.add(obj2)
                used.add(j)
        
        groups.append(list(group))
    
    return groups


def perform_boolean_union_on_group(group):
    """Union für eine Gruppe überschneidender Objekte"""
    if len(group) < 2:
        return group[0]
    
    print(f"    🔗 Union-Gruppe: {len(group)} überschneidende Objekte")
    
    # Erstes Objekt wird Base
    base = group[0]
    bpy.context.view_layer.objects.active = base
    base.select_set(True)
    
    print(f"      - Base: {base.name}")
    
    # Union mit allen anderen
    for obj in group[1:]:
        print(f"      - Union mit: {obj.name}")
        
        bool_mod = base.modifiers.new(name="BooleanUnion", type='BOOLEAN')
        bool_mod.operation = 'UNION'
        bool_mod.object = obj
        bool_mod.solver = 'FAST'
        bool_mod.use_self = True
        
        bpy.context.view_layer.objects.active = base
        bpy.ops.object.modifier_apply(modifier=bool_mod.name)
        
        bpy.data.objects.remove(obj, do_unlink=True)
    
    cleanup_mesh(base, threshold=0.00005)
    print(f"      ✓ Gruppe fertig")
    return base


# Boolean Union für mehrere Objekte
# ------------------------------------------------------------
def perform_boolean_union(objects):
    """Kombiniert mehrere Mesh-Objekte mit echter Boolean Union"""
    if len(objects) < 2:
        print("  ℹ Nur 1 Objekt vorhanden - Boolean Union nicht nötig")
        return objects[0] if objects else None
    
    print(f"\n  🔗 Boolean Union für {len(objects)} Objekte...")
    
    # Erstes Objekt wird Base
    base = objects[0]
    bpy.context.view_layer.objects.active = base
    base.select_set(True)
    
    print(f"  - Base-Objekt: {base.name}")
    
    # Alle anderen Objekte: Union Operation
    for obj in objects[1:]:
        print(f"  - Union mit: {obj.name}")
        
        # Boolean Modifier hinzufügen
        bool_mod = base.modifiers.new(name="BooleanUnion", type='BOOLEAN')
        bool_mod.operation = 'UNION'
        bool_mod.object = obj
        bool_mod.solver = 'FAST'
        bool_mod.use_self = True
        
        # Modifier anwenden
        bpy.context.view_layer.objects.active = base
        bpy.ops.object.modifier_apply(modifier=bool_mod.name)
        
        # Original-Objekt löschen
        bpy.data.objects.remove(obj, do_unlink=True)
    
    # Final Cleanup
    cleanup_mesh(base, threshold=0.00005)
    
    print(f"  ✓ Boolean Union fertig: {base.name}")
    return base


# Globale Funktion für Konsole
# ------------------------------------------------------------
def process_curve(obj, extrude, tube_radius=0.001):
    curve = obj.data

    # Prüfen ob geschlossen
    is_closed = any(spline.use_cyclic_u for spline in curve.splines)
    
    if is_closed:
        print("  - Geschlossene Linie erkannt → Extrusion")
        # Geschlossene Linien: Extrudieren zu Flächen
        curve.dimensions = '2D'
        curve.fill_mode = 'BOTH'
        curve.extrude = extrude
        
        # In Mesh umwandeln
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.convert(target='MESH')
        
        # Normals reparieren
        bpy.ops.object.shade_smooth()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.recalculate_normals(inside=False)
        bpy.ops.object.mode_set(mode='OBJECT')
        
        print("  - Extrudierte Fläche fertig")
    else:
        print("  - Offene Linie erkannt → Geschlossene Tube erzeugen")
        # Offene Linien: Zu geschlossenen Tubes mit Bevel
        make_solid_sweep(obj, extrude)
    
def convert_selected_svg_objects(extrude=0.001):
    print("\n=== convert_selected_svg_objects(): START ===")

    objs = [o for o in bpy.context.selected_objects if o.type in {"CURVE", "MESH"}]

    if not objs:
        print("Keine passenden Objekte ausgewählt.")
        print("=== ABORT ===\n")
        return

    # Immer sicherstellen, dass wir im Object Mode starten
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    processed_meshes = []

    for obj in objs:
        print(f"\n--- Verarbeite Objekt: {obj.name} ({obj.type}) ---")

        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)

        # CURVE → extrudieren + in Mesh umwandeln
        if obj.type == "CURVE":
            process_curve(obj, extrude, extrude)
            processed_meshes.append(obj)

        # MESH → Cleanup
        if obj.type == "MESH":
            cleanup_mesh(obj, threshold=0.0001)
            processed_meshes.append(obj)

    # ===== INTELLIGENTE UNION NUR BEI ÜBERSCHNEIDUNGEN =====
    if len(processed_meshes) > 1:
        print(f"\n=== Suche nach Überschneidungen in {len(processed_meshes)} Meshes ===")
        groups = find_overlapping_groups(processed_meshes)
        
        print(f"Gefunden: {len(groups)} Gruppen")
        for i, group in enumerate(groups):
            if len(group) > 1:
                print(f"  Gruppe {i+1}: {len(group)} überschneidende Objekte")
                perform_boolean_union_on_group(group)
            else:
                print(f"  Gruppe {i+1}: {group[0].name} (isoliert, keine Union nötig)")
        
        print("=== Verarbeitung abgeschlossen ===")
    else:
        print("\n=== Nur 1 Mesh - kein Union nötig ===")

    print("\n=== convert_selected_svg_objects(): DONE ===\n")
#convert_selected_svg_objects()
# ------------------------------------------------------------
# 2) Operator für Menü
# ------------------------------------------------------------

class IMPORT_OT_svg_to_seal(bpy.types.Operator):
    bl_idname = "import_mesh.svg_to_seal"
    bl_label = "Import SVG and Generate Seal"
    bl_options = {'REGISTER', 'UNDO'}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    extrude_amount: bpy.props.FloatProperty(name="Extrude", default=0.001)

    def validate_svg(self, path):
        tree = ET.parse(path)
        root = tree.getroot()

        forbidden = {
            "image": "Rasterbild gefunden",
            "text": "Text gefunden (nicht in Pfad umgewandelt)",
            "clipPath": "ClipPath gefunden",
            "mask": "Mask gefunden",
            "pattern": "Pattern gefunden",
            "use": "use-Referenz gefunden",
            "symbol": "Symbol gefunden"
        }

        warnings = []

        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag in forbidden:
                warnings.append(f"{forbidden[tag]}: <{tag}>")

        return warnings

    def execute(self, context):
        print("\n=== SVG Import Operator gestartet ===")

        warnings = self.validate_svg(self.filepath)
        if warnings:
            print("WARNUNG: SVG enthält problematische Elemente:")
            for w in warnings:
                print(" -", w)
                self.report({'WARNING'}, w)
            print("=== ABORT ===\n")
            return {'CANCELLED'}

        # Vorherige Objekte merken
        before = set(bpy.data.objects)

        print(f"Importiere SVG: {self.filepath}")
        bpy.ops.import_curve.svg(filepath=self.filepath)

        # Neue Objekte bestimmen
        after = set(bpy.data.objects)
        new_objects = list(after - before)

        if not new_objects:
            print("FEHLER: Keine Objekte importiert")
            self.report({'ERROR'}, "Keine Objekte importiert")
            print("=== ABORT ===\n")
            return {'CANCELLED'}

        print(f"{len(new_objects)} neue Objekte gefunden")

        # Auswahl setzen
        for obj in new_objects:
            obj.select_set(True)

        # Globale Funktion aufrufen
        convert_selected_svg_objects(extrude=self.extrude_amount)

        print("=== SVG Import Operator fertig ===\n")
        return {'FINISHED'}

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


# ------------------------------------------------------------
# 3) Registrierung
# ------------------------------------------------------------

def menu_func_import(self, context):
    self.layout.operator(IMPORT_OT_svg_to_seal.bl_idname, text="SVG to Seal (.svg)")

def register():
    bpy.utils.register_class(IMPORT_OT_svg_to_seal)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)

    # Globale Funktion im Modul registrieren
    import sys
    sys.modules[__name__].convert_selected_svg_objects = convert_selected_svg_objects

    print("SVG Seal Generator Add-on geladen")

def unregister():
    bpy.utils.unregister_class(IMPORT_OT_svg_to_seal)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    print("SVG Seal Generator Add-on entladen")

if __name__ == "__main__":
    register()