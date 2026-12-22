"""Drake rollouts for the simulation viewer (writes static/js/rollouts.json).

    pip install drake numpy
    python tools/simulate.py

Shapes come from tools/assets.json (see prepare_meshes.py): reconstructed meshes for the lamp
and laptop, CAD sizes for the 3-link object. Every panel uses the same shape, friction and push;
only the part densities (Fig. 5) differ. All joints are locked. Friction is assumed, not measured.
"""
import json, math
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from pydrake.all import (AddMultibodyPlantSceneGraph, AddCompliantHydroelasticProperties, AddContactMaterial,
    AddRigidHydroelasticProperties, Box, ContactModel, Convex, CoulombFriction, DiagramBuilder, FixedOffsetFrame,
    HalfSpace, PdControllerGains, PrismaticJoint, ProximityProperties, RigidTransform, RotationMatrix, RotationalInertia,
    Simulator, SpatialInertia, Sphere)

HERE = Path(__file__).resolve().parent
ASSETS = json.loads((HERE / 'assets.json').read_text())
FPS, SECONDS = 24, 2.5
# Time steps, s. Do not raise the lamp's: with a coarse step it sticks on slopes where it should slide.
DT = dict(lamp=.00025, laptop=.0005, threelink=.0005)
TIP = .012                                 # pusher radius, m

OBJECTS = {
    'lamp': dict(mu=.73, values=list(range(26, 44)),                           # ramp angle, deg
        rho=dict(gt=(1.462, 1.006, 1.357), pivot=(1.437, .695, 1.092), physx=(1.2, 2.491, 1.448),
                 siphy=(2.8, 4.543, 3.92), pugs=(3.099, 3.126, 3.326), water=(1, 1, 1))),
    'laptop': dict(mu=.33, values=[10 + k / 2 for k in range(17)],              # push height, cm
        rho=dict(gt=(1.39, 1.053), pivot=(1.376, .868), physx=(1.2, 1.211),
                 siphy=(3.026,) * 2, pugs=(1.822,) * 2, water=(1, 1))),
    'threelink': dict(mu=.35, values=[.6, .8, 1, 1.2, 1.4, 1.6, 1.8, 2, 2.5, 3, 4, 5, 6, 7, 8, 9],  # push force, N
        rho=dict(gt=(.413, .616, .539), pivot=(.387, .608, .648), physx=(.75,) * 3,
                 siphy=(1.56,) * 3, pugs=(3.35,) * 3, water=(1, 1, 1))),
}


def pusher_start(name, value):
    if name == 'lamp':
        return None
    if name == 'threelink':                # against the side of link 0, near its joint
        return [.135, -(.022 + TIP + .001), .022]
    T = np.array(ASSETS['laptop'][1]['pose'])   # just in front of the display, at the chosen height
    thin = int(np.argmin(ASSETS['laptop'][1]['box']))
    n = T[:3, thin] * np.sign(T[0, thin])       # display normal, pointing away from the user
    z = value / 100
    x = T[0, 3] - ((z - T[2, 3]) * n[2] + .0025 + TIP + .002) / n[0]
    return [round(float(x), 5), 0, z]


