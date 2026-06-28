"""
PULSE - Direct SMTP Email Test
Tests raw SMTP delivery to johnchinnu50@gmail.com
Run: python -X utf8 test_smtp_direct.py
"""
import os, smtplib, sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

# Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

smtp_host = os.getenv("SMTP_SERVER", "smtp.gmail.com")
smtp_port = int(os.getenv("SMTP_PORT", "587"))
sender    = os.getenv("SMTP_USERNAME", "")
password  = os.getenv("SMTP_PASSWORD", "")
recipient = "johnchinnu50@gmail.com"

print("=" * 55)
print("  PULSE SMTP Direct Test")
print("=" * 55)
print(f"  SMTP Server : {smtp_host}:{smtp_port}")
print(f"  Sender      : {sender or '(NOT SET)'}")
print(f"  Password    : {'SET (' + str(len(password)) + ' chars)' if password else '(NOT SET)'}")
print(f"  Recipient   : {recipient}")
print()

if not sender or not password:
    print("ERROR: SMTP_USERNAME or SMTP_PASSWORD not found in .env")
    sys.exit(1)

# Build the HTML body
sent_time = datetime.now().strftime("%A, %d %B %Y at %I:%M %p IST")
html_body = f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#f0f4f8;font-family:Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f0f4f8;padding:30px 0;">
    <tr><td align="center">
      <table width="560" cellpadding="0" cellspacing="0"
             style="background:#ffffff;border-radius:12px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,0.1);">

        <!-- Header -->
        <tr>
          <td style="background:linear-gradient(135deg,#1e1b4b,#4c1d95);padding:28px 36px;text-align:center;">
            <h1 style="margin:0;color:#ffffff;font-size:24px;font-weight:700;letter-spacing:2px;">PULSE</h1>
            <p style="margin:6px 0 0;color:#c4b5fd;font-size:12px;">Clinical Appointment Confirmation</p>
          </td>
        </tr>

        <!-- Body -->
        <tr>
          <td style="padding:30px 36px;">
            <p style="color:#1e293b;font-size:15px;margin:0 0 16px;">Dear <strong>Chinnu</strong>,</p>
            <p style="color:#475569;font-size:13px;line-height:1.7;margin:0 0 24px;">
              Your appointment with PULSE has been confirmed. Please find your appointment details below.
            </p>

            <!-- Card -->
            <table width="100%" cellpadding="0" cellspacing="0"
                   style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;margin-bottom:24px;">
              <tr><td style="padding:20px 24px;">
                <h3 style="margin:0 0 14px;color:#1e293b;font-size:14px;font-weight:700;
                            border-bottom:1px solid #e2e8f0;padding-bottom:10px;">
                  Appointment Details
                </h3>
                <table width="100%" cellpadding="5" cellspacing="0">
                  <tr>
                    <td style="color:#64748b;font-size:12px;width:110px;">Patient</td>
                    <td style="color:#1e293b;font-size:12px;font-weight:600;">Chinnu (PAT-B53120B1)</td>
                  </tr>
                  <tr>
                    <td style="color:#64748b;font-size:12px;">Doctor</td>
                    <td style="color:#1e293b;font-size:12px;font-weight:600;">Dr. Deepa Nair</td>
                  </tr>
                  <tr>
                    <td style="color:#64748b;font-size:12px;">Specialty</td>
                    <td style="color:#1e293b;font-size:12px;font-weight:600;">Dermatology</td>
                  </tr>
                  <tr>
                    <td style="color:#64748b;font-size:12px;">Location</td>
                    <td style="color:#1e293b;font-size:12px;font-weight:600;">Skin &amp; Care Clinic - Room 7</td>
                  </tr>
                  <tr>
                    <td style="color:#64748b;font-size:12px;">Date / Time</td>
                    <td style="color:#1e293b;font-size:12px;font-weight:600;">{sent_time}</td>
                  </tr>
                </table>
              </td></tr>
            </table>

            <p style="color:#475569;font-size:12px;line-height:1.7;margin:0;">
              Please arrive <strong>10 minutes early</strong> and bring any relevant medical documents.
              Your doctor has already received your full PULSE intake report.
            </p>
          </td>
        </tr>

        <!-- Footer -->
        <tr>
          <td style="background:#f1f5f9;padding:16px 36px;text-align:center;border-top:1px solid #e2e8f0;">
            <p style="margin:0;color:#94a3b8;font-size:11px;">
              PULSE Clinical System &nbsp;|&nbsp; Automated notification &mdash; do not reply
            </p>
          </td>
        </tr>

      </table>
    </td></tr>
  </table>
</body>
</html>
"""

subject = "Your Appointment Confirmed - PULSE Medical System (PAT-B53120B1)"

print("Connecting to SMTP server...")
try:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = f"PULSE Clinical System <{sender}>"
    msg["To"]      = recipient
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(smtp_host, smtp_port) as srv:
        srv.ehlo()
        print("  ehlo OK")
        srv.starttls()
        print("  starttls OK")
        srv.login(sender, password)
        print("  login OK")
        srv.sendmail(sender, recipient, msg.as_string())
        print("  sendmail OK")

    print()
    print("=" * 55)
    print(f"  SUCCESS: Email sent to {recipient}")
    print(f"  Subject : {subject}")
    print(f"  Check inbox at johnchinnu50@gmail.com")
    print("=" * 55)

except smtplib.SMTPAuthenticationError as e:
    print(f"\nSMTP AUTH ERROR: {e}")
    print("Check SMTP_USERNAME and SMTP_PASSWORD in .env")
    print("Gmail requires an App Password (not your Gmail password)")
    sys.exit(1)
except Exception as e:
    print(f"\nSMTP ERROR: {type(e).__name__}: {e}")
    sys.exit(1)
