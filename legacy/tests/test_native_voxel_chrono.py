"""CPU-only exact voxel compound representation and mocked PyChrono contract."""
import sys
import numpy as np
import pytest
from systema.k_mechanics.native_collision import voxel_collision_boxes
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.w_world.world import World
from systema.vec import v3
from systema.k_mechanics.engines import MissingBackend
from test_chrono_world_contract import fake_chrono


def _grid():
    values=np.full((5, 3, 2), None, dtype=object)
    values[:2,:,:]='wood'
    values[3:,:,:]='iron'
    values[0,1,1]=None
    values[4,2,0]=None
    return VoxelSolid.from_material_grid(values,.1)


def test_exact_material_homogeneous_nonoverlapping_box_partition():
    solid=_grid()
    boxes=voxel_collision_boxes(solid)
    observed=np.zeros(solid.cells.shape,dtype=int)
    for box in boxes:
        center=np.array(box.center);size=np.array(box.size)
        low=np.rint((center-size/2-solid.origin)/solid.pitch).astype(int)
        high=np.rint((center+size/2-solid.origin)/solid.pitch).astype(int)
        assert np.all(high>low)
        sl=tuple(slice(int(a),int(b)) for a,b in zip(low,high))
        assert np.all(solid.cells[sl])
        assert np.all(observed[sl]==0)
        observed[sl]=1
        if solid.material_labels is not None:
            assert np.all(solid.material_labels[sl]==solid.material_palette.index(box.material))
    assert np.array_equal(observed, solid.cells.astype(int))
    assert sum(b.voxel_count for b in boxes)==solid.occupied
    assert sum(np.prod(b.size) for b in boxes)==pytest.approx(solid.occupied*solid.cell_volume)
    assert boxes==voxel_collision_boxes(solid)
    assert {b.material for b in boxes}=={'wood','iron'}


def test_compound_shape_limit_rejects_unsafe_proxy():
    cells=np.zeros((9,1,1),dtype=bool);cells[::2,:,:]=True
    solid=VoxelSolid(cells,.1,v3(-.45,-.05,-.05),'wood')
    with pytest.raises(ValueError,match='more than 4'):
        voxel_collision_boxes(solid,max_boxes=4)
    for limit in (0,-1,True,1.5):
        with pytest.raises(ValueError,match='max_boxes'):
            voxel_collision_boxes(solid,max_boxes=limit)


def test_default_native_backend_uses_real_compound_shapes_not_sphere(monkeypatch):
    monkeypatch.setitem(sys.modules,'pychrono',fake_chrono())
    w=World(mechanics='cpu');w.mechanics.gravity=v3();w.mechanics.ground_z=-50
    solid=_grid()
    b=w.add_body(Body('tool',v3(3,3,3),material='wood'),solid)
    w.use_native_mechanics('chrono')
    backend=w._native_runtime.backend
    assert backend.system.parts[0].collision_enabled  # native ground collider is not visual-only
    assert b.id in backend.map
    cb=backend.map[b.id]
    boxes=voxel_collision_boxes(solid)
    assert len(cb.shapes)==len(boxes)
    assert backend.compound_box_counts[b.id]==len(boxes)
    assert cb.mass==pytest.approx(b.mass)
    assert np.allclose(cb.inertiaXX,np.diag(b.inertia_local))
    assert np.allclose(cb.inertiaXY,[b.inertia_local[0,1],b.inertia_local[0,2],b.inertia_local[1,2]])
    assert cb.collision_enabled
    from systema.m_matter.materials import get_material
    from systema.m_matter.materials import own_contact_values
    assert {shape.material.friction for shape,frame in cb.shapes} == {own_contact_values('wood')[0], own_contact_values('iron')[0]}
    assert {shape.material.young for shape,frame in cb.shapes} == {get_material('wood').young, get_material('iron').young}
    w.step_mechanics(.005)
    assert w._native_runtime.step_count==1
    first=cb
    cells=solid.cells.copy();cells[0,0,0]=False;solid.edit(cells=cells)
    w.refresh_body_geometry('tool')
    w.step_mechanics(.005)
    assert backend is not w._native_runtime.backend
    assert w._native_runtime.backend.map['tool'] is not first
    assert len(w._native_runtime.backend.map['tool'].shapes)==len(voxel_collision_boxes(solid))


def test_native_topology_split_transfers_multiple_independent_compounds(monkeypatch):
    monkeypatch.setitem(sys.modules,'pychrono',fake_chrono())
    w=World(mechanics='cpu');w.mechanics.gravity=v3();w.mechanics.ground_z=-50
    cells=np.ones((5,1,1),bool);cells[2,0,0]=False
    solid=VoxelSolid(cells,.1,v3(-.25,-.05,-.05),'wood')
    w.add_body(Body('beam',v3(3,3,3),material='wood'),solid)
    w.use_native_mechanics('chrono')
    ids=w.split_disconnected('beam')
    assert len(ids)==2
    w.step_mechanics(.005)
    backend=w._native_runtime.backend
    assert set(backend.map)==set(ids)
    assert all(backend.compound_box_counts[key]==1 for key in ids)


def test_native_voxel_requires_actual_compound_api_and_does_not_proxy(monkeypatch):
    api=fake_chrono()
    del api.ChCollisionShapeBox
    monkeypatch.setitem(sys.modules,'pychrono',api)
    w=World(mechanics='cpu');w.add_body(Body('block',v3(3,3,3),material='wood'),VoxelSolid.block((.2,.2,.2),.1,'wood'))
    with pytest.raises(MissingBackend,match='compound'):
        w.use_native_mechanics('chrono')
    assert w.mechanics_backend=='cpu'


def test_native_sphere_collision_is_explicitly_enabled(monkeypatch):
    monkeypatch.setitem(sys.modules, 'pychrono', fake_chrono())
    w=World(mechanics='cpu');w.add_body(Body('sphere',[3,3,3],radius=.1))
    w.use_native_mechanics('chrono')
    assert w._native_runtime.backend.map['sphere'].collision_enabled
    assert 'sphere' not in w._native_runtime.backend.compound_box_counts
