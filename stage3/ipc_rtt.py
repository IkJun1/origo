"""3단계 측정(버리는 코드): A↔B 별도 프로세스 계약의 왕복 비용. 두 Python 프로세스가
 shm  : 공유 메모리 카운터를 바쁜 대기(time.sleep(0))로 주고받음 + 명령 배열(팔 2개 × 6축 목표·이득 = 256 float32) 복사
 pipe : multiprocessing.Pipe로 같은 크기의 bytes를 주고받음
한 왕복(A가 감각 보냄 → B가 명령 돌려줌)의 벽시계를 잰다. 실행: numpy가 있는 아무 python."""
import json, os, time
import multiprocessing as mp
from multiprocessing import shared_memory
import numpy as np

N, NF = 20000, 256


def b_shm(name):
    s = shared_memory.SharedMemory(name=name); C = np.ndarray((2,), np.int64, buffer=s.buf, offset=0); X = np.ndarray((NF,), np.float32, buffer=s.buf, offset=16)
    k = 0
    while k < N:
        while C[0] <= k: time.sleep(0)
        k = int(C[0]); X[:] = X * 0.5 + 1; C[1] = k
    s.close()


def b_pipe(conn):
    for _ in range(N):
        m = conn.recv_bytes(); conn.send_bytes(m)


if __name__ == '__main__':
    ctx = mp.get_context('spawn'); rows = []
    s = shared_memory.SharedMemory(create=True, size=16 + NF * 4); C = np.ndarray((2,), np.int64, buffer=s.buf); C[:] = 0
    p = ctx.Process(target=b_shm, args=(s.name,)); p.start()
    t = []
    for k in range(1, N + 1):
        a = time.perf_counter(); C[0] = k
        while C[1] < k: time.sleep(0)
        t.append(time.perf_counter() - a)
    p.join(); s.close(); s.unlink()
    t = np.array(t[100:]) * 1e6; rows.append(dict(mode='shm_spin', us_median=float(np.median(t)), us_p99=float(np.percentile(t, 99))))
    a_, b_ = ctx.Pipe(); p = ctx.Process(target=b_pipe, args=(b_,)); p.start(); msg = bytes(NF * 4); t = []
    for _ in range(N):
        a = time.perf_counter(); a_.send_bytes(msg); a_.recv_bytes(); t.append(time.perf_counter() - a)
    p.join()
    t = np.array(t[100:]) * 1e6; rows.append(dict(mode='pipe', us_median=float(np.median(t)), us_p99=float(np.percentile(t, 99))))
    for r in rows: print(json.dumps(r))
    json.dump(dict(meta=dict(payload_bytes=NF * 4, round_trips=N), rows=rows), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results', 'ipc_rtt.json'), 'w'), indent=1)
