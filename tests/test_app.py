import io
import json
import unittest
from wsgiref.util import setup_testing_defaults

from app import LifeLink, FILES


class WebTest(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000
        self.app = LifeLink(lambda: self.now)
        self.addCleanup(self.app.close)
        self.search = "/api/donors?group=O%2B&area=Dadar&scope=area"

    def call(self, url, body=None, cookie="", origin="https://example.onrender.com"):
        path, _, query = url.partition("?")
        payload = json.dumps(body).encode()
        env = {"PATH_INFO": path, "QUERY_STRING": query, "HTTP_COOKIE": cookie,
               "REQUEST_METHOD": "POST" if body is not None else "GET",
               "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(payload)),
               "HTTP_HOST": "example.onrender.com", "HTTP_ORIGIN": origin,
               "wsgi.url_scheme": "https", "wsgi.input": io.BytesIO(payload)}
        setup_testing_defaults(env)
        def start_response(status, headers):
            self.status = int(status.split()[0])
            self.headers = dict(headers)
        result = b"".join(self.app(env, start_response))
        if self.headers["Content-Type"].startswith("application/json"):
            return json.loads(result)
        return result

    def test_health_and_static_files(self):
        self.assertEqual(self.call("/healthz"), {"status": "ok"})
        for path in FILES:
            self.assertTrue(self.call(path))
            self.assertEqual(self.status, 200)
        self.assertFalse(self.app.sessions)
        self.call("/donors.py")
        self.assertEqual(self.status, 404)

    def test_isolation_and_restart(self):
        self.assertEqual(len(self.call(self.search)["matches"]), 2)
        header = self.headers["Set-Cookie"]
        for setting in ("Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(setting, header)
        session = header.split(";")[0]
        self.call("/api/availability", {"id": 1, "action": "pause"}, session)
        self.assertEqual(self.status, 200)
        self.assertEqual(len(self.call(self.search, cookie=session)["matches"]), 1)
        self.assertEqual(len(self.call(self.search)["matches"]), 2)
        self.now += 14400
        self.assertEqual(len(self.call(self.search, cookie=session)["matches"]), 2)

    def test_bad_queries_and_post(self):
        self.call(self.search)
        session = self.headers["Set-Cookie"].split(";")[0]
        for url in ["/api/donors", self.search.replace("%2B", "+"), self.search + "&scope=city"]:
            self.call(url)
            self.assertEqual(self.status, 400)
        for value in [True, -12, "12", [], 2**65]:
            self.call("/api/availability", {"id": value, "action": "pause"}, session)
            self.assertEqual(self.status, 400)
        self.call("/api/register", {}, session, origin="https://other.example")
        self.assertEqual(self.status, 403)

    def test_confirmed_reset(self):
        self.call(self.search)
        session = self.headers["Set-Cookie"].split(";")[0]
        self.call("/api/availability", {"id": 1, "action": "pause"}, session)
        self.call("/api/reset", {}, session)
        self.assertEqual(self.status, 400)
        self.assertEqual(len(self.call(self.search, cookie=session)["matches"]), 1)
        self.call("/api/reset", {"confirm": True}, session)
        self.assertEqual(len(self.call(self.search, cookie=session)["matches"]), 2)

    def test_registration_and_simulated_request(self):
        self.call(self.search)
        session = self.headers["Set-Cookie"].split(";")[0]
        d = self.call("/api/register", {"alias":"Pia V.", "area":"Dadar",
                                        "group":"O+", "consent":True}, session)
        r = self.call("/api/requests", {"donor": d["id"], "area":"Dadar"}, session)
        self.call("/api/requests/status", {"id": r["id"], "status":"Accepted"}, session)
        state = self.call(self.search, cookie=session)
        self.assertEqual(state["requests"][0]["status"], "Accepted")
        self.assertEqual(len(state["matches"]), 3)

    def test_browser_radius_options_and_invalid_queries(self):
        url = self.search.replace("scope=area", "scope=city")
        for km in [5, 10, 20]:
            state = self.call(url + f"&radius={km}")
            self.assertEqual(self.status, 200)
            self.assertTrue(state["matches"])
            self.assertTrue(all(d["group"] == "O+" and d["distance"] <= km for d in state["matches"]))
        for suffix in ("", "0", "-1", "12", "5.0", "5&radius=10"):
            self.call(url + "&radius=" + suffix)
            self.assertEqual(self.status, 400)
        self.call(self.search + "&radius=10")
        self.assertEqual(self.status, 400)

    def test_simulation_details_survive_status_change_and_refresh(self):
        state = self.call(self.search)
        session = self.headers["Set-Cookie"].split(";")[0]
        for request in state["requests"]:
            self.assertIn(request["hospital"], state["hospitals"])
            self.assertIn(request["urgency"], state["urgencies"])
            self.assertGreater(request["units"], 0)
            self.assertGreaterEqual(request["required_date"], state["today"])
        details = {"hospital": state["hospitals"][2], "units": 4,
                   "urgency": "Critical", "required_date": "2030-01-02"}
        created = self.call("/api/requests", {"donor": 1, "area": "Dadar", **details}, session)
        for status in ["Pending", "Accepted", "Closed"]:
            if status != "Pending":
                self.call("/api/requests/status", {"id": created["id"], "status": status}, session)
            rows = self.call(self.search, cookie=session)["requests"]
            saved = next(r for r in rows if r["id"] == created["id"])
            self.assertEqual(saved["status"], status)
            self.assertEqual({key: saved[key] for key in details}, details)

    def test_simulated_request_rejects_bad_fields(self):
        self.call(self.search)
        session = self.headers["Set-Cookie"].split(";")[0]
        for invalid in ({"hospital": "Unlisted"}, {"hospital": None}, {"urgency": "Unknown"},
                        {"units": 0}, {"units": -1}, {"units": 1.5}, {"units": True},
                        {"units": 100}, {"required_date": "2000-01-01"}, {"required_date": ""},
                        {"required_date": "2030-02-30"}, {"required_date": None}):
            with self.subTest(fields=invalid):
                self.call("/api/requests", {"donor": 1, "area": "Dadar", **invalid}, session)
                self.assertEqual(self.status, 400)
        self.assertEqual(len(self.call(self.search, cookie=session)["requests"]), 4)
