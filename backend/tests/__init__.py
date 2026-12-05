"""Tests run on a fixed demo day, so rolling slots are always the same dates."""

import os

# A Saturday: free slots Mon 7 Dec 14:00, Thu 10 Dec 11:30, Fri 11 Dec 09:00, and
# Rahul's appointment Tue 8 Dec 10:00.
os.environ["BVS_DEMO_TODAY"] = "2026-12-05"
