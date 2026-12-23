"""직렬 공정의 모델베이스: 공통 모델 기반(ses_core.devs.Atomic)의 Python 모델.

같은 이름의 C++ 모델이 models.cpp 에 있다. 일감의 도착 시각과 작업량은 모델이 만들지 않고 load 로 준 표에서
읽는다. 그래서 설계와 충실도와 엔진이 달라도 같은 난수를 쓴다. 시각은 정수 눈금이다.

EVENTS 는 전이의 수다. 내부, 외부, 겹침 전이를 저마다 한 번으로 센다.
"""

from collections import Counter, deque

from ses_core.devs import INF, Atomic, module_of

TABLE: dict = {"arrivals": [], "sizes": []}
EVENTS: Counter = Counter()


def load(arrivals, sizes) -> None:
    """한 번의 실행에 쓸 일감들. arrivals[j] 와 sizes[j][단 - 1], 정수 눈금."""
    TABLE["arrivals"] = [int(a) for a in arrivals]
    TABLE["sizes"] = [[int(x) for x in row] for row in sizes]
    EVENTS.clear()


class Counted(Atomic):
    """전이를 세고 잔 시간 대신 다음 사건의 절대 시각(due)을 쓰는 바탕."""

    due = INF

    def ta(self):
        return INF if self.due == INF else max(0.0, self.due - self.now)

    def internal(self):
        EVENTS[type(self).__name__] += 1
        self.fire()

    def external(self, elapsed, bag):
        EVENTS[type(self).__name__] += 1
        self.take(bag)

    def confluent(self, bag):
        EVENTS[type(self).__name__] += 1
        self.fire()
        self.take(bag)

    def fire(self):
        pass

    def take(self, bag):
        pass


class Source(Counted):
    PORTS = {"out": ("Job", "out")}

    def init(self):
        self.k = 0
        self.due = self._next()

    def _next(self):
        return float(TABLE["arrivals"][self.k]) if self.k < len(TABLE["arrivals"]) else INF

    def output(self):
        return {"out": [{"id": self.k}]}

    def fire(self):
        self.k += 1
        self.due = self._next()


class Sink(Counted):
    PORTS = {"in": ("Job", "in")}
    REQUIRED = ("in",)

    def init(self):
        self.left = {}

    def take(self, bag):
        for job in bag.get("in", ()):
            self.left[job["id"]] = int(self.now)


class Buffer(Counted):
    """먼저 온 일감을 빈 서버에 준다. 서버는 비면 ack 로 알린다."""

    PORTS = {"in": ("Job", "in"), "ack": ("Ack", "in"), "out": ("Job", "out")}
    REQUIRED = ("in", "ack")

    def init(self):
        self.queue, self.free = deque(), deque()

    def _plan(self):
        self.due = self.now if self.queue and self.free else INF

    def output(self):
        return {"out": [{"id": self.queue[0], "to": self.free[0]}]}

    def fire(self):
        self.queue.popleft()
        self.free.popleft()
        self._plan()

    def take(self, bag):
        self.queue.extend(job["id"] for job in bag.get("in", ()))
        self.free.extend(ack["server"] for ack in bag.get("ack", ()))
        self._plan()


class Server(Counted):
    PORTS = {"in": ("Job", "in"), "out": ("Job", "out"), "done": ("Ack", "out")}
    REQUIRED = ("in",)
    PARAMS = {"stage": ("int", 0), "speed": ("float", 1.0)}

    def init(self):
        self.job, self.due = None, 0.0           # 처음에 비었음을 알린다

    def output(self):
        done = {"done": [{"server": self.name}]}
        return done if self.job is None else dict(done, out=[{"id": self.job}])

    def fire(self):
        self.job, self.due = None, INF

    def take(self, bag):
        for job in bag.get("in", ()):
            if job["to"] == self.name:
                self.job = job["id"]
                self.due = self.now + round(TABLE["sizes"][self.job][self.stage - 1] / self.speed)


class Pooled(Counted):
    """서버 하나와 고정 지연. 나가는 시각이 도착할 때 정해지므로 일감마다 사건은 둘이다."""

    PORTS = {"in": ("Job", "in"), "out": ("Job", "out")}
    REQUIRED = ("in",)
    PARAMS = {"stage": ("int", 0), "rate": ("float", 1.0), "delay": ("float", 0.0)}

    def init(self):
        self.free, self.leaving = 0.0, deque()

    def _plan(self):
        self.due = self.leaving[0][0] if self.leaving else INF

    def output(self):
        t = self.leaving[0][0]
        return {"out": [{"id": j} for at, j in self.leaving if at == t]}

    def fire(self):
        t = self.leaving[0][0]
        while self.leaving and self.leaving[0][0] == t:
            self.leaving.popleft()
        self._plan()

    def take(self, bag):
        for job in bag.get("in", ()):
            self.free = max(self.free, self.now) + round(TABLE["sizes"][job["id"]][self.stage - 1] / self.rate)
            self.leaving.append((self.free + self.delay, job["id"]))
        self._plan()


class DelayOnly(Pooled):
    PARAMS = {"stage": ("int", 0), "delay": ("float", 0.0)}

    def take(self, bag):
        self.leaving.extend((self.now + self.delay, job["id"]) for job in bag.get("in", ()))
        self._plan()


LIBRARY = {m.name: m for m in map(module_of, (Source, Sink, Buffer, Server, Pooled, DelayOnly))}
