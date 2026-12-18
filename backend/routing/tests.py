from django.test import SimpleTestCase
from .risk import assess, LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL


class RiskTests(SimpleTestCase):
    def lvl(self, w=0, r=0, s=0, load=20000):
        return assess(w, r, s, load)["level"]

    def test_wind(self):
        self.assertEqual(self.lvl(w=24.9), LOW)
        self.assertEqual(self.lvl(w=25), MODERATE)
        self.assertEqual(self.lvl(w=34.9), MODERATE)
        self.assertEqual(self.lvl(w=35), HIGH)
        self.assertEqual(self.lvl(w=44.9), HIGH)
        self.assertEqual(self.lvl(w=45), SEVERE)
        self.assertEqual(self.lvl(w=54.9), SEVERE)
        self.assertEqual(self.lvl(w=55), NO_TRAVEL)

    def test_rain(self):
        self.assertEqual(self.lvl(r=0.099), LOW)
        self.assertEqual(self.lvl(r=0.10), MODERATE)
        self.assertEqual(self.lvl(r=0.25), HIGH)
        self.assertEqual(self.lvl(r=0.50), SEVERE)
        self.assertEqual(self.lvl(r=1.00), SEVERE)
        self.assertEqual(self.lvl(r=1.01), NO_TRAVEL)

    def test_snow(self):
        self.assertEqual(self.lvl(s=0.49), LOW)
        self.assertEqual(self.lvl(s=0.5), MODERATE)
        self.assertEqual(self.lvl(s=1.0), HIGH)
        self.assertEqual(self.lvl(s=2.0), SEVERE)
        self.assertEqual(self.lvl(s=3.0), SEVERE)
        self.assertEqual(self.lvl(s=3.01), NO_TRAVEL)

    def test_load_rules(self):
        self.assertEqual(self.lvl(w=50, load=30000), SEVERE)
        self.assertEqual(self.lvl(w=50, load=30001), NO_TRAVEL)
        self.assertEqual(self.lvl(w=40, load=40000), HIGH)
        self.assertEqual(self.lvl(w=40, load=40001), SEVERE)
        self.assertEqual(self.lvl(w=55, load=1), NO_TRAVEL)

    def test_worst_of_three(self):
        self.assertEqual(self.lvl(w=10, r=0.3, s=0), HIGH)

