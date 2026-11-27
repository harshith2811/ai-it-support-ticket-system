"""Generate realistic multi-page IT troubleshooting PDFs in sample_docs/."""

from pathlib import Path
from typing import List, Tuple

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DOCS_DIR = PROJECT_ROOT / "sample_docs"


def build_pdf(filename: str, title: str, pages: List[List[Tuple[str, str]]]) -> Path:
    """Create a multi-page PDF document from structured (heading, body) sections."""
    SAMPLE_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SAMPLE_DOCS_DIR / filename

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=LETTER,
        rightMargin=0.8 * inch,
        leftMargin=0.8 * inch,
        topMargin=0.85 * inch,
        bottomMargin=0.85 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Title"],
        fontSize=18,
        spaceAfter=14,
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyTextClean",
        parent=styles["BodyText"],
        fontSize=10.5,
        leading=15,
        spaceAfter=8,
    )

    story = [Paragraph(title, title_style), Spacer(1, 0.1 * inch)]
    for page_idx, sections in enumerate(pages):
        if page_idx > 0:
            story.append(PageBreak())
        for heading, body in sections:
            story.append(Paragraph(heading, heading_style))
            for para in body.strip().split("\n\n"):
                story.append(Paragraph(para.replace("\n", "<br/>"), body_style))

    doc.build(story)
    return out_path


