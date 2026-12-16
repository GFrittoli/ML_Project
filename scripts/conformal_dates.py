"""The 7 October dates kept out of training as the conformal calibration set.

Shared by scripts that must leave them alone (train.py --calib-dates is given them
on the command line; make_unlabelled_chips.py and dark_vessels.py import them).
"""

CAL = ["2026-10-14", "2026-10-15", "2026-10-19", "2026-10-21", "2026-10-26", "2026-10-27",
       "2026-10-31"]
