from contextlib import redirect_stderr, redirect_stdout
from importlib.resources import files
from io import StringIO
import json
import os
import unittest
from unittest.mock import Mock, patch

from nightwatch_contour import SnapshotError, get_heatmap_snapshot
from nightwatch_contour.cli import main


def response(status, body=b"", retry_after=None):
    result = Mock(status=status)
    result.getheader.return_value = retry_after
    result.read.return_value = body
    return result


class ClientTests(unittest.TestCase):
    def setUp(self):
        net = patch("nightwatch_contour.client.HTTPSConnection")
        self.open = net.start()
        self.addCleanup(net.stop)
        pause = patch("nightwatch_contour.client.time.sleep")
        self.sleep = pause.start()
        self.addCleanup(pause.stop)
        self.connection = self.open.return_value
        self.demo = files("nightwatch_contour").joinpath("demo.json").read_bytes()

    def test_get_envelope(self):
        self.connection.getresponse.return_value = response(200, self.demo)
        with patch.dict(os.environ, GEX_API_KEY="example"):
            result = get_heatmap_snapshot("demo")
        self.assertEqual(result, json.loads(self.demo))
        self.open.assert_called_once_with("api.yehangshe.com", timeout=3)
        self.connection.request.assert_called_once_with(
            "GET", "/v1/derived/heatmap/DEMO/snapshot", headers={"Authorization": "Bearer example"}
        )
        self.connection.close.assert_called_once()

    def test_local_errors_never_send(self):
        with patch.dict(os.environ, clear=True), self.assertRaises(SnapshotError):
            get_heatmap_snapshot("DEMO")
        with self.assertRaises(ValueError):
            get_heatmap_snapshot("../other", api_key="example")
        self.open.assert_not_called()

    def test_retry_once_then_success(self):
        self.connection.getresponse.side_effect = [response(503), response(200, self.demo)]
        self.assertEqual(get_heatmap_snapshot("DEMO", api_key="example")["data"]["ticker"], "DEMO")
        self.sleep.assert_called_once()
        self.assertEqual(self.connection.close.call_count, 2)

    def test_timeout_is_bounded(self):
        self.connection.request.side_effect = TimeoutError()
        with self.assertRaisesRegex(SnapshotError, "timeout"):
            get_heatmap_snapshot("DEMO", api_key="example")
        self.assertEqual(self.open.call_count, 2)

    def test_rate_limits_auth_and_redirects_never_retry_or_echo_body(self):
        for status in (301, 401, 402, 403, 404, 429, 503):
            with self.subTest(status=status):
                self.open.reset_mock()
                self.connection.getresponse.return_value = response(status, b"sensitive", "30")
                with self.assertRaisesRegex(SnapshotError, str(status)) as caught:
                    get_heatmap_snapshot("DEMO", api_key="secret")
                self.assertNotIn("secret", str(caught.exception))
                self.assertNotIn("sensitive", str(caught.exception))
                self.open.assert_called_once()

    def test_inactive_subscription_is_explained(self):
        self.connection.getresponse.return_value = response(402)
        with self.assertRaisesRegex(SnapshotError, "subscription is active"):
            get_heatmap_snapshot("DEMO", api_key="example")

    def test_invalid_json_and_symbol_mismatch(self):
        for body in (b"?", b'{"data":null}', b"[]", self.demo):
            self.connection.getresponse.return_value = response(200, body)
            with self.assertRaises(SnapshotError):
                get_heatmap_snapshot("SPY", api_key="example")


class CliTests(unittest.TestCase):
    def test_offline_demo(self):
        with patch("nightwatch_contour.cli.get_heatmap_snapshot") as fetch:
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main(["--demo", "--json"]), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["formation"], "range_bound")
            self.assertTrue(result["path"]["thick"])
            fetch.assert_not_called()

    def test_freshness_is_shown_for_files_but_not_the_demo(self):
        path = str(files("nightwatch_contour").joinpath("demo.json"))
        for args, shown in ((["--demo"], False), (["--file", path], True)):
            with self.subTest(args=args), redirect_stdout(StringIO()) as output:
                main(args)
            self.assertEqual("Freshness" in output.getvalue(), shown)

    def test_contract_override(self):
        with redirect_stdout(StringIO()) as output:
            main(["--demo", "--strike", "95", "--direction", "put", "--expiration", "2026-09-25"])
        self.assertIn("95 PUT", output.getvalue())

    def test_bad_arguments_do_not_fetch(self):
        with patch("nightwatch_contour.cli.get_heatmap_snapshot") as fetch:
            for args in (
                ["--strike", "105"],
                ["--direction", "call", "--strike", "nan", "--expiration", "2026-09-25"],
                ["--direction", "put", "--strike", "95", "--expiration", "2026-09-31"],
            ):
                with self.subTest(args=args), self.assertRaises(SystemExit) as error, redirect_stderr(StringIO()):
                    main(["--ticker", "DEMO", *args])
                self.assertEqual(error.exception.code, 2)
            fetch.assert_not_called()
