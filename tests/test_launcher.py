import unittest
from unittest.mock import MagicMock, patch

from run import open_pages


class LauncherTests(unittest.TestCase):
    @patch("run.webbrowser.open_new_tab")
    @patch("run.urlopen")
    def test_opens_both_pages_once_after_startup(self, health, open_tab):
        server = MagicMock()
        server.poll.return_value = None
        ready = MagicMock()
        ready.__enter__.return_value.read.return_value = b"ok"
        health.side_effect = [ConnectionRefusedError(), ready]
        base = "http://127.0.0.1:9000"
        open_pages(server, base)
        self.assertEqual([call.args[0] for call in open_tab.call_args_list],
                         [base + "/", base + "/checkout"])
