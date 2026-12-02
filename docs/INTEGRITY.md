"""The rating-weight rule, in one place.

Code that applies the rule: `backend/app/integrity/weights.py`.
Conflict signals: `backend/app/integrity/signals.py`.

A rating is stored either way. It moves Skill, Potential, and Employer Trust
only after both sides have filed (the existing double-blind rule). The size of
that move is the rater's weight.

## Exclusion (weight 0)

A seeker and an employer are a relationship conflict when any of these is true.
Blank values never match.

- `device_id` is the same non-empty string.
- `phone_prefix` is the same non-empty string. The prefix is the first 6 digits
  of the national mobile number (last 10 digits). Sign-up and the seed store it.
- `address_cluster` is the same non-empty string, compared case-insensitively.

A conflict sets both directions to weight 0. The ratings can still be revealed.
Skill, Potential, and Employer Trust do not change. The desk queue lists the pair
with the reason and the label SIMULATED. The signals in the seed are simulated.

## Reduced weight

If the pair is not a conflict:

- The employer rating the seeker (Skill Glicko and Potential Kalman) uses weight
  0.5 when Employer Trust is below 55 (the Building band). Otherwise 1.
- The seeker rating the employer (Beta trust) uses weight 0.5 when the seeker is
  new: Skill RD is still at least 300. A new profile starts at RD 350. One full
  observation pulls RD under 300.
- The same seeker rating uses another 0.5 when the seeker account is flagged:
  an integrity report against them is open or actioned. A report marked reviewed
  is not a flag.
- The two seeker factors multiply. A new and flagged seeker is 0.25.
- A reduced weight never goes below 0.25, except a relationship conflict, which
  is 0 and is not raised back up.

Weight 1 uses the original Glicko, Kalman, and Beta steps. Weight 0 skips them.
A fractional weight scales the Glicko observation, the Kalman gain, and the Beta
evidence by that fraction. Weekly checkpoints use the same rule as trial ratings.
