# Admin settings

The prototype runs on one SQLite file. There is no hosted database in this build. Postgres and PostGIS are a pilot design only. They are not implemented.

## Run

| Command | What it does |
| --- | --- |
| `./dev.sh` | API on port 8421, web on port 4317. Seeds the SQLite file if it is missing. |
| `./dev.sh reset` | Deletes and rebuilds the synthetic Thanjavur seed, then exits. |
| `./dev.sh --reset` | Same rebuild, then starts the API and the web. |
| `./dev.sh test` | `pytest` in `backend/`. |
| `docker compose up` | Same two processes in containers. The database is still the SQLite file inside the api container volume (`./backend`). |

Web: http://127.0.0.1:4317  
Health: http://127.0.0.1:8421/api/health

## Environment variables

None of these are secrets in the repo. Defaults are in `backend/app/config.py`.

| Variable | Default | What it changes |
| --- | --- | --- |
| `KAAMSETU_MOCK_OTP` | `123456` | The only OTP the login accepts. No SMS is sent. |
| `KAAMSETU_ALLOW_DEMO_RESET` | off (`0`) | `./dev.sh` turns this on. `POST /api/officials/demo-reset` refuses without it. The button rebuilds this app's SQLite file only. |
| `KAAMSETU_PORT` | `8421` | API port. |
| `KAAMSETU_WEB_PORT` | `4317` | Web port, read by `dev.sh`. |
| `KAAMSETU_CORS_ORIGINS` | `*` | Browser origins allowed to call the API. Use a comma-separated list for a public HTTPS host. `*` does not send cookies. Login uses a bearer token. |
| `KAAMSETU_HOST` | `0.0.0.0` | Documented host. `dev.sh` binds uvicorn itself. |
| `OPENAI_API_KEY` | empty | Optional. Empty means every screen uses the deterministic fallback. The model only extracts or phrases. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Only used when a key is set. |
| `OPENAI_MODEL` | `gpt-4o-mini` | Text model. |
| `OPENAI_VISION_MODEL` | same as `OPENAI_MODEL` | Workplace-video tags. Without a key, tags are the mock file. |
| `KAAMSETU_SEEKER_CAP` | `3` | Max jobs one seeker can hold in an allocation. |
| `KAAMSETU_FRESHER_MIN_SHARE` | `0.30` | Share of seats still open at the start of a ring reserved for first-time seekers. Rounded up. |
| `KAAMSETU_FAIR_UNCERTAINTY_MAX` | `0.08` | Fairness term cap. |
| `KAAMSETU_FAIR_EXPOSURE_MAX` | `0.10` | Fairness term cap. |
| `KAAMSETU_FAIR_POTENTIAL_MAX` | `0.12` | Applied only on will-train jobs. |
| `KAAMSETU_FAIR_FIRST_TIME` | `0.04` | First-job bonus. |
| `KAAMSETU_GLICKO_C` | `30` | Skill RD growth per idle week. |
| `KAAMSETU_GLICKO_RD_MAX` | `350` | Skill RD cap. |
| `KAAMSETU_TRUST_DECAY` | `0.15` | Weekly decay of Employer Trust toward its prior. |

Do not put API keys in the repo. Set them in the shell or the host's environment.

## Seed

`python -m app.seed --reset` from `backend/`, or `./dev.sh reset`.

`Random(42)` rebuilds the same synthetic Thanjavur district: about 200 seekers, 60 jobs, real town coordinates, fake people. The UI label is **SIMULATED**.

| Phone | Role | Token stored on the row |
| --- | --- | --- |
| 9840011101 | Seeker, Priya Selvam | `demo-seeker-token` |
| 9840011104 | Fresher, Kavya Ramasamy | `demo-fresher-token` |
| 9840022202 | Employer, Annamalai Textiles, Tier 2 | `demo-employer-token` |
| 9840033303 | District desk | `demo-official-token` |

OTP for every account is `KAAMSETU_MOCK_OTP` (123456). Register numbers are not stored. Tier 0 shops in the seed have a vouch row from a seeded anchor (Thanjavur Government ITI, Kaveri Self-Help Group, or Papanasam panchayat).

## Reset

The district desk button **Reset to demo start** calls `POST /api/officials/demo-reset`. It requires the official role and `KAAMSETU_ALLOW_DEMO_RESET=1`. It rebuilds the SQLite seed. It does not touch any other database.

## Tiers

Tier 0 Local Vouched, Tier 1 Udyam (simulated), Tier 2 GST or EPFO (simulated). The prior is Beta(3.5, 2), Beta(4.5, 2), or Beta(6, 2). Change `TIER_PRIOR` in `backend/app/scoring/trust.py` and `TIER_POLICY` in `backend/app/services/tier_service.py`. A tier never removes a seeker. Revoking the last Tier 0 vouch clears that shop's verified flag. The desk shows who vouched, for whom, and when.
