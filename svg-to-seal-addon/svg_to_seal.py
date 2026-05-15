bl_info = {
    "name": "SVG to Seal Generator (with Validation)",
    "author": "Moritz + Copilot",
    "version": (1, 3),
    "blender": (5, 0, 0),
    "location": "File > Import > SVG to Seal",
    "description": "Validates SVG, imports, extrudes, converts to mesh, cleans up",
    "category": "Import-Export",
}
import bpy
import xml.etree.ElementTree as ET

# ------------------------------------------------------------
# 1) Globale Funktion: Kann direkt in der Konsole aufgerufen werden
# ------------------------------------------------------------

def convert_selected_svg_objects(extrude=0.001):
    print("=== SVG Seal Converter: START ===")

    selected = [obj for obj in bpy.context.selected_objects if obj.type in {"CURVE", "MESH"}]

    if not selected:
        print("Keine passenden Objekte ausgewählt.")
        return

    for obj in selected:
        print(f"Verarbeite Objekt: {obj.name} ({obj.type})")

        # Falls Curve → extrudieren und in Mesh umwandeln
        if obj.type == "CURVE":
            print(" - Curve erkannt → extrudiere und wandle um")
            curve = obj.data
            curve.fill_mode = 'BOTH'
            curve.extrude = extrude

            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
            bpy.ops.object.convert(target='MESH')

        # Cleanup für Mesh
        if obj.type == "MESH":
            print(" - Mesh Cleanup")
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)

            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.remove_doubles()
            bpy.ops.mesh.dissolve_limited()
            bpy.ops.object.mode_set(mode='OBJECT')

    print("=== SVG Seal Converter: DONE ===")


# ------------------------------------------------------------
# 2) Operator für Menü: nutzt dieselbe Funktion
# ------------------------------------------------------------

class IMPORT_OT_svg_to_seal(bpy.types.Operator):
    bl_idname = "import_mesh.svg_to_seal"
    bl_label = "Import SVG and Generate Seal"
    bl_options = {'REGISTER', 'UNDO'}

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    extrude_amount: bpy.props.FloatProperty(name="Extrude", default=0.001)

    # SVG Validierung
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
        print("=== SVG Import Operator gestartet ===")

        # SVG prüfen
        warnings = self.validate_svg(self.filepath)
        if warnings:
            print("WARNUNG: SVG enthält problematische Elemente:")
            for w in warnings:
                print(" -", w)
                self.report({'WARNING'}, w)
            return {'CANCELLED'}

        # Vorherige Objekte merken
        before = set(bpy.data.objects)

        print("Importiere SVG:", self.filepath)
        bpy.ops.import_curve.svg(filepath=self.filepath)

        # Neue Objekte bestimmen
        after = set(bpy.data.objects)
        new_objects = list(after - before)

        if not new_objects:
            print("FEHLER: Keine Objekte importiert")
            self.report({'ERROR'}, "Keine Objekte importiert")
            return {'CANCELLED'}

        print(f"{len(new_objects)} neue Objekte gefunden")

        # Auswahl setzen
        for obj in new_objects:
            obj.select_set(True)

        # Globale Funktion aufrufen
        convert_selected_svg_objects(extrude=self.extrude_amount)

        print("=== SVG Import Operator fertig ===")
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
    print("SVG Seal Generator Add-on geladen")

def unregister():
    bpy.utils.unregister_class(IMPORT_OT_svg_to_seal)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    print("SVG Seal Generator Add-on entladen")

if __name__ == "__main__":
    register()