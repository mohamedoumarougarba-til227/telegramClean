import os
import tempfile
import unittest
from datetime import datetime, timezone

# Keep test artifacts out of the user's real Telegram session directory.
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'LOCALAPPDATA': tmp}):
    from cleaner import cutoff, old, tokens, csv_safe

class RuleTests(unittest.TestCase):
    def test_threshold(self):
        threshold = datetime(2026, 5, 28, tzinfo=timezone.utc)
        self.assertTrue(old(datetime(2026, 5, 28), threshold))
        self.assertFalse(old(datetime(2026, 5, 29), threshold))
        self.assertFalse(old(None, threshold))
        self.assertLess(cutoff(6), datetime.now(timezone.utc))

    def test_exceptions(self):
        self.assertEqual(tokens(' @Bot, Nom ; 123\n@BOT'), {'bot', 'nom', '123'})

    def test_csv(self):
        for value in ('=1+1', '+x', '-x', '@x', '  =x'):
            self.assertEqual(csv_safe(value), "'" + value)
        self.assertEqual(csv_safe('Bonjour'), 'Bonjour')

if __name__ == '__main__':
    unittest.main()
