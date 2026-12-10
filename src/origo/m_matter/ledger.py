"""질량 장부(ARCHITECTURE 6.1절, A 등급). 모든 질량 이동은 transfer 하나로만 한다. 재고는 numpy 배열(프레임마다 NaN·음수 검사가 싸다)."""
import math
import numpy as np


class LedgerError(RuntimeError):
    pass


class Ledger:
    ROUNDING = ('rounding',)

    def __init__(self):
        self.index = {}; self.names = []
        self.v = np.zeros(1024); self.external = np.zeros(1024, bool)
        self.initial = 0.0
        self._add(self.ROUNDING, 0.0)

    def _add(self, name, amount):
        i = len(self.names)
        if i == len(self.v):
            self.v = np.concatenate([self.v, np.zeros(i)]); self.external = np.concatenate([self.external, np.zeros(i, bool)])
        self.index[name] = i; self.names.append(name); self.v[i] = amount; self.external[i] = name[0] == 'external'

    def open(self, name, amount=0.0):
        """계정을 연다. 처음 재고는 세계를 만들 때만 넣는다(그 뒤 질량은 이체로만 생긴다)."""
        if name in self.index: raise LedgerError(f'account exists: {name}')
        if not (math.isfinite(amount) and amount >= 0): raise LedgerError(f'bad opening amount {amount}')
        self._add(name, float(amount)); self.initial = self.total()

    def rename(self, old, new):
        """계정 이름만 바꾼다(재고 그대로): 개체 번호가 당겨질 때 몸 계정을 따라 옮긴다(B 사체)."""
        if new in self.index: raise LedgerError(f'account exists: {new}')
        i = self.index.pop(old); self.index[new] = i; self.names[i] = new; self.external[i] = new[0] == 'external'

    def __getitem__(self, name):
        return float(self.v[self.index[name]])

    def transfer(self, src, dst, amount):
        if isinstance(amount, bool) or not isinstance(amount, (int, float, np.floating)) or not math.isfinite(amount) or amount < 0:
            raise LedgerError(f'transfer amount must be finite and >= 0: {amount}')
        if src not in self.index or dst not in self.index: raise LedgerError(f'unknown account {src} or {dst}')
        i, j = self.index[src], self.index[dst]
        before = self.v[i]; after = before - amount
        if after < 0 and not self.external[i]:                 # 세계 밖 계정만 음수가 될 수 있다(비로 들어온 양)
            if after < -1e-12 * max(abs(before), amount, 1e-300):
                raise LedgerError(f'negative stock in {src}: {after}')
            self.v[0] += after; after = 0.0                      # 반올림 몫
        self.v[i] = after; self.v[j] += amount

    def absorb_rounding(self, name, amount):
        """배열 모듈이 반올림 음수를 0으로 올린 양(A13)만큼 반올림 계정에서 name으로 옮긴다(반올림 계정은 음수가 될 수 있고, 닫힘 검사가 크기를 본다)."""
        if not (math.isfinite(amount) and amount >= 0): raise LedgerError(f'bad rounding amount {amount}')
        self.v[0] -= amount; self.v[self.index[name]] += amount

    def total(self):
        return math.fsum(self.v[:len(self.names)])

    def check_closed(self):
        """모의 1초마다: Σ재고(외부 포함) = 처음 값(상대 1e-9), 반올림 계정 ≤ 1e-9 × 규모."""
        scale = max(abs(self.initial), 1e-300)
        if abs(self.total() - self.initial) > 1e-9 * scale: raise LedgerError(f'ledger not closed: {self.total()} vs {self.initial}')
        if abs(self.v[0]) > 1e-9 * scale: raise LedgerError(f'rounding account too large: {self.v[0]}')

    def stocks(self):
        """세계 안 재고(외부·반올림 제외) 배열: 정지 규칙 검사용."""
        n = len(self.names); m = ~self.external[:n]; m[0] = False
        return self.v[:n][m]

    def state(self):
        return dict(names=list(self.names), v=self.v[:len(self.names)].copy(), initial=self.initial)

    def load(self, s):
        self.__init__(); self.names = []; self.index = {}
        for name, x in zip(s['names'], s['v']): self._add(name, float(x))
        self.initial = s['initial']
