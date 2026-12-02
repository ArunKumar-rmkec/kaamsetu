# KaamSetu v2 progress

Step 1 of the prototype build (rings + paid trial days). Later runs still own voice, telephony, WhatsApp, IVR, e-KYC and tiered verification.

## Done

- Priority radius for seekers and employers (5 / 10 / 20 km). Ring 1 is inside both radii, ring 2 is the rest of the zone (home district + two nearest), ring 3 is outside the zone only when the seeker opts in. The radius never drops someone who is still in an allowed ring.
- Fresher-first equal opportunity inside every ring: one seat each before a second seat, and a fresher minimum share (`ceil(30% × seats still open)` at the start of that ring). A one-seat opening goes to a first-time seeker when one is eligible.
- Allocator is OR-Tools `SimpleMinCostFlow`. networkx stays only so the old cases can be checked for the same pairs. Pipeline is unchanged: hard safety filters, relevance, fairness bonus, then allocation.
- Real pin-to-pin distance. This run uses **SQLite + haversine**. If `KAAMSETU_DATABASE_URL` is Postgres, live matching uses PostGIS `ST_DistanceSphere`. The SQLite path still runs `./dev.sh`.
- Synthetic **Thanjavur** seed, labelled SIMULATED. People are fake. Town coordinates are real. Demo fresher: Kavya Ramasamy, `9840011104`.
- Sandbox printout (computed, not typed): `python -m app.sandbox` or `GET /api/officials/sandbox`. Seekers, jobs, coverage, exposure Gini, first-time-hire share.
- Paid trial days: `proposed → accepted → in_progress → completed → rated`, plus cancel and no-show. Payment is a recorded UPI reference in **test mode**. No money moves. Both ratings stay hidden until the second is filed, then Skill, Potential and Employer Trust update through the existing score code. Cancel and no-show do not move scores.
- `POST /api/trials/{id}/advance` fast-forwards one trial day for the demo. It is labelled test mode.
- `GET /api/health` reports counts, mock OTP, solver, distance method and database.
- Match cards show the ring and a "first job" reason when the seeker has not been hired before.

## Mocked or simulated (also labelled in the UI)

- OTP `123456`. No SMS.
- The Thanjavur population and the 4-week sandbox. Banner: SIMULATED.
- API Setu checks (unchanged from v1). Banner: SIMULATED.
- Trial wages. Banner: TEST MODE · no real money moves.
- Workplace video tags stay the v1 mock unless a vision key is set.

## Not in this run

Voice, telephony, WhatsApp, missed-call IVR, e-KYC, tiered shop verification, LangGraph, hosted Postgres. The design leaves room for a one-click seed reset (`./dev.sh --reset` already rebuilds the database), a Reach-out trigger, and the trial fast-forward above.

## Stack after this run

| Piece | What actually runs |
| --- | --- |
| API | FastAPI, Python 3.12 |
| Web | Next.js PWA |
| Database | SQLite file (`backend/data/kaamsetu.sqlite`). Postgres + PostGIS is wired and unused until the URL is set. |
| Agent layer | v1 function registry. The model only extracts and explains. It does not score or allocate. |
| Solver | OR-Tools min-cost flow |
| Distance | Haversine on stored coordinates |

## How to run

```bash
./dev.sh --reset    # rebuild the SIMULATED Thanjavur seed, then start
./dev.sh test       # scoring, rings, trials
```

Web http://127.0.0.1:4317 · API http://127.0.0.1:8421/api/health

Sandbox numbers, from `backend/` with the virtualenv active:

```bash
python -m app.sandbox
```

Sign in with OTP `123456`. Kavya (`9840011104`) is the fresher with a Ring 1 card. Annamalai (`9840022202`) records the test-mode trial payment.
