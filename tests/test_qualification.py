"""Qualification setup must release its allocated worker slot on failure."""
import unittest
from unittest.mock import Mock, patch
from tools.qualify import session
from boptest_bridge.core import BoptestError

class QualificationStartup(unittest.TestCase):
    def test_initialization_failure_stops_allocated_session(self):
        client = Mock()
        client.initialize.side_effect = BoptestError("bad init")
        with patch("tools.qualify.BoptestClient", return_value=client):
            with self.assertRaisesRegex(BoptestError, "bad init"):
                session("http://bench", "fixture", 0, 0, 60)
        client.stop.assert_called_once()

    def test_cleanup_failure_is_reported_with_original_failure(self):
        client = Mock()
        client.initialize.side_effect = BoptestError("bad init")
        client.stop.side_effect = BoptestError("stop refused")
        with patch("tools.qualify.BoptestClient", return_value=client):
            with self.assertRaisesRegex(BoptestError, "bad init.*cleanup failed.*stop refused"):
                session("http://bench", "fixture", 0, 0, 60)
