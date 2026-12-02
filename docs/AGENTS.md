# Agents in this build

KaamSetu does not use LangGraph. Agents are functions. The older ones are registered in `backend/app/agents/registry.py`. Reach-out, Talk / WhatsApp, and the keypad IVR are registered from `backend/app/channels/registry.py` onto the same dispatcher (`backend/app/agents/orchestrator.py`). A run writes an `agent_runs` row.

A model may extract words or phrase a sentence. It does not choose who is shown which job, it does not set a score, and it does not apply. With no `OPENAI_API_KEY`, the deterministic path still answers.

## Channel agents

| Name | What it does | Who decides |
| --- | --- | --- |
| `reach_out` | Places the long-wait call. Key 1 logs consent and applies with the saved profile. Any other key declines. The job is an allocated ring-1 or ring-2 match the allocator already wrote. | Code. The model is not used. |
| `local_chat` | In-app Talk and the WhatsApp-shaped thread. Fills a profile, answers jobs, a trial day, and scores, and applies only after an explicit yes. | Code. A model may fill empty slots. It cannot grant consent. Rules are the fallback. |
| `ivr_menu` | Missed call, free callback, then a keypad menu. 1 repeats, 2 reads matches, 3 consents and applies to the first open match, 9 asks for the district desk. | Code. The model is not used. |

Consent for an application is a row in `channel_consents` with `action=apply` and `granted=true`, written before the match becomes `accepted`. A profile save is `action=profile_save`. A decline is `granted=false` and does not apply.

## Already in the prototype

| Name | What it does | Who decides |
| --- | --- | --- |
| `voice_intake` | Older helper at `POST /api/agents/intake`. The Talk tab no longer calls this. | Code maps skills. A model, if present, only phrases. |
| `taxonomy_mapper` | Maps free text onto the closed skill list. Unknown codes are dropped. | Code. A model may suggest a code; the list still filters it. |
| `assessment` | Scores the six situational answers with the rubric. | Code. |
| `employer_verification` | Simulated shape check for a register number. The number is not stored. | Code. Labelled simulated. |
| `listing_verification` | Compares the job text with workplace-video tags. Mock tags unless a vision key is set. | Code compares. A vision model, if configured, only proposes tags. |
| `matching` | Hard filters, relevance, fairness, then OR-Tools min-cost flow inside each ring. | Code. |
| `consent_broker` | Records that identity is shared only after the seeker accepts on the in-app card. The route does the write. | Code. |
| `feedback_retention` | Notes that weekly ratings stay hidden until both sides file. | Code. |
| `fairness_auditor` | Runs the 4-week simulated comparison of plain ranking and KaamSetu. | Code. |

There is no e-KYC agent. Masked Aadhaar is the simulated DigiLocker flow in the integrity module. It is not an agent, and it does not decide a match.

## What is simulated when the keys are empty

- Reach-out is labelled **Simulated call**. The browser is the phone. Tamil and English text are on screen. The browser speaks them when it has speech synthesis.
- The WhatsApp-shaped page is labelled **Simulated WhatsApp**. Typed text always works. A voice note uses browser speech recognition when the browser has it.
- The keypad page is labelled **Simulated IVR**. It does not dial a real missed-call number.
- Bhashini is not called unless both `BHASHINI_API_KEY` and `BHASHINI_PIPELINE_URL` are set. The page still speaks with the browser. That POST was not verified against Bhashini.
- Twilio, Exotel, and WhatsApp Cloud API, when their variables are set, are thin HTTP calls. They were not verified against a live account. A failure falls back to the browser. Inbound WhatsApp delivery is not turned on.

Automatic Reach-out calls only a seeker with no active hire, registered at least `KAAMSETU_LONG_WAIT_DAYS` (default 90), with an allocated ring-1 or ring-2 match, outside 21:00–08:00 Asia/Kolkata, and not called in the past seven days. The district-desk cue can skip the wait, quiet hours, and the weekly cap. The call screen lists every skipped rule. Kavya (`9840011104`) and Priya (`9840011101`) are excluded so their demo cards stay as the seed left them.

## Stack that actually runs

| Piece | Running now |
| --- | --- |
| API | FastAPI, Python 3.12, port 8421 |
| Web | Next.js PWA, port 4317, English and Tamil labels |
| Database | SQLite file `backend/data/kaamsetu.sqlite` |
| Distance | Haversine on stored coordinates |
| Solver | OR-Tools min-cost flow |
| Scores | Glicko skill, Kalman potential, Beta employer trust, all in `backend/app/scoring/` |
| Channels | Function registry. Browser simulators unless the keys in `docs/ADMIN_SETTINGS.md` are set. |

Postgres, PostGIS, and pgvector are a pilot design. They are not built.
