"""One redstone edge must move a door once, even when the runtime echoes it."""

import unittest

import test_doors as harness

common = harness.common
ROOT = harness.ROOT


class Engine(object):
    """Target-runtime model: writing a door's state makes the engine report the
    consumer's own input as 0 for one tick and re-notify its neighbours."""

    def __init__(self, test, root, wire=None, halves=None):
        self.server = test.server
        self.sdk = test.sdk
        self.root = root
        self.wire = wire or root
        self.halves = halves or [root, common.add(root, (0, 1, 0))]
        self.level = 0
        self.lag = 0

    def states(self):
        return tuple(tuple(sorted(self.sdk.GetBlockStates(pos, 0).items())) for pos in self.halves)

    def edge(self, value):
        self.level = value
        self.server.on_strength(dict(zip(("posX", "posY", "posZ"), self.wire),
                                     blockName=self.server.name(self.wire, 0),
                                     dimensionId=0, newStrength=value, oldStrength=0))

    def tick(self):
        self.sdk.strength[self.sdk.key(self.wire)] = 0 if self.lag else self.level
        before = self.states()
        self.server.on_tick()
        changed = before != self.states()
        if changed:
            self.lag = 1
            for pos in self.halves:
                for offset in common.FACE_OFFSETS:
                    near = common.add(pos, offset)
                    if self.server.name(near, 0) in common.BLOCKS:
                        self.server.pending_neighbors.add((0,) + near)
        else:
            self.lag = max(0, self.lag - 1)
        return changed

    def open(self):
        return self.sdk.GetBlockStates(self.root, 0)[common.OPEN]


class RedstoneStabilityTests(unittest.TestCase):
    setUp = harness.DoorTests.setUp
    held = harness.DoorTests.held
    place = harness.DoorTests.place
    put_door = harness.DoorTests.put_door
    double_doors = harness.DoorTests.double_doors
    assert_open = harness.DoorTests.assert_open
    data = harness.DoorTests.data

    def test_transient_zero_read_after_opening_does_not_flip_the_door(self):
        self.place("iron")
        engine = Engine(self, (0, 1, 0))
        engine.edge(15)
        flips = [engine.tick() for _ in range(6)]
        self.assertEqual(flips, [True, False, False, False, False, False])
        self.assertEqual(engine.open(), 1)
        self.assertEqual(len(self.server.sounds), 1)

    def test_falling_edge_closes_once_and_is_not_reopened_by_echoes(self):
        self.place("iron")
        engine = Engine(self, (0, 1, 0))
        engine.edge(15)
        for _ in range(4):
            engine.tick()
        engine.edge(0)
        flips = [engine.tick() for _ in range(6)]
        self.assertEqual(flips, [True, False, False, False, False, False])
        self.assertEqual(engine.open(), 0)
        self.assertEqual(len(self.server.sounds), 2)

    def test_one_edge_opens_both_leaves_with_a_single_sound(self):
        first, second = self.double_doors("iron")
        halves = [first, common.add(first, (0, 1, 0)), second, common.add(second, (0, 1, 0))]
        engine = Engine(self, first, halves=halves)
        engine.edge(15)
        flips = [engine.tick() for _ in range(8)]
        self.assertEqual(sum(flips), 1)
        self.assert_open([first, second], 1, 1)
        self.assertEqual(len(self.server.sounds), 1)

    def test_power_from_the_other_leaf_is_not_lost(self):
        first, second = self.double_doors("iron")
        halves = [first, common.add(first, (0, 1, 0)), second, common.add(second, (0, 1, 0))]
        engine = Engine(self, first, halves=halves)
        engine.edge(15)
        for _ in range(4):
            engine.tick()
        # A neighbour echo on the unpowered leaf must not close the pair.
        self.server.pending_power[(0,) + second] = None
        engine.tick()
        self.assert_open([first, second], 1, 1)
        self.assertEqual(len(self.server.sounds), 1)

    def test_quick_pulse_still_opens_and_closes(self):
        self.place("iron")
        engine = Engine(self, (0, 1, 0))
        engine.edge(15)
        engine.tick()
        engine.edge(0)
        engine.tick()
        self.assertEqual(engine.open(), 0)
        self.assertEqual(len(self.server.sounds), 2)

    def test_event_zero_wins_over_a_stale_power_read(self):
        self.place("iron")
        engine = Engine(self, (0, 1, 0))
        engine.edge(15)
        engine.tick()
        self.assertEqual(engine.open(), 1)
        engine.edge(0)
        self.sdk.strength[self.sdk.key(engine.wire)] = 15   # runtime still reports power
        self.server.on_tick()
        self.assertEqual(engine.open(), 0)

    def test_persistent_zero_read_drops_a_missed_falling_edge(self):
        self.place("iron")
        engine = Engine(self, (0, 1, 0))
        engine.edge(15)
        engine.tick()
        self.assertEqual(engine.open(), 1)
        engine.level = 0                          # source removed without an event
        closed_at = None
        for i in range(2, 12):
            self.server.pending_power[(0, 0, 1, 0)] = None
            engine.tick()
            if closed_at is None and engine.open() == 0:
                closed_at = i
        self.assertIsNotNone(closed_at)
        self.assertGreaterEqual(closed_at, 5)     # repaired, never an instant flip
        self.assertEqual(engine.open(), 0)

    def test_zero_read_runtime_never_closes_a_powered_door(self):
        self.place("iron")
        engine = Engine(self, (0, 1, 0))
        engine.lag = 1                            # reads report 0 even on the edge
        engine.edge(15)
        engine.tick()
        self.assertEqual(engine.open(), 1)
        for _ in range(10):
            self.sdk.strength[self.sdk.key(engine.wire)] = 0
            self.server.pending_power[(0,) + engine.root] = None
            self.server.on_tick()
        self.assertEqual(engine.open(), 1)
        self.assertEqual(len(self.server.sounds), 1)

    def test_manual_open_without_power_survives_repeated_echoes(self):
        first, second = self.double_doors()
        self.server.use_custom("p", first, 0)
        for _ in range(5):
            for root in (first, second):
                self.server.pending_power[(0,) + root] = None
                self.server.pending_neighbors.add((0,) + root)
            self.server.on_tick()
        self.assert_open([first, second], 1)
        self.assertEqual(len(self.server.sounds), 1)


if __name__ == "__main__":
    unittest.main()
