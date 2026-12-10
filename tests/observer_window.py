"""test_i03_observer가 Xvfb 안에서 부르는 도우미: 관찰자를 SAPIEN 뷰어 창으로 띄워 자유 시점·캐릭터 시점 화면을 저장한다."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'), os.path.dirname(os.path.abspath(__file__))]

if __name__ == '__main__':
    out = sys.argv[1]
    from conftest import small_world
    from origo.w_world.runner import Runner
    for name, script in (('observer_free.png', []), ('observer_char.png', [(5, 'c')])):
        w = small_world.__wrapped__()
        r = Runner(w, render=False, sound=False, b_procs=False, fake=None, observer=dict(mode='window', script=script, shot=(25, os.path.join(out, name))))
        r.run(1.2, realtime=True); r.close()
    print('ok')