def build(name, rho, value):
    o = OBJECTS[name]
    b = DiagramBuilder()
    plant, _ = AddMultibodyPlantSceneGraph(b, DT[name])
    plant.set_contact_model(ContactModel.kHydroelasticWithFallback)
    mu = CoulombFriction(o['mu'], o['mu'])
    tilt = RigidTransform(RotationMatrix.MakeYRotation(math.radians(value if name == 'lamp' else 0)), [0, 0, 0])
    ground = ProximityProperties()
    AddContactMaterial(dissipation=5., friction=mu, properties=ground)
    AddRigidHydroelasticProperties(ground)
    plant.RegisterCollisionGeometry(plant.world_body(), tilt, HalfSpace(), 'ground', ground)

    # One rigid body: mass, center of mass and inertia follow from the meshes and part densities.
    total = SpatialInertia.Zero()
    for p, r in zip(ASSETS[name], rho):
        I = np.array(p['inertia']) * r * 1000
        total += SpatialInertia.MakeFromCentralInertia(p['volume'] * r * 1000, p['com'],
            RotationalInertia(I[0, 0], I[1, 1], I[2, 2], I[0, 1], I[0, 2], I[1, 2]))
    body = plant.AddRigidBody('object', total)
    for k, p in enumerate(ASSETS[name]):
        prop = ProximityProperties()
        AddContactMaterial(dissipation=5., friction=mu, properties=prop)
        AddCompliantHydroelasticProperties(resolution_hint=.02, hydroelastic_modulus=1e7, properties=prop)
        if 'hull' in p:
            shape, X = Convex(np.array(p['hull']).T, f'hull{k}'), RigidTransform()
        else:
            shape, X = Box(*p['box']), RigidTransform(np.array(p['pose']))
        plant.RegisterCollisionGeometry(body, X, shape, f'part{k}', prop)

    act = None
    if name != 'lamp':
        # Velocity-controlled pusher. Its force limit is the test variable for the 3-link object.
        axis, cap = ([1, 0, 0], 500.) if name == 'laptop' else ([0, 1, 0], float(value))
        tip = plant.AddRigidBody('pusher', SpatialInertia.SolidSphereWithMass(.05, TIP))
        prop = ProximityProperties()
        AddContactMaterial(dissipation=5., point_stiffness=1e5, friction=CoulombFriction(.1, .1), properties=prop)
        plant.RegisterCollisionGeometry(tip, RigidTransform(), Sphere(TIP), 'tip', prop)
        start = plant.AddFrame(FixedOffsetFrame('start', plant.world_frame(), RigidTransform(pusher_start(name, value))))
        joint = plant.AddJoint(PrismaticJoint('push', start, tip.body_frame(), axis))
        act = plant.AddJointActuator('drive', joint, cap)
        act.set_controller_gains(PdControllerGains(p=0., d=2000.))
    plant.Finalize()
    return b.Build(), plant, body, act, tilt


def run(name, rho, value):
    diagram, plant, body, act, tilt = build(name, rho, value)
    sim = Simulator(diagram)
    ctx = plant.GetMyMutableContextFromRoot(sim.get_mutable_context())
    plant.SetFreeBodyPose(ctx, body, tilt)
    port = plant.get_desired_state_input_port(body.model_instance()) if act else None
    up0, com0 = tilt.rotation().matrix()[:, 2], body.CalcCenterOfMassInBodyFrame(ctx)
    start, worst, frames = tilt @ com0, 0., []
    for k in range(int(SECONDS * FPS) + 1):
        if act:
            port.FixValue(ctx, [0, .09 if k > 3 else 0])
        sim.AdvanceTo(k / FPS)
        X = plant.EvalBodyPoseInWorld(ctx, body)
        travel = plant.GetJointByName('push').get_translation(ctx) if act else 0
        frames.append([round(float(x) * 1e4) for x in (*X.translation(), *X.rotation().ToQuaternion().wxyz(), travel)])
        worst = max(worst, math.degrees(math.acos(np.clip(X.rotation().matrix()[:, 2] @ up0, -1, 1))))
        if name == 'lamp' and np.linalg.norm(X @ com0 - start) > .3:
            break                          # slid or fell out of view
    moved = float(np.linalg.norm(X @ com0 - start))
    outcome = {'lamp': 'tips' if worst > 8 else 'slides' if moved > .02 else 'stays',
               'laptop': 'tips' if worst > 8 else 'slides',
               'threelink': 'slides' if moved > .02 else 'stays'}[name]
    return frames, outcome, worst, moved


if __name__ == '__main__':
    rows, pool = [], Pool()
    for name, o in OBJECTS.items():
        for method, rho in o['rho'].items():
            log = []
            for value, (f, outcome, worst, moved) in zip(o['values'], pool.starmap(run, [(name, rho, v) for v in o['values']])):
                log.append((value, outcome))
                rows.append(dict(object=name, method=method, value=value, outcome=outcome, push=pusher_start(name, value), frames=sum(f, [])))
            print(f'{name:10}{method:7}', ' '.join(f'{v:g}:{x[1]}' for v, x in log), flush=True)
    text = '{"fps":%d,"mu":%s,\n"runs":[\n%s\n]}' % (FPS, json.dumps({n: o['mu'] for n, o in OBJECTS.items()}),
        ',\n'.join(json.dumps(r, separators=(',', ':')) for r in rows))
    (HERE.parent / 'static/js/rollouts.json').write_text(text)
    print(len(text) // 1024, 'KB')
