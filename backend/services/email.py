"""
PULSE — Email Service
Sends real emails via Gmail SMTP using an App Password.

Setup (one-time):
  1. Go to https://myaccount.google.com/apppasswords
  2. Create an App Password for "PULSE Clinical System"
  3. Add to your environment (or .env in backend/):
       PULSE_EMAIL_SENDER=your_gmail@gmail.com
       PULSE_EMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx

If env vars are not set, the service gracefully falls back to console logging.
"""

import asyncio
import os
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

logger = logging.getLogger(__name__)

# Credentials are intentionally NOT cached at import time.
# They are read fresh per-call so python-dotenv has time to load .env.
# (Same pattern as the working OTP email in main.py)


def _build_html_email(patient_name: str, doctor_name: str, room_info: str, time_display: str) -> str:
    """Returns a professional HTML email body.
    FIXED: Added input validation to prevent injection attacks.
    FIXED: Sanitize HTML special characters in patient/doctor names.
    """
    # Sanitize inputs to prevent HTML injection
    patient_name = patient_name.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
    doctor_name = doctor_name.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
    room_info = room_info.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
    time_display = time_display.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
    return f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#f0f4f8;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f0f4f8;padding:30px 0;">
    <tr><td align="center">
      <table width="580" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,0.1);">

        <!-- Header -->
        <tr>
          <td style="background:linear-gradient(135deg,#1e1b4b,#4c1d95);padding:30px 40px;text-align:center;">
            <h1 style="margin:0;color:#ffffff;font-size:26px;font-weight:700;letter-spacing:2px;">⚕ PULSE</h1>
            <p style="margin:6px 0 0;color:#c4b5fd;font-size:13px;">Clinical Appointment Confirmation</p>
          </td>
        </tr>

        <!-- Body -->
        <tr>
          <td style="padding:36px 40px;">
            <p style="color:#1e293b;font-size:16px;margin:0 0 20px;">Dear <strong>{patient_name}</strong>,</p>
            <p style="color:#475569;font-size:14px;line-height:1.7;margin:0 0 28px;">
              Your intake report has been reviewed by our clinical team and a doctor has been assigned to your case.
              Please find your appointment details below.
            </p>

            <!-- Appointment Card -->
            <table width="100%" cellpadding="0" cellspacing="0" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;margin-bottom:28px;">
              <tr><td style="padding:24px 28px;">
                <h3 style="margin:0 0 16px;color:#1e293b;font-size:15px;font-weight:700;border-bottom:1px solid #e2e8f0;padding-bottom:12px;">
                  📋 Appointment Details
                </h3>
                <table width="100%" cellpadding="6" cellspacing="0">
                  <tr>
                    <td style="color:#64748b;font-size:13px;width:120px;">👨‍⚕️ Doctor</td>
                    <td style="color:#1e293b;font-size:13px;font-weight:600;">{doctor_name}</td>
                  </tr>
                  <tr>
                    <td style="color:#64748b;font-size:13px;">📍 Location</td>
                    <td style="color:#1e293b;font-size:13px;font-weight:600;">{room_info or "Main Consultation Wing"}</td>
                  </tr>
                  <tr>
                    <td style="color:#64748b;font-size:13px;">🕐 Date & Time</td>
                    <td style="color:#1e293b;font-size:13px;font-weight:600;">{time_display}</td>
                  </tr>
                </table>
              </td></tr>
            </table>

            <p style="color:#475569;font-size:13px;line-height:1.7;margin:0 0 8px;">
              ✅ Please arrive <strong>10 minutes early</strong> and bring any relevant medical documents or test results.
            </p>
            <p style="color:#475569;font-size:13px;line-height:1.7;margin:0;">
              Your doctor has already received your full PULSE intake report. If you need to reschedule, please contact the clinic directly.
            </p>
          </td>
        </tr>

        <!-- Footer -->
        <tr>
          <td style="background:#f1f5f9;padding:20px 40px;text-align:center;border-top:1px solid #e2e8f0;">
            <p style="margin:0;color:#94a3b8;font-size:12px;">PULSE Clinical System &nbsp;|&nbsp; This is an automated notification. Please do not reply.</p>
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>
"""


async def send_doctor_assignment_email(
    patient_email: str,
    patient_name: str,
    doctor_name: str,
    room_info: str,
    appointment_time: str = None,
):
    """
    Sends an appointment confirmation email to the patient.
    Uses Gmail SMTP if configured; falls back to console log otherwise.
    """
    if not patient_email:
        logger.warning(f"[EMAIL SERVICE] ⚠️ No email for patient '{patient_name}'. Skipping.")
        return

    # ── Read credentials fresh every call (avoids import-time dotenv race) ──
    smtp_host     = os.getenv("SMTP_SERVER",   "smtp.gmail.com")
    smtp_port     = int(os.getenv("SMTP_PORT", "587"))
    email_sender  = os.getenv("SMTP_USERNAME", "")
    email_password = os.getenv("SMTP_PASSWORD", "")
    configured    = bool(email_sender and email_password)

    # Format time
    time_display = "To be confirmed by the clinic"
    if appointment_time:
        try:
            dt = datetime.fromisoformat(appointment_time)
            time_display = dt.strftime("%A, %d %B %Y at %I:%M %p")
        except Exception:
            time_display = appointment_time

    subject   = "Your Appointment Confirmed — PULSE Medical System"
    html_body = _build_html_email(patient_name, doctor_name, room_info, time_display)

    # ── REAL SMTP send ──────────────────────────────────────────────────────
    if configured:
        def _send_sync():
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"]    = f"PULSE Clinical System <{email_sender}>"
            msg["To"]      = patient_email
            msg.attach(MIMEText(html_body, "html"))

            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.ehlo()
                server.starttls()
                server.login(email_sender, email_password)
                server.sendmail(email_sender, patient_email, msg.as_string())

        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, _send_sync)
            logger.info(f"[EMAIL SERVICE] ✅ Appointment email sent → {patient_email}")
        except Exception as e:
            logger.error(f"[EMAIL SERVICE] ❌ SMTP failed → {patient_email}: {e}")
            print(f"[EMAIL SERVICE] ❌ Exception detail: {e}")

    # ── MOCK fallback ───────────────────────────────────────────────────────
    else:
        await asyncio.sleep(0.3)
        mock_output = f"""
╔══════════════════════════════════════════════════════════╗
║   📧 MOCK EMAIL  (set PULSE_EMAIL_SENDER to send real)  ║
╚══════════════════════════════════════════════════════════╝
To:      {patient_email}
Subject: {subject}
Sent:    {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}

Dear {patient_name},

  Doctor:    {doctor_name}
  Location:  {room_info or "Main Consultation Wing"}
  Date/Time: {time_display}

Please arrive 10 minutes early.
Thank you for using PULSE.
══════════════════════════════════════════════════════════════
"""
        print(mock_output)
        logger.info(f"[EMAIL SERVICE] 📋 Mock email printed for {patient_email}")
