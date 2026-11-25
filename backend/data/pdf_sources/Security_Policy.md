# Northwind Labs — Security Policy

*Version 1.8 | Issued by Information Security | Last updated November 2025*

---

## Purpose and Scope

This policy establishes minimum security standards for all Northwind Labs employees,
contractors, and vendors who access company systems. Compliance is mandatory.
Violations may result in disciplinary action up to and including termination.

Questions: security@northwind.example.

---

## Page 2: Account Security Requirements

### Password Standards

All passwords for Northwind-managed systems must meet the following requirements:

- Minimum 14 characters
- At least one uppercase letter, one lowercase letter, one digit, and one special
  character
- Must not reuse the last 12 passwords
- Must be stored in the company-approved password manager (1Password); do not write
  passwords on paper or store them in plain text files

### Two-Factor Authentication (2FA)

Two-factor authentication is required on all accounts connected to Northwind systems.

- Enroll using Okta Verify (preferred) or a hardware key (YubiKey, available from IT).
- New employees must complete 2FA enrollment within their first week of joining
  Northwind Labs. Accounts without 2FA are automatically suspended after the grace
  period ends.
- If your 2FA device is lost or replaced, contact the IT Helpdesk immediately to
  initiate a reset. Do not attempt to disable 2FA yourself.

### Security Awareness Training

All employees must complete the Security Awareness Training module in the Learning
Portal within their first week. The module covers:

- Phishing recognition and reporting
- Safe data handling and classification
- Incident reporting procedures

Completion is tracked automatically. Employees who have not completed the training
within the deadline will receive a reminder from People Operations.

---

## Page 3: Data Handling and Acceptable Use

### Data Classification

Northwind Labs classifies data into four levels:

1. **Public** — information intentionally shared externally (marketing materials, job
   postings).
2. **Internal** — information for internal use only (meeting notes, internal wikis).
3. **Confidential** — business-sensitive information (source code, roadmaps, customer
   data). Access is role-based.
4. **Restricted** — highly sensitive information (security credentials, PII, financial
   records). Access requires explicit approval from the CISO.

Employees must handle all data at the appropriate classification level. When in doubt,
treat data as Confidential.

### Acceptable Use

Company-issued equipment may be used for limited personal use that does not interfere
with work duties, does not involve prohibited content, and does not introduce security
risks (e.g., installing unlicensed software).

Remote work: when working outside the office, connect to internal services only over
the company VPN (Tailscale). Do not use public Wi-Fi without VPN enabled.

---

## Page 4: Incident Response and Contacts

### Reporting Security Incidents

If you suspect a security incident (phishing email received, account compromise, lost
device, unauthorized access), report it immediately:

1. Email security@northwind.example with subject line **SECURITY INCIDENT**.
2. Do not attempt to investigate or remediate the incident yourself.
3. Preserve all evidence (do not delete emails, do not reboot the affected device
   until instructed).
4. The security team will acknowledge within 1 business hour and provide instructions.

### Key Security Contacts

| Role | Name | Email |
|---|---|---|
| Chief Information Security Officer (CISO) | Morgan Ellis | morgan.ellis@northwind.example |
| Security Operations | on-call team | security@northwind.example |
| IT Helpdesk (device/account issues) | Sam Patel | it-help@northwind.example |

*Information Security — security@northwind.example*
