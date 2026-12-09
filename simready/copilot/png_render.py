"""Static colored-face PNG renderer for the Copilot UI (Day-11 option C).

Tessellates a STEP file via OCC + BRepMesh_IncrementalMesh, then renders each
triangle as a PIL polygon using painter's-algorithm depth sorting and a fixed
isometric projection. Each face is colored by its combined-per-face score
(green/amber/red).

PIL was chosen over matplotlib because the sr conda env's matplotlib build
crashes on import-then-save under the same DLL space as pythonocc 7.9 on
Windows. PIL is already in the env, has no clash, and the painter's-algorithm
draw is adequate for a static "face-score" thumbnail.

No interactive 3D — just a static PNG embedded in the chat tool result.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from simready.healer import heal_shape
from simready.occ_compat import (
    OCC_AVAILABLE as _OCC_OK,
    BRep_Tool,
    BRepMesh_IncrementalMesh,
    Bnd_Box,
    TopLoc_Location,
    brepbndlib,
)
from simready.occ_utils import iter_faces
from simready.validator import validate_file_load

logger = logging.getLogger(__name__)

# A flagged face whose drawn area is below this share of the image gets a
# ring marker, so a small hole or fillet does not vanish in the thumbnail.
_MARKER_MAX_AREA_SHARE = 0.002
_MARKER_MIN_RADIUS_SHARE = 0.03
_MARKER_EDGE = (17, 24, 39)  # #111827
_MARKER_MAX_SPAN_SHARE = 0.15


# Match simready/ui/viz.py face_score_color thresholds so PNG matches future overlay UI.
_RED = (0.937, 0.267, 0.267, 1.0)     # #ef4444
_AMBER = (0.961, 0.620, 0.043, 1.0)   # #f59e0b
_GREEN = (0.133, 0.773, 0.369, 1.0)   # #22c55e


def color_for_score(score: float) -> tuple[float, float, float, float]:
    if score >= 0.75:
        return _RED
    if score >= 0.4:
        return _AMBER
    return _GREEN


def color_for_face(combined: float, rule: float) -> tuple[float, float, float, float]:
    """Colour one face from its fused score, never green when a rule check flagged it.

    The fused score blends rule and ML scores, so a face flagged by a Minor
    check (rule score ~0.33) next to a low ML score lands under the 0.4 amber
    cut and would read as clean. The UI caption says "green=clean", so any
    face with a rule score above zero is drawn at least amber.
    """
    color = color_for_score(combined)
    if rule > 0.0 and color == _GREEN:
        return _AMBER
    return color


def _lookup(scores: dict[Any, float], face_index: int) -> float:
    return float(scores.get(face_index, scores.get(str(face_index), 0.0)))


def _face_colour(
    face_index: int,
    per_face_scores: dict[Any, float],
    rule_face_scores: dict[Any, float],
) -> tuple[float, float, float, float]:
    return color_for_face(_lookup(per_face_scores, face_index), _lookup(rule_face_scores, face_index))


def _read_step(path: str, *, heal: bool = True) -> Any | None:
    """Load and heal ``path`` exactly as ``simready.pipeline`` does.

    The report's face indices come from the healed shape (the pipeline always
    runs ``heal_shape``), and ShapeFix can split or reorder faces, so the
    render must index the same shape. ``heal=False`` returns the shape as read,
    for callers that report the source file's own topology.
    """
    if not _OCC_OK:
        return None
    loaded = validate_file_load(path)
    if not loaded.is_valid or loaded.shape is None:
        return None
    return heal_shape(loaded.shape).healed_shape if heal else loaded.shape


def _bbox_diagonal(shape: Any) -> float:
    bbox = Bnd_Box()
    brepbndlib.Add(shape, bbox)
    # CornerMin/CornerMax: OCP cannot marshal Bnd_Box.Get().
    lo, hi = bbox.CornerMin(), bbox.CornerMax()
    return ((hi.X() - lo.X()) ** 2 + (hi.Y() - lo.Y()) ** 2 + (hi.Z() - lo.Z()) ** 2) ** 0.5


def _extract_triangles(
    shape: Any,
    per_face_scores: dict[Any, float],
    rule_face_scores: dict[Any, float] | None = None,
) -> tuple[
    list[list[tuple[float, float, float]]],
    list[tuple[float, float, float, float]],
    list[int],
]:
    """Return (tris, colors, face_ids) lists in parallel order."""
    diag = _bbox_diagonal(shape) or 1.0
    deflection = max(diag * 0.005, 0.05)
    BRepMesh_IncrementalMesh(shape, deflection, False, 0.5, True)

    tris: list[list[tuple[float, float, float]]] = []
    colors: list[tuple[float, float, float, float]] = []
    face_ids: list[int] = []

    for face_index, face in iter_faces(shape):
        loc = TopLoc_Location()
        try:
            tri = BRep_Tool.Triangulation(face, loc)
        except Exception:
            continue
        if tri is None:
            continue
        trsf = loc.Transformation()
        n_nodes = tri.NbNodes()
        if n_nodes < 3:
            continue
        nodes: list[tuple[float, float, float]] = []
        for j in range(1, n_nodes + 1):
            pnt = tri.Node(j).Transformed(trsf)
            nodes.append((pnt.X(), pnt.Y(), pnt.Z()))

        color = _face_colour(face_index, per_face_scores, rule_face_scores or {})

        for k in range(1, tri.NbTriangles() + 1):
            n1, n2, n3 = tri.Triangle(k).Get()
            tris.append([nodes[n1 - 1], nodes[n2 - 1], nodes[n3 - 1]])
            colors.append(color)
            face_ids.append(face_index)

    return tris, colors, face_ids


def _project_isometric(
    p: tuple[float, float, float],
    *,
    alpha: float = 0.5236,  # 30 deg, elevation
    beta: float = 0.5236,   # 30 deg, azimuth
) -> tuple[float, float, float]:
    """Project a 3D point to (screen_x, screen_y, depth) via fixed isometric view."""
    import math
    x, y, z = p
    cb, sb = math.cos(beta), math.sin(beta)
    ca, sa = math.cos(alpha), math.sin(alpha)
    # Yaw around Y, then pitch around X.
    x1 = x * cb - z * sb
    z1 = x * sb + z * cb
    y1 = y * ca + z1 * sa
    depth = -y * sa + z1 * ca
    return (x1, y1, depth)


def _save_png(
    tris: list[list[tuple[float, float, float]]],
    colors: list[tuple[float, float, float, float]],
    out_path: Path,
    *,
    width: int,
    height: int,
    face_ids: list[int] | None = None,
) -> Path | None:
    """PIL painter's-algorithm draw step. Unit-testable without OCC.

    Each triangle is projected via :func:`_project_isometric`, sorted by depth
    (far -> near), and filled with its RGB color. Output is a flat-shaded PNG
    on a white background. With ``face_ids`` (one per triangle), a non-green
    face whose visible part is smaller than ``_MARKER_MAX_AREA_SHARE`` of the
    image gets a ring around it (dark outside, its own colour inside).
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None

    if not tris:
        return None

    projected: list[list[tuple[float, float]]] = []
    depths: list[float] = []
    for tri in tris:
        pp = [_project_isometric(p) for p in tri]
        projected.append([(p[0], p[1]) for p in pp])
        depths.append(sum(p[2] for p in pp) / 3.0)

    flat_xs = [x for poly in projected for (x, _) in poly]
    flat_ys = [y for poly in projected for (_, y) in poly]
    minx, maxx = min(flat_xs), max(flat_xs)
    miny, maxy = min(flat_ys), max(flat_ys)
    sx = (maxx - minx) or 1.0
    sy = (maxy - miny) or 1.0
    margin = 0.06
    inner_w = width * (1.0 - 2 * margin)
    inner_h = height * (1.0 - 2 * margin)
    scale = min(inner_w / sx, inner_h / sy)
    off_x = (width - sx * scale) / 2.0
    off_y = (height - sy * scale) / 2.0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    # Face-id buffer drawn in the same order: pixel value = face id + 1, so
    # each face's *visible* area can be counted after the painter's pass.
    ids = Image.new("I", (width, height), 0) if face_ids is not None else None
    ids_draw = ImageDraw.Draw(ids) if ids is not None else None

    # Painter's algorithm: deepest first (background), nearest last (foreground).
    def _to_px(x: float, y: float) -> tuple[float, float]:
        # Flip Y so model +Y goes up in the image.
        return ((x - minx) * scale + off_x, height - ((y - miny) * scale + off_y))

    order = sorted(range(len(tris)), key=lambda i: depths[i])
    for i in order:
        poly_xy = [_to_px(x, y) for (x, y) in projected[i]]
        rgb = _rgb(colors[i])
        # No per-triangle outline — outlines would expose the BRepMesh
        # fan-triangulation pattern across planar faces (noisy). A
        # boundary-aware silhouette would need topology-level edge extraction;
        # deferred.
        draw.polygon(poly_xy, fill=rgb)
        if ids_draw is not None and face_ids is not None:
            ids_draw.polygon(poly_xy, fill=face_ids[i] + 1)

    if face_ids is not None:
        _draw_markers(draw, ids, colors, face_ids, width, height)

    img.save(out_path, format="PNG")
    return out_path


