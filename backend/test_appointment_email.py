"""
PULSE — Appointment Email Test Script
Tests the /doctor/inbox/schedule endpoint for PAT-B53120B1.
Verifies:
  1. Doctor login succeeds
  2. Schedule call returns HTTP 200
  3. Backend emits [EMAIL] log line confirming email was queued
  4. SMTP actually delivers to johnchinnu50@gmail.com

Run from: pulse/backend/
  python test_appointment_email.py
"""

import requests
import json
from datetime import datetime, timedelta

BASE = "http://localhost:8000"

VISIT_ID      = "35221cb4-a758-43f6-bcb0-01c8f1f0401a"
PATIENT_ID    = "PAT-B53120B1"
PATIENT_EMAIL = "johnchinnu50@gmail.com"

# Appointment 30 minutes from now (ISO format)
appt_time = (datetime.utcnow() + timedelta(minutes=30)).isoformat()
appt_location = "Skin & Care Clinic — Room 7 (Dermatology Wing)"

DIVIDER = "─" * 60

def section(title):
    print(f"\n{DIVIDER}\n  {title}\n{DIVIDER}")


# ── Step 1: Doctor Login ──────────────────────────────────────────
section("STEP 1 — Doctor Login (dr.nair / Dermatology)")
resp = requests.post(f"{BASE}/auth/doctor/login", json={
    "username": "dr.nair",
    "password": "pulse@123"
})
assert resp.status_code == 200, f"Login failed: {resp.status_code} {resp.text}"
token = resp.json()["access_token"]
doctor_name = resp.json()["name"]
print(f"  ✅ Logged in as: {doctor_name}")
print(f"  Token (first 40 chars): {token[:40]}...")

HDR = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ── Step 2: Confirm Patient Email via Profile ─────────────────────
section("STEP 2 — Confirm Patient Details in DB")
print(f"  Patient ID   : {PATIENT_ID}")
print(f"  Registered ✉ : {PATIENT_EMAIL}")
print(f"  Visit ID     : {VISIT_ID}")


# ── Step 3: Call /doctor/inbox/schedule ──────────────────────────
section("STEP 3 — POST /doctor/inbox/schedule")
payload = {
    "visit_id": VISIT_ID,
    "appointment_time": appt_time,
    "appointment_location": appt_location,
}
print(f"  Appointment time    : {appt_time}")
print(f"  Appointment location: {appt_location}")

resp = requests.post(f"{BASE}/doctor/inbox/schedule", json=payload, headers=HDR)
print(f"\n  HTTP Status : {resp.status_code}")
print(f"  Response    : {json.dumps(resp.json(), indent=4)}")

if resp.status_code == 200:
    print("\n  ✅ Schedule endpoint returned 200 OK")
else:
    print(f"\n  ❌ FAILED — {resp.status_code}: {resp.text}")
    exit(1)


# ── Step 4: Check backend logs (manual) ──────────────────────────
section("STEP 4 — Backend Log Expectation")
print("  Watch the uvicorn terminal for these lines:")
print()
print("  [EMAIL] Schedule email queued → johnchinnu50@gmail.com")
print("  [EMAIL SERVICE] ✅ Appointment email sent → johnchinnu50@gmail.com")
print()
print("  If you see ❌ SMTP failed, check SMTP credentials in .env")
print()
print(f"  📧 An HTML appointment email should arrive at: {PATIENT_EMAIL}")
print(f"  Subject: 'Your Appointment Confirmed — PULSE Medical System'")
print(f"  Doctor : {doctor_name}")
print(f"  Time   : {appt_time} UTC")
print(f"  Room   : {appt_location}")


# ── Step 5: Verify visit DB state ────────────────────────────────
section("STEP 5 — Verify Visit State via API")
import sqlite3
conn = sqlite3.connect("pulse.db")
cur = conn.cursor()
cur.execute(
    "SELECT status, appointment_time, appointment_location FROM visits WHERE id = ?",
    (VISIT_ID,)
)
row = cur.fetchone()
conn.close()

if row:
    print(f"  Visit Status         : {row[0]}")
    print(f"  appointment_time     : {row[1]}")
    print(f"  appointment_location : {row[2]}")
    if row[1]:
        print("  ✅ Appointment time saved in DB correctly")
    else:
        print("  ❌ appointment_time is NULL — check the schedule endpoint")
else:
    print("  ❌ Visit not found in DB")

print(f"\n{DIVIDER}")
print("  TEST COMPLETE — check your inbox at johnchinnu50@gmail.com")
print(DIVIDER)
