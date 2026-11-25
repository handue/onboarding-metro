# Evaluation Report

**Model:** granite3.3:8b  
**Provider:** ollama  
**Map generated at:** 2026-11-25T01:27:38.502567+00:00  
**Evaluated at:** 2026-11-25T02:17:25.438286+00:00  

## Metrics

| Metric | Value | Detail |
|--------|-------|--------|
| AI stations | 20 | — |
| GT stations | 18 | — |
| Matched | 15 | — |
| Precision | 0.75 | 15/20 |
| Recall | 0.833 | 15/18 |
| Line accuracy | 0.8 | over 15 matched |
| Day exact | 0.8 | over 15 matched |
| Conflict recall | 1.0 | 4 flagged |
| Conflict precision | 0.75 | 3/4 |
| Sources verified (≥90) | 30/42 | — |
| Flagged for review | 6 | — |
| Coverage (task appears anywhere on the map) | 0.944 | 17/18 |

> Station match is one-to-one (each GT station is claimed by at most one AI station); coverage is many-to-one (a GT station is covered if any AI source—anywhere on the map—references the same document with a sufficiently similar quote).

## Matched

- GT: **Request GitHub Access and Dev Environment** ↔ AI: **Request GitHub Access** (score=101.0)
- GT: **Set Up Two-Factor Authentication** ↔ AI: **Set up Two-Factor Authentication (2FA)** (score=101.0)
- GT: **Set Up Password Manager** ↔ AI: **Set Up Password Manager** (score=101.0)
- GT: **Complete Security Awareness Training** ↔ AI: **Complete Security Awareness Training** (score=101.0)
- GT: **Meet Onboarding Buddy** ↔ AI: **Meet Onboarding Buddy** (score=101.0)
- GT: **First Pipeline Review Meeting** ↔ AI: **Complete First Pipeline Review Meeting (Sales)** (score=101.0)
- GT: **On-Call Shadowing** ↔ AI: **Complete On-Call Shadowing (Engineering)** (score=101.0)
- GT: **Provision CRM Account in Salesforce** ↔ AI: **Provision CRM Account (Sales)** (score=100.8)
- GT: **Collect and Set Up Laptop** ↔ AI: **Collect Laptop and Verify Username** (score=100.8)
- GT: **Book Recurring 1:1 with Manager** ↔ AI: **Schedule 1:1 with Manager** (score=100.8)
- GT: **Request Figma Seat and Design System Walkthrough** ↔ AI: **Request Figma Seat (Designers)** (score=100.8)
- GT: **Understand Equipment Return Policy** ↔ AI: **Return Equipment on Departure** (score=100.7)
- GT: **Attend HR Orientation** ↔ AI: **Attend All-Hands Meeting** (score=100.6)
- GT: **Connect to Slack** ↔ AI: **Connect to Slack** (score=90.0)
- GT: **Understand Leave Policy** ↔ AI: **Follow Leave Notification Rules** (score=88.0)

## Missed (GT stations not matched)

- Post Intro and Join Team Channels
- Sign Code of Conduct Acknowledgment
- Complete Benefits Enrollment

## Extra (AI stations not matched)

- Introduce Yourself in #introductions
- Complete Dev Environment Setup (Engineers Only)
- Complete Design System Walkthrough (Designers)
- Activate Northwind Account
- Configure VPN

## Uncovered (GT stations not covered by any AI source)

- Connect to Slack
