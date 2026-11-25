"""Generate the five Northwind Labs sample PDFs from plain text content.

Output: backend/data/pdfs/
  Employee_Handbook.pdf    (4 pages)
  IT_Setup_Guide.pdf       (4 pages)
  Security_Policy.pdf      (4 pages)
  Benefits_Overview.pdf    (4 pages)
  Team_Directory.pdf       (4 pages)

Each PDF contains real searchable text (not images), page numbers in the footer,
headings, bullet lists, numbered steps, and at least one simple table across the set.

Run from the repo root:
    backend/.venv/bin/python backend/scripts/make_pdfs.py
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF  # type: ignore[import-untyped]

OUT_DIR = Path(__file__).parent.parent / "data" / "pdfs"


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------


class NWDoc(FPDF):
    """FPDF subclass with Northwind Labs header/footer and helpers."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.doc_title = title
        self.set_margins(15, 20, 15)
        self.set_auto_page_break(auto=True, margin=18)

    # -- Header ---------------------------------------------------------------

    def header(self) -> None:
        from fpdf.enums import XPos, YPos  # noqa: PLC0415

        self.set_font("Helvetica", "B", 10)
        self.set_text_color(50, 50, 50)
        self.cell(0, 8, "Northwind Labs", new_x=XPos.RIGHT, new_y=YPos.TOP)
        self.set_font("Helvetica", "", 10)
        self.set_x(-80)
        self.cell(60, 8, self.doc_title, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(180, 180, 180)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)

    # -- Footer ---------------------------------------------------------------

    def footer(self) -> None:
        self.set_y(-13)
        self.set_draw_color(180, 180, 180)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 100, 100)
        self.cell(0, 8, f"Page {self.page_no()}", align="C")

    # -- Helpers --------------------------------------------------------------

    def h1(self, text: str) -> None:
        self.set_x(self.l_margin)
        self.ln(3)
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(20, 20, 60)
        self.multi_cell(0, 7, text)
        self.set_draw_color(80, 80, 180)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)
        self.set_text_color(0, 0, 0)

    def h2(self, text: str) -> None:
        self.set_x(self.l_margin)
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(30, 30, 100)
        self.multi_cell(0, 6, text)
        self.ln(1)
        self.set_text_color(0, 0, 0)

    def body(self, text: str) -> None:
        self.set_x(self.l_margin)
        self.set_font("Helvetica", "", 10)
        self.set_text_color(0, 0, 0)
        self.multi_cell(0, 5, text)
        self.ln(1)

    def bullet(self, text: str, indent: int = 4) -> None:
        from fpdf.enums import XPos, YPos  # noqa: PLC0415

        self.set_font("Helvetica", "", 10)
        self.set_x(self.l_margin + indent)
        bullet_w = 5
        text_w = self.w - self.l_margin - self.r_margin - indent - bullet_w
        self.cell(bullet_w, 5, "-", new_x=XPos.RIGHT, new_y=YPos.TOP)
        self.multi_cell(text_w, 5, text)

    def numbered(self, n: int, text: str, indent: int = 4) -> None:
        from fpdf.enums import XPos, YPos  # noqa: PLC0415

        self.set_font("Helvetica", "", 10)
        self.set_x(self.l_margin + indent)
        num_w = 7
        text_w = self.w - self.l_margin - self.r_margin - indent - num_w
        self.cell(num_w, 5, f"{n}.", new_x=XPos.RIGHT, new_y=YPos.TOP)
        self.multi_cell(text_w, 5, text)

    def table(
        self,
        headers: list[str],
        rows: list[list[str]],
        col_widths: list[float] | None = None,
    ) -> None:
        """Render a simple bordered table."""
        usable = self.w - self.l_margin - self.r_margin
        if col_widths is None:
            w = usable / len(headers)
            col_widths = [w] * len(headers)

        self.set_font("Helvetica", "B", 9)
        self.set_fill_color(220, 225, 240)
        self.set_draw_color(140, 140, 160)
        for i, h in enumerate(headers):
            self.cell(col_widths[i], 7, h, border=1, fill=True)
        self.ln()

        self.set_font("Helvetica", "", 9)
        self.set_fill_color(255, 255, 255)
        fill = False
        for row in rows:
            if self.get_y() > self.h - self.b_margin - 14:
                self.add_page()
            self.set_fill_color(248, 248, 252) if fill else self.set_fill_color(255, 255, 255)
            for i, cell in enumerate(row):
                self.cell(col_widths[i], 6, cell, border=1, fill=True)
            self.ln()
            fill = not fill
        self.ln(2)

    def italic_note(self, text: str) -> None:
        self.set_x(self.l_margin)
        self.set_font("Helvetica", "I", 9)
        self.set_text_color(80, 80, 80)
        self.multi_cell(0, 5, text)
        self.set_text_color(0, 0, 0)
        self.ln(1)

    def bold_body(self, text: str) -> None:
        self.set_x(self.l_margin)
        self.set_font("Helvetica", "B", 10)
        self.multi_cell(0, 5, text)
        self.set_font("Helvetica", "", 10)


