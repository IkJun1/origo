"""관찰자 개체 상태·소리(human-mind 후속 14). 기준은 돌리기 전에 적었다:
- 상태 줄: 개체마다 몸 신호 11개(계약 body와 같은 값), 상태 줄 사이 최대 발성 크기(voice_db)·귀 크기(ear_db, dB SPL)를 싣는다.
  개체 1이 RMS 0.2 Pa로 발성하면 80 dB ±1, 개체 0 귀에 RMS 0.02 Pa가 들리면 60 dB ±1, 소리가 없는 쪽은 없음(None). 보낸 뒤 비운다.
- 듣기: 개체 0을 고르면 제어 틱 10개(0.1초)마다 그 개체 두 귀 소리 조각 하나를 보낸다: 표본율 = 틱당 표본 × 100, 16비트 두 채널 엇갈림,
  값 = clip(Pa × 0.1) × 32767. 끄면 보내지 않는다.
- /audio?s=: 번호 s 뒤 조각들(마지막 다섯까지)을 잇고 X-Seq·X-Rate를 준다. 새 조각이 없으면 204."""
import socket, time, urllib.request
import numpy as np
from origo.w_world.world import World
from origo.w_world.runner import Runner
from origo.i_interface import observer


class Conn:
    def __init__(self): self.sent = []
    def send(self, m): self.sent.append(m)
    def poll(self): return False


def test_status_levels_body_and_listen():
    w = World(seed=0, threads=2); w.add_agent(0.0, 0.0, 0.0); w.add_agent(2.0, 0.0, 0.0)
    r = Runner(w, render=False, sound=False, b_procs=False, fake=None)
    try:
        c = Conn(); r.oconn = c; r.listen = 0; m = 160; t = np.arange(m) / 16000.0
        r.voices = np.zeros((2, 160), np.float32); r.voices[1] = 0.2 * np.sqrt(2) * np.sin(2 * np.pi * 500 * t)
        ear = np.zeros((2, 2, m), np.float32); ear[0] = 0.02 * np.sqrt(2) * np.sin(2 * np.pi * 300 * t); w.acoustics.out = ear
        for _ in range(10): r.hear()
        au = [x for x in c.sent if x[0] == 'audio']
        assert len(au) == 1 and au[0][1] == m * 100
        pcm = np.frombuffer(au[0][2], '<i2').reshape(-1, 2)
        assert pcm.shape == (10 * m, 2) and np.array_equal(pcm[:m], (np.clip(ear[0].T * 0.1, -1, 1) * 32767).astype('<i2'))
        r.send_status(); A = [x for x in c.sent if x[0] == 'status'][-1][1]['agents']
        assert abs(A[1]['voice_db'] - 80) <= 1 and A[0]['voice_db'] is None, A
        assert abs(A[0]['ear_db'] - 60) <= 1 and A[1]['ear_db'] is None, A
        assert np.allclose(A[0]['body'], np.round(w.physio.sig[0], 3)) and len(A[0]['body']) == 11
        r.send_status(); A = [x for x in c.sent if x[0] == 'status'][-1][1]['agents']
        assert A[1]['voice_db'] is None and A[0]['ear_db'] is None                     # 보낸 뒤 비운다
        r.listen = None; n0 = len(c.sent)
        for _ in range(20): r.hear()
        assert not [x for x in c.sent[n0:] if x[0] == 'audio']
    finally:
        r.close()


def test_audio_endpoint():
    import collections
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    audio = dict(seq=7, rate=16000, chunks=collections.deque([(i, bytes([i]) * 4) for i in range(1, 8)], maxlen=20))
    observer.serve('127.0.0.1', port, [None, -1], [], audio=audio); time.sleep(0.2)
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/audio?s=0') as r:
        assert r.status == 200 and r.headers['X-Seq'] == '7' and r.headers['X-Rate'] == '16000'
        assert r.read() == b''.join(bytes([i]) * 4 for i in range(3, 8))                # 마지막 다섯
    with urllib.request.urlopen(f'http://127.0.0.1:{port}/audio?s=7') as r:
        assert r.status == 204
