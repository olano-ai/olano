"""Tests for basket pricing. Run them with: python -m unittest -v"""

import unittest

from pricing import basket_total


class BasketTotalTest(unittest.TestCase):
    def test_small_basket_pays_shipping(self):
        self.assertEqual(basket_total([8.99, 6.50]), 19.44)

    def test_member_discount_from_thirty(self):
        # A member's 30.00 basket: 10% off, plus shipping.
        self.assertEqual(basket_total([18.00, 12.00], member=True), 30.95)

    def test_free_shipping_from_forty(self):
        self.assertEqual(basket_total([25.00, 15.00]), 40.00)

    def test_member_large_basket(self):
        self.assertEqual(basket_total([30.00, 20.00], member=True), 45.00)


if __name__ == "__main__":
    unittest.main()
