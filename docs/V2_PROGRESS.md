# KaamSetu v2 progress

Rings, paid trial days, the shop tier ladder, the voucher log, integrity checks, a simulated DigiLocker flow, and fairness dashboard v2 are on main. This step adds the voice, chat, and keypad channels.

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

## Integrity, masked e-KYC, fairness desk v2

- Relationship conflicts: the same device id, the same 6-digit phone prefix, or the same address cluster. Blank values do not match. Flagged pairs can still rate, and those ratings do not move Skill, Potential, or Employer Trust. The desk lists the pairs. The seed plants three simulated pairs. The rule is in `docs/INTEGRITY.md`.
- Rating weight: low employer trust (score under 55) and a new seeker (Skill RD still at least 300) or a flagged seeker account count at half weight. A new and flagged seeker is 0.25. A conflict is 0. Weekly checkpoints use the same rule.
- Report button on a listing, an employer, and a seeker. The district desk can filter the queue and mark a row reviewed or actioned with a note. Each step is an audit row.
- Masked Aadhaar is a Simulated DigiLocker flow. Consent is logged. Stored fields are the mask `XXXX-XXXX-1234`, the name, and the year of birth. There is no full Aadhaar column. A verified seeker gets a badge. Withdrawal deletes it.
- Fairness dashboard v2 on `/officials` counts ring coverage, fresher share of matches and hires, exposure Gini, trial outcomes, the integrity queue, and employer tier counts from the `tier` column. Reach-out consent is counted from `reach_calls` when that table has rows. An empty table shows no rate.

## Not built

LangGraph and a public hosted URL. Postgres, PostGIS, and pgvector are a pilot design only. They are not in the running app. Live Twilio, Exotel, WhatsApp, and Bhashini calls are thin adapters and were not verified against those services. With no keys, the browser is the phone.

The Police Verified badge is in. A seeker or an employer leaves a short note. The desk approves or rejects it. The badge is shown on the profile and on cards. Matching does not read it. Label: Simulated. There is no police API.

## How to run

```bash
./dev.sh
./dev.sh test
./dev.sh reset
docker compose up
```

Web http://127.0.0.1:4317 · API http://127.0.0.1:8421/api/health

OTP `123456`. Kavya `9840011104` is the fresher. Annamalai `9840022202` is Tier 2. The desk is `9840033303`. A new shop uses `/employer/verify`.

## Voice, chat, and IVR

A separate module (`backend/app/channels/`) adds three registry agents: `reach_out`, `local_chat`, `ivr_menu`. LangGraph is not used. With no keys, the browser is the phone and the chat window: labels are Simulated call, Simulated WhatsApp, and Simulated IVR. Tamil and English text are on the screen. Browser speech speaks when it can. Rule-based extraction answers when `OPENAI_API_KEY` is empty.

An application is written only after a consent row. Reach-out key 1 and IVR key 3 apply to a match the allocator already made. Any other Reach-out key declines. The desk cue is `/officials/reach`. The call simulator is `/channels/call`. Talk is `/seeker/chat`. The WhatsApp-shaped thread is `/seeker/whatsapp`. The keypad is `/channels/ivr`. Employer rows are `/employer/applications`.

Automatic calls wait `KAAMSETU_LONG_WAIT_DAYS` (90), skip 21:00–08:00 Asia/Kolkata, and cap at one call per seeker per seven days. The cue button can skip those three rules and says so on the call. Kavya and Priya are not selected. Details are in `docs/AGENTS.md` and `docs/ADMIN_SETTINGS.md`.
