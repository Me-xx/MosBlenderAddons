from .svg_to_seal import register, unregister

bl_info = {
    "name": "SVG Seal Generator",
    "author": "Moritz + Copilot",
    "version": (1, 1),
    "blender": (5, 1, 0),
    "location": "File > Import > SVG to Seal",
    "description": "Validates SVG, imports, extrudes, cleans mesh",
    "category": "Import-Export",
}

def register():
    from .svg_to_seal import register as reg
    reg()

def unregister():
    from .svg_to_seal import unregister as unreg
    unreg()