"""Rollouts for the simulation viewer (static/js/rollouts.json).

    pip install drake numpy
    python tools/simulate.py

Every method gets the same shapes, friction and push; only the part densities differ.
Joints are locked, as in Sec. IV-D of the paper, so each object is one rigid body.
Shapes are boxes with ASSUMED dimensions, not the reconstructed meshes. To use the real
assets, replace the Box shapes and inertias in build() with your URDF/SDF and rerun.
"""
import json, math
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from pydrake.all import (AddMultibodyPlantSceneGraph, AddCompliantHydroelasticProperties, AddContactMaterial,
    AddRigidHydroelasticProperties, Box, ContactModel, CoulombFriction, DiagramBuilder, FixedOffsetFrame, HalfSpace, PdControllerGains,
    PrismaticJoint, ProximityProperties, Quaternion, RigidTransform, RotationMatrix, Simulator, SpatialInertia, Sphere,
    UnitInertia)

FPS, SECONDS = 24, 2.5
# Time steps, s. Do not raise the lamp's: at 2 ms it sticks on slopes where it should slide.
DT = dict(lamp=.00025, laptop=.0005, threelink=.0005)


def rot(axis, deg):
    a = math.radians(deg) / 2
    return [math.cos(a), *(math.sin(a) * np.array(axis))]


# Parts: (size, centre, quaternion) in the object frame, z up, metres. Densities: Fig. 5, g/cm3.
def lamp():
    # Length ratios base : support : head = 0.65 : 1 : 0.9, read from the photos in Figs. 3 and 6.
    L, q1, q2 = .285, 90, 96               # support length; base-support and support-head angles
    b, a = .65 * L, math.radians(q1 - 180 + q2)
    top = np.array([-.3 * b, 0, .018 + L])
    d = np.array([math.cos(a), 0, math.sin(a)])
    return [((b, .11, .018), (0, 0, .009), rot((0, 1, 0), 0)),
            ((.014, .034, L), (-.3 * b, 0, .018 + L / 2), rot((0, 1, 0), 0)),
            ((.9 * L, .038, .011), tuple(top + .45 * L * d), rot((0, 1, 0), -math.degrees(a)))]


HINGE, OPEN = .108, 110
LEAN = math.radians(OPEN - 90)


def laptop():
    a = OPEN                               # opening angle; hinge edge at x = +0.108
    d = np.array([math.sin(math.radians(a - 90)), 0, math.cos(math.radians(a - 90))])
    return [((.22, .32, .013), (0, 0, .0065), rot((0, 1, 0), 0)),
            ((.006, .32, .21), tuple(np.array([HINGE, 0, .014]) + .105 * d), rot((0, 1, 0), a - 90))]


def threelink():
    # chain lying on the table, bent in the plane
    out, p, yaw = [], np.array([0., 0.]), 0
    for turn in (0, 35, 60):
        yaw += turn
        u = np.array([math.cos(math.radians(yaw)), math.sin(math.radians(yaw))])
        c = p + u * .06
        out.append(((.11, .05, .045), (c[0], c[1], .0225), rot((0, 0, 1), yaw)))
        p = p + u * .125
    return out


# Test conditions. mu is assumed and the same for every method. For the lamp and the laptop it is
# set so that the object with TRUE densities slides without tipping, as the real ones do in Fig. 6.
# Critical friction for the lamp (below it: slides, above it: topples), from the center of mass:
# SiPhy 0.81, PhysX-Omni 0.88, PUGS 0.92, water 0.95, true 1.00, PIVOT 1.15.
OBJECTS = {
    'lamp': dict(parts=lamp(), mu=0.94, values=list(range(36, 49)),          # ramp angle, deg
        rho=dict(gt=(1.462, 1.006, 1.357), pivot=(1.437, .695, 1.092), physx=(1.2, 2.491, 1.448),
                 siphy=(2.8, 4.543, 3.92), pugs=(3.099, 3.126, 3.326), water=(1, 1, 1))),
    'laptop': dict(parts=laptop(), mu=0.3, values=[12 + k / 2 for k in range(15)],     # push height, cm
        rho=dict(gt=(1.39, 1.053), pivot=(1.376, .868), physx=(1.2, 1.211),
                 siphy=(3.026,) * 2, pugs=(1.822,) * 2, water=(1, 1))),
    'threelink': dict(parts=threelink(), mu=0.35, values=[1, 1.2, 1.4, 1.6, 1.8, 2, 2.5, 3, 4, 5, 6, 7, 8, 9, 10],  # force, N
        rho=dict(gt=(.413, .616, .539), pivot=(.387, .608, .648), physx=(.75,) * 3,
                 siphy=(1.56,) * 3, pugs=(3.35,) * 3, water=(1, 1, 1))),
}


def com(o, rho):
    m = np.array([np.prod(s) * r * 1000 for (s, _, _), r in zip(o['parts'], rho)])
    return m.sum(), sum(mi * np.array(c) for mi, (_, c, _) in zip(m, o['parts'])) / m.sum()


def pusher_start(name, value):
    if name == 'lamp':
        return None
    if name == 'threelink':
        return [.165, -.005, .0225]
    z = value / 100                        # just in front of the display, at the chosen height
    return [round(HINGE + (z - .014) * math.tan(LEAN) - .015 / math.cos(LEAN) - .003, 5), 0, z]