# ---------------------------------------------------------------------------
# Document builders
# ---------------------------------------------------------------------------


def build_employee_handbook() -> None:
    doc = NWDoc("Employee Handbook")

    # -- Page 1 --
    doc.add_page()
    doc.h1("Northwind Labs - Employee Handbook")
    doc.italic_note("Version 3.1 | Issued by People Operations | Last updated September 2025")
    doc.ln(2)
    doc.h2("Welcome to Northwind Labs")
    doc.body(
        "Northwind Labs is a ~120-person software company headquartered in Portland, Oregon. "
        "We build developer-tools and analytics platforms for mid-market engineering teams. "
        "This handbook covers your first two weeks and the policies that govern ongoing "
        "employment. Read it once cover to cover; you will sign a code-of-conduct "
        "acknowledgment by the end of your first week."
    )

    doc.h2("Day 1 Priorities")
    doc.body("On Day 1 you will complete the following tasks before leaving the office:")
    doc.numbered(
        1,
        "Collect your laptop from the IT desk on the second floor and confirm that your "
        "OS username matches your company email (you@northwind.example).",
    )
    doc.numbered(
        2,
        "Sign the Employment Agreement and Code of Conduct form in BambooHR. HR will send "
        "the DocuSign link to your personal email before 9 a.m. on Day 1.",
    )
    doc.numbered(
        3,
        "Attend the HR Orientation session at 10 a.m. in the Cascades room (or Zoom link "
        "in the calendar invite for remote employees). The session covers benefits "
        "enrollment, leave policies, and the company culture overview.",
    )
    doc.numbered(
        4,
        "Meet your Onboarding Buddy - your manager will introduce you over Slack before " "lunch.",
    )
    doc.numbered(
        5,
        "Set up your password manager account using the IT welcome email (see IT Setup "
        "Guide for step-by-step instructions).",
    )

    # -- Page 2 --
    doc.add_page()
    doc.h2("End of First Week")
    doc.body("By the end of your first week (Day 5) you must complete:")
    doc.numbered(
        1,
        "Complete security awareness training in the Learning Portal. The module takes "
        "roughly 45 minutes. You will receive a completion certificate by email.",
    )
    doc.numbered(2, "Book a 1:1 with your direct manager for every week in your first 90 days.")
    doc.numbered(3, "Post a brief self-introduction in the #introductions Slack channel.")
    doc.numbered(
        4,
        "Complete the benefits enrollment form in BambooHR (see Benefits Overview for "
        "deadlines).",
    )
    doc.ln(2)
    doc.bold_body("Engineers only:")
    doc.body(
        "By the end of your first week, request GitHub access for the repositories listed in "
        "the Engineering Onboarding Confluence page. Your manager must approve the request "
        "before access is granted."
    )
    doc.bold_body("Sales only:")
    doc.body(
        "By the end of your first week, work with your manager to get your CRM account "
        "provisioned in Salesforce."
    )
    doc.bold_body("Designers only:")
    doc.body(
        "By the end of your first week, request a Figma seat from your design lead and "
        "schedule the design system walkthrough."
    )

    doc.h2("Within 10 Business Days")
    doc.numbered(1, "Complete the first pipeline review meeting if you are on the Sales team.")
    doc.numbered(
        2,
        "Complete on-call shadowing for one full on-call rotation if you are on an "
        "Engineering team.",
    )
    doc.numbered(3, "Complete the design system walkthrough if you are a Designer.")

    # -- Page 3 --
    doc.add_page()
    doc.h1("Policies")

    doc.h2("Leave Policy")
    doc.body(
        "Northwind Labs offers flexible PTO. There is no fixed accrual; employees may take "
        "PTO at their discretion with reasonable notice to their manager and team."
    )
    doc.bold_body("Planned leave:")
    doc.body(
        "notify your manager at least 3 days in advance for absences of 1-2 days. For "
        "absences of 3 days or more, follow the extended-leave process in BambooHR."
    )
    doc.bold_body("Unplanned absence:")
    doc.body("notify your manager and team as early as possible on the day of the absence.")

    doc.h2("Code of Conduct")
    doc.body(
        "All employees must read and acknowledge the Code of Conduct. You will sign the "
        "acknowledgment form in DocuSign by the end of your first week. The full Code of "
        "Conduct is available on the Confluence intranet."
    )

    doc.h2("Equipment Policy")
    doc.body(
        "Northwind Labs issues each employee a laptop and any peripherals required for the "
        "role. Equipment must be treated with reasonable care."
    )
    doc.bold_body("On departure:")
    doc.body(
        "equipment must be returned within 24 hours of your last day. Devices must be wiped "
        "to factory settings. Failure to return equipment on time may result in the cost "
        "being deducted from the final paycheck."
    )
    doc.body(
        "Accessories (keyboard, mouse, monitor cable) may be kept by the employee at the "
        "company's discretion."
    )

    # -- Page 4 --
    doc.add_page()
    doc.h1("Contacts and Acknowledgment")

    doc.h2("Key Contacts")
    doc.table(
        ["Department", "Contact", "Email"],
        [
            ["People Operations (HR)", "Jordan Reyes", "jordan.reyes@northwind.example"],
            ["IT Helpdesk", "Sam Patel", "it-help@northwind.example"],
            ["Payroll", "Dana Kim", "payroll@northwind.example"],
            ["Office Manager", "Riley Torres", "office@northwind.example"],
        ],
        [60, 50, 60],
    )

    doc.h2("Acknowledgment")
    doc.body(
        "By completing the DocuSign form in BambooHR on Day 1, you confirm that you have "
        "received, read, and understood this Employee Handbook and agree to abide by all "
        "policies herein."
    )
    doc.body(
        "Northwind Labs reserves the right to update this handbook at any time. Material "
        "changes will be communicated by email and require a fresh acknowledgment."
    )
    doc.italic_note("People Operations - people@northwind.example - +1 (503) 555-0100")

    doc.output(str(OUT_DIR / "Employee_Handbook.pdf"))
    print("  Employee_Handbook.pdf written (4 pages)")


