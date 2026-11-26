# Evaluation Report

**Model:** granite3.3:8b  
**Provider:** ollama  
**Map generated at:** 2026-11-25T08:11:12.559158+00:00  
**Evaluated at:** 2026-11-25T08:11:42.643509+00:00  

## Metrics

| Metric | Value | Detail |
|--------|-------|--------|
| AI stations | 20 | — |
| GT stations | 18 | — |
| Matched | 14 | — |
| Precision | 0.7 | 14/20 |
| Recall | 0.778 | 14/18 |
| Line accuracy | 0.857 | over 14 matched |
| Day exact | 0.786 | over 14 matched |
| Conflict recall | 0.667 | 4 flagged |
| Conflict precision | 0.5 | 2/4 |
| Sources verified (≥90) | 33/34 | — |
| Flagged for review | 0 | — |
| Coverage (task appears anywhere on the map) | 0.944 | 17/18 |

> Station match is one-to-one (each GT station is claimed by at most one AI station); coverage is many-to-one (a GT station is covered if any AI source—anywhere on the map—references the same document with a sufficiently similar quote).

## Matched

- GT: **Set Up Two-Factor Authentication** ↔ AI: **Set up Two-Factor Authentication** (score=101.0)
- GT: **Complete Security Awareness Training** ↔ AI: **Complete Security Awareness Training** (score=101.0)
- GT: **First Pipeline Review Meeting** ↔ AI: **Complete first pipeline review meeting (Sales team)** (score=101.0)
- GT: **On-Call Shadowing** ↔ AI: **Complete on-call shadowing (Engineering team)** (score=101.0)
- GT: **Connect to Slack** ↔ AI: **Connect to Slack** (score=101.0)
- GT: **Complete Benefits Enrollment** ↔ AI: **Complete benefits enrollment** (score=101.0)
- GT: **Collect and Set Up Laptop** ↔ AI: **Set up laptop and account** (score=100.8)
- GT: **Book Recurring 1:1 with Manager** ↔ AI: **Book a 1:1 with your Direct Manager** (score=100.8)
- GT: **Provision CRM Account in Salesforce** ↔ AI: **Provision CRM account (Sales only)** (score=100.8)
- GT: **Understand Equipment Return Policy** ↔ AI: **Return Equipment Within 24 Hours** (score=100.7)
- GT: **Request Figma Seat and Design System Walkthrough** ↔ AI: **Request Figma seat (Designers only)** (score=100.7)
- GT: **Request GitHub Access and Dev Environment** ↔ AI: **Dev Environment Setup (Engineers Only)** (score=100.6)
- GT: **Post Intro and Join Team Channels** ↔ AI: **Post a Brief Self-Introduction** (score=100.5)
- GT: **Meet Onboarding Buddy** ↔ AI: **Meet Onboarding Buddy** (score=90.0)

## Missed (GT stations not matched)

- Set Up Password Manager
- Attend HR Orientation
- Sign Code of Conduct Acknowledgment
- Understand Leave Policy

## Extra (AI stations not matched)

- GitHub Access (Engineers Only)
- Complete design system walkthrough (Designers only)
- Install Required Software
- Activate Northwind Account
- Configure VPN
- Attend All-Hands Meeting

## Uncovered (GT stations not covered by any AI source)

- Understand Leave Policy
