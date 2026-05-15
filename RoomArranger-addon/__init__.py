from .wrlExporter import register, unregister

bl_info = {
    "name": "WRL Generator",
    "author": "Moritz + Copilot",
    "version": (1, 0),
    "blender": (5, 1, 0),
    "location": "File > Export > Roomarranger WRL",
    "description": "WRL das im Roomarranger als Objekt verwendet werden kann",
    "category": "Import-Export",
}

def register():
    from .wrlExporter import register as reg
    reg()

def unregister():
    from .wrlExporter import unregister as unreg
    unreg()