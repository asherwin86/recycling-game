"""Procedural meshes, so the game needs no model files.

Coordinates are Panda3D's: +X right, +Y forward, +Z up. A Mesh collects triangles
with a position, normal and RGBA colour per vertex, then builds one Geom.
All faces wind counter-clockwise when seen from outside.
"""
import array
import math

from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
                          GeomVertexArrayFormat, GeomEnums, NodePath, Quat, Vec3, lookAt)

_FORMAT = None


def _format():
    global _FORMAT
    if _FORMAT is None:
        arr = GeomVertexArrayFormat()
        arr.addColumn("vertex", 3, Geom.NTFloat32, Geom.CPoint)
        arr.addColumn("normal", 3, Geom.NTFloat32, Geom.CVector)
        arr.addColumn("color", 4, Geom.NTFloat32, Geom.CColor)
        fmt = GeomVertexFormat()
        fmt.addArray(arr)
        _FORMAT = GeomVertexFormat.registerFormat(fmt)
    return _FORMAT


def rgb(c, k=1.0, a=1.0):
    """0-255 colour tuple -> float RGBA, optionally brightened/darkened by k."""
    return (min(1.0, c[0] / 255 * k), min(1.0, c[1] / 255 * k), min(1.0, c[2] / 255 * k), a)


def _norm(v):
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / l, v[1] / l, v[2] / l)


def _cross(u, v):
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


