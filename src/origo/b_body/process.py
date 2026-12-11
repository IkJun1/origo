"""B 프로세스(ARCHITECTURE 15.1절): 하나가 개체 n명을 묶어 돈다(`b_mock` 자리). A 쪽은 버스의 감각·명령 고리(A52), C 쪽은 CRing.
C가 없으면(데이터 모으기, BI6) policy가 행동을 낸다: 'scripted'(i_interface/scripted 제어기) 또는 None(가만히).
conn: C 행동을 기다리는 동안 'state'를 받으면 (B 상태, 묶음 번호, 감각 묶음, 관측)을 돌려준다(Env 저장). resume: 그 값에서 시작한다(관측을 다시 내고 행동을 기다린다)."""
import time
import numpy as np
from . import contract_c as CC
from .bbody import BBody, act_from_rows


def main(bus_args, seed=0, spec='basic', cring_args=None, policy=None, wait_image=True, conn=None, resume=None):
    from ..o_optics.bus import Bus, STOP, SENSE_SEQ, RING
    from .ring import CRing, OBS_SEQ, ACT_SEQ, STOP as C_STOP
    bus = Bus(*bus_args); n = bus.n_cams
    cr = CRing(cring_args[0], name=cring_args[1], spec=cring_args[2]) if cring_args else None
    b = BBody(n, seed, spec); seq = 0; S = None
    if resume is not None: b.load(resume['b']); seq = resume['seq']; S = resume['S']; O = resume['O']
    stop = lambda: bus.ctr[STOP] or (cr is not None and cr.ctr[C_STOP])
    while not stop():
        if S is None:
            if bus.ctr[SENSE_SEQ] < seq: time.sleep(1e-4); continue
            S = bus.sense[seq % RING].copy(); ft = int(S['frame_tick'][0]); img = None
            if ft >= 0:                                               # 결정론: S가 가리키는 프레임 영상이 다 올 때까지
                sl = bus.img_slot(ft)
                while wait_image and (bus.img_tick[sl] != ft).any() and not stop(): time.sleep(0)
                img = bus.img[sl].copy()
                if bus.eyes > 1: img = img.reshape(n, bus.eyes, *img.shape[1:])
            O = b.sense(S, img)
        if cr is not None:
            cr.obs[seq % RING] = O; cr.ctr[OBS_SEQ] = seq
            loaded = None
            while cr.ctr[ACT_SEQ] < seq and not stop():
                if conn is not None and conn.poll():
                    m = conn.recv()
                    if m == 'state': conn.send(dict(b=b.state(), seq=seq, S=S, O=O))
                    else: loaded = m[1]; break                       # ('load', 상태): Env 되돌리기(A147)
                time.sleep(1e-4)
            if loaded is not None:
                b.load(loaded['b']); seq = loaded['seq']; S = loaded['S']; O = loaded['O']; continue   # 불러온 관측을 내고 그 행동을 기다린다
            act = cr.act[seq % RING].copy()
        elif policy == 'scripted':
            from ..i_interface import scripted
            t = float(S['tick'][0]) * 0.002; rr = [scripted.command(k, t) for k in range(n)]
            act = act_from_rows([r for r, _ in rr], [g for _, g in rr])
        else:
            act = CC.still(n)
        act['tick'] = S['tick']
        bus.cmd[seq % RING] = b.act(act, S); bus.cmd_seq[:] = seq; seq += 1; S = None
    bus.close()
    if cr is not None: cr.close()
