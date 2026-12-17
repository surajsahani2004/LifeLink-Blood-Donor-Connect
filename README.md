# LifeLink · Blood Donor Connect

A NAVONMESH healthcare prototype for finding volunteers by exact blood group and Mumbai locality. A fresh demo starts with 32 fictional donors across 12 localities, including 28 recent check-ins.

**For demonstration only.** No real people are contacted. Do not enter patient information or real donor details. Availability indicates willingness to respond. Only licensed blood centres determine eligibility and compatibility.

![LifeLink dashboard with Dadar donor cards and search controls](docs/dashboard.png)

## Run on Windows

Use Python 3.10 or newer and a browser with JavaScript and first-party cookies enabled. From PowerShell in the repository folder, run the following command.

```powershell
python app.py
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/). Use **Ctrl+C** in the terminal to stop the server. If the port is busy, run `python app.py --port 8080` and visit [http://127.0.0.1:8080/](http://127.0.0.1:8080/). The Windows Python launcher also works with `py -3 app.py`.

The local version uses Python's standard library and built-in SQLite. There is no installation step, API key or internet requirement. Open the server URL instead of double-clicking the HTML file. The optional [eRaktKosh blood stock link](https://eraktkosh.mohfw.gov.in/BLDAHIMS/bloodbank/stockAvailability.cnt) opens an external site and needs internet access.

## Try the demo

Use **Reset demo** in the footer to restore the starting records and check-in times. Confirming clears changes for the current browser session.

| Step | Expected result |
| --- | --- |
| Select **O+**, **Dadar, Mumbai** and **Search donors**. | Mira S. and Kabir R. appear in distance order. |
| Open Mira's **View profile**. | **Why this donor matches** explains the group, locality, estimated distance and current availability. |
| Choose **Pause**. Go to **Donors**, check Mira in for two hours and return to **Dashboard**. | The O+ result count changes from 2 to 1 and back to 2. |
| Search for **AB-** in Dadar, then select **Search all Mumbai for AB-**. | The local search is empty. The citywide search shows Noor A. in Parel. |
| Select **Simulate request** on Noor's card, choose a fictional hospital, units, urgency and required date, then confirm. | **Requests** shows a pending entry. Accept it and close it to demonstrate the status history. |
| Choose **Register donor** and try a fictional alias, group and locality. | Consent is required. Registration starts a two-hour check-in and opens the matching search. |
| Switch to **Map** and expand to Mumbai. Select a highlighted locality. | The cards filter to that locality. Open a profile from the map list. |
| Visit **Analytics**. | See the percentage of all registered donors currently available, plus breakdowns by group and locality. A fresh session starts at 87.5% (28 of 32). |

The [five-minute cue sheet](LifeLink-Demo.pdf) covers the main demonstration. Use **Donors** for the volunteer controls. The original [planning notes](NAVONMESH-PLAN.md) predate the expanded implementation.

## Matching and simulation rules

- **Search** uses the exact selected ABO and Rh label. The initial **All blood groups** choice is for browsing. Expanding to Mumbai only removes the locality restriction.
- **Distance** uses the Haversine formula from the selected locality centre. Sample records have fictional offsets. New registrations use the locality centre, which the interface labels explicitly. The offline schematic groups results by locality and never requests GPS coordinates. Distances are approximate straight-line estimates.
- **Search radius** defaults to **Locality only**. Choose **Within 5 km**, **Within 10 km** or **Within 20 km** next to the sort control to include other Mumbai localities within that radius. The filter uses unrounded distances from the selected locality centre, including the boundary. Choose **All Mumbai** for unrestricted citywide results. The exact group filter stays in effect.
- **Ranking** sorts by shortest distance, then newest check-in and ID for ties. **Most recent** changes the primary sort to check-in time.
- **Availability** requires a check-in age of at least zero and less than 7,200 seconds. Pause removes the donor from search immediately. The server applies this rule on every query. Each result card shows a live countdown and the remaining fraction of its two-hour window. The browser updates these every second using the server time as a reference. The active page refreshes at the next expiry or within 30 seconds, and again when it regains visibility.
- **Requests** support one open simulation per donor. The form uses fictional hospitals, 1–99 whole units, Routine, Urgent or Critical urgency, and a required date of today or later in Mumbai. These are demo controls. Pending requests can be accepted, declined or cancelled. Pending requests expire if the donor pauses or times out. Accepted requests may be closed or cancelled. The navigation badge counts pending requests. The active total also includes accepted requests.
- **Privacy** relies on fictional data and separate temporary demo sessions. The same browser can demonstrate both roles. There are no real accounts, contact details, hospital integrations, SMS messages or medical recommendations.

## Test

```powershell
python -m unittest discover -s tests -v
```

The 25 automated tests cover exact matching, Rh signs, Haversine distances, radius boundaries, tie-breaking, expiry, overall availability, consent, aliases, pause/reactivation, simulated request details and transitions, Mumbai dates, static assets, session isolation, API validation and reset. Tests use fresh in-memory databases and a controlled clock.

## Deploy from GitHub to Render

The included [render.yaml](render.yaml) defines a Python web service. The production server dependency is pinned in [requirements.txt](requirements.txt). The local Windows command still works without installing it.

After reviewing the application and publishing the approved files to GitHub, choose one deployment method.

1. **Configuration from the repository** — In Render, select **New → Blueprint**, connect the GitHub repository, choose the branch containing `render.yaml`, review the free web service configuration and apply it.
2. **Manual web service** — Select **New → Web Service**, connect the GitHub repository and use the following settings.

| Render setting | Value |
| --- | --- |
| Runtime | Python 3 |
| Root directory | Leave blank for the repository root |
| Python version | The included `.python-version` selects Python 3.13 |
| Build command | `pip install -r requirements.txt` |
| Start command | `waitress-serve --listen=0.0.0.0:$PORT --url-scheme=https --max-request-body-size=4096 app:app` |
| Health check path | `/healthz` |
| Instances | One |
| Secrets | None |

Render supplies `PORT`. Waitress serves the same WSGI application as the local server. The HTTPS setting supports Render's TLS termination and secure demo cookies. Use the generated HTTPS URL to check `/healthz` for `{"status":"ok"}`, then run the O+ and pause demonstration. Open a private browser window to confirm a separate session.

**Storage limits** — SQLite runs in memory for each browser session. Refreshing retains changes while the session is live. Restarting, redeploying or spinning down the service clears them. The app removes sessions after four hours of inactivity and keeps up to 128 sessions, evicting the least recently used when full. A persistent multi-user service would require a separate design for access control and shared storage. See [Render web services](https://render.com/docs/web-services), [Python versions](https://render.com/docs/python-version) and [free service limits](https://render.com/docs/free).

## Source guide

| File | Responsibility |
| --- | --- |
| `app.py` | WSGI routes, browser sessions, static files, health check and loopback server |
| `donors.py` | SQLite schema, seed data, validation, matching and request lifecycle |
| `static/index.html`, `static/styles.css` | Responsive dashboard, navigation and forms |
| `static/app.js` | Search, profiles, availability, simulation, offline map and analytics |
| `static/icons.js`, `static/*.svg` | Local icons, logo and Mumbai illustration |
| `tests/` | Database and web application tests |
