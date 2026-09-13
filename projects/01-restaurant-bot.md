# Project 1: Restaurant Bot

## Overview
A WhatsApp/Telegram bot for restaurants that handles menu inquiries, table bookings, and FAQs automatically.

## Target Customer
Small-to-medium restaurants, cafes, and food trucks in Egypt and the Gulf.

## Problem Statement
Restaurants receive hundreds of daily messages asking about:
- Menu items and prices
- Opening hours
- Table availability
- Delivery options
- Location

Staff waste time answering repetitive questions.

## Solution
An AI-powered bot that:
1. Shows interactive menu
2. Handles table reservations
3. Answers FAQs automatically
4. Integrates with delivery platforms

## Technical Requirements

### Channels
- WhatsApp (via Evolution API for testing, Meta Cloud API for production)
- Telegram (for quick demos)

### Features
- Interactive menu with categories and prices
- Table booking with time slots
- FAQ automation (hours, location, delivery)
- Order status tracking
- Multi-language support (Arabic + English)

### Tech Stack
- FastAPI webhook endpoints
- Redis for session management and debouncing
- ARQ for async task processing
- OpenRouter (Gemini Flash) for LLM
- PostgreSQL for bookings and menu data

### Integration Points
- Talabat / HungerStation / Deliveroo APIs (optional)
- Google Maps for location
- Calendar system for bookings

## Pricing Tiers

| Tier | Price | Messages/Month | Features |
|------|-------|---------------|----------|
| Starter | $299 | 1,000 | Menu bot + FAQ |
| Growth | $599 | 5,000 | + Booking + Multi-location |
| Pro | $999 | Unlimited | + Delivery integration + Analytics |

## Success Metrics
- Response time < 2 seconds
- 90% query resolution without human intervention
- 30% reduction in staff workload

## Implementation Priority: HIGH
- Fast to build (2-3 days)
- Easy to demo
- Clear ROI for customers
