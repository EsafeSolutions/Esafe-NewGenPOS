import unittest

from esafepos.pos_charges import clean_charges


class ChargeTests(unittest.TestCase):
    def test_percentage_and_fixed_charges(self):
        rows = clean_charges([dict(label="VAT", account="Tax", amount=18, kind="Percent", enabled=True),
                              dict(label="Transportation", account="Delivery", amount=50, kind="Fixed")])
        self.assertEqual(rows[0]["amount"], 18)
        self.assertFalse(rows[1]["enabled"])

    def test_invalid_amounts(self):
        for amount in (-1, 101, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                clean_charges([dict(label="VAT", account="Tax", amount=amount, kind="Percent")])

    def test_missing_account_and_label(self):
        for row in (dict(label="VAT"), dict(account="Tax")):
            with self.assertRaises(ValueError):
                clean_charges([row])

    def test_charge_limit(self):
        with self.assertRaises(ValueError):
            clean_charges([{}] * 31)


if __name__ == "__main__":
    unittest.main()