def build_it_setup_guide() -> None:
    doc = NWDoc("IT Setup Guide")

    # -- Page 1 --
    doc.add_page()
    doc.h1("Northwind Labs - IT Setup Guide")
    doc.italic_note("Version 2.4 | Issued by IT Operations | Last updated October 2025")
    doc.ln(2)
    doc.h2("Overview")
    doc.body(
        "This guide walks every new employee through setting up their laptop, accounts, and "
        "remote-access tools. Complete every section in order. Contact the IT Helpdesk at "
        "it-help@northwind.example or Slack #it-help if you get stuck."
    )

    doc.h2("Step 1 - Activate your Northwind Account")
    doc.numbered(1, "Open the activation link in the welcome email sent to your personal address.")
    doc.numbered(
        2,
        "Set a password of at least 14 characters containing uppercase, lowercase, a digit, "
        "and a special character.",
    )
    doc.numbered(
        3,
        "Save the password in the company password manager (1Password). Your 1Password "
        "invitation is in a separate welcome email from no-reply@northwind.example.",
    )

    doc.h2("Step 2 - Set up Two-Factor Authentication (2FA)")
    doc.body("Two-factor authentication is mandatory for every Northwind account.")
    doc.numbered(1, "Download the Okta Verify app on your mobile device (iOS or Android).")
    doc.numbered(2, "Navigate to accounts.northwind.example and click Set up 2FA.")
    doc.numbered(3, "Scan the QR code displayed on screen with Okta Verify.")
    doc.numbered(4, "Enter the 6-digit code shown in the app to confirm the enrollment.")
    doc.numbered(
        5,
        "Store the backup recovery codes in 1Password under the entry Northwind Account.",
    )
    doc.ln(2)
    doc.bold_body("You must complete 2FA setup by the end of Day 1.")
    doc.body(
        "IT access to Slack, GitHub, and internal systems is blocked until 2FA is active on "
        "your account."
    )

    # -- Page 2 --
    doc.add_page()
    doc.h2("Step 3 - Connect to Slack")
    doc.numbered(1, "Install Slack from slack.com/downloads.")
    doc.numbered(2, "Sign in to the northwindlabs Slack workspace using your Okta SSO credentials.")
    doc.numbered(
        3,
        "Join the following channels: #general, #engineering, #announcements, "
        "#introductions, and your team channel (e.g., #eng-platform).",
    )
    doc.numbered(
        4,
        "Enable desktop and mobile notifications so you do not miss time-sensitive messages.",
    )

    doc.h2("Step 4 - Install Required Software")
    doc.body("Install the following tools before the end of Day 1:")
    doc.bullet("1Password desktop app - 1password.com/downloads")
    doc.bullet("Zoom - zoom.us/download")
    doc.bullet("Slack - see Step 3")
    doc.bullet("VPN client (Tailscale) - download from tailscale.com; authenticate with Okta SSO")

    # -- Page 3 --
    doc.add_page()
    doc.h1("Engineering and Remote Access")

    doc.h2("VPN Setup (All Employees)")
    doc.body("Tailscale provides zero-config VPN access to internal services.")
    doc.numbered(1, "Install Tailscale (see Step 4).")
    doc.numbered(2, "Click Log in and authenticate with your Northwind Okta account.")
    doc.numbered(3, "Verify connectivity by pinging internal.northwind.example from a terminal.")
    doc.body(
        "Tailscale must be active whenever you access internal services from outside the " "office."
    )

    doc.h2("GitHub Access (Engineers Only)")
    doc.numbered(
        1,
        "Create a personal GitHub account at github.com if you do not have one, or use "
        "your existing account.",
    )
    doc.numbered(
        2,
        "Add your GitHub username to the Engineering Onboarding sheet linked from the "
        "#eng-onboarding Slack channel.",
    )
    doc.numbered(
        3,
        "Your manager will add you to the NorthwindLabs GitHub organization. You will "
        "receive an invitation email; accept it within 24 hours.",
    )
    doc.numbered(4, "Clone the nw-platform repository and confirm you can push a test branch.")
    doc.ln(2)
    doc.bold_body("Engineers only:")
    doc.body(
        "Complete the dev environment setup using the scripts/bootstrap.sh script in "
        "nw-platform. It installs the required Node and Python versions, sets up pre-commit "
        "hooks, and runs the test suite to confirm the environment is healthy."
    )

    doc.h2("Equipment Return")
    doc.body(
        "If you leave the company, all Northwind-issued equipment is subject to return. "
        "There is a 48-hour return window starting from the date and time recorded as your "
        "final day in BambooHR. Equipment returned after this window may incur charges. "
        "Coordinate pickup or drop-off with the IT desk (it-help@northwind.example)."
    )

    # -- Page 4 --
    doc.add_page()
    doc.h1("Troubleshooting and Helpdesk")

    doc.h2("Common Issues")
    doc.table(
        ["Issue", "First step", "Escalate to"],
        [
            [
                "Cannot activate account",
                "Check spam folder for welcome email",
                "it-help@northwind.example",
            ],
            [
                "2FA device lost",
                "Log in with backup code from 1Password",
                "IT Helpdesk - reset 2FA in Okta",
            ],
            [
                "Slack SSO fails",
                "Re-authenticate Okta in browser",
                "it-help@northwind.example",
            ],
            [
                "VPN not connecting",
                "Confirm Tailscale is running; re-auth Okta",
                "it-help@northwind.example",
            ],
            [
                "GitHub invite not received",
                "Check spam; ask manager to resend",
                "it-help@northwind.example",
            ],
        ],
        [55, 65, 50],
    )

    doc.h2("IT Helpdesk Hours")
    doc.body("Monday-Friday, 8 a.m.-6 p.m. Pacific Time.")
    doc.body("Walk-in support: second floor, Room IT-204.")
    doc.body("Remote support: Slack #it-help or email it-help@northwind.example.")
    doc.body(
        "After-hours emergencies: call +1 (503) 555-0199 and leave a voicemail; on-call IT "
        "will respond within 2 hours."
    )
    doc.italic_note("IT Operations - it-help@northwind.example - +1 (503) 555-0199")

    doc.output(str(OUT_DIR / "IT_Setup_Guide.pdf"))
    print("  IT_Setup_Guide.pdf written (4 pages)")


