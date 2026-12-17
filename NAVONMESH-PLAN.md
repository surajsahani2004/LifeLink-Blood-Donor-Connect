# LifeLink · NAVONMESH build plan

**Make the first search work before adding anything else.** A judge should be able to choose **O+** and **Mumbai → Dadar**, see two matching profiles, and understand why each appeared. Then pause one volunteer and repeat the same search.

This is a design for a single laptop and fictional data. Mumbai localities and the two-hour check-in are example product choices. The assigned chit requires search by group and location and a live display of matching profiles.

## 1. Problem understanding

A coordinator has a blood group requested by a blood centre and a place where volunteers are needed. A list of names alone leaves two questions unanswered. Who has recently offered to respond? What can the coordinator do if nobody in that locality has checked in?

**Acceptance test** — Choose a group and locality, run a real query, and show only matching profiles. Changing either input must change the results when the data warrants it. An empty result must be clear.

## 2. Existing solutions and limitations

| Approach | What it offers | Design implication for LifeLink |
| --- | --- | --- |
| [eRaktKosh](https://eraktkosh.mohfw.gov.in/BLDAHIMS/bloodbank/eraktkoshfaq.cnt) | Blood stock, update status and nearby blood banks. | Stock at a centre and a volunteer's current willingness to respond answer different questions. Keep the two separate. |
| [Friends2Support](https://www.friendstosupport.org/) | Search by group and geography. Its [registration form](https://friendstosupport.org/register) includes availability and permission to display a name and telephone number. | Basic filters and an availability flag already exist. Demonstrate automatic expiry, an explanation on each card and a search without published phone numbers. |
| A forwarded group message | A quick way to reach a community. | An old forward can circulate after availability changes. In LifeLink, each search checks the current record. |

These comparisons motivate the design. They do not establish that any one feature is unique worldwide.

## 3. Proposed solution

Give volunteers a short, renewable **“I can respond”** window. One click records the current server time. **Pause** clears it. After two hours, a profile drops out on the next search automatically. No scheduled job is needed.

> **Mira · O+ · Dadar, Mumbai**  
> Checked in 10 minutes ago · Same locality · Exact group

When Dadar has no AB- result, offer **Search all Mumbai for AB-**. Never silently change the geography or suggest a different blood group. If the whole city is empty, say so and suggest contacting the treating hospital or blood centre.

## 4. Selling points and practical impact

- **Visible control.** Pause and recheck the same query to prove the volunteer controls visibility.
- **Explainable results.** Show the group, locality and age of the check-in. No opaque score or training data is needed.
- **Useful next action.** Widen one geographic boundary without changing the request. Avoid GPS, precise addresses and invented travel times.

Measure seconds from opening the search to the first correct shortlist, then count incorrect and stale cards. Aim for under 20 seconds and zero mismatches in a rehearsal. These are test targets. A real-world pilot would also need to measure actual replies.

## 5. MVP priorities

| Order | Deliverable | Completion check |
| --- | --- | --- |
| 1 · Required | Eight group choices, city and locality selectors, search, count, cards and a clear empty state | O+ in Dadar and AB- in Dadar give different, correct results. |
| 2 · Differentiator | Expiry, check-in age and a clearly labelled **Donor demo** for Mira | Pause, search, check in, search. The count goes 2 → 1 → 2. |
| 3 · Recovery | Explicit citywide search | The AB- search goes from zero in Dadar to one in Mumbai. |
| 4 · Only with spare time | A simulated request and acknowledgement in a second view | Label it as a local simulation. Never imply a real message was sent. |

Keep real contact, public accounts, maps, SMS, compatibility prediction and generative AI out of the core. Exact filters are sufficient, and there is no labelled response history to justify a prediction model.

## 6. Technology stack

Use HTML, CSS and browser JavaScript for two small views. Use Python 3 with `http.server`, `urllib.parse`, `json`, `sqlite3` and `unittest`. These require no package installation on the inspected laptop. Bind to `127.0.0.1` for the local demo. Use local assets so the search works offline.

## 7. System architecture

```mermaid
flowchart LR
    S[Find donors] -->|GET /api/donors| H[Local Python server]
    D[Donor demo] -->|POST /api/demo/availability| H
    H --> V[Validate inputs and read server clock]
    V --> Q[Matching and update functions]
    Q <--> DB[(SQLite in memory)]
    H -->|JSON| S
```

- `app.py` starts a single-threaded `HTTPServer`, serves only the named UI files, and returns JSON. Keep one SQLite connection open for the server lifetime. Separate in-memory connections would lose the shared state.
- `donors.py` creates and seeds the table once, validates filters, runs parameterized queries and updates the demo volunteer. Pass the clock value into these functions so tests can freeze time.
- `static/index.html`, `static/app.js` and `static/styles.css` render selectors, result cards and the donor view. Use `URLSearchParams` so O+ travels as `O%2B`. Use `textContent` for profile text. Clear stale cards on a failed request and show a retry action.
- Send a search such as `GET /api/donors?group=O%2B&city=Mumbai&area=Dadar&scope=area`. Accept only one of the eight groups, a valid city/area pair and a known scope (`area` or `city`). Return 400 for invalid filters and 200 with an empty list for a valid search with no matches.
- Accept only `check_in` or `pause` on the demo POST route. Bind it to Mira on the server. Rerun the previous search after a successful update. A separate tab can use **Search** again. Real accounts would require authentication and ownership checks.

## 8. Database design

One row per fictional volunteer. A nullable check-in timestamp represents both the last check-in and a pause. Store UTC Unix seconds. Use a fixed 7,200-second display window and reject future timestamps. Medical eligibility and compatibility testing belong to the blood centre. See [WHO blood safety guidance](https://www.who.int/news-room/fact-sheets/detail/blood-safety-and-availability/).

```sql
CREATE TABLE donors (
    id INTEGER PRIMARY KEY,
    alias TEXT NOT NULL,
    blood_group TEXT NOT NULL CHECK (
        blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')
    ),
    city TEXT NOT NULL,
    area TEXT NOT NULL,
    checked_in_at INTEGER
);
```

Use named parameters. Pass the original area even when widening to the city. This lets local volunteers sort first.

```sql
SELECT id, alias, blood_group, city, area,
       (:now - checked_in_at) / 60 AS minutes_ago
FROM donors
WHERE blood_group = :group AND city = :city
  AND (:scope = 'city' OR (:scope = 'area' AND area = :area))
  AND checked_in_at > :now - 7200 AND checked_in_at <= :now
ORDER BY (area = :area) DESC, checked_in_at DESC, id ASC;
```

**Rehearsal dataset** — Set times relative to server startup. A dash in the age column means SQL `NULL`.

| ID | Alias | Group | City | Area | Minutes ago |
| --- | --- | --- | --- | --- | ---: |
| 1 | Mira | O+ | Mumbai | Dadar | 10 |
| 2 | Kabir | O+ | Mumbai | Dadar | 35 |
| 3 | Tara | O+ | Mumbai | Dadar | — |
| 4 | Dev | O+ | Mumbai | Dadar | 120 |
| 5 | Ravi | O- | Mumbai | Dadar | 5 |
| 6 | Noor | AB- | Mumbai | Parel | 15 |
| 7 | Isha | O+ | Mumbai | Bandra | 2 |
| 8 | Sam | AB- | Pune | Kothrud | 4 |
| 9 | Avi | A+ | Mumbai | Parel | 7 |
| 10 | Zoya | A- | Mumbai | Bandra | 20 |
| 11 | Jai | B+ | Mumbai | Parel | 30 |
| 12 | Leela | B- | Mumbai | Dadar | 25 |

## 9. Implementation roadmap

Choose the column that fits the time left. The shorter schedule starts at 10:40 AM and protects the final 30 minutes. Follow the rows in order if working solo. For a team, split the interface, matching logic, and testing/documentation, and agree on response fields first.

| Full 270 minutes | Starting at 10:40 | Deliverable |
| --- | --- | --- |
| 9:30–9:45 | 10:40–10:50 | Check fresh repository, agree on the search and expected cards, boot the server. |
| 9:45–10:30 | 10:50–11:20 | Seed SQLite and prove the O+ and AB- queries. |
| 10:30–11:15 | 11:20–11:55 | Wire the browser to the API. Show profiles and zero results. Push this working milestone. |
| 11:15–12:00 | 11:55–12:25 | Add Mira's pause and check-in controls, plus age and reason text. |
| 12:00–12:30 | 12:25–12:40 | Add city expansion. Check positive and negative signs. |
| 12:30–1:00 | 12:40–1:05 | Run tests and fix failures. Test offline and restart from a clean session. |
| 1:00–1:30 | 1:05–1:30 | Freeze features, complete README, capture fallback evidence, rehearse and push. |
| 1:30–2:00 | 1:30–2:00 | Check demo order, verify judge access, submit the URL by 1:45 and confirm receipt before 2. |

If the search is still broken at noon, drop the optional request flow and city expansion first. Preserve the required search, card accuracy, empty state, tests and submission time.

## 10. Testing strategy

**Already checked during planning** — The SQL above ran in SQLite against the 12 rows in this document. It returned the expected results in 16 matching scenarios, including pause, renewal, expiry, ties and cross-city exclusions. The schema also rejected an invalid blood group. These checks cover the proposed query only. Browser behaviour, HTTP validation and the application test suite remain to be implemented and verified.

Use a fixed clock in `tests/test_donors.py` and reset the in-memory database for each test. Run `python -m unittest discover -s tests -v` after implementing the suite.

| Check | Expected result |
| --- | --- |
| O+ / Dadar | Mira, Kabir in order. Exclude paused Tara, expired Dev, O- Ravi and Bandra's Isha. |
| O- / Dadar and O+ / Bandra | Ravi alone, then Isha alone. Both filters are active. |
| AB- / Dadar → Mumbai | Empty, then Noor alone. Exclude Sam in Pune. |
| O+ / Dadar → Mumbai | Mira, Kabir, Isha. Locality beats recency. |
| Check-in ages 7,199 s, 7,200 s, future and NULL | Only the first is visible. Equal timestamps sort by ID. |
| Pause Mira, refresh, check in, search | One result persists on refresh, then two return. |
| Missing group, X+, invalid locality pair or scope | HTTP 400. No previous results remain on screen. |
| Browser and failure drill | Verify O+ encoding, keyboard use and narrow screen. Stop server, verify retry, restart offline and repeat the first search. |

## 11. GitHub documentation and submission

The [README draft](README.md) describes expected behaviour. Before submission, replace its design status with what works, run the documented setup from a fresh checkout, record actual test results, add one synthetic screenshot, and name each contributor and their work. Keep secrets and personal data out of commits.

Use real milestone commits as each part works, for example `Filter seeded volunteers by group and locality`, `Add pause and timed check-in` and `Test expiry and document the demo`. Push early enough to fix access issues.

According to the supplied NAVONMESH rulebook, pp. 3–7, the repository must be created after 9:30 AM, the core developed during the event, and every teammate able to explain their work, including AI-assisted work. Verify the final commit and judge access at [the project repository](https://github.com/surajsahani2004/LifeLink-Blood-Donor-Connect). Push and submit its URL through the designated channel **before 2:00 PM**. Stop all project changes at 2:00 PM.

The four judging categories are each worth five marks. Show the problem and your design choice, a correct live search, readable implementation with tests, and practical value with honest limits.

## 12. Five-minute live demonstration

Start a fresh local session shortly before presenting so the fictional check-ins are recent. Keep the browser at the search view. Have a screenshot or recording ready as supporting evidence if the live demo fails. The rulebook still requires a live demonstration.

| Clock | Presenter cue |
| --- | --- |
| 0:00–0:30 | “A coordinator in Dadar has been asked to find O+ volunteers. Which people have said recently that they can respond?” |
| 0:30–1:15 | Select O+, Mumbai, Dadar. Search. Read Mira and Kabir's cards and the reasons they appear. |
| 1:15–2:15 | Pause Mira. Repeat the same search. Point to Kabir alone. Check Mira back in and show the count returning to two. |
| 2:15–3:00 | Change to AB-. Show zero results in Dadar. Expand to Mumbai. Point out Noor in Parel and the unchanged group. |
| 3:00–3:40 | Explain the group, place and time conditions. Show one passing boundary test if implemented. |
| 3:40–4:00 | “This helps a coordinator shortlist recent volunteers. A blood centre still checks eligibility and compatibility.” |
| 4:00–5:00 | Leave the result visible and take questions. End within five minutes, including questions. |

**Likely question — Why two hours?** It is a configurable visibility window for this prototype. A pilot could compare reply rates against how often volunteers have to renew.

**Likely question — Why no AI?** The criteria are explicit and testable. A prediction model would need consented, representative response data and a measured advantage over this baseline.

**Likely question — Can I contact Noor?** The prototype demonstrates discovery using fictional people. A real pilot would need verified access and a private request that the volunteer can accept or decline.