def generate_all() -> List[Path]:
    docs = [
        (
            "Network_and_VPN_Troubleshooting_Guide.pdf",
            "Enterprise Network & VPN Troubleshooting Guide (SOP-NET-2026)",
            [
                [
                    (
                        "1. Corporate VPN Connection Errors (Error 619 & MFA Timeout)",
                        "Applies to GlobalProtect and Cisco AnyConnect VPN clients on Windows 11 and macOS.\n\n"
                        "Symptom: Users receive 'VPN Error 619: A connection to the remote computer could not be established' "
                        "or Multi-Factor Authentication (MFA) push prompt times out before approval.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Confirm the device has an active base internet connection by opening an external HTTPS website.\n"
                        "2. Check the Authenticator mobile app for pending MFA push notifications and ensure phone date/time is set to Automatic.\n"
                        "3. In GlobalProtect, click Settings -> Connections -> Refresh Connection, or sign out and re-authenticate with SSO.\n"
                        "4. If Error 619 persists on home Wi-Fi, test switching to a mobile hotspot to verify whether the home ISP blocks GRE/IPsec UDP ports 500/4500. Enable 'SSL Fallback (TCP 443)' in VPN client preferences.\n"
                        "5. If the local machine certificate expired, run 'gpupdate /force' on Windows (while on corporate network or via cached refresh) and restart the PanGPS / VPN service.",
                    ),
                    (
                        "2. Split-Tunnel DNS Resolution Failures Over VPN",
                        "Symptom: VPN connects successfully, but internal hostnames such as intranet.corp.internal or git.corp.internal fail to resolve.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Flush the local DNS resolver cache: run 'ipconfig /flushdns' in Command Prompt on Windows, or 'sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder' on macOS.\n"
                        "2. Verify that IPv6 is temporarily disabled on the virtual VPN adapter if conflicting with split-DNS routes.\n"
                        "3. Confirm internal DNS server 10.20.0.10 is listed under the VPN adapter properties.",
                    ),
                ],
                [
                    (
                        "3. Office Wi-Fi (Corp-Secure 802.1X) & Wired Ethernet Drops",
                        "Symptom: Frequent Wi-Fi disconnections, 'No Internet, Secured' status, or self-assigned 169.254.x.x IP address.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Forget the 'Corp-Secure' SSID and reconnect using corporate email credentials (do not connect to Corp-Guest for internal work).\n"
                        "2. Renew DHCP lease: run 'ipconfig /release' followed by 'ipconfig /renew' on Windows.\n"
                        "3. Check wall jack link lights on wired connections and try an alternate patch cable if amber/unlit.\n"
                        "4. Disable third-party consumer VPNs or custom static DNS overrides (such as 8.8.8.8) which block internal NAC authentication.",
                    ),
                    (
                        "4. Critical Network Outage Escalation Policy",
                        "CRITICAL SEVERITY CRITERIA:\n"
                        "- Core data center switch, firewall cluster, or entire office floor/building offline.\n"
                        "- Corporate VPN gateway unreachable for multiple employees simultaneously.\n\n"
                        "Mandatory Policy: Do NOT instruct employees to reboot network closet switches, alter static gateway tables, or bypass corporate firewall controls. "
                        "Escalate immediately to Senior Network & Infrastructure Engineering with affected building/floor, timestamps, and traceroute outputs if safely available.",
                    ),
                ],
            ],
        ),
        (
            "Hardware_and_Software_Support_SOP.pdf",
            "Endpoint Hardware & Enterprise Software Support SOP (SOP-EUC-2026)",
            [
                [
                    (
                        "1. USB-C / Thunderbolt Docking Station & Dual-Monitor Issues",
                        "Symptom: External monitors show 'No Signal', flicker, or USB peripherals disconnect when connected through a Thunderbolt/USB-C dock.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Unplug the USB-C host cable from the laptop AND unplug AC power from the docking station for 30 seconds (full power drain).\n"
                        "2. Ensure the laptop is plugged into a Thunderbolt / DisplayPort Alt-Mode USB-C port (marked with a lightning or 'D' icon), not a charge-only USB port.\n"
                        "3. Reconnect AC power to the dock first, wait 10 seconds, then plug the host cable into the laptop.\n"
                        "4. Open Windows Display Settings -> Multiple Displays -> Detect, and install pending dock firmware updates from Company Software Center.",
                    ),
                    (
                        "2. Laptop Overheating, Fan Noise & Battery Safety",
                        "Symptom: Laptop chassis becomes abnormally hot, battery drains in under 45 minutes, or trackpad lifts.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Check Task Manager / Activity Monitor for runaway processes exceeding 80% CPU and restart the offending application.\n"
                        "2. Ensure cooling vents are unobstructed on a hard flat surface.\n"
                        "3. SAFETY WARNING: If the battery appears swollen or the trackpad/chassis is bulging, power off the laptop immediately, unplug the charger, and request an urgent hardware replacement loaner from IT Facilities.",
                    ),
                ],
                [
                    (
                        "3. Network Printer Spooler & Follow-Me Queue Errors",
                        "Symptom: Print jobs stay stuck in 'Printing' or 'Error - Spooling' status on corporate MFPs.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Open Services (services.msc) as administrator or ask IT Support to restart the 'Print Spooler' service.\n"
                        "2. Clear stalled temporary jobs inside C:\\Windows\\System32\\spool\\PRINTERS after stopping Print Spooler, then start the service again.\n"
                        "3. Re-add the shared queue \\\\print01.corp.internal\\FollowMe-Color and tap your employee badge at any floor MFP within 24 hours.",
                    ),
                    (
                        "4. Enterprise Software Crashes (Microsoft Teams, Office & VS Code)",
                        "Symptom: Microsoft Teams fails to load chats/meetings, Excel freezes on launch, or VS Code extensions fail behind corporate proxy.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. For Microsoft Teams cache corruption: quit Teams completely from the system tray, clear '%LocalAppData%\\Packages\\MSTeams_8wekyb3d8bbwe\\LocalCache', and relaunch.\n"
                        "2. For Microsoft 365 Office launch crashes: hold Ctrl while opening the app to test Safe Mode, then run 'Quick Repair' via Settings -> Installed Apps -> Microsoft 365.\n"
                        "3. For VS Code / developer tools SSL errors: verify the corporate Zscaler root certificate bundle is selected in Software Center -> Dev Certificates.\n"
                        "4. Repeated Blue Screen of Death (BSOD) crashes (2+ times in 24h) must be escalated for hardware diagnostics and memory testing.",
                    ),
                ],
            ],
        ),
        (
            "Email_Account_and_Database_Playbook.pdf",
            "Email, Identity & Database Operations Playbook (SOP-OPS-2026)",
            [
                [
                    (
                        "1. Outlook Sync Failures, OST Corruption & Bounce Errors",
                        "Symptom: Outlook desktop says 'Disconnected', fails to send/receive, or reports 'Cannot open your default e-mail folders / .ost file is in use or corrupted'.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Verify webmail access first at https://mail.corp.internal (Outlook on the Web) to isolate whether the issue is local to the Outlook desktop client.\n"
                        "2. Close Outlook completely (verify OUTLOOK.EXE is not running in Task Manager).\n"
                        "3. Rename the cached OST file in %LocalAppData%\\Microsoft\\Outlook\\ from '.ost' to '.ost.bak' and reopen Outlook so it rebuilds a clean cache from Exchange.\n"
                        "4. If mailbox quota exceeds 95%, move older attachments to the Online Archive folder.\n"
                        "5. For newly granted shared mailbox access, allow up to 60 minutes for Active Directory replication before restarting Outlook.",
                    ),
                    (
                        "2. Active Directory Password Resets & Account Lockouts",
                        "Symptom: Employee receives 'Your account has been locked out' or 'Invalid username or password' after a recent password change.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Wait 15 minutes for automatic Active Directory lockout cooldown if triggered by 5 consecutive invalid login attempts.\n"
                        "2. IMPORTANT: After changing your domain password, update saved credentials on ALL connected devices (mobile phone Mail app, corporate Wi-Fi profile, and Windows Credential Manager) to prevent repeated background lockouts.\n"
                        "3. Use the self-service portal at https://passwordreset.corp.internal using registered MFA.\n"
                        "4. If the employee lost their MFA hardware token or replaced their smartphone, IT Identity Verification is required before resetting MFA enrollment.\n"
                        "5. CRITICAL SECURITY NOTE: Suspected unauthorized logins, impossible travel alerts, or ransomware messages must be escalated immediately to Senior Security Operations (SOC).",
                    ),
                ],
                [
                    (
                        "3. Analytics & Reporting Database Access Issues",
                        "Symptom: Reporting queries time out or BI tools fail to connect to the read-only PostgreSQL analytics replica.\n\n"
                        "Verified Resolution Steps:\n"
                        "1. Ensure you are connected to the Corporate VPN before connecting to analytics-ro.db.corp.internal on port 5432.\n"
                        "2. Set SSL Mode to 'require' in your SQL client / ODBC driver configuration.\n"
                        "3. Avoid unfiltered SELECT * scans across multi-year fact tables; filter by date partition and limit result rows to prevent hitting the 120-second query statement_timeout.",
                    ),
                    (
                        "4. Critical Production Database Incident & Escalation SOP",
                        "CRITICAL SEVERITY CRITERIA:\n"
                        "- Production database (PostgreSQL / SQL Server / ERP / Billing DB) is unreachable, returning connection pool exhaustion errors across services, or showing data corruption / deadlocks.\n\n"
                        "Mandatory Safety Policy:\n"
                        "- Do NOT instruct employees or Tier-1 agents to run database restarts, manual failovers, KILL PID commands, TRUNCATE, or DROP statements.\n"
                        "- Immediately mark the ticket Critical and escalate to Senior Database Reliability Engineering (DBA).\n"
                        "- Collect only read-only diagnostic context if safe: exact error code, service name, UTC start timestamp, and impacted region.",
                    ),
                ],
            ],
        ),
    ]

    generated = []
    for filename, title, pages in docs:
        generated.append(build_pdf(filename, title, pages))
    return generated


if __name__ == "__main__":
    paths = generate_all()
    for p in paths:
        print(f"Generated: {p}")