def build_security_policy() -> None:
    doc = NWDoc("Security Policy")

    # -- Page 1 --
    doc.add_page()
    doc.h1("Northwind Labs - Security Policy")
    doc.italic_note("Version 1.8 | Issued by Information Security | Last updated November 2025")
    doc.ln(2)
    doc.h2("Purpose and Scope")
    doc.body(
        "This policy establishes minimum security standards for all Northwind Labs employees, "
        "contractors, and vendors who access company systems. Compliance is mandatory. "
        "Violations may result in disciplinary action up to and including termination."
    )
    doc.body("Questions: security@northwind.example.")

    doc.h2("Two-Factor Authentication (2FA)")
    doc.body(
        "Two-factor authentication is required on all accounts connected to Northwind systems."
    )
    doc.bullet(
        "Enroll using Okta Verify (preferred) or a hardware key (YubiKey, available from IT)."
    )
    doc.bullet(
        "New employees must complete 2FA enrollment within their first week of joining "
        "Northwind Labs. Accounts without 2FA are automatically suspended after the grace "
        "period ends."
    )
    doc.bullet(
        "If your 2FA device is lost or replaced, contact the IT Helpdesk immediately to "
        "initiate a reset. Do not attempt to disable 2FA yourself."
    )

    # -- Page 2 --
    doc.add_page()
    doc.h1("Account Security Requirements")

    doc.h2("Password Standards")
    doc.body("All passwords for Northwind-managed systems must meet the following requirements:")
    doc.bullet("Minimum 14 characters")
    doc.bullet(
        "At least one uppercase letter, one lowercase letter, one digit, and one special "
        "character"
    )
    doc.bullet("Must not reuse the last 12 passwords")
    doc.bullet(
        "Must be stored in the company-approved password manager (1Password); do not write "
        "passwords on paper or store them in plain text files"
    )

    doc.h2("Security Awareness Training")
    doc.body(
        "All employees must complete the Security Awareness Training module in the Learning "
        "Portal within their first week. The module covers:"
    )
    doc.bullet("Phishing recognition and reporting")
    doc.bullet("Safe data handling and classification")
    doc.bullet("Incident reporting procedures")
    doc.body(
        "Completion is tracked automatically. Employees who have not completed the training "
        "within the deadline will receive a reminder from People Operations."
    )

    # -- Page 3 --
    doc.add_page()
    doc.h1("Data Handling and Acceptable Use")

    doc.h2("Data Classification")
    doc.body("Northwind Labs classifies data into four levels:")
    doc.numbered(
        1,
        "Public - information intentionally shared externally (marketing materials, job "
        "postings).",
    )
    doc.numbered(
        2,
        "Internal - information for internal use only (meeting notes, internal wikis).",
    )
    doc.numbered(
        3,
        "Confidential - business-sensitive information (source code, roadmaps, customer "
        "data). Access is role-based.",
    )
    doc.numbered(
        4,
        "Restricted - highly sensitive information (security credentials, PII, financial "
        "records). Access requires explicit approval from the CISO.",
    )
    doc.body(
        "Employees must handle all data at the appropriate classification level. When in "
        "doubt, treat data as Confidential."
    )

    doc.h2("Acceptable Use")
    doc.body(
        "Company-issued equipment may be used for limited personal use that does not "
        "interfere with work duties, does not involve prohibited content, and does not "
        "introduce security risks (e.g., installing unlicensed software)."
    )
    doc.body(
        "Remote work: when working outside the office, connect to internal services only "
        "over the company VPN (Tailscale). Do not use public Wi-Fi without VPN enabled."
    )

    # -- Page 4 --
    doc.add_page()
    doc.h1("Incident Response and Contacts")

    doc.h2("Reporting Security Incidents")
    doc.body(
        "If you suspect a security incident (phishing email received, account compromise, "
        "lost device, unauthorized access), report it immediately:"
    )
    doc.numbered(1, "Email security@northwind.example with subject line SECURITY INCIDENT.")
    doc.numbered(2, "Do not attempt to investigate or remediate the incident yourself.")
    doc.numbered(
        3,
        "Preserve all evidence (do not delete emails, do not reboot the affected device "
        "until instructed).",
    )
    doc.numbered(
        4,
        "The security team will acknowledge within 1 business hour and provide instructions.",
    )

    doc.h2("Key Security Contacts")
    doc.table(
        ["Role", "Name", "Email"],
        [
            ["CISO", "Morgan Ellis", "morgan.ellis@northwind.example"],
            ["Security Operations", "on-call team", "security@northwind.example"],
            ["IT Helpdesk", "Sam Patel", "it-help@northwind.example"],
        ],
        [60, 50, 60],
    )
    doc.italic_note("Information Security - security@northwind.example")

    doc.output(str(OUT_DIR / "Security_Policy.pdf"))
    print("  Security_Policy.pdf written (4 pages)")


