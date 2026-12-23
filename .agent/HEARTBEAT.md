# Heartbeat orders
Repeat forever:
1. Run `python3 .agent/waker.py pulse` with timeout 600. It waits, then reports
   the worker's last activity.
2. If the worker looks stopped or there is an error, record it in .agent/HEARTBEAT.log and keep going.
3. Only if there are 5+ commits since your last review: review them as a skeptical
   new user in a temporary folder. Write the 5 worst problems, with reproductions, to
   .agent/VERDICT.md. Do not edit product code or commit.
4. Go to step 1. Keep replies to one line.
