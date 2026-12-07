"""Exercise fresh script startup without the host's extra standard library."""

import builtins
import contextlib
import io
import unittest

import test_doors as harness
import test_door_interaction as interaction
from pack_preservation import archived_pack

ROOT = harness.ROOT
SCRIPTS = ROOT / "behavior_pack/glassDoorsScripts"
HOST_IMPORT = builtins.__import__


def engine_import(name, globals=None, locals=None, fromlist=(), level=0):
    if not level and name.split(".")[0] not in ("math", "time", "mod"):
        raise ImportError("No module named " + name)
    return HOST_IMPORT(name, globals, locals, fromlist, level)


def load_script(name, source=None, extra=None):
    script_builtins = dict(vars(builtins), __import__=engine_import)
    namespace = {"__name__": "glassDoorsScripts." + name, "__package__": "glassDoorsScripts",
                 "__builtins__": script_builtins}
    namespace.update(extra or {})
    source = source if source is not None else (SCRIPTS / (name + ".py")).read_text(encoding="utf8")
    exec(compile(source, str(SCRIPTS / (name + ".py")), "exec"), namespace)
    return namespace


class RuntimeImportTests(unittest.TestCase):
    held = harness.DoorTests.held
    data = harness.DoorTests.data
    put_door = harness.DoorTests.put_door
    event = interaction.InteractionTests.event

    def setUp(self):
        harness.DoorTests.setUp(self)
        interaction.client_api.GetEngineCompFactory = lambda: self.sdk

    def boot(self, extra=None):
        server = load_script("server", extra=extra)
        client = load_script("client")
        with contextlib.redirect_stdout(io.StringIO()):
            self.server = server["GlassDoorsServer"]("emoemcmenpro", "GlassDoorsServer")
            self.client = client["GlassDoorsClient"]("emoemcmenpro", "GlassDoorsClient")
        self.sdk.system = self.server
        self.client.deliver = self.server.on_client_action
        return server

    def test_1_2_7_startup_reproduces_the_user_numbers_import_error(self):
        source = archived_pack(ROOT, "1.2.7")["behavior_pack"]["glassDoorsScripts/server.py"].decode("utf8")
        with self.assertRaisesRegex(ImportError, "No module named numbers"):
            load_script("server", source)

    def test_fresh_runtime_scripts_boot_with_only_existing_engine_dependencies(self):
        for name in ("macaw_catalogue", "moretrapdoor_catalogue", "common", "garage"):
            load_script(name)
        server = self.boot()
        self.assertEqual(server["INTEGER_TYPES"], (int,))
        self.assertIn("DoorAction", self.server.registered_events)
        self.assertIn("ClientItemUseOnEvent", self.client.registered_events)

    def test_all_560_types_place_once_after_restricted_startup(self):
        self.boot()
        for info in harness.common.ITEMS.values():
            with self.subTest(item=info["item"]):
                self.sdk.world.clear()
                self.sdk.put((0, 0, 0))
                self.held(name=info["item"])
                self.client.on_press({})
                args = self.event((0, 0, 0))
                self.client.on_item_use(args)
                self.client.on_item_use(dict(args))
                self.assertTrue(args["ret"])
                self.assertEqual(self.server.name((0, 1, 0), 0), info["block"])
                self.assertEqual(self.data()[harness.common.OPEN], 0)
                if not info["trap"] and info.get("kind") != "garage":
                    self.assertEqual(self.server.name((0, 2, 0), 0), info["block"])
                    self.assertEqual(self.data((0, 2, 0))[harness.common.UPPER], 1)
                self.assertEqual(self.sdk.inventory["p"]["count"], 7)
        self.assertEqual(len(self.client.sent), 560)
        self.assertFalse(self.server.sounds)
        self.assertFalse(self.server.drops)

    def test_builtin_int_and_python_2_long_branch_preserve_sequence_validation(self):
        class Long(int):
            pass

        for extra, integer in ((None, int), ({"long": Long}, Long)):
            with self.subTest(integer=integer.__name__):
                self.setUp()
                namespace = self.boot(extra)
                self.assertIn(integer, namespace["INTEGER_TYPES"])
                root = self.put_door((0, 1, 0))
                request = dict(self.event(root), action="block", __id__="p", session="startup",
                               itemName=harness.common.item_name(self.sdk.inventory["p"]))
                for value in (None, True, False, "1", 1.0, 0, -1):
                    self.server.on_client_action(dict(request, sequence=value))
                    self.assertEqual(self.data()[harness.common.OPEN], 0)
                request["sequence"] = integer(1 << 64)
                self.server.on_client_action(request)
                self.assertEqual(self.data()[harness.common.OPEN], 1)
                self.server.tick += 200
                self.server.on_client_action(request)
                self.assertEqual(self.data()[harness.common.OPEN], 1)
                self.server.on_client_action(dict(request, sequence=integer((1 << 64) + 1)))
                self.assertEqual(self.data()[harness.common.OPEN], 0)
                self.assertEqual(len(self.server.sounds), 2)


if __name__ == "__main__":
    unittest.main()