def build_benefits_overview() -> None:
    doc = NWDoc("Benefits Overview")

    # -- Page 1 --
    doc.add_page()
    doc.h1("Northwind Labs - Benefits Overview")
    doc.italic_note("Version 2.0 | Issued by People Operations | Last updated August 2025")
    doc.ln(2)
    doc.h2("Introduction")
    doc.body(
        "Northwind Labs offers a comprehensive benefits package to full-time employees. "
        "This document summarizes enrollment deadlines, plan options, and key contacts. "
        "Full plan details are available in BambooHR under My Benefits."
    )
    doc.body(
        "Eligibility begins on your hire date for new employees. You have a limited window "
        "to enroll; benefits not elected within the enrollment period require a qualifying "
        "life event to change."
    )

    doc.h2("Medical Insurance")
    doc.body("Northwind Labs offers three medical plan tiers through Aetna:")
    doc.table(
        ["Plan", "Monthly Premium (Employee)", "Deductible", "Out-of-Pocket Max"],
        [
            ["Basic HMO", "$0 (fully covered)", "$1,500", "$4,000"],
            ["Enhanced PPO", "$85", "$750", "$2,500"],
            ["Premier PPO", "$210", "$250", "$1,500"],
        ],
        [38, 52, 32, 38],
    )
    doc.body(
        "Northwind Labs covers 100% of the Basic HMO premium for the employee. Dependents "
        "may be added at the rates shown in BambooHR."
    )

    # -- Page 2 --
    doc.add_page()
    doc.h2("Dental and Vision")
    doc.bullet(
        "Dental: Delta Dental PPO; $0 employee premium for preventive care; 80% coverage "
        "for basic restorative; 50% for major restorative."
    )
    doc.bullet("Vision: VSP; one exam per year covered at 100%; $150 frame/lens allowance.")

    doc.h2("Leave Policy")
    doc.body(
        "Northwind Labs operates a flexible PTO model. There is no fixed cap; employees are "
        "expected to take PTO in a manner that does not disrupt team delivery."
    )
    doc.bold_body("Planned leave:")
    doc.body(
        "a minimum of 5 business days notice is required for planned absences to allow for "
        "coverage planning. Submit your request in BambooHR and confirm with your manager. "
        "Last-minute PTO requests (fewer than 5 business days notice) will be evaluated at "
        "the manager's discretion."
    )
    doc.bold_body("Parental leave:")
    doc.body(
        "12 weeks fully paid, available to all parents regardless of gender. Notify People "
        "Operations at least 60 days before the expected leave start date."
    )
    doc.bold_body("Sick leave:")
    doc.body(
        "there is no separate sick-leave bank; sick days are covered by the flexible PTO "
        "balance."
    )

    # -- Page 3 --
    doc.add_page()
    doc.h2("Benefits Enrollment Deadlines")
    doc.body(
        "You must complete benefits enrollment within 30 days of your hire date. Elections "
        "made after this window require a qualifying life event and cannot be backdated."
    )
    doc.body(
        "Enrollment is completed in BambooHR. If you need help, contact Jordan Reyes at "
        "jordan.reyes@northwind.example."
    )

    doc.h2("Retirement (401k)")
    doc.body(
        "Northwind Labs offers a 401k through Fidelity. Employees are eligible to enroll "
        "immediately on hire. The company matches 50% of contributions up to 6% of base "
        "salary (3% maximum company match)."
    )
    doc.body("Enroll at netbenefits.fidelity.com using your Northwind SSO.")

    doc.h2("Additional Perks")
    doc.bullet(
        "Learning and Development: $1,500 per year for courses, books, and conferences. "
        "Submit receipts via BambooHR for reimbursement."
    )
    doc.bullet(
        "Home Office Stipend: $500 one-time stipend for remote employees to set up their "
        "workspace. Submit a receipt within 90 days of hire."
    )
    doc.bullet("Mental Health: EAP through Lyra Health; unlimited sessions; fully covered.")

    # -- Page 4 --
    doc.add_page()
    doc.h1("Contacts and Enrollment Checklist")

    doc.h2("Benefits Enrollment Checklist")
    doc.body("Complete each item within 30 days of your hire date:")
    doc.numbered(1, "Log in to BambooHR and navigate to My Benefits > Open Enrollment.")
    doc.numbered(2, "Select a medical plan (Basic HMO, Enhanced PPO, or Premier PPO).")
    doc.numbered(
        3,
        "Add dependents if applicable (spouse, domestic partner, children under 26).",
    )
    doc.numbered(4, "Elect or waive dental and vision coverage.")
    doc.numbered(5, "Enroll in the 401k at netbenefits.fidelity.com.")
    doc.numbered(
        6,
        "Submit any Learning and Development or Home Office Stipend receipts if applicable.",
    )

    doc.h2("Key Benefits Contacts")
    doc.table(
        ["Benefit", "Contact", "Email"],
        [
            ["Medical, Dental, Vision", "Jordan Reyes (HR)", "jordan.reyes@northwind.example"],
            ["401k", "Fidelity Benefits Line", "1-800-343-0860"],
            ["EAP (Mental Health)", "Lyra Health", "+1 (877) 505-7147"],
            ["Home Office Stipend", "People Operations", "people@northwind.example"],
        ],
        [55, 50, 65],
    )
    doc.italic_note("People Operations - people@northwind.example - +1 (503) 555-0100")

    doc.output(str(OUT_DIR / "Benefits_Overview.pdf"))
    print("  Benefits_Overview.pdf written (4 pages)")


