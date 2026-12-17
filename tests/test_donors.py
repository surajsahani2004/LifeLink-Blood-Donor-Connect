import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import donors as api


class DirectoryTest(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000
        self.db = api.create_database(self.now)
        self.addCleanup(self.db.close)

    def find(self, group="O+", area="Dadar", scope="area"):
        return api.search(self.db, group, area, scope, self.now)

    def test_exact_search_and_rh(self):
        self.assertEqual([d["id"] for d in self.find()], [1, 2])
        self.assertEqual([d["id"] for d in self.find("O-")], [5])
        self.assertEqual([d["id"] for d in self.find(area="Bandra")], [7])
        self.assertEqual(len(self.find("all")), 6)

    def test_city_fallback_keeps_group(self):
        self.assertEqual(self.find("AB-"), [])
        results = self.find("AB-", scope="city")
        self.assertEqual([d["alias"] for d in results], ["Noor A."])
        self.assertEqual([d["id"] for d in self.find(scope="city")], [1, 2, 7])

    def test_rejects_invalid_filters(self):
        for args in [("X+",), ("O+", "Pune"), ("O+", "Dadar", "any"), ("",)]:
            with self.assertRaises(api.ValidationError):
                self.find(*args)

    def test_haversine(self):
        self.assertEqual(api.haversine((19, 72), (19, 72)), 0)
        self.assertAlmostEqual(api.haversine((0, 0), (0, 1)), 111.195, places=3)
        self.assertAlmostEqual(api.haversine((0, 179), (0, -179)), 222.39, places=2)

    def test_nearest_before_recent_and_stable_ties(self):
        rows = self.find("all", scope="city")
        distances = [d["distance"] for d in rows]
        self.assertEqual(distances, sorted(distances))
        self.db.execute("UPDATE donors SET north=0,east=0 WHERE id IN (1,2)")
        api.set_availability(self.db, 2, "check_in", self.now)
        self.assertEqual(self.find()[0]["id"], 2)
        api.set_availability(self.db, 1, "check_in", self.now)
        self.assertEqual(self.find()[0]["id"], 1)

    def test_two_hour_boundary_and_future(self):
        for age, expected in [(7199, 2), (7200, 1), (-1, 1)]:
            self.db.execute("UPDATE donors SET checked_in_at=? WHERE id=1", (self.now-age,))
            self.assertEqual(len(self.find()), expected)

    def test_pause_reactivation(self):
        api.set_availability(self.db, 1, "pause", self.now)
        self.assertEqual([row["id"] for row in self.find()], [2])
        api.set_availability(self.db, 1, "check_in", self.now)
        self.assertEqual(len(self.find()), 2)
        self.assertEqual(self.find()[0]["expires"], self.now + 7200)

    def test_registration_needs_consent_and_excludes_contacts(self):
        fields = {"alias": "Riya K.", "group": "O+", "area": "Dadar", "consent": True}
        for invalid in [dict(consent=False), dict(consent="true"), dict(group="X+"),
                        dict(alias="9876543210"), dict(area="Delhi"), dict(alias="<script>")]:
            with self.assertRaises(api.ValidationError):
                api.register(self.db, fields | invalid, self.now)
        uid = api.register(self.db, fields, self.now)
        self.assertEqual(self.find()[0]["id"], uid)
        with self.assertRaises(api.ValidationError):
            api.register(self.db, fields, self.now)

    def test_no_contact_or_individual_coordinates_in_response(self):
        response = api.dashboard(self.db, "all", "Dadar", "area", self.now)
        for row in response["directory"]:
            self.assertEqual(set(row), {"id", "alias", "group", "area", "checked",
                                        "expires", "status", "distance"})

    def test_request_transitions(self):
        rid = api.create_request(self.db, 1, "Parel", self.now)
        for bad in ["Closed", "Fake"]:
            with self.assertRaises(api.ValidationError):
                api.update_request(self.db, rid, bad, self.now)
        with self.assertRaises(api.ValidationError):
            api.create_request(self.db, 1, "Dadar", self.now)
        api.update_request(self.db, rid, "Accepted", self.now)
        api.update_request(self.db, rid, "Closed", self.now)
        with self.assertRaises(api.ValidationError):
            api.update_request(self.db, rid, "Accepted", self.now)
        for status in ("Declined", "Cancelled"):
            rid = api.create_request(self.db, 1, "Dadar", self.now)
            api.update_request(self.db, rid, status, self.now)

    def test_pending_requests_expire(self):
        rid = api.create_request(self.db, 1, "Dadar", self.now)
        self.now += 6600  # Mira started ten minutes before the fixture time.
        state = api.dashboard(self.db, "all", "Dadar", "area", self.now)
        self.assertEqual(next(r for r in state["requests"] if r["id"] == rid)["status"], "Expired")
        with self.assertRaises(api.ValidationError):
            api.create_request(self.db, 1, "Dadar", self.now)

    def test_pause_ends_pending_before_renewal(self):
        rid = api.create_request(self.db, 1, "Dadar", self.now)
        api.set_availability(self.db, 1, "pause", self.now)
        api.set_availability(self.db, 1, "check_in", self.now)
        with self.assertRaises(api.ValidationError):
            api.update_request(self.db, rid, "Accepted", self.now)

    def test_radii_use_selected_centre_and_keep_exact_group(self):
        for radius, count in [(5, 2), (10, 4), (20, 24)]:
            with self.subTest(radius=radius):
                rows = api.search(self.db, "all", "Colaba", "city", self.now, radius)
                self.assertEqual(len(rows), count)
                self.assertTrue(all(d["distance"] <= radius for d in rows))
        near = api.search(self.db, "AB-", "Dadar", "city", self.now, 5)
        self.assertEqual([d["area"] for d in near], ["Parel"])
        self.assertEqual(api.search(self.db, "AB-", "Colaba", "city", self.now, 5), [])

    def test_radius_is_inclusive_without_rounding(self):
        with patch.object(api, "haversine", side_effect=[5, 5.001, 4.999]):
            rows = api.search(self.db, "O+", "Dadar", "city", self.now, 5)
        self.assertEqual([r["distance"] for r in rows], [4.999, 5])

    def test_percentage_tracks_full_directory_even_for_empty_search(self):
        def percentage():
            return api.dashboard(self.db, "AB-", "Dadar", "area", self.now)["availability_percent"]
        self.assertEqual(percentage(), 87.5)
        api.set_availability(self.db, 1, "pause", self.now)
        self.assertEqual(percentage(), 84.4)
        api.set_availability(self.db, 1, "check_in", self.now)
        self.assertEqual(percentage(), 87.5)
        self.now += api.WINDOW
        self.assertEqual(percentage(), 0)

    def test_countdown_and_pending_end_at_exact_expiry(self):
        rid = api.create_request(self.db, 1, "Dadar", self.now)
        self.now += 6599
        self.assertEqual(self.find()[0]["expires"] - self.now, 1)
        self.now += 1
        self.assertEqual(self.find(), [])
        state = api.dashboard(self.db, "all", "Dadar", "area", self.now)
        self.assertIsNone(state["directory"][0]["expires"])
        self.assertEqual(next(r for r in state["requests"] if r["id"] == rid)["status"], "Expired")

    def test_mumbai_midnight_changes_required_date(self):
        midnight = int(datetime(2026, 12, 17, 18, 30, tzinfo=timezone.utc).timestamp())
        self.assertEqual(api.today(midnight - 1).isoformat(), "2026-12-17")
        self.assertEqual(api.today(midnight).isoformat(), "2026-12-18")
