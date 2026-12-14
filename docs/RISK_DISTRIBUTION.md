# Dashboard risk distribution

Both roles currently access the shared session-only assessment records. There is
no worker ownership/facility filter. The chart receives that accessible array and
counts assessments, including multiple saved assessments for the same patient.
It never reads Research CIG probabilities and does not change records.

Finite probabilities in [0,1] and consistent stored categories are required.
Unversioned and `PINTIG-BANDS-1.0` records are checked against their original
four-band boundaries, then grouped by the current five-tier WHO 2019 display
bands. Stored records are never changed. Unknown explicit classification versions
are excluded rather than reclassified. Missing or invalid values and inconsistent
categories are also excluded and their count is shown.

The five WHO 2019 category cutoffs are Very Low <5%, Low 5–<10%, Moderate
10–<20%, High 20–<30%, and Very High >=30%. This is only a display mapping for
the illustrative PINTIG estimate, not a WHO model prediction.

Percentages use valid represented assessments as denominator and display one
decimal place. Rounding does not change counts. Five categories remain visible
when empty. Selecting a category exposes a textual summary without filtering or
changing saved records. State rerenders provide updates after saving.
