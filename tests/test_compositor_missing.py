"""focus-snapshot and type with a missing compositor binary or no focus."""

from __future__ import annotations

import types
import unittest
from unittest import mock

from tests.helper_loader import load_helper
from tests.test_helper_security import FakeBackend, invoke_main

MISSING = "/nonexistent/compositor-binary"


class TestCompositorMissing(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = load_helper()

    def setUp(self) -> None:
        self.saved = {k: getattr(self.mod, k) for k in ("HYPRCTL", "TYPE_TIMEOUT_MS")}
        self.addCleanup(self._cleanup)
        self.mod.TYPE_TIMEOUT_MS = 50
        self.mod.BACKEND = FakeBackend(secret="abc")
        self.outputs: dict[str, str] = {}
        real = self.mod.exec_abs

        # The sandbox /tmp is noexec: serve present binaries from a stub and
        # run the real exec_abs for a missing one.
        def exec_abs(path, args, **kw):
            if path in self.outputs:
                return types.SimpleNamespace(returncode=0, stdout=self.outputs[path], stderr="")
            return real(path, args, **kw)

        patcher = mock.patch.object(self.mod, "exec_abs", side_effect=exec_abs)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _cleanup(self) -> None:
        for k, v in self.saved.items():
            setattr(self.mod, k, v)
        self.mod.BACKEND = None

    def setup_hyprland(self, hypr: str | None) -> None:
        if hypr is None:
            self.mod.HYPRCTL = MISSING
        else:
            self.mod.HYPRCTL = "/fake/hyprctl"
            self.outputs["/fake/hyprctl"] = hypr

    CASES = {
        "hyprland without focus": "{}",
        "hyprland missing": None,
    }

    def test_focus_snapshot_exits_3_without_a_traceback(self) -> None:
        for name, hypr in self.CASES.items():
            with self.subTest(name):
                self.setup_hyprland(hypr)
                code, out, err = invoke_main(self.mod, ["focus-snapshot"])
                self.assertEqual((code, out), (3, ""))
                self.assertIn("no compositor focus", err)

    def test_type_exits_3_without_a_traceback(self) -> None:
        for name, hypr in self.CASES.items():
            with self.subTest(name):
                self.setup_hyprland(hypr)
                code, _out, err = invoke_main(self.mod, ["type", "--account", "a"])
                self.assertEqual(code, 3)
                self.assertIn("no compositor focus", err)
                self.assertEqual(self.mod.BACKEND.get_secret_calls, [])

    def test_type_with_hyprland_missing_exits_8_before_reading_secret(self) -> None:
        self.setup_hyprland(None)
        code, _out, err = invoke_main(
            self.mod,
            ["type", "--account", "a", "--compositor", "hyprland", "--expect-id", "1"],
        )
        self.assertEqual(code, self.mod.EXIT_FOCUS_CHANGED)
        self.assertIn("session lock state unknown", err)
        self.assertEqual(self.mod.BACKEND.get_secret_calls, [])

    def test_niri_is_refused_as_an_unsupported_compositor(self) -> None:
        code, _out, err = invoke_main(
            self.mod,
            ["type", "--account", "a", "--compositor", "niri", "--expect-id", "7"],
        )
        self.assertEqual(code, 2, err)
        self.assertEqual(self.mod.BACKEND.get_secret_calls, [])

    def test_layers_unreadable_when_the_binary_is_missing_or_unsupported(self) -> None:
        self.setup_hyprland(None)
        for compositor in ("hyprland", "niri"):
            self.assertIsNone(self.mod.read_layers(compositor))


if __name__ == "__main__":
    unittest.main()
