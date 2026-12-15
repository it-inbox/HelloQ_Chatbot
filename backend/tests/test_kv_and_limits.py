from app.infra.answer_cache import AnswerCache
from app.infra.history import HistoryStore
from app.infra.kv import MemoryKV, ResilientKV
from app.infra.rate_limit import DailyBudget, Limit, RateLimiter


class Clock:
    def __init__(self, now: float = 1_000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_memory_kv_expiry_and_incr_keep_original_window():
    clock = Clock()
    kv = MemoryKV(clock=clock)
    kv.set("a", "1", ttl=10)
    assert kv.get("a") == "1"
    clock.now += 11
    assert kv.get("a") is None

    assert kv.incr("c", ttl=10) == 1
    clock.now += 6
    assert kv.incr("c", ttl=10) == 2
    clock.now += 5  # 11s after creation: the window ends even though it was touched
    assert kv.incr("c", ttl=10) == 1


def test_memory_kv_size_cap():
    kv = MemoryKV(max_keys=10)
    for i in range(50):
        kv.set(f"k{i}", "v", ttl=100)
    assert len(kv._data) <= 10
    assert kv.get("k49") == "v"


def test_rate_limiter_blocks_then_resets_next_window():
    clock = Clock(now=120.0)
    limiter = RateLimiter(MemoryKV(clock=clock), clock=clock)
    limit = Limit("t", max_requests=3, window_seconds=60)

    results = [limiter.check("ip1", limit) for _ in range(4)]
    assert [r.allowed for r in results] == [True, True, True, False]
    assert results[-1].retry_after == 60
    assert limiter.check("ip2", limit).allowed  # other subjects are independent

    clock.now = 181.0  # next window
    assert limiter.check("ip1", limit).allowed


def test_daily_budget_cap_and_unlimited():
    clock = Clock(now=86_400.0 * 5)
    store = MemoryKV(clock=clock)
    budget = DailyBudget(store, "llm", cap=2, clock=clock)
    assert [budget.consume() for _ in range(3)] == [True, True, False]

    clock.now += 86_400  # tomorrow
    assert budget.consume()

    assert all(DailyBudget(store, "free", cap=0, clock=clock).consume() for _ in range(5))


def test_resilient_kv_falls_back_and_recovers():
    clock = Clock()

    class Flaky:
        def __init__(self):
            self.down = True
            self.data = {}

        def _check(self):
            if self.down:
                raise ConnectionError("redis is down")

        def get(self, key):
            self._check()
            return self.data.get(key)

        def set(self, key, value, ttl):
            self._check()
            self.data[key] = value

        def incr(self, key, ttl):
            self._check()
            self.data[key] = str(int(self.data.get(key, "0")) + 1)
            return int(self.data[key])

        def delete(self, key):
            self._check()
            self.data.pop(key, None)

    primary = Flaky()
    kv = ResilientKV(primary, MemoryKV(clock=clock), (ConnectionError,), retry_after=30, clock=clock)

    assert kv.incr("n", 10) == 1  # served by memory
    assert kv.incr("n", 10) == 2
    primary.down = False
    assert kv.incr("n", 10) == 3  # still in the back-off window: memory
    clock.now += 31
    assert kv.incr("n", 10) == 1  # Redis is back and is used again


def test_history_store_trims_truncates_and_ignores_bad_data():
    store = MemoryKV()
    history = HistoryStore(store, ttl_seconds=100, max_messages=4, max_chars=10)
    for i in range(3):
        history.append_exchange("s", f"question number {i}", f"answer number {i}")
    messages = history.load("s")
    assert len(messages) == 4
    assert messages[-1] == {"role": "assistant", "content": "answer num"}
    assert history.load("other") == []

    store.set("history:bad", "not json", 100)
    assert history.load("bad") == []
    store.set("history:odd", '[{"role":"system","content":"x"},{"role":"user","content":1}]', 100)
    assert history.load("odd") == []

    history.clear("s")
    assert history.load("s") == []


def test_answer_cache_normalises_and_invalidates():
    store = MemoryKV()
    cache = AnswerCache(store, ttl_seconds=100)
    cache.put("How do I   hide my status?", {"answer": "x"})
    assert cache.get("how do i hide my status?") == {"answer": "x"}

    cache.bump_version()
    assert cache.get("how do i hide my status?") is None

    assert AnswerCache(store, ttl_seconds=0).get("anything") is None
