# Project 2: Clinic Bot (Medical Assistant)

## Overview
A Telegram bot for clinics and doctors that handles patient inquiries, appointment booking, and pre/post-operative instructions.

## Target Customer
Private clinics, dental practices, and specialist doctors (starting with general surgery).

## Problem Statement
Doctors and clinic staff waste time answering:
- Appointment availability
- Pre-operative instructions
- Post-operative care questions
- Clinic location and hours
- Insurance and payment queries

## Solution
An AI-powered medical assistant that:
1. Books and manages appointments
2. Sends pre-op reminders and instructions
3. Provides post-op care guidance
4. Answers common medical FAQs
5. Escalates urgent cases to human staff

## Technical Requirements

### Channels
- Telegram (primary — easy for doctors to adopt)
- WhatsApp (via Evolution API)

### Features
- Appointment scheduling with calendar integration
- Pre-operative instruction delivery
- Post-operative follow-up automation
- Symptom triage (urgent vs non-urgent)
- Medical FAQ with evidence-based answers
- Multi-language support (Arabic + English)

### Tech Stack
- FastAPI webhook endpoints
- Redis for session management
- ARQ for async reminders and follow-ups
- OpenRouter (Gemini Flash) for LLM
- PostgreSQL for appointments and patient data
- PubMed API for evidence-based responses

### Integration Points
- Google Calendar / Outlook for appointments
- SMS gateway for reminders
- EMR systems (future)

## Safety & Compliance

| Requirement | Implementation |
|-------------|---------------|
| Medical disclaimer | Every response includes: "This is an AI opinion — consult your doctor" |
| Emergency detection | Keywords trigger immediate human escalation |
| Data privacy | No PHI stored without consent |
| Audit trail | All interactions logged |

## Pricing Tiers

| Tier | Price | Appointments/Month | Features |
|------|-------|-------------------|----------|
| Starter | $199 | 100 | Booking + FAQ |
| Growth | $399 | 500 | + Pre/post-op automation |
| Pro | $699 | Unlimited | + EMR integration + Analytics |

## Success Metrics
- 80% reduction in appointment-related calls
- 95% patient satisfaction with bot responses
- Zero missed appointments due to reminders

## Implementation Priority: HIGH
- Doctor already interested (first customer)
- Clear value proposition
- Can be built in 3-5 days
