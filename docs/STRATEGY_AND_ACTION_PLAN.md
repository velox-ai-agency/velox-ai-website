# Velox-AI Strategy & Action Plan

**Version:** 1.0
**Date:** September 17, 2026
**Author:** Hermes Agent (Strategic Planning Division)

---

## 1. Executive Summary

Velox-AI is a Multi-Tenant AI Chatbot SaaS targeting SMEs in Egypt and the Gulf. The product automates customer interactions (orders, bookings, FAQs, lead capture) via WhatsApp and Telegram, with a focus on Arabic/Egyptian dialect support.

**Mission:** Become the #1 AI automation platform for Egyptian SMEs within 12 months.

**Revenue Target:** 50,000 EGP MRR by Month 6.

---

## 2. Current State Assessment

### ✅ Assets Built:
| Asset | Status | Value |
|-------|--------|-------|
| Tawasol AI Backend (FastAPI + ARQ + pgvector) | ✅ Working | Core product |
| Telegram Bot Integration | ✅ Working | Demo channel |
| Cloudflare Tunnel + DNS | ✅ Working | Infrastructure |
| 14 Cloudflare Pages Demos | ✅ Live | Social proof |
| n8n + Evolution API | ✅ Working | Automation stack |
| Multi-tenant architecture | ✅ Working | Scalable |

### ⚠️ Gaps:
| Gap | Impact | Priority |
|-----|--------|----------|
| No frontend admin panel | Can't self-serve clients | 🔴 High |
| No payment integration | Can't collect revenue | 🔴 High |
| No WhatsApp production | Missed market | 🟡 Medium |
| No medical knowledge base | Can't serve doctor client | 🟡 Medium |
| No sales process | Can't close deals | 🔴 High |

---

## 3. Strategic Positioning

### 3.1 Value Proposition

**For Restaurants:**
> "موظف طلبات بيشتغل 24/7 — بياخد الـ order، بيأكد مع العميل، وبيبعت للكيتشن. يوفر 3 ساعات يومياً."

**For Clinics:**
> "مساعد ذكي بيساعد في التشخيص الأولي، بيحجز المواعيد، وبيتابع مع المرضى."

**For Real Estate:**
> "موظف مبيعات متاح طول الوقت — بيعرض العقارات، بيفلتر العملاء، وبيحجز الـ viewings."

### 3.2 Competitive Moat

| Competitor | Their Weakness | Our Advantage |
|------------|---------------|---------------|
| ChatGPT | No Arabic dialect, no integrations | Egyptian Arabic + WhatsApp |
| Manual labor | Expensive, unavailable 24/7 | Cheaper, always on |
| Other chatbots | English-first, no local support | Arabic-first, local support |

---

## 4. Go-to-Market Strategy

### 4.1 Beachhead Market: Restaurants in Cairo

**Why restaurants:**
- Highest pain point (WhatsApp orders)
- Easiest to demonstrate ROI
- Largest segment in Egypt
- Word-of-mouth potential

**Target profile:**
- 10-50 employees
- Already using WhatsApp for orders
- Paying 1-2 employees for customer service
- Located in Cairo (Maadi, Nasr City, Zamalek, New Cairo)

### 4.2 Sales Motion

**Phase 1: Direct Outreach (Month 1-2)**
1. Visit restaurants in person
2. Show live demo on Telegram
3. Offer 14-day free trial
4. Close with monthly subscription

**Phase 2: Referral Program (Month 3-4)**
- 20% discount for referrals
- Case studies from early clients
- Testimonials + metrics

**Phase 3: Partnerships (Month 5-6)**
- POS system integrations (Foodics, Otel)
- Delivery platform integrations (Talabat, Elmenus)
- Business consultants

### 4.3 Pricing Strategy

| Tier | Price | Features | Target |
|------|-------|----------|--------|
| **Starter** | 2,500 EGP/mo | Chatbot + Menu + FAQ | Small cafes |
| **Growth** | 5,000 EGP/mo | + Orders + Kitchen + Analytics | Restaurants |
| **Pro** | 10,000 EGP/mo | + Delivery + Payment + Multi-location | Chains |
| **Enterprise** | Custom | Custom integrations + SLA | Large businesses |

---

## 5. Product Roadmap

### Phase 1: Foundation (Month 1) — "Demo Ready"
- [ ] Fix Cloudflare Dashboard routes
- [ ] Complete Telegram Bot demo
- [ ] Record demo video (real restaurant scenario)
- [ ] Create pricing page
- [ ] Set up payment (Paymob/Fawry)

### Phase 2: MVP (Month 2) — "First Paying Client"
- [ ] Simple admin panel (menu management)
- [ ] Order flow (cart → confirm → kitchen notification)
- [ ] Basic analytics (conversations, orders, revenue)
- [ ] Onboarding flow (self-serve trial)

### Phase 3: Growth (Month 3-4) — "Scale"
- [ ] WhatsApp Business API integration
- [ ] Delivery platform APIs (Talabat, Elmenus)
- [ ] Payment integration (Paymob)
- [ ] Multi-language (Gulf Arabic, English)
- [ ] Referral system

### Phase 4: Expansion (Month 5-6) — "New Verticals"
- [ ] Medical diagnostic bot (doctor client)
- [ ] Real estate bot
- [ ] Appointment booking system
- [ ] CRM integration
- [ ] White-label option

---

## 6. Revenue Model

### 6.1 Revenue Streams

| Stream | Description | Timeline |
|--------|-------------|----------|
| Subscriptions | Monthly SaaS fees | Month 2 |
| Setup fees | One-time onboarding | Month 2 |
| Custom development | Vertical-specific features | Month 4 |
| Transaction fees | Payment processing | Month 5 |

