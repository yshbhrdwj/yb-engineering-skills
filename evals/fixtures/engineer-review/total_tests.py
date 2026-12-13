import unittest

from total import total_cents


class TotalTests(unittest.TestCase):
    def test_explicit_positive_fee(self):
        self.assertEqual(total_cents([100, 250], 25), 375)