def build(name, rho, value):
    o = OBJECTS[name]
    b = DiagramBuilder()
    plant, sg = AddMultibodyPlantSceneGraph(b, DT[name])
    plant.set_contact_model(ContactModel.kHydroelasticWithFallback)
    mu = CoulombFriction(o['mu'], o['mu'])
    tilt = RigidTransform(RotationMatrix.MakeYRotation(math.radians(value if name == 'lamp' else 0)), [0, 0, 0])

    ground = ProximityProperties()
    AddContactMaterial(dissipation=5., friction=mu, properties=ground)
    AddRigidHydroelasticProperties(ground)
    plant.RegisterCollisionGeometry(plant.world_body(), tilt, HalfSpace(), 'ground', ground)

    # One rigid body: mass, center of mass and inertia follow from the part densities.
    pose = [RigidTransform(RotationMatrix(Quaternion(np.array(q) / np.linalg.norm(q))), c) for _, c, q in o['parts']]
    total = SpatialInertia.Zero()
    for (size, _, _), X, r in zip(o['parts'], pose, rho):
        M = SpatialInertia(np.prod(size) * r * 1000, [0, 0, 0], UnitInertia.SolidBox(*size))
        total += M.ReExpress(X.rotation()).Shift(-X.translation())
    body = plant.AddRigidBody('object', total)
    for k, ((size, _, _), X) in enumerate(zip(o['parts'], pose)):
        prop = ProximityProperties()
        AddContactMaterial(dissipation=5., friction=mu, properties=prop)
        AddCompliantHydroelasticProperties(resolution_hint=.02, hydroelastic_modulus=1e7, properties=prop)
        plant.RegisterCollisionGeometry(body, X, Box(*size), f'part{k}', prop)

    act = None
    if name != 'lamp':
        # Velocity-controlled pusher. Its force is the test variable for the 3-link object.
        p0, axis = pusher_start(name, value), [1, 0, 0] if name == 'laptop' else [0, 1, 0]
        cap = 500. if name == 'laptop' else float(value)
        tip = plant.AddRigidBody('pusher', SpatialInertia.SolidSphereWithMass(.05, .012))
        prop = ProximityProperties()
        AddContactMaterial(dissipation=5., point_stiffness=1e5, friction=CoulombFriction(.1, .1), properties=prop)
        plant.RegisterCollisionGeometry(tip, RigidTransform(), Sphere(.012), 'tip', prop)
        joint = plant.AddJoint(PrismaticJoint('push', plant.AddFrame(FixedOffsetFrame('start', plant.world_frame(), RigidTransform(p0))), tip.body_frame(), axis))
        act = plant.AddJointActuator('drive', joint, cap)
        act.set_controller_gains(PdControllerGains(p=0., d=2000.))
    plant.Finalize()
    return b.Build(), plant, body, act, tilt


def run(name, rho, value):
    diagram, plant, body, act, tilt = build(name, rho, value)
    sim = Simulator(diagram)
    ctx = plant.GetMyMutableContextFromRoot(sim.get_mutable_context())
    plant.SetFreeBodyPose(ctx, body, tilt)
    inst = plant.world_body().model_instance() if act is None else body.model_instance()
    port = plant.get_desired_state_input_port(inst) if act else None
    up0 = tilt.rotation().matrix()[:, 2]
    com0 = body.CalcCenterOfMassInBodyFrame(ctx)
    start, worst, frames = tilt @ com0, 0., []
    for k in range(int(SECONDS * FPS) + 1):
        if act:
            port.FixValue(ctx, [0, .09 if k > 3 else 0])
        sim.AdvanceTo(k / FPS)
        X = plant.EvalBodyPoseInWorld(ctx, body)
        q = X.rotation().ToQuaternion().wxyz()
        travel = plant.GetJointByName('push').get_translation(ctx) if act else 0
        frames.append([round(float(x) * 1e4) for x in (*X.translation(), *q, travel)])
        if name == 'lamp' and np.linalg.norm(X @ com0 - start) > .3:
            break                          # slid or fell out of view
        worst = max(worst, math.degrees(math.acos(np.clip(X.rotation().matrix()[:, 2] @ up0, -1, 1))))
    moved = float(np.linalg.norm(X @ com0 - start))
    outcome = {'lamp': 'tips' if worst > 8 else 'slides' if moved > .02 else 'stays',
               'laptop': 'tips' if worst > 8 else 'slides',
               'threelink': 'slides' if moved > .02 else 'stays'}[name]
    return frames, outcome, worst, moved


if __name__ == '__main__':
    out = Path(__file__).resolve().parent.parent / 'static/js/rollouts.json'
    rows, pool = [], Pool()
    for name, o in OBJECTS.items():
        for method, rho in o['rho'].items():
            log = []
            for value, (f, outcome, worst, moved) in zip(o['values'], pool.starmap(run, [(name, rho, v) for v in o['values']])):
                log.append((value, outcome))
                rows.append(dict(object=name, method=method, value=value, outcome=outcome, push=pusher_start(name, value), frames=sum(f, [])))
            print(f'{name:10}{method:7}', ' '.join(f'{v:g}:{x}' for v, x in log), flush=True)
    shapes = {n: [dict(size=s, pos=[round(float(x), 5) for x in c], quat=[round(float(x), 5) for x in q]) for s, c, q in o['parts']] for n, o in OBJECTS.items()}
    text = '{"fps":%d,"shapes":%s,\n"runs":[\n%s\n]}' % (FPS, json.dumps(shapes), ',\n'.join(json.dumps(r, separators=(',', ':')) for r in rows))
    out.write_text(text)
    print(out, len(text) // 1024, 'KB')
