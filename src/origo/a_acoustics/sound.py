"""소리 프로세스(4.1절, A49): 물리 프로세스가 보낸 작업(음원과 경로)으로 충돌음을 합성하고 두 귀 지연 줄을 돌려 블록을 공유 메모리에 쓴다.
상태를 바꾸지 않는 세계의 함수다. 복원 때는 물리 프로세스가 최근 1초 작업을 다시 보낸다('replay')."""
import numpy as np
from ..o_optics.bus import Bus, STOP, SOUND_READY, SOUND_DONE
from .acoustics import Renderer


def main(bus_args, conn):
    bus = Bus(*bus_args); mk = lambda: Renderer(bus.n_cams, fs=32000 if bus.spec == 'human' else 16000, shadow=bus.spec == 'human')   # 사람 사양: 32 kHz + 머리 그림자
    rd = mk(); bus.ctr[SOUND_READY] = 1
    while not bus.ctr[STOP]:
        if not conn.poll(0.001): continue
        m = conn.recv()
        if m[0] == 'job':
            bus.audio[(m[1]['tick'] // 5) % 2] = rd.render(m[1]); bus.ctr[SOUND_DONE] = m[1]['tick']
        elif m[0] == 'replay':
            rd = mk()
            for j in m[1]: rd.render(j)
            if m[1]: bus.audio[(m[1][-1]['tick'] // 5) % 2] = rd.out; bus.ctr[SOUND_DONE] = m[1][-1]['tick']
    bus.close()
