"""Turns the reconstructed meshes into the files used by the viewer and by simulate.py.

    pip install trimesh fast_simplification scipy numpy
    python tools/prepare_meshes.py LAMP_DIR LAPTOP_DIR

LAMP_DIR   : base.obj, support.obj, head.obj  (standlamp_2dgs_profile_c_angle_limited)
LAPTOP_DIR : base_metric_watertight.ply, moving_link_metric_watertight.ply
The 3-link object uses its CAD box sizes. Output frame: metres, z up, object resting on z = 0.
"""
import json, sys
from pathlib import Path
import numpy as np, trimesh
from scipy.spatial.transform import Rotation as R

SITE = Path(__file__).resolve().parent.parent
FACES = 6000


def part(name, verts, faces, hull=False):
    m = trimesh.Trimesh(verts, faces, process=True)
    obb = m.bounding_box_oriented.primitive
    light = m.simplify_quadric_decimation(face_count=min(FACES, len(m.faces))) if len(m.faces) > FACES else m
    light = trimesh.Trimesh(light.vertices, light.faces)
    light.visual = trimesh.visual.ColorVisuals(light)
    light.export(SITE / f'static/models/{name}.glb')
    out = dict(glb=f'static/models/{name}.glb', volume=float(m.volume), com=m.center_mass.round(6).tolist(),
               # central inertia at a density of 1 kg/m3
               inertia=(m.moment_inertia).tolist(), box=np.round(obb.extents, 6).tolist(), pose=np.round(obb.transform, 7).tolist())
    if hull:
        v = m.vertices.copy()
        v[v[:, 2] < .003, 2] = 0           # flat underside, without reconstruction noise
        out['hull'] = trimesh.Trimesh(v).convex_hull.simplify_quadric_decimation(face_count=400).convex_hull.vertices.round(5).tolist()
    print(name, 'cm3 %.1f' % (m.volume * 1e6), 'faces', len(light.faces))
    return out


def joint(label, origin, axis, zero, low, high):
    """Turning by (angle - zero) degrees about the axis moves the child part from the exported pose."""
    axis = np.array(axis) / np.linalg.norm(axis)
    JOINTS[-1].append(dict(label=label, origin=np.round(origin, 6).tolist(), axis=np.round(axis, 6).tolist(), zero=zero, min=low, max=high))


JOINTS = []


def rotate(p, origin, axis, angle):
    return origin + R.from_rotvec(np.array(axis) / np.linalg.norm(axis) * angle).apply(p - origin)


def lamp(folder, support_deg=75, inner_deg=90):
    """Pose: support 75 deg from the base, head 90 deg from the support (within the joint limits)."""
    M = [trimesh.load(Path(folder) / f'{p}.obj', force='mesh') for p in ('base', 'support', 'head')]
    j1 = np.array([.189152437, .487238263, .282938769]); a1 = np.array([.012877855, .701134686, -.712912556])
    j2 = j1 + np.array([.10654559, -.214787942, -.209437457]); a2 = np.array([-.0424409774, -.707857658, .705078931])
    q1 = np.radians(116.8 - support_deg); q2 = np.radians(inner_deg - 180 + 60.3)   # scanned pose is q = 0
    V = [M[0].vertices, rotate(M[1].vertices, j1, a1, q1), rotate(rotate(M[2].vertices, j2, a2, q2), j1, a1, q1)]
    box = M[0].bounding_box_oriented.primitive
    z = box.transform[:3, np.argmin(box.extents)]; z = z * np.sign(z @ (M[1].center_mass - M[0].center_mass))
    x = M[0].center_mass - j1; x = x - (x @ z) * z; x /= np.linalg.norm(x)
    F = np.array([x, np.cross(z, x), z]); o = M[0].center_mass
    V = [(v - o) @ F.T for v in V]
    low = np.percentile(V[0][:, 2], .5)
    V = [v - [0, 0, low] for v in V]
    turn = R.from_rotvec(a1 / np.linalg.norm(a1) * q1)
    JOINTS.append([])                      # limits from the lamp URDF
    joint('Base to support', (j1 - o) @ F.T - [0, 0, low], -(F @ a1), support_deg, 26, 130)
    joint('Support to head', (rotate(j2, j1, a1, q1) - o) @ F.T - [0, 0, low], F @ turn.apply(a2), inner_deg, 28, 138)
    return [part('lamp_' + n, v, m.faces, n == 'base') for n, v, m in zip(('base', 'support', 'head'), V, M)]


def laptop(folder):
    """Pose as scanned (opening angle about 117 deg). x points from the front edge to the hinge."""
    M = [trimesh.load(Path(folder) / f, force='mesh') for f in ('base_metric_watertight.ply', 'moving_link_metric_watertight.ply')]
    F = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1.]]); o = M[0].bounds.mean(0); low = np.percentile(M[0].vertices[:, 2], .5)
    V = [(m.vertices - [o[0], o[1], low]) @ F.T for m in M]
    box = trimesh.Trimesh(V[1], M[1].faces).bounding_box_oriented.primitive
    k = np.argsort(box.extents)[1]         # the 206 mm side runs from the hinge to the top edge
    up = box.transform[:3, k] * np.sign(box.transform[2, k])
    JOINTS.append([])                      # hinge taken at the lower edge of the display
    joint('Opening angle', box.transform[:3, 3] - up * box.extents[k] / 2, [0, 1, 0], round(float(np.degrees(np.arctan2(up[2], -up[0])))), 10, 135)
    return [part('laptop_' + n, v, m.faces) for n, v, m in zip(('base', 'display'), V, M)]


def threelink(q1=np.radians(40), q2=np.radians(50)):
    """CAD: three 44 x 44 mm links of 150, 110 and 85 mm joined by two hinges with perpendicular axes."""
    B = [trimesh.creation.box((l, .044, .044)) for l in (.150, .110, .085)]
    c = [np.array([.075, 0, 0]), np.array([.057, -.027, 0]), np.array([.0445, 0, -.027])]
    j1, j2 = np.array([.152, .027, 0]), np.array([.114, -.027, .027])
    V0 = B[0].vertices + c[0]
    V1 = j1 + R.from_rotvec([0, 0, q1]).apply(B[1].vertices + c[1])
    V2 = j1 + R.from_rotvec([0, 0, q1]).apply(j2 + R.from_rotvec([0, -q2, 0]).apply(B[2].vertices + c[2]))
    JOINTS.append([])
    lift = np.array([0, 0, .022]); turn = R.from_rotvec([0, 0, q1])
    joint('Link 0 to link 1', j1 + lift, [0, 0, 1], round(np.degrees(q1)), 0, 180)
    joint('Link 1 to link 2', j1 + turn.apply(j2) + lift, turn.apply([0, -1, 0]), round(np.degrees(q2)), 0, 180)
    return [part(f'link_{i}', v + [0, 0, .022], b.faces) for i, (v, b) in enumerate(zip((V0, V1, V2), B))]


if __name__ == '__main__':
    out = dict(lamp=lamp(sys.argv[1]), laptop=laptop(sys.argv[2]), threelink=threelink())
    (SITE / 'tools/assets.json').write_text(json.dumps(out))
    (SITE / 'static/models/assets.json').write_text(json.dumps({n: dict(
        parts=[dict(volume=p['volume'], com=p['com']) for p in ps], joints=js) for (n, ps), js in zip(out.items(), JOINTS)}, indent=1))
