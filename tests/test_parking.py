import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parking


class ParkingRulesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        parking.DATABASE = Path(self.temp.name) / "parking.sqlite3"
        parking.initialize()
        self.db_context = parking.database(write=True)
        self.db = self.db_context.__enter__()

    def tearDown(self):
        self.db_context.__exit__(None, None, None)
        self.temp.cleanup()

    def register(self, plate="TS09AB1234", phone="9876543210", category="Student", vehicle_type="Car"):
        return parking.register(self.db, {
            "name": "Test Owner", "phone": phone, "category": category,
            "plate": plate, "vehicle_type": vehicle_type
        })

    def test_register_and_allocate_then_release_slot(self):
        self.register()
        result = parking.check_in(self.db, {"plate": "TS09AB1234", "use_pass": False})
        self.assertIn("Assigned", result["message"])
        with self.assertRaises(ValueError):
            parking.check_in(self.db, {"plate": "TS09AB1234", "use_pass": False})
        checkout = parking.check_out(self.db, {"plate": "TS09AB1234"})
        self.assertIn("Slot", checkout["message"])
        second = parking.check_in(self.db, {"plate": "TS09AB1234", "use_pass": False})
        self.assertIn("Assigned", second["message"])

    def test_duplicate_vehicle_registration_is_rejected(self):
        self.register()
        with self.assertRaises(ValueError):
            self.register(phone="9876543211")

    def test_capacity_cannot_remove_occupied_bay(self):
        self.register()
        parking.check_in(self.db, {"plate": "TS09AB1234", "use_pass": False})
        with self.assertRaises(ValueError):
            parking.resize_zone(self.db, {
                "zone": "A",
                "capacity": {"Two-wheeler": 0, "Four-wheeler": 0, "Large vehicle": 0}
            })

    def test_expired_pass_is_logged(self):
        self.register()
        self.db.execute(
            "INSERT INTO passes(plate, plan, starts, expires, price) VALUES (?, ?, ?, ?, ?)",
            ("TS09AB1234", "Monthly", "2020-01-01", "2020-02-01", 300)
        )
        result = parking.check_in(self.db, {"plate": "TS09AB1234", "use_pass": True})
        self.assertTrue(result["notice"])
        count = self.db.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        self.assertEqual(count, 1)

    def test_pass_choice_must_be_boolean(self):
        self.register()
        with self.assertRaises(ValueError):
            parking.check_in(self.db, {"plate": "TS09AB1234", "use_pass": "false"})

    def test_manual_incident_requires_registered_vehicle_and_known_reason(self):
        self.register()
        result = parking.log_incident(self.db, {
            "plate": "TS09AB1234", "reason": "Blocked access"
        })
        self.assertIn("recorded", result["message"])
        with self.assertRaises(ValueError):
            parking.log_incident(self.db, {
                "plate": "TS09AB1234", "reason": "made up reason"
            })


if __name__ == "__main__":
    unittest.main()
