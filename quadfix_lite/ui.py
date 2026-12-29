# SPDX-License-Identifier: GPL-3.0-or-later
import os
import textwrap
import tomllib
from bpy.types import Panel
from . import feedback, upsell

FULL_URL = "https://mendbox.gumroad.com/l/quadfix"
CLEANQUAD_URL = "https://superhivemarket.com/products/cleanquad"
FULL_TEXT = "Full version fills holes with a clean quad grid (no triangle fans) and bridges two edge loops with quads."


def _version():
    try:
        with open(os.path.join(os.path.dirname(__file__), "blender_manifest.toml"), "rb") as f:
            return tomllib.load(f).get("version", "?")
    except Exception:
        return "?"


VERSION = _version()


def wrapped(layout, context, text, icon):
    """A label cuts long text with "..."; this breaks it into lines that fit the sidebar."""
    chars = max(16, int((context.region.width - 70) / (7.5 * context.preferences.system.ui_scale)))
    for n, line in enumerate(textwrap.wrap(text, chars, break_on_hyphens=False)):
        layout.label(text=line, icon=icon if n == 0 else "BLANK1")


def draw_cleanquad(layout, context):
    """The one-click Boolean cleanup is its own paid add-on: a link, nothing pops up by itself."""
    box = layout.box()
    box.label(text="Boolean Cleanup", icon="MOD_BOOLEAN")
    wrapped(box, context, "One click after a Boolean: CleanQuad, a separate paid add-on.", "INFO")
    box.operator("wm.url_open", text="Get CleanQuad", icon="URL").url = CLEANQUAD_URL


class QUADFIXLITE_PT_panel(Panel):
    bl_label = "QuadFix Lite"
    bl_idname = "QUADFIXLITE_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "QuadFix Lite"
    bl_context = "mesh_edit"

    @feedback.below
    def draw(self, context):
        p = context.scene.quadfix_lite
        col = self.layout.column(align=True)
        col.prop(p, "only_selected")
        col.separator()
        col.operator("quadfix_lite.select_bad", icon="RESTRICT_SELECT_OFF")
        col.separator()
        box = col.box()
        box.label(text="Quads", icon="MOD_TRIANGULATE")
        box.operator("quadfix_lite.ngons_to_quads", icon="MESH_PLANE")
        box.prop(p, "angle_face")
        box.prop(p, "angle_shape")
        box.prop(p, "keep_planar")
        box.prop(p, "aggressive")
        box.prop(p, "keep_marks")
        box.prop(p, "keep_uvs")
        if p.report:
            col.separator()
            wrapped(col, context, p.report, "INFO")
        draw_cleanquad(self.layout, context)
        upsell.draw_locked(self.layout, "Holes", "MESH_GRID", ("Fill Holes with Quads",))
        upsell.draw_locked(self.layout, "Bridge", "EDGESEL", ("Bridge to Quads",))
        box = self.layout.box()
        wrapped(box, context, FULL_TEXT, "INFO")
        upsell.draw_full(box)
        self.layout.label(text=f"QuadFix Lite v{VERSION}")


classes = (QUADFIXLITE_PT_panel,)
