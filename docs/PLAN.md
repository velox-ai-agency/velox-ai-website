# خطة البناء والتسعير والتسويق — Velox-AI

> **تاريخ الخطة:** سبتمبر 2026
> **الهدف:** بناء product قابل للبيع في 30 يوم

---

## 🎯 الـ Product:

### المنتج: AI Chatbot SaaS for SMEs

**عندك دلوقتي:**

| المكون | الحالة | الـ API |
|--------|--------|--------|
| FastAPI Backend | ✅ شغال | `localhost:8000` |
| n8n | ✅ شغال | `n8n.veloxai.work` |
| Evolution API | ✅ WhatsApp متصل | `evo.veloxai.work` |
| 9Router | ✅ AI LLM | `localhost:20128` |
| Cloudflare Tunnel | ✅ | secure access |

---

## 📋 خطة البناء (30 يوم):

### الأسبوع 1: الأساس (يوم 1-7)

| اليوم | المهمة | الناتج |
|------|--------|--------|
| 1 | نقل الـ n8n workflow من الـ iMac | Telegram Bot workflow شغال |
| 2 | ضبط Evolution API webhooks | WhatsAppBot يرد تلقائي |
| 3 | تجربة 5 cases سيناريوهات | نتأكد إن الـ AI بيرد صح |
| 4 | إعداد الـ Database (tenants) | أول tenant تجريبي |
| 5 | تجربة سرعة الرد | < 5 ثواني |
| 6 | إصلاح الأخطاء | System stable |
| 7 | إعداد demo account | حساب تجريبي للعملاء |

### الأسبوع 2: العميل الأول (يوم 8-14)

| اليوم | المهمة | الناتج |
|------|--------|--------|
| 8 | تحديد العميل الأول (مطعم/عيادة) | Prospect |
| 9 | Demo call + تحديد المتطلبات | Requirements doc |
| 10 | تخصيص البوت (prompts, responses) | Custom bot |
| 11 | اختبار مع العميل | Feedback |
| 12 | تعديل بناءً على feedback | Improved bot |
| 13 | إعداد الـ onboarding docs | Docs ready |
| 14 | Go-live 🚀 | First paying customer |

### الأسبوع 3: التقديم (يوم 15-21)

| اليوم | المهمة | الناتج |
|------|--------|--------|
| 15 | جمع feedback من العميل الأول | Testimonial |
| 16 | إعداد landing page | Page live |
| 17 | إعداد pricing page | واضح ومحدد |
| 18 | إعداد onboarding flow | Self-serve |
| 19 | إعداد الـ billing (Stripe) | الدفع شغال |
| 20 | إعداد الـ support (Telegram/Email) | Support ready |
| 21 | إطلاق العميل الثاني + الثالث | Growth |

### الأسبوع 4: النمو (يوم 22-30)

| اليوم | المهمة | الناتج |
|------|--------|--------|
| 22-23 | إعداد referral program | Workflows |
| 24-25 | بناء case studies | Content |
| 26-27 | إعداد حملات إعلانية | Ads |
| 28-29 | الوصول لـ 5 عملاء | Revenue |
| 30 | تقييم وتحسين | Next iteration |

---

## 💰 التسعير:

### الـ Tiers:

| الباقة | السعر | الرسائل/شهر | القنوات | الدعم |
|--------|-------|------------|---------|------|
| **Starter** | $149 | 2,000 | 1 (WhatsApp أو Telegram) | Email |
| **Growth** | $349 | 5,000 | 2 channels | Email + Chat |
| **Pro** | $649 | 15,000 | 3 channels | Priority |
| **Enterprise** | Custom | Unlimited | Unlimited | Dedicated |

### الـ Add-ons:

| الإضافة | السعر |
|---------|-------|
| Additional channel | +$50/channel |
| Custom AI model | +$100 |
| Medical/Surgical bot | +$200 |
| API access | +$150 |
| White-label | +$300 |

### الـ Comparison:

| الباقة | إحنا | Tidio | Zendesk | Landbot |
|--------|-------|-------|---------|---------|
| Entry | $149 | $29 | $55/agent | €45 |
| Mid | $349 | $749 | $115/agent | €295 |
| Enterprise | Custom | Custom | Custom | Custom |

---

## 📢 التسويق:

### الـ Channels:

| القناة | الفعل | التكلفة |
|--------|-------|--------|
| **Cold Email** | استهداف 500 SME/أسبوع | $0 |
| **LinkedIn Outreach** | 50 connection request/day | $0 |
| **Telegram Groups** | الانضمام لـ 10 groups + نشر | $0 |
| **WhatsApp Broadcast** | إرسال لـ contacts الموجودين | $0 |
| **Google Ads** | إعلانات محلية | $300/شهر |
| **Content Marketing** | محتوى عربي + إنجليزي | $0 |

### الـ Targeting:

| القطاع | الدولة | الـ Pain Point |
|--------|--------|---------------|
| مطاعم | مصر + الخليج | الرد على الحجوزات والاستفسارات |
| عيادات | مصر + الخليج | حجز المواعيد + تعليمات |
| متاجر | مصر | Tracking + Returns |
| مكاتب عقارية | الخليج | Lead qualification |

---

## 🎯 الـ Offers:

### العرض الأول (أول 10 عملاء):

| الباقة | السعر العادي | السعر الخاص |
|--------|-------------|-------------|
| Starter | $149 | **$99** (33% off) |
| Growth | $349 | **$249** (29% off) |

### الـ Free Trial:

| المدة | الرسائل | القنوات |
|-------|---------|---------|
| 14 يوم | 200 | 1 |

---

## 📊 الـ Unit Economics:

### تكلفة التشغيل الشهرية (per client):

| الباقة | LLM Cost | Hosting | Total | Revenue | Margin |
|--------|----------|---------|-------|---------|--------|
| Starter | $20 | $15 | $35 | $149 | 77% |
| Growth | $75 | $25 | $100 | $349 | 71% |
| Pro | $200 | $50 | $250 | $649 | 62% |

---

## 🎯 الـ Goals:

| الشهر | العملاء | الإيرادات | الهدف |
|-------|---------|----------|-------|
| 1 | 1-2 | $150-300 | First customer |
| 2 | 3-5 | $500-1,000 | Product-market fit |
| 3 | 6-10 | $1,500-3,000 | Growth |
| 6 | 20-30 | $5,000-10,000 | Scale |

---

## ⚡ الـ Next Action:

### بدي تبدأ بأي؟

| الأولوية | الفعل | المدة |
|----------|-------|-------|
| 1 | إعداد demo account + تجربته | يوم |
| 2 | إعداد landing page (موجود عندك Cloudflare Pages) | يوم |
| 3 | تحديد أول عميل محتمل | أسبوع |
| 4 | Demo call مع العميل | أسبوع |
| 5 | تخصيص البوت حسب احتياجه | أسبوع |
| 6 | Go-live + تحصيل أول دفعة | أسبوعين |

---

> **الخلاصة:**
> - ابنِ الأساس (الأسبوع 1)
> - خد عميل واحد (الأسبوع 2)
> - وسّع (الأسبوع 3-4)
>
> — لا تستنى لـ "product perfect" — ship fast, iterate.
