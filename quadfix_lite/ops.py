# QuadFix Lite - N-gons to quads and mesh cleanup for Blender.
# Copyright (C) 2026 Mendbox Studio
# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
import bmesh
from math import radians
from bpy.props import FloatProperty, BoolProperty, PointerProperty
from bpy.types import Operator, PropertyGroup


# ---------------------------------------------------------------- helpers

def _bm_from_edit(obj):
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    return bm


def _update(obj, bm):
    bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)


def _stats(bm):
    tris = sum(1 for f in bm.faces if len(f.verts) == 3)
    quads = sum(1 for f in bm.faces if len(f.verts) == 4)
    ngons = len(bm.faces) - tris - quads
    return tris, quads, ngons


def _edit_objects(context):
    """Every mesh object in Edit Mode (one per mesh datablock), the active one first."""
    act = context.edit_object
    objs = [o for o in getattr(context, "objects_in_mode_unique_data", []) if o.type == "MESH"]
    if act is not None and act.type == "MESH":
        objs = [act] + [o for o in objs if o.data != act.data]
    return objs


def _others_note(context, what):
    """Text for the report of a tool that works on the active object only, when more objects are in Edit Mode."""
    n = len(_edit_objects(context)) - 1
    if n < 1:
        return ""
    return f" ({n} more object{'s' if n != 1 else ''} in Edit Mode not {what}: this tool works on the active object)"


def _to_quads_keep_selection(bm, faces, angle_face, angle_shape, aggressive,
                             keep_edges=False, keep_mats=False, keep_uvs=False):
    """Triangulate and join `faces`. In Face and Edge select mode the faces made here come back unselected, so the
    selection would shrink with every run: what replaces selected faces is selected again. Selected and
    unselected faces (Only Selected off) are converted apart, so nothing unselected ends up selected."""
    for chosen in (True, False):
        group = [f for f in faces if f.is_valid and f.select == chosen]
        if not group:
            continue
        tri = bmesh.ops.triangulate(bm, faces=group, quad_method="BEAUTY", ngon_method="BEAUTY")
        made = _tris_to_quads(bm, tri["faces"], angle_face, angle_shape, aggressive,
                              keep_edges, keep_mats, keep_uvs)
        if chosen:
            for f in list(tri["faces"]) + list(made):
                if f.is_valid:
                    f.select = True


def _is_planar(f, tol):
    """True if all verts lie within tol*face_size of the face plane."""
    if len(f.verts) <= 4:
        return True
    n = f.normal
    if n.length == 0:
        return False
    c = f.calc_center_median()
    size = max((v.co - c).length for v in f.verts) or 1.0
    return all(abs((v.co - c).dot(n)) <= tol * size for v in f.verts)


def _tris_to_quads(bm, faces, angle_face, angle_shape, aggressive=False,
                   keep_edges=False, keep_mats=False, keep_uvs=False):
    """Join triangle pairs. keep_* = never join across a seam or sharp edge / a material border / a UV island
    border (off for faces the add-on has just made itself, a hole patch has no marks inside)."""
    if aggressive:
        angle_face = angle_shape = radians(180)
    res = bmesh.ops.join_triangles(
        bm, faces=[f for f in faces if len(f.verts) == 3],
        angle_face_threshold=angle_face, angle_shape_threshold=angle_shape,
        cmp_seam=keep_edges, cmp_sharp=keep_edges, cmp_uvs=keep_uvs, cmp_vcols=False, cmp_materials=keep_mats)
    return res.get("faces", [])


# ---------------------------------------------------------------- properties