def build_team_directory() -> None:
    doc = NWDoc("Team Directory")

    # -- Page 1 --
    doc.add_page()
    doc.h1("Northwind Labs - Team Directory")
    doc.italic_note("Version 5.2 | Issued by People Operations | Last updated November 2025")
    doc.ln(2)
    doc.h2("About This Directory")
    doc.body(
        "This directory lists the core teams at Northwind Labs, their leads, and primary "
        "Slack channels. Use it to find the right person for onboarding questions."
    )
    doc.body(
        "For the full employee directory (phone extensions, office locations), log in to "
        "BambooHR and navigate to Company > Directory."
    )

    doc.h2("Engineering Teams")
    doc.table(
        ["Team", "Lead", "Email", "Slack Channel"],
        [
            ["Platform Engineering", "Alex Oduya", "alex.oduya@northwind.example", "#eng-platform"],
            ["Frontend Engineering", "Priya Nair", "priya.nair@northwind.example", "#eng-frontend"],
            ["Data Engineering", "Wei Chen", "wei.chen@northwind.example", "#eng-data"],
            ["Site Reliability", "Tomas Rivera", "tomas.rivera@northwind.example", "#eng-sre"],
        ],
        [42, 36, 60, 32],
    )

    doc.h2("Product and Design")
    doc.table(
        ["Team", "Lead", "Email", "Slack Channel"],
        [
            ["Product Management", "Sarah Kimura", "sarah.kimura@northwind.example", "#product"],
            ["Design", "Maya Johansson", "maya.johansson@northwind.example", "#design"],
            ["UX Research", "Dev Patel", "dev.patel@northwind.example", "#ux-research"],
        ],
        [42, 36, 60, 32],
    )

    # -- Page 2 --
    doc.add_page()
    doc.h1("Sales, Marketing, and Operations")

    doc.h2("Sales and Marketing")
    doc.table(
        ["Team", "Lead", "Email", "Slack Channel"],
        [
            [
                "Account Executives",
                "Chris Lombardi",
                "chris.lombardi@northwind.example",
                "#sales-ae",
            ],
            [
                "Sales Development",
                "Fatima Al-Hassan",
                "fatima.alhassan@northwind.example",
                "#sales-sdr",
            ],
            ["Marketing", "Lena Vasquez", "lena.vasquez@northwind.example", "#marketing"],
            ["Customer Success", "Omar Nguyen", "omar.nguyen@northwind.example", "#cs-team"],
        ],
        [42, 36, 62, 30],
    )

    doc.h2("Operations and Support")
    doc.table(
        ["Team", "Lead", "Email", "Slack Channel"],
        [
            [
                "People Operations (HR)",
                "Jordan Reyes",
                "jordan.reyes@northwind.example",
                "#people-ops",
            ],
            ["IT Operations", "Sam Patel", "it-help@northwind.example", "#it-help"],
            ["Finance", "Dana Kim", "dana.kim@northwind.example", "#finance"],
            ["Legal", "Avery Monroe", "avery.monroe@northwind.example", "#legal"],
        ],
        [42, 36, 62, 30],
    )

    # -- Page 3 --
    doc.add_page()
    doc.h1("Onboarding Contacts and First-Week Checklist")

    doc.h2("Your Onboarding Contacts")
    doc.body("Every new hire is assigned an Onboarding Buddy from their team. Your buddy will:")
    doc.bullet("Introduce you to the team on Day 1 (over Slack or in person).")
    doc.bullet("Schedule a team introduction meeting within your first week.")
    doc.bullet("Be your go-to person for informal questions during the first 30 days.")
    doc.body(
        "If you have not heard from your Onboarding Buddy by noon on Day 1, message "
        "people@northwind.example."
    )

    doc.h2("First-Week Social Checklist")
    doc.body("Complete these steps to get connected during your first week:")
    doc.numbered(
        1,
        "Post a self-introduction in #introductions (name, role, fun fact, photo optional).",
    )
    doc.numbered(2, "Join your team Slack channel and introduce yourself.")
    doc.numbered(
        3,
        "Add yourself to the team page on Confluence (your buddy will walk you through " "this).",
    )
    doc.numbered(
        4,
        "Book your recurring 1:1 with your manager (ask your manager for their preferred "
        "scheduling tool - most use Calendly).",
    )
    doc.numbered(
        5,
        "Attend the weekly all-hands meeting (every Thursday at 10 a.m. Pacific; calendar "
        "invite sent on Day 1).",
    )

    # -- Page 4 --
    doc.add_page()
    doc.h2("Key Company-Wide Channels")
    doc.table(
        ["Channel", "Purpose"],
        [
            ["#general", "Company-wide announcements and discussion"],
            ["#announcements", "Official company news (read-only)"],
            ["#introductions", "New-hire introductions"],
            ["#random", "Off-topic, fun conversation"],
            ["#it-help", "IT support requests"],
            ["#people-ops", "HR questions"],
        ],
        [50, 120],
    )
    doc.italic_note("People Operations - people@northwind.example - +1 (503) 555-0100")

    doc.output(str(OUT_DIR / "Team_Directory.pdf"))
    print("  Team_Directory.pdf written (4 pages)")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Writing PDFs to {OUT_DIR}/")
    build_employee_handbook()
    build_it_setup_guide()
    build_security_policy()
    build_benefits_overview()
    build_team_directory()
    print("Done. 5 PDFs generated.")


if __name__ == "__main__":
    main()
