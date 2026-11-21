"""B 흉내 프로세스: 계약 v0만 쓰고 스크립트 제어기로 명령을 만든다(B가 생기기 전 대용, 7.1절)."""
import time
import numpy as np
from . import contract, scripted
from ..w_world.clock import DT


def main(k, bus_args, wait_image=True, corrupt_every=0, voice=False):
    """corrupt_every > 0: 그 간격마다 NaN 명령을 보낸다(비정상 입력 시험용). voice: 440 Hz 1 Pa(입 1 m 앞) 발성을 보낸다(A04 계약 시험용).
    감각 묶음은 공유 메모리 고리에서 번호 순서대로 읽고, 명령을 같은 번호 칸에 쓴 뒤 번호를 올린다(A52)."""
    from ..o_optics.bus import Bus, STOP, SENSE_SEQ, RING
    bus = Bus(*bus_args[:3], name=bus_args[3]); seq = 0
    while not bus.ctr[STOP]:
        if bus.ctr[SENSE_SEQ] < seq: time.sleep(1e-4); continue
        s = bus.sense[seq % RING, k].copy()
        if wait_image and s['frame_tick'] >= 0:     # 결정론: S_k가 가리키는 프레임 영상이 올 때까지 기다린다(−1 = 아직 영상 없음)
            sl = bus.img_slot(s['frame_tick'])
            while bus.img_tick[sl, k] != s['frame_tick'] and not bus.ctr[STOP]: time.sleep(0)
            img = bus.img[sl, k].copy()             # 그 프레임의 영상을 읽는다(대용 B는 쓰지 않는다)
        row, grips = scripted.command(k, float(s['tick']) * DT)
        if corrupt_every and (int(s['tick']) // 5) % corrupt_every == corrupt_every - 1: row = row.copy(); row[3] = np.nan
        v = None
        if voice:
            n0 = int(s['tick']) * 32; v = np.sin(2 * np.pi * 440 * (n0 + np.arange(160)) / 16000).astype(np.float32)
        bus.cmd[seq % RING, k] = np.frombuffer(contract.pack_cmd(row, grips, int(s['tick']), voice=v), contract.CMD)[0]
        bus.cmd_seq[k] = seq; seq += 1
    bus.close()