class QuadFixLiteProps(PropertyGroup):
    angle_face: FloatProperty(name="Face Angle", default=radians(90), min=0, max=radians(180), subtype="ANGLE",
                              description="Max angle between triangle normals to join into a quad")
    angle_shape: FloatProperty(name="Shape Angle", default=radians(90), min=0, max=radians(180), subtype="ANGLE",
                               description="Max deviation from a rectangle to accept a quad")
    only_selected: BoolProperty(name="Only Selected", default=True,
                                description="Work on the selected faces only; off = the whole visible mesh. Faces that "
                                            "are not selected never change")
    keep_planar: BoolProperty(name="Keep Planar N-gons", default=True,
                              description="Leave flat n-gons untouched (clean on flat surfaces); only convert curved n-gons and triangles")
    aggressive: BoolProperty(name="Aggressive Quads", default=False,
                             description="Join any two triangles into a quad regardless of angle (fewest triangles, less regular shapes)")
    keep_marks: BoolProperty(name="Keep Seams, Sharp & Materials", default=True,
                             description="Do not join two triangles across a seam, a sharp edge or a material border")
    keep_uvs: BoolProperty(name="Keep UV Islands", default=False,
                           description="Do not join across a UV island border. May leave more triangles")
    report: bpy.props.StringProperty(name="Report", default="")


def register_props():
    bpy.types.Scene.quadfix_lite = PointerProperty(type=QuadFixLiteProps)


def unregister_props():
    del bpy.types.Scene.quadfix_lite


# ---------------------------------------------------------------- operators

class QUADFIXLITE_OT_ngons_to_quads(Operator):
    """Convert selected n-gons and triangles into quads"""
    bl_idname = "quadfix_lite.ngons_to_quads"
    bl_label = "N-gons to Quads"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH" and context.edit_object

    def execute(self, context):
        p = context.scene.quadfix_lite
        obj = context.edit_object
        bm = _bm_from_edit(obj)
        bm.normal_update()
        # hidden faces are never worked on (Only Selected off = the whole visible mesh)
        wanted = lambda f: ((f.select or not p.only_selected) and not f.hide and len(f.verts) != 4
                            and not (p.keep_planar and len(f.verts) > 4 and _is_planar(f, 0.01)))
        faces = [f for f in bm.faces if wanted(f)]
        note = _others_note(context, "converted")
        if not faces:
            p.report = "Nothing to convert (all quads or flat n-gons)" + note
            self.report({"WARNING" if note else "INFO"}, p.report)
            return {"CANCELLED"}
        before = _stats(bm)
        if faces:
            _to_quads_keep_selection(bm, faces, p.angle_face, p.angle_shape, p.aggressive,
                                     keep_edges=p.keep_marks, keep_mats=p.keep_marks, keep_uvs=p.keep_uvs)
        _update(obj, bm)
        after = _stats(bm)
        p.report = f"n-gons {before[2]}→{after[2]}, tris {before[0]}→{after[0]}, quads {before[1]}→{after[1]}" + note
        self.report({"WARNING" if note else "INFO"}, p.report)
        return {"FINISHED"}


class QUADFIXLITE_OT_select_bad(Operator):
    """Select all non-quad faces and boundary (hole) edges"""
    bl_idname = "quadfix_lite.select_bad"
    bl_label = "Select Non-Quads & Holes"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH" and context.edit_object

    def execute(self, context):
        nbad = nholes = 0
        bms = []
        for obj in _edit_objects(context):
            bm = _bm_from_edit(obj)
            bms.append((obj, bm))
            for g in (bm.verts, bm.edges, bm.faces):
                for x in g:
                    x.select = False
            for f in bm.faces:                    # hidden geometry is not selected and not counted
                if len(f.verts) != 4 and not f.hide:
                    f.select = True
                    nbad += 1
            for e in bm.edges:
                if e.is_boundary and not e.hide:
                    e.select = True
                    nholes += 1
        note = ""
        mode = tuple(context.tool_settings.mesh_select_mode)
        if nholes and not (mode[0] or mode[1]):
            # Face select mode alone can not hold selected edges (they would be dropped): show them
            context.tool_settings.mesh_select_mode = (False, True, True)
            note = " (Edge select mode switched on to show the hole edges)"
        for obj, bm in bms:
            if note:
                bm.select_mode = {"EDGE", "FACE"}
            bm.select_flush_mode()
            _update(obj, bm)
        context.scene.quadfix_lite.report = f"{nbad} non-quad faces, {nholes} boundary edges" + note
        self.report({"INFO"}, context.scene.quadfix_lite.report)
        return {"FINISHED"}


classes = (QuadFixLiteProps, QUADFIXLITE_OT_ngons_to_quads, QUADFIXLITE_OT_select_bad)
