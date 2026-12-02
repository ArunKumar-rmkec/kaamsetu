# KaamSetu v2 progress

PR #1 (rings and paid trial days) is on main. This step adds the shop tier ladder, the voucher log, and the demo reset. Voice, WhatsApp, IVR, and e-KYC are not in this build.

## Done

- Priority rings and OR-Tools allocation. The radius orders seats. It does not drop someone who is still in an allowed ring. Fresher share is `ceil(30% × seats still open)` inside every ring.
- Paid trial days: `proposed → accepted → in_progress → completed → rated`, plus cancel and no-show. Payment is a test-mode UPI reference. Scores move only after both ratings. The advance-day control is labelled **TEST MODE · advance trial day**.
- Database is SQLite. Distance is haversine. OR-Tools is the allocator.
- Tier ladder. Tier 0 is a logged vouch from a named anchor (ITI, SHG, or panchayat). Tier 1 is a simulated Udyam shape check. Tier 2 is a simulated GST or EPFO shape check. The number is not stored. Banner: **Simulated**. Copy: "We verify trust, not tax."
- The tier sets the Employer Trust prior (alpha 3.5, 4.5, or 6.0, beta 2) and a badge on the employer card and on listing and match cards. It is not a seeker filter.
- Voucher log on the district desk: who vouched, for which shop, and when. A desk user can revoke a vouch. Revoking the last Tier 0 vouch clears that shop's verified flag. The row stays.
- Shop screen at `/employer/verify`, in English and Tamil: Tier 0, then a job with paid trial days and a 5/10/20 km radius.
- Demo reset: `./dev.sh reset`, `./dev.sh --reset`, and `POST /api/officials/demo-reset` when `KAAMSETU_ALLOW_DEMO_RESET=1`. The desk button is **Reset to demo start**.
- `GET /api/health` reports sqlite, haversine, ortools, and the mock list.
- `docker compose up` runs the same SQLite app.

## Mocked or simulated (labelled in the UI)

- OTP `123456`. No SMS.
- Thanjavur population and the 4-week sandbox. Banner: SIMULATED.
- Udyam, GST, EPFO. Banner: Simulated. Numbers are not stored.
- Trial wages and the advance-day control. Banner: TEST MODE · no real money moves.
- Workplace video tags stay the mock unless a vision key is set.

## Not built

Voice, telephony, WhatsApp, missed-call IVR, e-KYC, LangGraph, a public hosted URL. Postgres, PostGIS, and pgvector are a pilot design only. They are not in the running app.

## How to run

```bash
./dev.sh
./dev.sh test
./dev.sh reset
docker compose up
```

Web http://127.0.0.1:4317 · API http://127.0.0.1:8421/api/health

OTP `123456`. Kavya `9840011104` is the fresher. Annamalai `9840022202` is Tier 2. The desk is `9840033303`. A new shop uses `/employer/verify`.
