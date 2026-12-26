import unittest
from unittest.mock import Mock

from meshhalla.preflight import (
    RUNTIME_MODULES, check_native, import_problems, interpreter_problem,
)


class TestWindowsPreflight(unittest.TestCase):
    def test_accept_supported_windows_x64_python(self):
        for minor in (12, 13, 14):
            self.assertIsNone(interpreter_problem((3, minor, 0), "win-amd64", "CPython"))

    def test_reject_old_future_wrong_architecture_or_pypy(self):
        for version, tag, impl in (
            ((3, 11, 9), "win-amd64", "CPython"),
            ((3, 15, 0), "win-amd64", "CPython"),
            ((3, 14, 0), "win32", "CPython"),
            ((3, 14, 0), "win-arm64", "CPython"),
            ((3, 12, 0), "linux-x86_64", "CPython"),
            ((3, 12, 0), "win-amd64", "PyPy"),
        ):
            with self.subTest(version=version, tag=tag, impl=impl):
                self.assertIsNotNone(interpreter_problem(version, tag, impl))

    def test_check_import_success(self):
        importer = Mock()
        self.assertEqual(import_problems(RUNTIME_MODULES, importer), [])
        self.assertEqual(importer.call_count, len(RUNTIME_MODULES))

    def test_missing_bleak_and_broken_winrt_are_both_reported(self):
        def importer(name):
            if name == "bleak":
                raise ModuleNotFoundError("No module named 'bleak'")
            if name == "bleak.backends.winrt.client":
                raise OSError("DLL load failed")
        failures = import_problems(RUNTIME_MODULES, importer)
        self.assertEqual(len(failures), 2)
        self.assertIn("No module named", failures[0])
        self.assertIn("DLL load failed", failures[1])

    def test_native_preflight_allocates_and_closes_without_connecting(self):
        core = Mock()
        factory = Mock(return_value=core)
        self.assertIsNone(check_native(factory))
        factory.assert_called_once_with("0" * 64)
        self.assertEqual(core.method_calls, [unittest.mock.call.close()])

    def test_native_loader_error_is_reported(self):
        factory = Mock(side_effect=OSError("Wrong DLL architecture"))
        self.assertIn("Wrong DLL architecture", check_native(factory))
