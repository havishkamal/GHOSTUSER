from ghostuser.loops import LoopDetector


def test_third_repeat_is_a_loop():
    loops = LoopDetector()
    assert [loops.record("page", "click A") for _ in range(3)] == [False, False, True]


def test_ping_pong_is_detected():
    loops = LoopDetector()
    results = [loops.record(*pair) for pair in [("a", "go"), ("b", "back")] * 3]
    assert results.index(True) == 4


def test_same_action_on_different_pages_is_fine():
    loops = LoopDetector()
    assert not any(loops.record(f"page{i}", "click Next") for i in range(10))