class Mesh:
    def __init__(self):
        self.v = array.array("f")
        self.idx = array.array("I")
        self.count = 0
        self._tf = [(0.0, 0.0, 0.0, 1.0, 0.0)]       # ox, oy, oz, cos(h), sin(h)

    # -- local transform stack (position + heading about Z) -------------------
    def push(self, x=0.0, y=0.0, z=0.0, heading_deg=0.0):
        ox, oy, oz, c, s = self._tf[-1]
        a = math.radians(heading_deg)
        ca, sa = math.cos(a), math.sin(a)
        self._tf.append((ox + c * x - s * y, oy + s * x + c * y, oz + z, c * ca - s * sa, s * ca + c * sa))

    def pop(self):
        self._tf.pop()

    def _vert(self, p, n, col):
        ox, oy, oz, c, s = self._tf[-1]
        self.v.extend((ox + c * p[0] - s * p[1], oy + s * p[0] + c * p[1], oz + p[2],
                       c * n[0] - s * n[1], s * n[0] + c * n[1], n[2],
                       col[0], col[1], col[2], col[3]))
        self.count += 1
        return self.count - 1

    # -- primitives -----------------------------------------------------------
    def quad(self, p0, p1, p2, p3, col, n=None):
        if n is None:
            n = _norm(_cross(_sub(p1, p0), _sub(p3, p0)))
        a, b, c, d = (self._vert(p, n, col) for p in (p0, p1, p2, p3))
        self.idx.extend((a, b, c, a, c, d))

    def tri(self, p0, p1, p2, col, n=None):
        if n is None:
            n = _norm(_cross(_sub(p1, p0), _sub(p2, p0)))
        a, b, c = (self._vert(p, n, col) for p in (p0, p1, p2))
        self.idx.extend((a, b, c))

    def box(self, x0, y0, z0, x1, y1, z1, col, bottom=False, top=True):
        if top:
            self.quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), col, (0, 0, 1))
        if bottom:
            self.quad((x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0), col, (0, 0, -1))
        self.quad((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), col, (0, 1, 0))
        self.quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), col, (0, -1, 0))
        self.quad((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), col, (1, 0, 0))
        self.quad((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), col, (-1, 0, 0))

    def flat(self, x0, y0, x1, y1, z, col):
        """Upward-facing rectangle (road paint, floors)."""
        self.quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), col, (0, 0, 1))

    def roof(self, x0, y0, x1, y1, z0, h, roof_col, gable_col, overhang=4.0):
        """Gable roof with its ridge running along X."""
        xa, xb = x0 - 2, x1 + 2
        ya, yb = y0 - overhang, y1 + overhang
        ym, zt = (y0 + y1) / 2, z0 + h
        self.quad((xb, yb, z0), (xa, yb, z0), (xa, ym, zt), (xb, ym, zt), roof_col, _norm((0, h, yb - ym)))
        self.quad((xa, ya, z0), (xb, ya, z0), (xb, ym, zt), (xa, ym, zt), roof_col, _norm((0, -h, ym - ya)))
        self.tri((x1, y0, z0), (x1, y1, z0), (x1, ym, zt), gable_col, (1, 0, 0))
        self.tri((x0, y1, z0), (x0, y0, z0), (x0, ym, zt), gable_col, (-1, 0, 0))

    def cylinder(self, cx, cy, z0, r, h, col, seg=12, r_top=None, top_col=None, bottom=False):
        rt = r if r_top is None else r_top
        slope = (r - rt) / h if h else 0.0
        base = self.count
        for i in range(seg + 1):
            a = math.tau * i / seg
            ca, sa = math.cos(a), math.sin(a)
            n = _norm((ca, sa, slope))
            self._vert((cx + r * ca, cy + r * sa, z0), n, col)
            self._vert((cx + rt * ca, cy + rt * sa, z0 + h), n, col)
        for i in range(seg):
            b = base + 2 * i
            self.idx.extend((b, b + 2, b + 3, b, b + 3, b + 1))
        if rt > 0:
            tc = top_col or col
            c0 = self._vert((cx, cy, z0 + h), (0, 0, 1), tc)
            ring = [self._vert((cx + rt * math.cos(math.tau * i / seg), cy + rt * math.sin(math.tau * i / seg), z0 + h),
                               (0, 0, 1), tc) for i in range(seg + 1)]
            for i in range(seg):
                self.idx.extend((c0, ring[i], ring[i + 1]))
        if bottom:
            c0 = self._vert((cx, cy, z0), (0, 0, -1), col)
            ring = [self._vert((cx + r * math.cos(math.tau * i / seg), cy + r * math.sin(math.tau * i / seg), z0),
                               (0, 0, -1), col) for i in range(seg + 1)]
            for i in range(seg):
                self.idx.extend((c0, ring[i + 1], ring[i]))

    def sphere(self, cx, cy, cz, r, col, seg=10, rings=6, squash=1.0):
        base = self.count
        for j in range(rings + 1):
            phi = math.pi * j / rings
            for i in range(seg + 1):
                th = math.tau * i / seg
                n = (math.sin(phi) * math.cos(th), math.sin(phi) * math.sin(th), math.cos(phi))
                self._vert((cx + r * n[0], cy + r * n[1], cz + r * n[2] * squash), n, col)
        for j in range(rings):
            for i in range(seg):
                a = base + j * (seg + 1) + i
                b = a + seg + 1
                self.idx.extend((a, b + 1, a + 1, a, b, b + 1))

    def ring(self, cx, cy, z, r_in, r_out, col, seg=28):
        for i in range(seg):
            a0, a1 = math.tau * i / seg, math.tau * (i + 1) / seg
            c0, s0, c1, s1 = math.cos(a0), math.sin(a0), math.cos(a1), math.sin(a1)
            self.quad((cx + r_in * c0, cy + r_in * s0, z), (cx + r_out * c0, cy + r_out * s0, z),
                      (cx + r_out * c1, cy + r_out * s1, z), (cx + r_in * c1, cy + r_in * s1, z), col, (0, 0, 1))

    # -- output ---------------------------------------------------------------
    def build(self, name="mesh"):
        vdata = GeomVertexData(name, _format(), Geom.UHStatic)
        vdata.uncleanSetNumRows(self.count)
        vdata.modifyArray(0).modifyHandle().copyDataFrom(self.v.tobytes())
        prim = GeomTriangles(Geom.UHStatic)
        prim.setIndexType(GeomEnums.NTUint32)
        prim.modifyVertices().uncleanSetNumRows(len(self.idx))
        prim.modifyVertices().modifyHandle().copyDataFrom(self.idx.tobytes())
        geom = Geom(vdata)
        geom.addPrimitive(prim)
        node = GeomNode(name)
        node.addGeom(geom)
        return NodePath(node)


def place_beam(np, a, b, thickness):
    """Stretch a unit beam model (box along +Y, 1 long) between points a and b."""
    d = Vec3(b[0] - a[0], b[1] - a[1], b[2] - a[2])
    length = d.length()
    if length < 1e-4:
        np.hide()
        return
    np.show()
    q = Quat()
    lookAt(q, d / length, Vec3(0, 0, 1))
    np.setPos(a[0], a[1], a[2])
    np.setQuat(q)
    np.setScale(thickness, length, thickness)


def beam_model(col):
    m = Mesh()
    m.box(-0.5, 0.0, -0.5, 0.5, 1.0, 0.5, col, bottom=True)
    return m.build("beam")
