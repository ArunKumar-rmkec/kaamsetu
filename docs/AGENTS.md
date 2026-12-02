# Agents in this build

The code uses a function registry (`backend/app/agents/registry.py`), not a graph runtime. Each name below is a function the API can call. The language model is optional. With no `OPENAI_API_KEY`, the deterministic path still answers. Nothing in this list writes a score or a seat from model output.

| Name | What it does | Who decides |
| --- | --- | --- |
| `voice_intake` | Turns a chat line into a profile draft. Keyword mapper when no model is configured. | Code extracts. The model, if present, only phrases. |
| `taxonomy_mapper` | Maps free text onto the closed skill list. | Code. |
| `assessment` | Scores the six situational answers with the rubric. | Code. |
| `employer_verification` | Simulated shape check for a register number. The number is not stored. | Code. Labelled simulated. |
| `listing_verification` | Compares the job text with workplace-video tags. Mock tags unless a vision key is set. | Code compares. A vision model, if configured, only proposes tags. |
| `matching` | Runs hard filters, relevance, fairness, then OR-Tools min-cost flow. | Code. |
| `consent_broker` | Records that identity is shared only after the seeker accepts. The route does the write. | Code. |
| `feedback_retention` | Notes that weekly ratings stay hidden until both sides file. | Code. |
| `fairness_auditor` | Runs the 4-week simulated comparison of plain ranking and KaamSetu. | Code. |

There is no LangGraph app, no WhatsApp agent, no telephony agent, and no e-KYC agent in this build.

## Stack that actually runs

| Piece | Running now |
| --- | --- |
| API | FastAPI, Python 3.12, port 8421 |
| Web | Next.js PWA, port 4317, English and Tamil labels |
| Database | SQLite file `backend/data/kaamsetu.sqlite` |
| Distance | Haversine on stored coordinates |
| Solver | OR-Tools min-cost flow. networkx remains in the repo as the parity check used by tests. |
| Scores | Glicko skill, Kalman potential, Beta employer trust, all in `backend/app/scoring/` |

Postgres, PostGIS, and pgvector are a pilot design. They are not built.
