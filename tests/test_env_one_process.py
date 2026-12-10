"""12절 9: ws-a 한 환경·한 프로세스에서 sapien·landlab·pvlib·manifold3d·trimesh·scipy와 코어가 함께 import되고 동작한다."""
import numpy as np


def test_all_parts_import_and_run_together():
    import sapien, landlab, pvlib, manifold3d, trimesh, scipy
    from landlab.components import SoilMoisture
    from origo import _core
    g = landlab.RasterModelGrid((4, 4)); assert g.number_of_nodes == 16
    m = manifold3d.Manifold.cube([1, 1, 1]); assert abs(m.volume() - 1.0) < 1e-9
    # 동경 127°의 정오 ≈ 03:00 UTC
    sp = pvlib.solarposition.get_solarposition(__import__('pandas').date_range('2026-06-21 03:00', periods=1, freq='h', tz='UTC'), 37.5, 127.0)
    assert 0 < float(sp['apparent_elevation'].iloc[0]) < 90
    w = _core.World(0.002, 1, 16); w.advance(3); assert w.tick == 3
    s = sapien.Scene(); cam = s.add_camera('c', 32, 32, 1.0, 0.05, 10.0); s.update_render(); cam.take_picture()
    assert cam.get_picture('Color').shape == (32, 32, 4)
    assert SoilMoisture is not None and trimesh.creation.box().is_watertight and scipy.__version__