def _rgb(color: tuple[float, float, float, float]) -> tuple[int, int, int]:
    r, g, b = (int(max(0.0, min(1.0, c)) * 255) for c in color[:3])
    return (r, g, b)


def _draw_markers(
    draw: Any,
    ids: Any,
    colors: list[tuple[float, float, float, float]],
    face_ids: list[int],
    width: int,
    height: int,
) -> None:
    """Ring each non-green face whose visible area is small, so it stays visible.

    Visible area comes from the face-id buffer, so a hole wall mostly hidden
    behind its own face counts only the pixels that show, and the ring is
    centred on those pixels. Faces hidden from this view get no ring (a ring
    drawn through the solid would point at nothing), and neither do faces
    whose visible part spans more than ``_MARKER_MAX_SPAN_SHARE`` of the image.
    """
    color_of: dict[int, tuple[float, float, float, float]] = {}
    for color, face_id in zip(colors, face_ids):
        color_of.setdefault(face_id, color)

    max_area = width * height * _MARKER_MAX_AREA_SHARE
    min_radius = min(width, height) * _MARKER_MIN_RADIUS_SHARE
    flagged = {face_id + 1 for face_id, color in color_of.items() if color != _GREEN}
    if not flagged:
        return

    # Visible pixel count and bounding box per flagged face.
    seen: dict[int, list[float]] = {}  # id -> [count, xmin, ymin, xmax, ymax]
    # get_flattened_data replaces getdata (deprecated, removed in Pillow 14).
    pixels = ids.get_flattened_data() if hasattr(ids, "get_flattened_data") else ids.getdata()
    for offset, value in enumerate(pixels):
        if value in flagged:
            x, y = offset % width, offset // width
            box = seen.get(value)
            if box is None:
                seen[value] = [1, x, y, x, y]
            else:
                box[0] += 1
                box[1], box[2] = min(box[1], x), min(box[2], y)
                box[3], box[4] = max(box[3], x), max(box[4], y)

    max_span = min(width, height) * _MARKER_MAX_SPAN_SHARE
    for value in sorted(seen):
        count, x0, y0, x1, y1 = seen[value]
        if count >= max_area or max(x1 - x0, y1 - y0) > max_span:
            continue
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        radius = max(min_radius, (x1 - x0) / 2.0 + 4.0, (y1 - y0) / 2.0 + 4.0)
        ring = max(2, int(min_radius / 4))
        # Dark outer ring so the marker reads on a face of the same colour,
        # then the face colour just inside it.
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=_MARKER_EDGE, width=ring)
        inner = radius - ring
        draw.ellipse(
            (cx - inner, cy - inner, cx + inner, cy + inner),
            outline=_rgb(color_of[value - 1]),
            width=ring,
        )


