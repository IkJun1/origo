"""누르며 톱질하는 팔이 떨지 않는다(A128). EXP01 실행 잡음 시드 0(스레드 2)으로 처음부터 끝까지 돌린다.
기준(시험 파일을 쓰기 전에 진단에서 잰 값과 함께 적었다):
- EXP01 성공 조건(seeds._exp01)을 채운다: 날 있는 조각을 쥐고 널을 둘로 자른다(고치기 전: 50초 톱질에 못 잘랐다).
- 톱질하는 동안 널–소켓 마찰 일 합 ≤ 50 J(고친 뒤 9.6 J. 고치기 전 865 J: 팔꿈치 돌림 속도를 위팔 중심 속도로 재어 톱질 왕복까지 되받아쳐
  거의 편 팔이 떨었고, 날을 댄 널이 소켓에서 덜걱였다. 날–나무 마찰은 7~11 J).
- 쥔 손이 명령 목표에서 5 cm 안(고치기 전: 마찰열에 손이 데어 힘 상한이 0이 되자 0.9 m 떠났다), 손 부상 inj1 < 0.1(멍 문턱 BRUISE 밑: 힘이 줄지 않는다)."""
import numpy as np
from origo.experiments import exp01
from origo.experiments.seeds import _exp01
from origo.o_optics.scene import quat_mat


def test_exp01_noise_seed0_saws_with_steady_arm():
    sc = exp01.build(threads=2); p = sc['puppet']; p.noise_seed = 0; w = sc['world']; rec = {}
    stick = w.objects[sc['stick']]['body']
    sock = {v['body'] for v in w.objects.values() if v['material'] == 'wood' and v.get('static') and v['body'] is not None}
    work = [0.0]; far = [0.0]; orig = w.heat.add_friction
    def tally(rows, dt):
        if 'edge_area' in rec and rec.get('cut_s') is None:
            for r in rows:
                s = {int(r[0]), int(r[1])}
                if r[3] > 0 and stick in s and s & sock: work[0] += float(r[3])
        return orig(rows, dt)
    w.heat.add_friction = tally
    def tick():
        if 'edge_area' in rec and rec.get('cut_s') is None and p.held(1) is not None:
            c, qt = p.torso(); far[0] = max(far[0], float(np.linalg.norm(c + quat_mat(np.asarray(qt)[None])[0] @ p.row[6:9] - p.hand_pose(1)[0])))
    exp01.step(sc, exp01.script(sc, rec), on_tick=tick)
    assert _exp01(sc, rec), {k: v for k, v in rec.items() if k != 'edge_area'}
    assert work[0] <= 50.0 and far[0] <= 0.05 and w.physio.inj1[0] < 0.1, (work[0], far[0], float(w.physio.inj1[0]))
