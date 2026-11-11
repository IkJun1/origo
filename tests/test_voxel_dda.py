"""3D DDA reference agrees with exhaustive surface-box intersections."""
import numpy as np
import pytest
from systema.m_matter.geometry import VoxelSolid
from systema.k_mechanics.mechanics import Body
from systema.o_optics.voxel_vision import cast_voxel_rays
from systema.o_optics.voxel_raymarch import cast_grid_dda
from systema.m_matter.materials import get_material
from systema.o_optics.optics import Camera


def example():
    grid=np.empty((5,6,4),dtype=object)
    grid[:]='wood'
    grid[1:3,1:4,1:3]=None
    grid[3:4,:,:]='granite'
    shape=VoxelSolid.from_material_grid(grid,.2)
    b=Body('test',(4,6,3),material='wood')
    b.orientation=np.array([.9238795325112867,0,0,.3826834323650898])
    return b,shape


def test_many_rays_match_bounded_exhaustive_reference():
    b,solid=example()
    cam=Camera((4,3,3),(4,6,3),width=38,height=26)
    rays=cam.rays().reshape(-1,3)
    ref=cast_voxel_rays(cam.position,rays,b,solid,max_surface_voxels=4096)
    new=cast_grid_dda(cam.position,rays,b,solid)
    assert np.array_equal(np.isfinite(ref[0]),np.isfinite(new[0]))
    hits=np.isfinite(ref[0])
    assert hits.any()
    assert np.allclose(ref[0][hits],new[0][hits],rtol=1e-10,atol=1e-9)
    assert np.array_equal(ref[2][hits],new[2][hits])


def test_cavities_do_not_create_opaque_solid():
    solid=VoxelSolid.block((.6,.6,.6),.1,'wood')
    cells=solid.cells.copy();cells[2:4,2:4,:]=False;solid.edit(cells=cells)
    b=Body('hollow',(0,0,2),material='wood')
    d,_,c=cast_grid_dda((0,0,2),np.array([[0,0,1],[1,0,0]]),b,solid)
    assert not np.isfinite(d[0])  # ray along the open cavity escapes unobstructed
    assert np.isfinite(d[1])  # lateral ray hits the real surrounding wall


def test_large_world_slab_has_no_surface_budget_and_keeps_material():
    solid=VoxelSolid.block((12,12,.1),.1,'wood')
    b=Body('wide',(0,0,1),material='wood',radius=30)
    d,n,c=cast_grid_dda((0,-20,1),np.array([[0,1,0],[0,-1,0]]),b,solid)
    assert d[0]==pytest.approx(14.)
    assert tuple(c[0])==get_material('wood').rgb
    assert not np.isfinite(d[1])


def test_dda_computational_budget_fails_closed_on_extreme_unbounded_shape():
    solid=VoxelSolid.block((.1,.1,10),.1,'wood')
    b=Body('column',(0,0,1),material='wood')
    with pytest.raises(RuntimeError,match='step budget'):
        cast_grid_dda((0,-3,1),np.array([[0,1,0]]),b,solid,max_steps=8)