def render_face_score_png(
    step_path: str,
    per_face_scores: dict[Any, float] | None,
    out_dir: Path,
    *,
    rule_face_scores: dict[Any, float] | None = None,
    width: int = 800,
    height: int = 600,
) -> Path | None:
    """Render `step_path` as a 3D PNG colored per-face by combined score.

    ``rule_face_scores`` (the report's rule-only ``per_face_scores``) marks
    faces a check flagged; those never render green (see ``color_for_face``).

    Returns the PNG path on success, ``None`` if OCC / PIL missing or
    the geometry produces no tessellation. All failures are logged and
    swallowed so a render miss never fails an analyze_geometry tool call.
    """
    if not _OCC_OK:
        return None
    try:
        shape = _read_step(step_path)
        if shape is None:
            return None
        tris, colors, face_ids = _extract_triangles(shape, per_face_scores or {}, rule_face_scores or {})
        if not tris:
            return None
        stem = Path(step_path).stem
        ts = datetime.now().strftime("%Y%m%dT%H%M%S")
        out_path = out_dir / f"{stem}_{ts}.png"
        return _save_png(tris, colors, out_path, width=width, height=height, face_ids=face_ids)
    except Exception as exc:  # pragma: no cover — keep render strictly best-effort
        logger.warning("render_face_score_png failed for %s: %s", step_path, exc)
        return None
