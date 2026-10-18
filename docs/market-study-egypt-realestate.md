# Market Study — AI WhatsApp Instant-Lead-Response for Egyptian Real-Estate Agents

**Product:** Velox-AI — a WhatsApp auto-reply / instant lead-response layer for buyer leads (FastAPI + ARQ + Redis + PostgreSQL, OpenRouter LLM chain, Groq Whisper for Arabic/Egyptian STT, Evolution API for WhatsApp transport).
**Target:** independent agents and small brokerages in Cairo, Giza, Alexandria, Sheikh Zayed, New Cairo, 6th of October.
**Date compiled:** 2 October 2026.
**Evidence rule:** every number below carries the URL it came from. Where I could not verify a figure from a primary/credible source, I say so explicitly rather than estimate. Numbers marked ⚠️ come from vendor or secondary sources and should be treated as directional, not audited.

---

## 1. Market context: how big and how hot is Egyptian real estate right now

| Data point | Value | Source |
|---|---|---|
| Total sales value, top 20 developers, FY2025 | **EGP 1.56tn, +10–11% YoY** | The Board Consulting FY2025 newsletter — https://theboardconsulting.com/wp-content/uploads/2026/03/The-Board-Consulting-2025-Full-Year-Newsletter.pdf |
| Sales **volume**, top 20 developers, FY2025 | **~68,000 units, −7% YoY** | same |
| Average ticket FY2025 | **~EGP 18m** (mid-size 42m), +3% | same |
| Top 10 developers' sales FY2025 | EGP 1.26tn = **74% of top-30 sales value** | same |
| TMG FY2025 contracted sales | EGP 382.2bn (#1); Palm Hills 207bn; Emaar 179bn | same; corroborated by https://enterpriseam.com/egypt/hardhats/egypts-real-estate-market-has-been-cooling-since-even-before-the-war-on-iran/ |
| Whole-market context 2024–25 | Egyptian property market ≈ **EGP 3.2tn**; North Coast alone ≈ EGP 1.2tn (36% of national) | Daily News Egypt citing The Board Consulting — https://www.dailynewsegypt.com/2026/06/05/talaat-moustafa-group-dominates-egypts-north-coast-market-with-egp-130bn-in-2025-sales/ |
| Residential price growth, April 2025 | **+30.4% YoY nominal, +14.5% inflation-adjusted** | Realting / Aqarmap — https://realting.com/news/egyptian-real-estate-market-analytics ; corroborated https://blogs.realestate.gov.eg/real-estate-market-trends-in-egypt/ |
| Aqarmap residential price index, Oct 2025 | **+13.25% YoY, 6,240 points**; +2.3× in 5 years | Realting (citing Aqarmap) — https://realting.com/news/egyptian-real-estate-market-analytics |
| Cairo residential stock, Q3 2025 | **~317,000 units**; 7,500 delivered in Q3, 13,800 more projected by Q4 2025 | JLL *Cairo Living Market Dynamics Q3 2025* — https://www.jll.com/content/dam/jllcom/en/us/documents/reports/research-reports/25-insights-cairo-living-market-dynamics-q3-2025.pdf |
| New Cairo / 6th Oct YoY, Q3 2025 | sale prices **+18.5% / +22.6%**; rents **+16.9% / +17.6%** | JLL (same) |
| Avg gross rental yield Q2 2025 | **6.77%** (New Cairo studios >10%; Mohandessin 13%; Sheikh Zayed 5–8%) | https://blogs.realestate.gov.eg/real-estate-market-trends-in-egypt/ ; Q4 2025 6.72% per Global Property Guide ⚠️ https://www.globalpropertyguide.com/middle-east/egypt/price-history |
| Developer price guidance 2025 / 2026 forecast | +20–30% in 2025; **arD expects +8–12% in 2026** | Association of Real Estate Developers via Zawya — https://www.zawya.com/en/business/real-estate/egypts-real-estate-market-enters-2026-with-greater-maturity-after-year-of-repositioning-369615 |
| Speculative demand collapse | Share of investment-first buyers fell from **55% (2024) to <20% (2025)** | The Board Consulting FY2025 (same newsletter) |
| Macro drag | CBE policy rate **19%** (held 6 straight meetings to Sep 2026; 525bp of cuts during 2025); headline inflation **14.5%** Aug 2026; housing & utilities sub-component **42.8%** | Trading Economics / CAPMAS — https://tradingeconomics.com/egypt/interest-rate , https://tradingeconomics.com/egypt/inflation-cpi |

**Read for the pitch.** This is a large, still-growing, inflation-hedged market — but it has just crossed from a speculative frenzy into a correction/normalisation. Developers held prices by stretching payment plans (average plan length went from 4.3 years in 2015 to over 8.5 years by 2024, per Aqarmap's *Egypt Real Estate Trends 2025* — https://i.aqarmap.com/trends/aqarmap-trends-2025-en-full.pdf). That matters commercially: when speculative buyers leave, the deals that remain are won by *speed, qualification and payment-plan transparency*, not by hype. That is exactly the job an instant-response bot does.

---

## 2. The addressable population of agents — and why "independent agent" is the right beachhead

| Data point | Value | Source |
|---|---|---|
| Realtors in Egypt | **30,000+ realtors**; **6,500+ registered brokerage/marketing companies** | Egyptian Association for Realtors, via Daily News Egypt — https://www.dailynewsegypt.com/2023/07/24/30k-realtors-over-6500-registered-brokerage-companies-operate-in-egypt-realtors-association/ |
| Brokerage market size (Mordor, whole market) | USD 586bn (2025) → 636bn (2026), 8.55% CAGR; **Greater Cairo = 86.15% of 2025 revenue**; residential 70.45%; individuals/households 67.05% | Mordor Intelligence — https://www.mordorintelligence.com/industry-reports/egypt-real-estate-brokerage-market |
| Commercial registry records | InfobelPRO lists **3,291 real-estate-agent entities** registered in Egypt's commercial registry (NACE 6831) | https://www.infobelpro.com/companies/egypt/real-estate-agents |

⚠️ Caveat worth being honest about: the Mordor "brokerage market" figure is transaction *value*, not brokerage *revenue*, and is roughly two orders of magnitude larger than the top-30 developer sales line. Use it for directional context only. The 30,000-realtor / 6,500-company figure is from 2023 and I found **no verified 2026 update** — I'm not 100% sure whether it has grown. Treat the TAM as "tens of thousands of agents, thousands of small firms," not as a precise count.

**Segment sizing arithmetic (clearly labelled as my estimate, not a cited figure).** If ~6,500 registered marketing companies hold ~70–80% of the agent population, the independent/owner-operator segment is plausibly 20,000–25,000 agents. At an illustrative EGP 3,000–5,000/month subscription (see §6), that is a EGP 60m–125m/month ARR ceiling — a realistic 3-year beachhead target is a few percent of it. Do not present this as sourced.

---

## 3. Why WhatsApp, and why *now* — the channel evidence

| Data point | Value | Source |
|---|---|---|
| Internet users, Egypt | **98.2m**, penetration **82.7%** (Oct 2025) | DataReportal *Digital 2026: Egypt* — https://datareportal.com/reports/digital-2026-egypt |
| Mobile connections | **121m**, 102% of population; 95.4% broadband-capable | same |
| Social media identities | **51.6m** (43.4% of population, Oct 2025) | same |
| Facebook ad reach, Egypt | **51.6m users**; ad reach = 52.5% of internet users; +4.95m (+10.6%) YoY | same (Meta ad tools) |
| Instagram ad reach | **21.7m users** (18.2% of population); +2.65m (+13.9%) YoY | same |
| TikTok 18+ ad reach | **48.8m users**, 65.5% of adults | same |
| Egypt WhatsApp users | **~52m MAU; 76% of smartphone users; 72% of online consumers message businesses via WhatsApp** | ⚠️ ChatDaddy vendor guide — https://chatdaddy.tech/blog/whatsapp-business-api-egypt (cites Statista/DataReportal lineage). I could **not** independently verify the 52m figure from DataReportal or Meta directly — DataReportal's Egypt report does not break out WhatsApp. Treat 52m as a good-faith vendor estimate, not a primary statistic. |
| Egyptian developers already use WhatsApp as a sales channel | "Developers like Talaat Moustafa Group, Palm Hills, SODIC use WhatsApp for lead qualification, virtual tours, payment-plan discussions" | ⚠️ same vendor source |

**The strategic point.** Facebook reach (~51.6m) and Instagram (~21.7m) are where the *lead* is bought; WhatsApp (~52m users, and effectively universal on mobile) is where the *conversation* is closed. The lead arrives as an ad click on Facebook/Instagram/TikTok and lands in a WhatsApp thread within a minute. A business that is slow on WhatsApp is not losing a lead politely — it is donating a warmed, already-interested buyer to the first competitor who answers. In a market where a serious buyer messages eight brokerages on a Friday evening (field observation, not a statistic), being first is the whole game.

---

## 4. The problem we are selling into: response time

This is the core pain claim, and it needs careful handling — a lot of the popular "speed to lead" statistics are vendor folklore.

**What is well-supported:**
- The MIT/Harvard Lead Response Management study (Oldroyd, first published 2007) found contacting a web lead within **5 minutes vs 30 minutes** dramatically increases odds of reaching and qualifying it; the often-quoted **21×** figure originates here. **Caveats that matter for an Egyptian sale:** it studied general B2B/B2C web leads, **not** real estate, and measured *contact and qualification*, not closed deals. — documented in https://vilartech.com/blog/real-estate-lead-response-time-egypt/
- NAR's repeated survey finding that **most buyers interview only one agent** before choosing. This is the mechanism that makes speed decisive.
- Meta ad traffic peaks in the **evening and at weekends** — precisely when a Cairo brokerage running a 10am–6pm Sun–Thu sales floor is closed. (Field observation from the same source; treat as an observation, not a statistic.)

**What I could NOT verify, and will not claim:** I found **no reliable published data on Egyptian real-estate median response times**. Any number a competitor quotes for "Egyptian agents take X hours to reply" should be treated as marketing. Do not put it in a deck without a source. The honest version of the pitch is: *"go measure your own median first-response time, split by hour of arrival — we bet there's a cliff outside working hours."* That measurement is itself a compelling demo.

**Local compounding factors (from vilartech's Egypt field work, same caveat — observation not statistic):**
1. **Bulk enquiry.** Buyers fan out across many brokerages; the first agent to send a real answer (price, payment plan, availability) becomes the reference point.
2. **WhatsApp silence is loud.** Buyers see delivered/read receipts; a 3-hour gap is a signal, not a neutral wait.
3. **Rota fixes don't work structurally.** Agents are on viewings; nobody covers 2am; triage is the least rewarding task and degrades under load.

**The product thesis, restated correctly:** the goal is *not* "thank you, an agent will contact you shortly" — buyers get four identical ones. It's a first reply that (a) names the specific unit/compound they asked about, (b) answers the price/payment-plan question before it's asked, and (c) asks exactly **one** qualifying question (budget, timeline, or cash vs instalments). That's the differentiated offer, and it's measurable.

---

## 5. Regulatory context — a tailwind for professional tooling

| Item | Detail | Source |
|---|---|---|
| Brokerage registration is now mandatory | **Law 21/2022** (amending Law 120/1982) makes registration compulsory; **Ministerial Decision 578/2025**, issued 16 Dec 2025, published 17 Jan 2026, effective **18 Jan 2026**, creates the GOEIC register | Property Finder / GOEIC — https://www.propertyfinder.eg/blog/en/real-estate-brokerage-law-egypt/ ; https://vilartech.com/blog/egypt-real-estate-broker-law-registration-2026/ |
| Four broker types | seller's broker, buyer's broker, dual broker, rental broker | same |
| Tiered categories by deal value | A >EGP 100m (capital EGP 1m); B >50m (EGP 500k); C >10m (EGP 50k); D ≤10m (EGP 20k) | same |
| Penalties for operating unregistered | up to **2 years' imprisonment** or fines EGP 50,000–1,000,000 | https://vilartech.com/blog/egypt-real-estate-broker-law-registration-2026/ |
| Written brokerage contract + non-cash payment above EGP 10,000; deal/commission register mandatory | Commercial Code Law 17/1999 Art. 192–205 + Law 21/2022 | https://vilartech.com/blog/real-estate-broker-commission-egypt/ |
| GOEIC training requirement | 3-day accredited course, **EGP 1,500**; GOEIC has a delivery protocol with Property Finder Egypt | https://vilartech.com/blog/egypt-real-estate-broker-law-registration-2026/ |

**Commercial implication:** a brokerage that now must keep a written contract, a deal register, and commission records per transaction is a brokerage that needs software it does not currently own. Velox-AI's conversation log + per-lead record is a natural compliance-adjacent artefact — this is a strong second-order sales argument and should be in the deck.

**Data-protection constraint (must be in the design, not just the deck):** **Law 151/2020** (Personal Data Protection Law) governs processing; the Egyptian Data Protection Center enforces it; explicit consent is required for processing and direct marketing; cross-border transfer restrictions apply; serious violations carry criminal penalties (reported as up to 5 years' imprisonment). ⚠️ The 5-year figure comes from a vendor summary (https://chatdaddy.tech/blog/whatsapp-business-api-egypt) — I have **not** verified the penalty article in the statute itself. The law's existence and consent requirement are solid (NATLEX: https://natlex.ilo.org/dyn/natlex2/r/natlex/fe/details?p3_isn=111246&cs=1c2P3AfHgLTzjaCaGdWFAqxMoyyVTno2m6emtknnETzOR4L35fstMiJNV2Ld5berdxzVg1ra8tYsrtKzsg). Get Egyptian counsel to confirm obligations before launch.

**WhatsApp Business Platform pricing (Meta, per-message since 1 July 2025):** Meta's official page confirms the shift to per-message charging effective 1 July 2025 and announces further changes for Meta Business Agent / service / utility messages from 1 Aug and 1 Oct 2026 (https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing). Egypt-specific rates quoted by a BSP ⚠️ (ChatDaddy, March 2026): marketing ≈ **$0.0972**, utility ≈ **$0.0096**, authentication ≈ **$0.0192**, **customer-initiated service conversations free**. **Get your own BSP quote before pricing the product** — this table is one vendor's, not Meta's official Egypt rate card.

---

## 6. Competitive landscape and pricing anchor

| Player | Position | Source |
|---|---|---|
| **Aqarmap** | Leading portal: **2m+ monthly users**, **267k+ live listings** on the site (their own about page cites 300k+ properties and 1,000+ compounds); **~35% of leads generated come from GCC, the US and Europe**; sells "Leads Insights" and "Supply & Demand" data products to brokers/developers | https://aqarmap.com.eg/i/aboutus/index.html ; https://i.aqarmap.com/trends/aqarmap-trends-2025-en-full.pdf ; https://aqarmap.com.eg/en/ (listing count read 2 Oct 2026) |
| **Property Finder Egypt** | #1-claimed portal; monetises via a **flat monthly subscription charged to brokers**, free for end users; now running broker-certification events with GOEIC under Law 21/2022 | https://www.reademergent.com/p/propertyfinder-menas-proptech-powerhouse ; https://www.propertyfinder.eg/blog/en/real-estate-brokerage-law-egypt/ |
| **Nawy** | Raised a **$52m Series A (May 2025)** led by Partech/DPI — largest proptech raise in the region; ~$75m in total equity + debt | TechCrunch — https://techcrunch.com/2025/05/11/egypts-nawy-lands-a-52m-series-a-to-take-on-mena/ ; DPI — https://www.dpi-llp.com/2025/05/12/nawy-raises-52-million-to-transform-real-estate-access-and-expand-proptech-innovation-across-mena/ |
| **Local CRM/AI vendors** | Solid Egypt announced AI in its real-estate CRM (2024); Vilartech/V Estate sells commission ledgers + speed-to-lead positioning; LeadsEstate, Whispyr AI, Solaia all market Egypt-specific lead-response/CRM | https://www.dailynewsegypt.com/2024/02/05/solid-egypt-announces-its-plan-to-apply-ai-technology-in-its-crm-system/ ; vilartech / leads-estate / solaia ⚠️ (most are vendors with unsourced claims — check each before citing) |
| **Direct WhatsApp use by developers** | TMG, Palm Hills, SODIC reportedly run WhatsApp lead qualification, virtual tours, payment-plan discussion at scale | ⚠️ vendor-sourced, https://chatdaddy.tech/blog/whatsapp-business-api-egypt |

**What's genuinely open:** the portals own *lead generation* and are charging brokers subscription for listings. Nobody credible owns *inbound WhatsApp triage and qualification* for the independent agent. Velox-AI sits one layer below the portal, on the channel the buyer actually replies on. The risk to manage is that Aqarmap/Property Finder add first-response tooling to their broker products — so the moat must be **Egyptian-Arabic conversation quality** (colloquial handling, STT on voice notes, code-switching with English), not just "we have a bot."

**Pricing anchor.** Property Finder's flat broker subscription is the closest public benchmark, but **I could not find its actual price** — do not invent one. My recommended structure (my view, not sourced):
- **Solo agent:** EGP 1,500–2,500/month — auto-reply 24/7, lead qualification, agent handoff.
- **Small brokerage (3–15 agents):** EGP 4,000–8,000/month — per-seat, plus shared inventory/lead pool.
- **Pay-per-qualified-lead option:** EGP 30–80 per *qualified* lead (not raw) — attractive to agents who refuse subscriptions; only viable once qualification precision is proven.
Anchor against the value of one saved deal: at a ~2–3% commission on an EGP 5m New Cairo unit, one deal ≈ EGP 100k–150k gross (see §7). One extra deal per quarter pays for a year.

---

## 7. Unit economics: what one lead is worth

Commission structure (all from https://vilartech.com/blog/real-estate-broker-commission-egypt/ citing Aqarmap guidance, Hapi Journal Jan 2026, Al-Borsa Nov 2025):

| Deal type | Commission | Source basis |
|---|---|---|
| Resale | **1.5%–2.5%** of property value, who pays set by agreement | Aqarmap guidance, updated Nov 2025 ⚠️ reported practice |
| Rental | **one month's rent**, commonly taken from both owner and tenant | same ⚠️ |
| Developer sales | traditional ≈ **≤2.5%**, but reported reaching **7% in New Cairo and 10–12% in some cases** Jan 2026; Real Estate Development Chamber deputy head argued commissions should not exceed 2.5% | Hapi Journal / Al-Borsa ⚠️ reported, contested |
| Agent's share inside a brokerage | some firms raised agents to **~70% of commission** (Nov 2025) — aggressive end; RE/MAX Jareed advertises 80% to agents ⚠️ | vilartech ; https://remaxjareed.com/en/blog/remax-jareed-agents-80-commission-split-egypt-2026/ |
| Referral fee | ~0.5% to clients who bring a buyer | same |

**Worked example (my arithmetic, using cited inputs):** EGP 5.5m New Cairo resale unit at 2% = **EGP 110k gross commission**; after a 70% agent split, EGP 33k to the agent, EGP 77k to the firm. At a developer-side 7% on an EGP 3m North Coast unit = EGP 210k gross. **This is why speed is worth real money here** — and why a subscription priced at single-digit thousands of EGP/month is an easy sell when one saved lead covers it.

**Legal note that matters for the AI's disclosure behaviour:** under Commercial Code Art. 194–195, a broker earns the fee on the **preliminary contract**, and if that contract is later rescinded the fee can still be claimed. The bot must therefore be trained **not** to make binding commitments on price, payment plan, or availability — those are the agent's calls and the developer's contract terms. This is both a legal-safety issue and a trust issue.

---

## 8. Sales motions that fit how Egyptian agents actually buy

1. **Agent-led, not company-led.** The 30,000-realtor / 6,500-company split means most buyers are solo operators with no procurement department and no budget process. Sell to the agent, not "the brokerage." One-person-company onboarding, card payment, cancel monthly.
2. **Sell the measurement, then the bot.** "Let me show you your own median first-response time by hour" is a free, undeniable demo. Most agents have never measured it (vilartech: most agencies cannot answer this). The bot is the fix for a number they just discovered is bad.
3. **Anchor on the worked example.** One saved New Cairo deal ≈ ten months of subscription. Avoid ROI claims you can't compute — give them the arithmetic tool with *their* unit price and *their* commission rate.
4. **Where to start geographically:** Sheikh Zayed, New Cairo/5th Settlement, 6th of October, NAC, then Alexandria. Rationale: Greater Cairo is 86.15% of brokerage revenue (Mordor), and JLL/Aqarmap data show these are the highest-growth and highest-rent-growth corridors (+18–23% sale prices YoY, +17–18% rents YoY in Q3 2025).
5. **Diaspora angle.** ~35% of Aqarmap leads come from GCC/US/Europe (Aqarmap Trends 2025). Agents selling to Egyptians abroad want replies at 3am Cairo time in Arabic *and* English — a real, demonstrable Velox-AI capability.
6. **Language is the moat, not the stack.** Buyers write Egyptian colloquial, mix English terms, and send voice notes. Groq Whisper STT on Egyptian dialect + a dialect-tuned LLM chain is a defensible differentiator; "we also have an LLM" is not.

---

## 9. Risks and what I could not verify

| Item | Status |
|---|---|
| Egypt WhatsApp user count (~52m) | ⚠️ Vendor-sourced only (ChatDaddy). Not confirmed in DataReportal or Meta primary data. Do not put in an investor deck without a primary source. |
| 30,000 realtors / 6,500 companies | From 2023; **no verified 2026 update found**. |
| Egyptian real-estate median response time | **No reliable published figure exists.** Never quote one. |
| PDPL criminal penalty (up to 5 years) | ⚠️ Vendor summary; not verified against the statute. Verify with Egyptian counsel. |
| WhatsApp API Egypt rate card | ⚠️ One BSP's published table, not Meta's official Egypt pricing. Get a direct BSP quote. |
| Mordor brokerage "market size" | Transaction value, not brokerage revenue — directional only. |
| 2.5% / 7% / 12% commission rates | Reported market practice and contested; **no legal rate exists** (Commercial Code Art. 192–205 leaves it to agreement → custom → judge). |
| Rent reform (Law 164/2025) | A 15% annual mandated increase on revalued "old rent" leases, implemented in phases across governorates from Sept 2025/Dec 2025; ~1.6m tenants affected per Türkiye Today ⚠️. Relevant context for rental-side inventory but not core to this product. https://www.egyptindependent.com/egypt-mandates-15-increase-to-deregulate-old-rent-leases/ |
| E-commerce WhatsApp adoption in Egypt ($9bn market) | ⚠️ Vendor-sourced; not used in any recommendation above. |

---

## 10. Sources (all accessed 2 October 2026)

1. The Board Consulting, *FY 2025 Real Estate Newsletter* — https://theboardconsulting.com/wp-content/uploads/2026/03/The-Board-Consulting-2025-Full-Year-Newsletter.pdf
2. Daily News Egypt, TMG / North Coast market — https://www.dailynewsegypt.com/2026/06/05/talaat-moustafa-group-dominates-egypts-north-coast-market-with-egp-130bn-in-2025-sales/
3. Daily News Egypt, 30k realtors / 6,500 brokerage companies — https://www.dailynewsegypt.com/2023/07/24/30k-realtors-over-6500-registered-brokerage-companies-operate-in-egypt-realtors-association/
4. Daily News Egypt, Solid Egypt AI CRM — https://www.dailynewsegypt.com/2024/02/05/solid-egypt-announces-its-plan-to-apply-ai-technology-in-its-crm-system/
5. Realting / Aqarmap, Egypt market analytics — https://realting.com/news/egyptian-real-estate-market-analytics
6. Aqarmap, *Egypt Real Estate Trends 2025* (PDF) — https://i.aqarmap.com/trends/aqarmap-trends-2025-en-full.pdf
7. Aqarmap, About / Join Us — https://aqarmap.com.eg/i/aboutus/index.html , https://aqarmap.com.eg/en/
8. JLL, *Cairo Living Market Dynamics Q3 2025* (PDF) — https://www.jll.com/content/dam/jllcom/en/us/documents/reports/research-reports/25-insights-cairo-living-market-dynamics-q3-2025.pdf
9. Official Egyptian Real Estate Platform blog, Q2 2025 trends — https://blogs.realestate.gov.eg/real-estate-market-trends-in-egypt/
10. Association of Real Estate Developers 2025 annual report via Zawya — https://www.zawya.com/en/business/real-estate/egypts-real-estate-market-enters-2026-with-greater-maturity-after-year-of-repositioning-369615
11. EnterpriseAM, Egypt market cooling — https://enterpriseam.com/egypt/hardhats/egypts-real-estate-market-has-been-cooling-since-even-before-the-war-on-iran/
12. DataReportal, *Digital 2026: Egypt* — https://datareportal.com/reports/digital-2026-egypt
13. DataReportal, *Digital 2025: Egypt* — https://datareportal.com/reports/digital-2025-egypt
14. Property Finder Egypt / GOEIC on the new brokerage law — https://www.propertyfinder.eg/blog/en/real-estate-brokerage-law-egypt/
15. Vilartech, Broker commission in Egypt 2026 (law + market rates) — https://vilartech.com/blog/real-estate-broker-commission-egypt/
16. Vilartech, Egypt broker registration 2026 — https://vilartech.com/blog/egypt-real-estate-broker-law-registration-2026/
17. Vilartech, Speed to lead in Egyptian real estate — https://vilartech.com/blog/real-estate-lead-response-time-egypt/
18. Mordor Intelligence, Egypt real estate brokerage market — https://www.mordorintelligence.com/industry-reports/egypt-real-estate-brokerage-market
19. Mordor Intelligence, Egypt residential real estate — https://www.mordorintelligence.com/industry-reports/residential-real-estate-market-in-egypt
20. InfobelPRO, Egypt real-estate-agent registry records — https://www.infobelpro.com/companies/egypt/real-estate-agents
21. Meta for Developers, WhatsApp Business Platform pricing — https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing
22. Meta, WhatsApp Business Platform pricing overview — https://whatsappbusiness.com/products/platform-pricing/
23. NATLEX, Egypt Law 151/2020 Personal Data Protection Law — https://natlex.ilo.org/dyn/natlex2/r/natlex/fe/details?p3_isn=111246&cs=1c2P3AfHgLTzjaCaGdWFAqxMoyyVTno2m6emtknnETzOR4L35fstMiJNV2Ld5berdxzVg1ra8tYsrtKzsg
24. ACC, Egypt Data Protection Law No. 151/2020 (PDF) — https://www.acc.com/sites/default/files/program-materials/upload/Data%20Protection%20Law%20-%20Egypt%20-%20EN%20-%20MBH.PDF
25. Trading Economics, Egypt interest rate — https://tradingeconomics.com/egypt/interest-rate
26. Trading Economics, Egypt inflation (CAPMAS) — https://tradingeconomics.com/egypt/inflation-cpi
27. Global Property Guide, Egypt price & yield history — https://www.globalpropertyguide.com/middle-east/egypt/price-history
28. TechCrunch, Nawy $52m Series A — https://techcrunch.com/2025/05/11/egypts-nawy-lands-a-52m-series-a-to-take-on-mena/
29. DPI, Nawy round detail — https://www.dpi-llp.com/2025/05/12/nawy-raises-52-million-to-transform-real-estate-access-and-expand-proptech-innovation-across-mena/
30. Emergent, Property Finder MENA proptech (broker subscription monetisation) — https://www.reademergent.com/p/propertyfinder-menas-proptech-powerhouse
31. Egypt Independent, Law 164/2025 old-rent 15% increase — https://www.egyptindependent.com/egypt-mandates-15-increase-to-deregulate-old-rent-leases/
32. Egyptian Board of REALTORS, commission mechanics (US comparison, for structure only) — https://egyptianboard.org/real-estate-commissions-facts/
33. RE/MAX Jareed, 80% commission split (Egypt) — https://remaxjareed.com/en/blog/remax-jareed-agents-80-commission-split-egypt-2026/
34. ⚠️ ChatDaddy, WhatsApp Business API in Egypt (WhatsApp user count, BSP pricing, PDPL summary) — https://chatdaddy.tech/blog/whatsapp-business-api-egypt

---

## Bottom line

The market is large (EGP 1.56tn of top-20 developer sales in 2025), still growing (+10%), digitally native (82.7% internet penetration, 51.6m social media users), and WhatsApp is the closing channel — but the sector has just shifted from speculative frenzy to a normalisation phase where speculative buyers fell from 55% to under 20% of purchases. In that phase, deals are won on responsiveness and payment-plan clarity. There are ~30,000 realtors and ~6,500 registered brokerage companies (2023 figures, unverified since), overwhelmingly independent and unserved by tooling below the portal layer, and a new 2026 regulatory regime (Law 21/2022 + Decision 578/2025) is forcing written contracts and deal registers that create software demand as a side effect.

The single most honest gap: **there is no reliable published statistic for Egyptian real-estate response times.** Don't fake it. Lead with the customer's own measurement instead — which is both more credible and a better demo.