### 6.2 Unit Economics

| Metric | Value |
|--------|-------|
| Average Revenue Per User (ARPU) | 5,000 EGP/mo |
| Customer Acquisition Cost (CAC) | 1,500 EGP |
| Lifetime Value (LTV) | 30,000 EGP (6 months) |
| LTV:CAC Ratio | 20:1 |
| Gross Margin | 85% |

### 6.3 Targets

| Month | Clients | MRR | Revenue |
|-------|---------|-----|---------|
| 1 | 0 | 0 | Demo phase |
| 2 | 2 | 10,000 | First revenue |
| 3 | 5 | 25,000 | Product-market fit |
| 4 | 10 | 50,000 | Scale |
| 5 | 15 | 75,000 | Growth |
| 6 | 20 | 100,000 | Target |

---

## 7. Action Plan: Next 30 Days

### Week 1: Demo Perfection
| Day | Task | Owner | Deliverable |
|-----|------|-------|-------------|
| 1 | Fix Cloudflare routes | Hisham | `api.veloxai.work` live |
| 2 | Test Telegram Bot end-to-end | Hermes | Working demo |
| 3 | Record demo video | Hisham | 2-min video |
| 4 | Create pricing page | Claude | Landing page |
| 5 | Set up Paymob account | Hisham | Payment ready |

### Week 2: Outreach Preparation
| Day | Task | Owner | Deliverable |
|-----|------|-------|-------------|
| 6 | Build prospect list (50 restaurants) | Hisham | Spreadsheet |
| 7 | Create pitch deck | Claude | 5-slide deck |
| 8 | Prepare demo script | Hisham | 10-min script |
| 9 | Set up CRM (simple) | Hermes | Tracking system |
| 10 | Practice demo delivery | Hisham | Ready to present |

### Week 3: First Outreach
| Day | Task | Owner | Deliverable |
|-----|------|-------|-------------|
| 11 | Visit 5 restaurants (Maadi) | Hisham | 5 demos |
| 12 | Visit 5 restaurants (Nasr City) | Hisham | 5 demos |
| 13 | Follow up with interested | Hisham | 2-3 meetings |
| 14 | Close first client | Hisham | Signed agreement |
| 15 | Onboard first client | Hermes + Hisham | Live bot |

### Week 4: Iterate & Scale
| Day | Task | Owner | Deliverable |
|-----|------|-------|-------------|
| 16 | Collect feedback | Hisham | Feature requests |
| 17 | Implement top 3 requests | Hermes | Updates live |
| 18 | Record case study | Hisham | Testimonial |
| 19 | Launch referral program | Hisham | Program live |
| 20 | Plan Month 2 | Both | Updated plan |

---

## 8. Key Performance Indicators (KPIs)

### 8.1 North Star Metric
**Monthly Recurring Revenue (MRR)**

### 8.2 Leading Indicators

| KPI | Month 1 | Month 2 | Month 3 |
|-----|---------|---------|---------|
| Demos given | 20 | 30 | 40 |
| Trial signups | 5 | 10 | 15 |
| Conversion rate | 20% | 25% | 30% |
| Churn rate | 0% | 5% | 5% |

### 8.3 Lagging Indicators

| KPI | Target |
|-----|--------|
| MRR | 50,000 EGP by Month 4 |
| Clients | 10 by Month 4 |
| NPS | >50 |
| Support tickets | <5/week |

---

## 9. Risks & Mitigations

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|------------|
| Can't close first client | Medium | High | Offer free trial, money-back guarantee |
| Technical issues | Low | Medium | Keep infrastructure simple, monitor 24/7 |
| Competition | Medium | Medium | Focus on Arabic + local support |
| Cash flow | Medium | High | Keep costs low, charge upfront |
| Scope creep | High | Medium | Stick to roadmap, say no to custom work |

---

## 10. Resource Requirements

### 10.1 Tools & Services

| Tool | Cost | Purpose |
|------|------|---------|
| Paymob | 2.5% per transaction | Payments |
| Cloudflare | $0 | Hosting + DNS |
| Oracle VPS | $0 (free tier) | Backend hosting |
| Telegram Bot API | $0 | Bot channel |

### 10.2 Time Allocation

| Activity | Hisham | Hermes | Claude |
|----------|--------|--------|--------|
| Sales & Outreach | 60% | — | — |
| Product Development | 20% | 40% | 80% |
| Support | 10% | 20% | — |
| Strategy | 10% | 10% | — |

---

## 11. Success Criteria

### ✅ Month 1 Success:
- [ ] Demo working end-to-end
- [ ] 20 demos given
- [ ] 2 trial signups
- [ ] 1 paying client

### ✅ Month 3 Success:
- [ ] 5 paying clients
- [ ] 25,000 EGP MRR
- [ ] <5% churn
- [ ] 1 case study

### ✅ Month 6 Success:
- [ ] 20 paying clients
- [ ] 100,000 EGP MRR
- [ ] 2 verticals (restaurants + clinics)
- [ ] Break-even

---

## 12. Immediate Next Steps

1. **Today:** Fix Cloudflare Dashboard routes
2. **Tomorrow:** Test Telegram Bot with real restaurant data
3. **Day 3:** Record demo video
4. **Day 4:** Build prospect list
5. **Day 5:** Start outreach

---

**Prepared by:** Hermes Agent — Strategic Planning
**Approved by:** Hisham Abulnaga, Founder & CEO, Velox-AI
