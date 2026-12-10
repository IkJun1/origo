"""하나의 시계(W03): 64비트 정수 틱(2 ms). 부동소수 시간을 더해 가지 않는다(ARCHITECTURE 2절)."""
import numbers

DT = 0.002
# 주기(틱). 모두 틱의 정수배(A3)
PERIODS = dict(step=1, control=5, frame=16, nan_check=16, water=20, heat=50, fire=50, air=250, ledger=500, tile=500, aggregate=1_800_000)


class Clock:
    def __init__(self, tick=0):
        self.tick = int(tick)

    @staticmethod
    def check(n):
        if isinstance(n, bool) or not isinstance(n, numbers.Integral) or n < 0:
            raise ValueError(f'tick count must be an integer >= 0, got {n!r}')
        return int(n)

    def advance(self, n):
        self.tick += self.check(n)

    @property
    def time(self):
        return self.tick * DT

    def boundaries(self, n, period):
        """(tick, tick+n] 안의 주기 경계 틱."""
        first = (self.tick // period + 1) * period
        return list(range(first, self.tick + n + 1, period))
