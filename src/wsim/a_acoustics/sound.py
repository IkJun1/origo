"""소리 프로세스(4.1절). 4단계: 합성 없음(빈 파형, 모의). 사건당 0.86 ms(EM 3.6 22)를 쓰는 가짜 부하로 예산을 확인한다."""
import time
import numpy as np
from ..o_optics.bus import Bus, STOP, SOUND_READY, SOUND_DONE

COST_S = 0.86e-3


def busy(sec):
    t = time.perf_counter() + sec
    while time.perf_counter() < t: pass


def main(bus_args, conn):
    bus = Bus(*bus_args[:3], name=bus_args[3]); bus.ctr[SOUND_READY] = 1
    while not bus.ctr[STOP]:
        if not conn.poll(0.001): continue
        tick, n_events = conn.recv()
        busy(n_events * COST_S)                     # shortcut: 합성 대신 시간만 쓴다. EXP09에서 PyImpact 발췌로 바꾼다
        bus.ctr[SOUND_DONE] = tick
    bus.close()
