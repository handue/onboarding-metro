# Northwind Labs — IT Setup Guide

*Version 2.4 | Issued by IT Operations | Last updated October 2025*

---

## Overview

This guide walks every new employee through setting up their laptop, accounts, and
remote-access tools. Complete every section in order. Contact the IT Helpdesk at
it-help@northwind.example or Slack `#it-help` if you get stuck.

---

## Page 2: Accounts and Security Setup

### Step 1 — Activate your Northwind Account

1. Open the activation link in the welcome email sent to your personal address.
2. Set a password of at least 14 characters containing uppercase, lowercase, a digit,
   and a special character.
3. Save the password in the company password manager (1Password). Your 1Password
   invitation is in a separate welcome email from `no-reply@northwind.example`.

### Step 2 — Set up Two-Factor Authentication (2FA)

Two-factor authentication is mandatory for every Northwind account.

1. Download the Okta Verify app on your mobile device (iOS or Android).
2. Navigate to `accounts.northwind.example` and click **Set up 2FA**.
3. Scan the QR code displayed on screen with Okta Verify.
4. Enter the 6-digit code shown in the app to confirm the enrollment.
5. Store the backup recovery codes in 1Password under the entry **Northwind Account**.

**You must complete 2FA setup by the end of Day 1.** IT access to Slack, GitHub, and
internal systems is blocked until 2FA is active on your account.

### Step 3 — Connect to Slack

1. Install Slack from `slack.com/downloads`.
2. Sign in to the `northwindlabs` Slack workspace using your Okta SSO credentials.
3. Join the following channels: `#general`, `#engineering`, `#announcements`,
   `#introductions`, and your team channel (e.g., `#eng-platform`).
4. Enable desktop and mobile notifications so you do not miss time-sensitive messages.

### Step 4 — Install Required Software

Install the following tools before the end of Day 1:

- **1Password** desktop app — `1password.com/downloads`
- **Zoom** — `zoom.us/download`
- **Slack** — see Step 3
- **VPN client (Tailscale)** — download from `tailscale.com`; authenticate with Okta SSO

---

## Page 3: Engineering and Remote Access

### VPN Setup (All Employees)

Tailscale provides zero-config VPN access to internal services.

1. Install Tailscale (see Step 4).
2. Click **Log in** and authenticate with your Northwind Okta account.
3. Verify connectivity by pinging `internal.northwind.example` from a terminal.

Tailscale must be active whenever you access internal services from outside the office.

### GitHub Access (Engineers Only)

1. Create a personal GitHub account at `github.com` if you do not have one, or use
   your existing account.
2. Add your GitHub username to the **Engineering Onboarding** sheet linked from the
   `#eng-onboarding` Slack channel.
3. Your manager will add you to the `NorthwindLabs` GitHub organization. You will
   receive an invitation email; accept it within 24 hours.
4. Clone the `nw-platform` repository and confirm you can push a test branch.

**Engineers only:** Complete the dev environment setup using the `scripts/bootstrap.sh`
script in `nw-platform`. It installs the required Node and Python versions, sets up
pre-commit hooks, and runs the test suite to confirm the environment is healthy.

### Equipment Return

If you leave the company, all Northwind-issued equipment is subject to return.
There is a **48-hour return window** starting from the date and time recorded as your
final day in BambooHR. Equipment returned after this window may incur charges.
Coordinate pickup or drop-off with the IT desk (`it-help@northwind.example`).

---

## Page 4: Troubleshooting and Helpdesk

### Common Issues

| Issue | First step | Escalate to |
|---|---|---|
| Cannot activate account | Check spam folder for welcome email | it-help@northwind.example |
| 2FA device lost | Log in with backup code from 1Password | IT Helpdesk — reset 2FA in Okta |
| Slack SSO fails | Re-authenticate Okta in browser | it-help@northwind.example |
| VPN not connecting | Confirm Tailscale is running; re-auth Okta | it-help@northwind.example |
| GitHub invite not received | Check spam; ask manager to resend | it-help@northwind.example |

### IT Helpdesk Hours

Monday–Friday, 8 a.m.–6 p.m. Pacific Time.

Walk-in support: second floor, Room IT-204.
Remote support: Slack `#it-help` or email it-help@northwind.example.
After-hours emergencies: call +1 (503) 555-0199 and leave a voicemail; on-call IT will
respond within 2 hours.

*IT Operations — it-help@northwind.example — +1 (503) 555-0199*
