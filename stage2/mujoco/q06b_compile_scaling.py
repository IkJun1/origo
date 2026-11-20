"""질문 6 보충: mj_compile 비용이 물체 수에 어떻게 느는가, 기본 메모리 arena 크기(narena). 상자만 있는 장면."""
from common import *

def xml(n, size=''):
    side = int(np.ceil(np.sqrt(n)))
    b = ''.join(f'<body pos="{(i%side)*0.3} {(i//side)*0.3} 0.05"><freejoint/><geom type="box" size=".05 .05 .05"/></body>' for i in range(n))
    return f'<mujoco>{size}<worldbody><geom type="plane" size="0 0 1"/>{b}</worldbody></mujoco>'

rows = []
for n in [250, 500, 1000, 2000, 4000, 5200]:
    for size in ['', '<size memory="1G"/>']:
        x = xml(n, size)
        t0 = time.perf_counter(); m = mujoco.MjModel.from_xml_string(x); ms = (time.perf_counter() - t0) * 1e3
        rows.append(dict(bodies=n, nv=m.nv, size=size or 'default', compile_ms=ms, narena_MB=m.narena / 1e6))
save('q06b_compile_scaling', rows)
