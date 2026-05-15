#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import math
import argparse
from collections import defaultdict

# ------------------------------
# OBJ parsing (merged mesh)
# ------------------------------

def load_obj(filepath):
    vertices = []
    faces = []
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("v "):
                parts = line.split()
                if len(parts) >= 4:
                    x, y, z = map(float, parts[1:4])
                    vertices.append([x, y, z])
            elif line.startswith("f "):
                parts = line.split()[1:]
                vidx = []
                for p in parts:
                    s0 = p.split("/")[0]
                    if not s0:
                        continue
                    idx = int(s0)
                    if idx < 0:
                        idx = len(vertices) + idx
                    else:
                        idx = idx - 1
                    vidx.append(idx)
                if len(vidx) >= 3:
                    faces.append(vidx)
            # ignore vn, vt, mtllib, usemtl, o, g, s
    return vertices, faces

# ------------------------------
# Linear algebra helpers
# ------------------------------

def vsub(a,b): return [a[0]-b[0], a[1]-b[1], a[2]-b[2]]
def vdot(a,b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def vcross(a,b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def vlen(a): return math.sqrt(vdot(a,a))
def vnorm(a):
    l=vlen(a)
    return [0.0,0.0,0.0] if l==0 else [a[0]/l,a[1]/l,a[2]/l]

def face_normal(v0,v1,v2):
    return vnorm(vcross(vsub(v1,v0), vsub(v2,v0)))

def mesh_centroid(verts):
    if not verts: return [0.0,0.0,0.0]
    sx=sy=sz=0.0
    for x,y,z in verts:
        sx+=x; sy+=y; sz+=z
    n=float(len(verts))
    return [sx/n, sy/n, sz/n]

# ------------------------------
# Axis remap and placement
# ------------------------------

def remap_obj_to_ra(vertices):

    # OBJ (x,y,z) -> RA (X=Breite, Y=Tiefe, Z=Höhe)
    # Hier KEIN Achsentausch, nur 1:1 übernehmen
    # Falls nötig, kannst du auch eine Rotation einbauen
    # Beispiel: (x,y,z) -> (x,z,y) war falsch für RA
    # Richtig:
    return  # nichts tun

    # OBJ (x,y,z) -> WRL/RA (X=width, Y=depth, Z=height): (x,z,y)
    for v in vertices:
        x,y,z = v
        v[0], v[1], v[2] = x, z, y

def place_origin_lbb(vertices):
    if not vertices:
        return [0,0,0],[0,0,0]
    minx = min(v[0] for v in vertices)
    miny = min(v[1] for v in vertices)
    minz = min(v[2] for v in vertices)
    for v in vertices:
        v[0]-=minx; v[1]-=miny; v[2]-=minz
    maxx = max(v[0] for v in vertices)
    maxy = max(v[1] for v in vertices)
    maxz = max(v[2] for v in vertices)
    return [minx,miny,minz], [maxx,maxy,maxz]

# ------------------------------
# Triangulation
# ------------------------------

def triangulate(faces):
    tris=[]
    for face in faces:
        if len(face)==3:
            tris.append(tuple(face))
        else:
            v0 = face[0]
            for i in range(1,len(face)-1):
                tris.append((v0, face[i], face[i+1]))
    return tris

# ------------------------------
# Normals fix and conflict detection
# ------------------------------

def correct_normals_outward(vertices, tris):
    center = mesh_centroid(vertices)
    new_tris=[]
    normals=[]
    flips=0
    for t in tris:
        v0=vertices[t[0]]; v1=vertices[t[1]]; v2=vertices[t[2]]
        n = face_normal(v0,v1,v2)
        c = [(v0[0]+v1[0]+v2[0])/3.0, (v0[1]+v1[1]+v2[1])/3.0, (v0[2]+v1[2]+v2[2])/3.0]
        to_out = vsub(c, center)
        if vdot(n, to_out) < 0:
            new_tris.append((t[0], t[2], t[1]))  # flip
            normals.append([-n[0], -n[1], -n[2]])
            flips+=1
        else:
            new_tris.append(t)
            normals.append(n)
    return new_tris, flips, normals

def adjacency(tris):
    edge_map = defaultdict(list)
    for i,(a,b,c) in enumerate(tris):
        for e in ((a,b),(b,c),(c,a)):
            key = tuple(sorted(e))
            edge_map[key].append(i)
    return edge_map

def detect_conflicts(tris, normals, angle_threshold_deg=170.0):
    cos_thresh = math.cos(math.radians(angle_threshold_deg))
    conf=set()
    for faces in adjacency(tris).values():
        if len(faces)==2:
            f1,f2 = faces
            n1=normals[f1]; n2=normals[f2]
            dot = max(-1.0, min(1.0, vdot(n1,n2)))
            if dot < cos_thresh:
                conf.add(tuple(sorted((f1,f2))))
    return sorted(conf)

# ------------------------------
# 2D convex hulls for cuts
# ------------------------------

def convex_hull_2d(points):
    if len(points)<=1: return list(range(len(points)))
    pts = sorted(enumerate(points), key=lambda p:(p[1][0],p[1][1]))
    def cross(o,a,b): return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    lower=[]
    for idx,p in pts:
        while len(lower)>=2 and cross(points[lower[-2]], points[lower[-1]], p) <= 0:
            lower.pop()
        lower.append(idx)
    upper=[]
    for idx,p in reversed(pts):
        while len(upper)>=2 and cross(points[upper[-2]], points[upper[-1]], p) <= 0:
            upper.pop()
        upper.append(idx)
    hull = lower[:-1] + upper[:-1]
    seen=set(); ordered=[]
    for i in hull:
        if i not in seen:
            ordered.append(i); seen.add(i)
    return ordered

def make_cuts(vertices):
    pts_xy=[(v[0],v[1]) for v in vertices]
    pts_xz=[(v[0],v[2]) for v in vertices]
    pts_yz=[(v[1],v[2]) for v in vertices]
    return {
        'XY': convex_hull_2d(pts_xy),
        'XZ': convex_hull_2d(pts_xz),
        'YZ': convex_hull_2d(pts_yz),
    }

# ------------------------------
# WRL writer (with Viewpoint and instance)
# ------------------------------

def write_list(f, items, per_line=1):
    for i, val in enumerate(items):
        end = ",\n" if i < len(items)-1 else "\n"
        if per_line==1:
            f.write(f"              {val}{end}")
        else:
            # items is a tuple/list of scalars per element
            f.write("              " + " ".join(val) + end)

def write_wrl(filepath, vertices, tris, crease_angle, proto_name,
              default_diffuse=(0.6,0.6,0.6), include_default_appearance=True,
              cuts=None, instantiate_proto=True, add_viewpoint=True):
    # Szenegröße für Viewpoint
    maxx=max(v[0] for v in vertices); maxy=max(v[1] for v in vertices); maxz=max(v[2] for v in vertices)
    cx, cy, cz = maxx/2.0, maxy/2.0, maxz/2.0

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("#VRML V2.0 utf8\n\n")

        # Optionaler globaler Viewpoint + WorldInfo, damit Viewer was sieht
        f.write("WorldInfo { title \"ToskanaGarderobe\" }\n")
        if add_viewpoint:
            # Positioniere die Kamera vor dem Objekt und blicke zum Zentrum
            # Einfach: setze Viewpoint etwas vor Y und leicht über Z
            vpX, vpY, vpZ = cx, -max(maxx, maxy, maxz)*2.0, cz
            # Orientierung: nach +Y blicken => Standardblick ist -Z; wir müssen drehen.
            # Vereinfachung: viele Viewer richten Viewpoint automatisch – wir setzen nur Position.
            f.write(f"Viewpoint {{ position {vpX:.3f} {vpY:.3f} {vpZ:.3f} description \"Auto\" }}\n\n")

        # PROTO Header
        if include_default_appearance:
            r,g,b = default_diffuse
            f.write(f"PROTO {proto_name} [\n")
            f.write("  field SFNode appearance Appearance {\n")
            f.write("    material Material {\n")
            f.write(f"      diffuseColor {r:.3f} {g:.3f} {b:.3f}\n")
            f.write("      specularColor 0.401 0.401 0.401\n")
            f.write("      shininess 0.5\n")
            f.write("      ambientIntensity 0.0\n")
            f.write("      transparency 0.0\n")
            f.write("    }\n")
            f.write("  }\n")
            f.write("] {\n")
        else:
            f.write(f"PROTO {proto_name} [ field SFNode appearance NULL ] {{\n")

        f.write("  Group {\n")
        f.write("    children [\n")

        # Hauptmesh
        f.write("      Shape {\n")
        f.write("        appearance IS appearance\n")
        f.write("        geometry IndexedFaceSet {\n")
        f.write("          solid FALSE\n")
        f.write(f"          creaseAngle {crease_angle:.6f}\n")
        f.write("          coord Coordinate {\n")
        f.write("            point [\n")
        for i, v in enumerate(vertices):
            end = ",\n" if i < len(vertices)-1 else "\n"
            f.write(f"              {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}{end}")
        f.write("            ]\n")
        f.write("          }\n")
        f.write("          coordIndex [\n")
        for i, (a,b,c) in enumerate(tris):
            end = ",\n" if i < len(tris)-1 else "\n"
            f.write(f"            {a} {b} {c} -1{end}")
        f.write("          ]\n")
        f.write("        }\n")
        f.write("      }\n")

        # 2D-Schnittlinien
        if cuts:
            def write_cut(idxs, color):
                if not idxs or len(idxs) < 3:
                    return
                f.write("      Shape {\n")
                f.write("        appearance Appearance {\n")
                f.write("          material Material {\n")
                f.write(f"            emissiveColor {color[0]:.3f} {color[1]:.3f} {color[2]:.3f}\n")
                f.write("          }\n")
                f.write("        }\n")
                f.write("        geometry IndexedLineSet {\n")
                f.write("          coord Coordinate {\n")
                f.write("            point [\n")
                for i, v in enumerate(vertices):
                    end = ",\n" if i < len(vertices)-1 else "\n"
                    f.write(f"              {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}{end}")
                f.write("            ]\n")
                f.write("          }\n")
                f.write("          coordIndex [\n")
                loop = idxs + [idxs[0]]
                for i in range(len(loop)-1):
                    end = ",\n" if i < len(loop)-2 else "\n"
                    f.write(f"            {loop[i]} {loop[i+1]} -1{end}")
                f.write("          ]\n")
                f.write("        }\n")
                f.write("      }\n")

            write_cut(cuts.get('XY'), (0.0, 1.0, 0.0))
            write_cut(cuts.get('XZ'), (0.0, 0.5, 1.0))
            write_cut(cuts.get('YZ'), (1.0, 0.2, 0.2))

        f.write("    ]\n")
        f.write("  }\n")
        f.write("}\n\n")  # end PROTO

        # PROTO-Instanz (wichtig für Viewer)
        if instantiate_proto:
            f.write(f"{proto_name} {{\n")
            if not include_default_appearance:
                f.write("  appearance Appearance { material Material { diffuseColor 0.7 0.7 0.7 } }\n")
            f.write("}\n")

# ------------------------------
# Pipeline
# ------------------------------

def process_obj_to_wrl(obj_file,
                       proto_name=None,
                       crease_angle=1.57,
                       include_default_appearance=True,
                       out_path=None,
                       instantiate_proto=True,
                       add_viewpoint=True):
    if proto_name is None:
        proto_name = os.path.splitext(os.path.basename(obj_file))[0]
    if out_path is None:
        out_path = os.path.splitext(obj_file)[0] + ".wrl"

    verts, faces = load_obj(obj_file)
    if not verts or not faces:
        raise RuntimeError("OBJ enthält keine verwertbaren Vertices/Faces.")

    # Achsen-Remap
    remap_obj_to_ra(verts)

    # Größe vor Platzierung
    minx=min(v[0] for v in verts); maxx=max(v[0] for v in verts)
    miny=min(v[1] for v in verts); maxy=max(v[1] for v in verts)
    minz=min(v[2] for v in verts); maxz=max(v[2] for v in verts)
    size_before=(maxx-minx, maxy-miny, maxz-minz)

    # Ursprung setzen
    origin_shift, size_after = place_origin_lbb(verts)

    # Triangulieren
    tris = triangulate(faces)

    # Normalen korrigieren
    tris_fix, flips, normals = correct_normals_outward(verts, tris)

    # Konflikte
    conflicts = detect_conflicts(tris_fix, normals, angle_threshold_deg=170.0)

    # Cuts
    cuts = make_cuts(verts)

    # WRL schreiben
    write_wrl(out_path, verts, tris_fix, crease_angle, proto_name,
              include_default_appearance=include_default_appearance,
              cuts=cuts, instantiate_proto=instantiate_proto, add_viewpoint=add_viewpoint)

    # Report
    print(f"Objektname: {proto_name}")
    print(f"Größe vor Platzierung (X,Y,Z): {size_before[0]:.3f} x {size_before[1]:.3f} x {size_before[2]:.3f} m")
    print(f"Größe im Raum (X,Y,Z):       {size_after[0]:.3f} x {size_after[1]:.3f} x {size_after[2]:.3f} m  [1 Einheit = 1 m in RA]")
    print(f"Anzahl Punkte (Vertices):    {len(verts)}")
    print(f"Anzahl Dreiecke:             {len(tris_fix)}")
    print(f"Verschiebung des Ursprungs:  Δ({origin_shift[0]:.3f}, {origin_shift[1]:.3f}, {origin_shift[2]:.3f})")
    print(f"Geflippte Dreiecke:          {flips}")
    if conflicts:
        print(f"Normalen-Konflikte: {len(conflicts)} Paare (z.B.): {conflicts[:5]}")
    else:
        print("Keine signifikanten Normalen-Konflikte erkannt (>170°).")
    print(f"Exportiert nach: {out_path}")
    print("Hinweis: Datei enthält Viewpoint und PROTO-Instanz für Viewer; für Room Arranger stört das nicht.")

# ------------------------------
# CLI
# ------------------------------

def main():
    ap = argparse.ArgumentParser(description="OBJ → WRL (VRML97) für Room Arranger (Merge, PROTO, Normals, 2D-Cuts, Viewpoint, Instanz).")
    ap.add_argument("obj", help="Pfad zur OBJ-Datei (z.B. ToskanaGarderobe.obj.txt)")
    ap.add_argument("--proto", default=None, help="PROTO-Name (Default: Dateiname)")
    ap.add_argument("--crease", type=float, default=1.57, help="creaseAngle in Radiant (Default 1.57 ≈ 90°)")
    ap.add_argument("--no-default-appearance", action="store_true", help="Appearance im PROTO auf NULL lassen")
    ap.add_argument("--no-instance", action="store_true", help="Keine PROTO-Instanz am Ende schreiben")
    ap.add_argument("--no-viewpoint", action="store_true", help="Keinen Viewpoint schreiben")
    ap.add_argument("--out", default=None, help="Ausgabedatei .wrl")
    args = ap.parse_args()

    process_obj_to_wrl(
        args.obj,
        proto_name=args.proto,
        crease_angle=args.crease,
        include_default_appearance=not args.no_default_appearance,
        out_path=args.out,
        instantiate_proto=not args.no_instance,
        add_viewpoint=not args.no_viewpoint
    )

if __name__ == "__main__":
    main()
