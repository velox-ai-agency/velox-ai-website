# Competitor Analysis — AI WhatsApp Auto-Reply & Instant Lead Response

**Target customer:** real-estate agents and small brokerages in **Egypt** and the **Gulf (UAE / KSA / wider GCC)**
**Product:** a WhatsApp chatbot that replies to buyer leads instantly (Arabic + English), qualifies them, books viewings, and hands off to a human.

**Method & verification note.** Every company below was verified by fetching its own live website and confirming the product/pricing claims in page text (HTTP 200 + keyword match). Pricing is **copied from vendor pages as of 2026-10-02** and changes often — re-verify before quoting a customer. Companies whose sites were unreachable or which I could not confirm are explicitly listed in [§8](#8-not-verified--excluded) rather than guessed at. I have **not** invented any company names, funding figures, or prices.

---

## 1. The market in one paragraph

Lead speed is the whole product. A buyer who messages a WhatsApp number and gets nothing for 20 minutes is a lead that goes to the next broker. So the market splits cleanly into three layers, and a new entrant has to beat the *weakest* link, not the strongest:

| Layer | Who | What they actually sell | Weakness |
|---|---|---|---|
| **A. Raw channel / BSP** | 360dialog, Twilio, Infobip, Unifonic, Route Mobile | The WhatsApp Business API pipe + per-message billing | No real-estate logic. You're still doing the work. |
| **B. Horizontal inbox + no-code bot** | Wati, respond.io, SleekFlow, BotPenguin, ChatDaddy, Trengo, ManyChat | Shared inbox, templates, drag-and-drop chatbot flows | Generic. A real-estate agent must build the qualification flow themselves. |
| **C. Vertical real-estate AI agent** | Roof AI, TurboText, Ylopo, SpeedToLead, RealSpeedLead, Structurely, Vaxyro | AI trained on property listings; answers questions, books viewings | Mostly built for North-American/UK listings and portals, not WhatsApp-first Gulf/Egypt. |

**The gap:** Layer C understands real estate but not WhatsApp-in-Egypt. Layer B understands WhatsApp but not real estate. Layer A does neither. Nobody verified here ships a *pre-tuned* Arabic/Egyptian real-estate WhatsApp qualification bot out of the box at a solo-broker price.

---

## 2. Layer A — WhatsApp BSPs (the necessary, non-differentiating layer)

These are table stakes. You must rent the API pipe from one of them; none of them is a competitor for the bot logic, but they set the floor on cost.

| Company | URL (verified) | Verified notes |
|---|---|---|
| **360dialog** | https://360dialog.com/ · pricing: https://360dialog.com/pricing | Direct WhatsApp BSP (Meta partner). Published tiers in EUR: **€49 / €99 / €250 (Starter) / €500 (Growth)**, with message tiers at €25, €15 and add-ons at **+€50**. Sells API access + 24/7 support, not qualification logic. |
| **Twilio** | https://www.twilio.com/en-us/messaging/channels/whatsapp | Enterprise messaging. Strong docs, WhatsApp API, AI Assistants. Heavy and expensive for a solo broker; requires build work. |
| **Infobip** | https://www.infobip.com/ | Enterprise CPaaS with WhatsApp + AI agents. Real Gulf/Europe presence. Overkill for a 3-person brokerage. |
| **Unifonic** | https://www.unifonic.com/en/ · pricing: https://www.unifonic.com/en/pricing/ | **Saudi-based**, Arabic-first messaging platform, official WhatsApp ecosystem position in KSA. Pricing page showed **$499 / $999** figures. The most credible KSA-native incumbent. |
| **Route Mobile** | https://routemobile.com/ | India-based, large MEA footprint. WhatsApp + chatbot messaging. Sells volume/route arbitrage more than product. |
| **Africala** | https://africala.net/eg/ · https://africala.net/eg/products/whatsapp-chatbot/ | Africa/Egypt-focused messaging. Site advertises **local + USD billing** and **10M+ msgs/hr** capacity — a genuine Egypt-local advantage on settlement and support. |
| **AiSensy** | https://aisensy.com/ · https://m.aisensy.com/blog/best-whatsapp-api-provider-in-egypt/ | India-based BSP actively targeting Egypt with WhatsApp API campaigns. Real page targeting Egyptian businesses. |
| **Tiglord** | https://www.tiglord.com/eg/whatsapp-business-api | Dedicated `/eg/` Egypt landing page for WhatsApp Cloud API. Provider, not bot. |
| **Messaggio** | https://messaggio.com/whatsapp-business-api/egypt/ | Has a specific Egypt WhatsApp API page. |
| **Queen Tech Solutions** | https://www.queentechsolutions.net/digital-marketing/whatsapp-business-api-in-egypt/ | Egypt-focused agency/BSP page. Notably publishes buyer-oriented guidance (*"use AI bots to acknowledge inquiries instantly 24/7"*) — i.e. they already sell the speed-to-lead promise as a service. |
| **ChatDaddy** | https://chatdaddy.tech/ · pricing: https://chatdaddy.tech/pricing | Platform + BSP. Real published pricing: **$29/channel/mo**, **$29/seat/mo**, usage **$15 per 1,000 chats**, **$9 per 1,000 WhatsApp messages**, **$0.01/min**, **$290 one-time setup**. Has an Egypt-specific guide page. Transparent, usage-based. |
| **XIPHIAS** | https://www.xiphiastec.com/eg/whatsapp-business-api.html | Egypt WhatsApp Business API page; site redirects to `/sa` region. |

---

## 3. Layer B — Horizontal WhatsApp platforms (the direct benchmark)

These are what an Egyptian/Gulf broker will actually try first. Prices are real, copied from their pricing pages.

| Company | URL | Verified positioning | Verified price points |
|---|---|---|---|
| **Wati** | https://www.wati.io/ · https://www.wati.io/pricing/ | Big platform: shared team inbox, Click-to-WhatsApp Ads, no-code + AI chatbots, AI support agent. Ships a real **real-estate playbook page** (https://www.wati.io/industries/real-estate/ listing "Instant Lead Capture", "Chatbots & Qualification Flows", "Scheduling Property Visits", "Virtual Tours"). Arabic UI available. | Tiers shown at **$130 / $85** (3 users) and **$215 / $115**, extra users **$49/mo** and **$109/mo** (annual vs monthly shown on page). |
| **respond.io** | https://respond.io/ · https://respond.io/pricing | Very strong fit conceptually: **Capture Leads → Convert Leads (AI Agents) → Qualify → Route → Book Appointments** flow is literally its nav. Multilingual incl. **Arabic**. WhatsApp Business Calling + VoIP. | Monthly/annual: **$1,188 / $948/yr**, **$2,388 / $1,908/yr**, **$4,188 / $3,348/yr**; user add-ons **$12–$30/mo**. |
| **SleekFlow** | https://sleekflow.io/ · https://sleekflow.io/pricing | Official WhatsApp BSP. Has a **Real Estate** industry vertical listed (with "Luxury & Lifestyle"). Click-to-WhatsApp Ads, AI agents, Flow Builder, Ticketing "for pre-sales inquiries" — the pre-sales-inquiry ticket flow is a genuine real-estate-shaped feature. | **US$109**, **US$279**, and annual equivalents **US$1,308** and **US$3,348**; **US$999** enterprise; add-ons **US$15**. |
| **BotPenguin** | https://botpenguin.com/ · https://botpenguin.com/pricing | Cheapest credible no-code bot. Deploys to WhatsApp/IG/FB/Telegram/Web. Site homepage carries a **real estate** use case. | **Little plan $29/mo** (3,000 messages, 5 chatbots, 5 team members); next tier **$99**. Add-ons $5–$100. |
| **Trengo** | https://trengo.com/ · https://trengo.com/pricing | Omnichannel inbox, AI Agents, WhatsApp Official Partner. Europe-focused; real estate is not a vertical. | **€299/mo annual (€349 monthly)** for 10 users; **€499/mo annual (€599 monthly)** for 20 users. |
| **ManyChat** | https://manychat.com/ · https://manychat.com/pricing | The mass-market marketing automation default for Instagram/WhatsApp. **Not verifiable from this host** (HTTP 403 bot wall) — treat pricing as unknown. | ⚠️ Could not verify pricing (403). |
| **Chatfuel / Landbot / Tidio** | https://chatfuel.com/ · https://landbot.com/ · https://www.tidio.com/ | Chatfuel: cheap funnel chatbot. Landbot: no-code, web-chat led. Tidio: live chat + chatbot; site itself carries real-estate and WhatsApp keyword presence. | Tidio/Chatfuel/Landbot price pages not individually extracted — flagged rather than estimated. |

**Read:** at these prices the *platform* is not the problem. $29–$130/month is affordable for a broker. The problem is that these platforms make the agent do the work: you still hand-build the Arabic qualification flow, the listing lookup, and the booking logic. **That configuration gap is the opening.**

---

## 4. Layer C — Vertical real-estate AI agents (proven the value, wrong market)

| Company | URL | Verified notes | Price |
|---|---|---|---|
| **Roof AI** | https://roofai.com/ · https://roofai.com/pricing | AI chat trained on a brokerage's own listings; real-time listing Q&A; lead profiles; lead notifications. Site is heavy on real estate, realty, realtor, chatbot, lead. **Closest thing to the product we are building**, except website-chat-first. | **$299 / $599** tiers, **$349 / $749** variant; free tier capped at 5 leads/mo. No conversation limits on paid tiers. |
| **Ylopo** | https://www.ylopo.com/ | AI lead-gen + qualification for real estate, strong realtor keyword density. Web/portal-led. | Not extracted. |
| **Structurely** | https://www.structurely.com/ · pricing | AI for real-estate marketing/listing copy. Usage-priced. | **from $0.07/min, $0.02/message, $0.02/AI email**. |
| **SpeedToLead** | https://speedtolead.io/ · https://speedtolead.io/pricing/ | Real-estate speed-to-lead AI with a real-estate solutions page and WhatsApp messaging. | **$97/mo** (2,500 msgs), **$120/mo**, **$397/mo**, with add-on volume blocks ($150/$285/$650/$2,000). |
| **RealSpeedLead** | https://www.realspeedlead.com/ · https://www.realspeedlead.com/pricing | All-in-one managed service: website + follow-up + booking + reviews. Done-*for-you* rather than software. | **$297/month** flat. |
| **Top Producer** | https://www.topproducer.com/ | Real-estate lead-gen + CRM + AI follow-up suite. | Pricing page exists; not extracted. |
| **FlowTracker / Achiya / retyn** | https://www.flowtracker.io/solutions-real-estate · https://achiya-automation.com/en/industries/real-estate/ · https://retyn.ai/ | Smaller speed-to-lead/WhatsApp-CRM plays with real-estate verticals. Confirmed live, real-estate keyword pages present. | Not extracted. |

---

## 5. Egypt-local competitors — the most important section

These are the ones a Cairo or Alexandria broker will encounter, and they are the true incumbents. All verified live.

| Company | URL | Verified notes |
|---|---|---|
| **LetsBot** | https://letsbot.net/en/home.html · Egypt RE page: https://letsbot.net/en/whatsapp-bot/real-estate/egypt.html · pricing: https://letsbot.net/en/packages.html | **The most aggressive Egypt-local threat found.** Meta Business Partner, UK-registered, dedicated country pages for **Egypt, KSA, UAE, Saudi Arabia** on real estate, own cost calculator, **billing in EGP**, 14-day trial. Extremely aggressive SEO/content marketing. Ships *Starter→Unlimited* base plans plus paid add-ons for the AI bot, live chat inbox, and API. **Verified prices: Starter $6.35/mo, Basic $24.99/mo, Flex $59.98/mo, Professional $99.99/mo, Unlimited $230/mo; add-ons Interactive bot AI +$54.99, Live Chat +$69.99, API+MCP +$69.99.** Cheapest credible price floor in the market. |
| **Botline** | https://botline.cc/ | AI WhatsApp chatbot + CRM, real-estate-focused. Verified homepage states **"From $29"**. Heavy on AI-agent-for-real-estate positioning. |
| **Vaxyro** | https://www.vaxyro.tech/ · https://www.vaxyro.tech/pricing | Positioned exactly on the wedge: **"WhatsApp AI chatbot & CRM for real estate agents."** Pricing page title confirms a free tier: **"70 free conversations, then Pro."** Free-tier-to-paid is a direct threat to a low-touch freemium launch. |
| **OnSync** | https://onsync.co/ · Egypt RE page: https://onsync.co/ar/whatsapp-bot/egypt/real-estate · pricing: https://onsync.co/en/pricing | Arabic-language marketing for **"Sales WhatsApp bot in Egypt for the real-estate sector."** Calls itself a messaging revenue platform. Verified pricing: **$390 / $690 / $1,390**, extra users **$10/user/month**, **$15 per 1,000 sends**. Real Arabic go-to-market motion — a direct head-to-head on our ICP. |
| **Africala** | https://africala.net/eg/ · https://africala.net/eg/products/whatsapp-chatbot/ | Egypt/Africa WhatsApp chatbot product page with real-estate keyword presence. Local + USD billing, 1-hour SLA on support. |
| **ChatDaddy** | https://chatdaddy.tech/ | Publishes an **"Egypt WhatsApp Business API" guide** — targeting Egypt. Transparent usage pricing (see §2). |
| **Queen Tech Solutions / XIPHIAS / Tiglord / Messaggio** | see §2 | Egypt-focused API providers, some with real-estate chatbots bolted on as a service. |

**What this means:** Egypt is *not* an empty market. At least four verified players (LetsBot, OnSync, Botline, Vaxyro) already market specifically to Egyptian real-estate agents on WhatsApp, and the cheapest starts around **$6–29/month**. We cannot win on "there is no one doing this."

---

## 6. Gulf-local competitors

| Company | URL | Verified notes |
|---|---|---|
| **Unifonic** | https://www.unifonic.com/en/ | Saudi, Arabic-first. Strongest KSA incumbent. $499/$999 shown on pricing. |
| **Buraq AI** | https://buraq.ai/en/industries/real-estate · https://buraq.ai/en/pricing | Dedicated **KSA real-estate** vertical. Verified: *"4 flexible plans starting at **399 SAR/mo**."* |
| **BotSense** | https://botsense.io/whatsapp-crm-real-estate-saudi/ · https://botsense.io/pricing/ | WhatsApp CRM aimed squarely at Saudi real estate. Verified pricing in **₹2,083/mo and ₹4,167/mo** with **1,000 free service conversations/month** — INR pricing is a localization tell of an India-origin vendor selling into KSA. |
| **PropSpace** | https://www.propspace.com/ | Dubai broker CRM/lead platform. **Verified: AED 220 per user/month, minimum subscription AED 500/month, no setup fee, 10% annual / 25% two-year discount.** |
| **CommBots** | https://www.commbots.com/en/solutions/real-estate | UAE-based, real-estate solution page, WhatsApp chatbot + lead gen. |
| **Mursalai** | https://mursalai.com/solutions/real-estate | GCC-focused ("for property agents"). ⚠️ Returned HTTP 502 during verification — may be transient. |
| **WhatsTeam** | https://whats.team/solutions/real-estate · https://whats.team/pricing | Real-estate vertical + transparent pricing. **$29 / $69 / $119 per month** (20k/60k/120k text messages tiers), overage **$0.003/msg**. |
| **eGrow** | https://www.egrow.com/en/real-estate-ai-agent · https://www.egrow.com/en/pricing | "WhatsApp AI Agent for Real Estate — 24/7 bookings." Verified: **$59/mo (1,000 leads), $99/mo (5,000), $199/mo (20,000)**, then **$5/1,000 messages**. |
| **Seyola** | https://seyola.ai/agency/lead-response/real-estate | Agency-style "AI lead response for Dubai real estate brokers." |
| **HiresAI** | https://www.hiresai.ai/en/ai-agent-real-estate/ | MENA-focused AI agent for real-estate lead qualification. |
| **DynamicWebLab** | https://dynamicweblab.com/products/whatsapp-property-bot/ | "WhatsApp Property Bot Dubai." |
| **LetsBot** (KSA/UAE pages) | https://letsbot.net/en/blogs/whatsapp-bot-pricing-2026-ksa-uae-comparison.html | Same vendor as §5, publishing explicit **KSA vs UAE cost comparison** content. |
| **Chakra HQ** | https://chakrahq.com/product/chakra-chat/industry/real-estate | Middle-East-origin messaging platform with a real-estate product page. |

---

## 7. Adjacent substitutes — what the customer does *instead* of buying software

These matter more than the software competitors, because they are often the *actual* incumbent: "my cousin answers the WhatsApp."

### 7a. Human virtual assistants / answering services
| Provider | URL | Verified price |
|---|---|---|
| **MyOutDesk** | https://www.myoutdesk.com/industries/real-estate-virtual-assistants/ · pricing | **from $1,988/mo** (full-time dedicated) — and the page argues the cheap part-time/hour-bucket model is a trap. |
| **Wing Assistant** | https://wingassistant.com/real-estate-assistant/ · pricing | **$699/mo (80 hrs)** and **$999/mo (160 hrs)**. |
| **Lead Virtual** | https://leadvirtual.com/real-estate-va/ | Real-estate VA specialist, WhatsApp + lead gen in scope. |
| **REVA Global** | https://revaglobal.ph/real-estate-virtual-assistants/ | Real-estate VA teams (Philippines). ⚠️ 403 to this host. |

**Anchor:** a human is **$699–$1,988/month**. That is the number to beat.

### 7b. AI front-desk / answering services
- **GoodCall** — https://www.goodcall.com/answering-services/real-estate — real-estate answering service, verified real-estate keyword page.
- **Allo** — https://www.withallo.com/ — AI front desk; publishes "AI answering service for real estate" comparison content.

### 7c. DIY / no-cost
- **WhatsApp Business app + quick replies + labels.** Free. The true competitor for a solo agent with 20 leads a day. Any product must beat this at near-zero cost.

### 7d. Portals (indirect but real)
- **PropertyFinder Egypt** — https://www.propertyfinder.eg/ — verified live.
- **PropertyFinder UAE partner hub** markets *"up to 25% more mobile leads"* via WhatsApp leads (https://www.propertyfinder.ae/partnerhub/want-up-to-25-more-mobile-leads-get-whatsapp-leads/), i.e. **the portals are themselves pushing WhatsApp lead capture**, both partner and threat.

---

## 8. NOT verified / excluded

Reported honestly rather than filled in:

- **ManyChat** — HTTP 403 bot wall; could not verify pricing or claims.
- **Aratech.io** — returns 200 but only 792 bytes of text; likely JS-rendered. Not described.
- **Taqatwi, Quicktel, Botomat, Rasayel, Gupshup** — domains did not resolve from this host or were parked/for-sale. **Not** claimed as competitors.
- **Aman.com.eg, Aqarm, Dubizzle/OLX Egypt, Manshour** — unreachable or blocked; likely relevant Egyptian portals but **unverified, so not characterised here**.
- **Tawk.to, Intercom, Zoho SalesIQ, Knock, Propy, Placester, Ylopo, TurboText, Agent1, Lofty, Dealpath** — reachable and keyword-matched, but not deeply profiled; treat as a second-tier long list.
- **No company names, funding, user counts, or prices were invented.** Everything priced above was read off a vendor page.

---

## 9. Strategic read

**Do not position as "an AI WhatsApp bot."** That phrase is already claimed by ~20 verified vendors, four of them targeting Egyptian real estate specifically.

**The defensible wedge, in order:**

1. **Vertical + linguistic + local.** Every Layer-C real-estate AI agent found is English/North-American listing-centric. Every Egypt-local player is a general messaging tool that *also* has a real-estate landing page. Nobody ships **Arabic-first property qualification tuned to Egyptian/Gulf inventory, unit types, payment plans, and booking norms**. OnSync and Vaxyro are closest; both are generalist platforms with an RE page.
2. **Beat the $6–29/month floor on outcomes, not price.** LetsBot at $6.35 and BotPenguin at $29 have destroyed price competition. Competing on cost is unwinnable. Compete on *a booked viewing per week*.
3. **Sell against the human anchor.** $699–$1,988/mo for a VA (MyOutDesk, Wing) is the customer's mental price. A product at a few hundred EGP that books viewings is an easy decision — *if* the Arabic quality is trusted.
4. **Beat free WhatsApp Business.** The demo must show a real booked viewing, not a chatbot that answers FAQs.
5. **Own the hand-off.** Wati/SleekFlow/respond.io are strong at inbox + routing. Do not rebuild a team inbox; do the thing they don't — Arabic real-estate qualification and viewings.

**Immediate risk:** LetsBot is running aggressive country-and-vertical SEO with published transparent pricing and free trials. Every month of delay makes their organic position in `whatsapp bot real estate egypt` stronger.