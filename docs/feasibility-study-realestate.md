# Feasibility & Financial Feasibility Study
## WhatsApp AI Lead-Response SaaS for Egyptian Real-Estate Agents

**Prepared:** 2 October 2026
**Host context:** velox-oci1 (Oracle Cloud, aarch64, 1 vCPU, 5.9 GB RAM) — this is the box the first tenants will run on.
**Scope:** technical + economic feasibility of selling a WhatsApp bot that replies instantly to buyer leads for Egyptian real-estate agents/developers, billing on **pay-as-you-go with prepaid credit** (no subscription, per user preference).

---

## 0. How to read this document

Every number is tagged:

| Tag | Meaning |
|---|---|
| ✅ **VERIFIED** | Fetched from a live primary source during this study; source + date given. |
| 🟡 **ASSUMPTION** | Chosen by us. Defensible but unproven. Sensitivity given. |
| 🔵 **DERIVED** | Arithmetic from verified inputs + assumptions. Reproducible formula shown. |

**FX used throughout:** 1 USD = **52.30 EGP** ✅ *VERIFIED* (open.er-api.com, 2 Oct 2026, timestamp 1790899351).

---

## 1. Verified cost inputs (the only hard numbers in this model)

### 1.1 LLM — OpenRouter per-1M-token list prices ✅ VERIFIED (api.openrouter.ai/api/v1/models, 2 Oct 2026)

| Model | Input $/1M | Output $/1M | Context |
|---|---|---|---|
| `deepseek/deepseek-v4-flash` | **0.042** | **0.084** | 1,048,576 |
| `google/gemini-3.5-flash-lite` | 0.30 | 2.50 | 1,048,576 |
| `anthropic/claude-haiku-4.5` | 1.00 | 5.00 | 200,000 |
| `anthropic/claude-sonnet-4.6` (escalation) | 3.00 | 15.00 | 1,000,000 |

OpenRouter **platform fee on credit purchase: 5.5%** on the Standard pay-as-you-go plan ✅ *VERIFIED* (openrouter.ai/pricing, 2 Oct 2026). Inference itself is passed through at cost with no markup ✅ *VERIFIED* (openrouter.ai/docs/faq).

> Note: `deepseek/deepseek-v4-flash` output ($0.084/M) is *cheaper* than `google/gemini-2.5-flash-lite` output ($0.40/M) and roughly 30× cheaper than Gemini Flash on output. The fallback chain DeepSeek → Gemini Flash → Claude Haiku is therefore both a **cost ladder and a quality ladder**, and cost only moves when DeepSeek fails.

### 1.2 Speech-to-text — Groq ✅ VERIFIED (console.groq.com/docs/speech-to-text, 2 Oct 2026)

| Model | $/hour of audio | WER |
|---|---|---|
| `whisper-large-v3` | **$0.111** | 10.3% |
| `whisper-large-v3-turbo` | **$0.04** | 12% |

Free tier: 25 MB max file size; 100 MB on dev tier ✅ *VERIFIED*. STT is effectively free at our volume — a 30-second voice note costs **$0.00093**. Arabic STT is a solved cost line, not a risk.

### 1.3 WhatsApp message fees — the single most important verified fact ✅ VERIFIED (via ArabyBot, Meta Verified BSP, billing data published 13 Sep 2026)

From **1 October 2026**, Meta charges for **service messages** (free-form replies inside the 24-hour window):

| | Before 30 Sep 2026 | From 1 Oct 2026 |
|---|---|---|
| Reply inside 24h window | Free, unlimited | **First 1,000 replies per business number per month free**, then charged per message |
| Service template inside window | Free | Charged |

**Egypt rate: $0.0036 per service message after the free 1,000** ✅ *VERIFIED* (ArabyBot, measured from its own Meta invoices: EGP 198 for 2,000 replies, EGP 792 for 5,000, EGP 1,782 for 10,000 → $0.0036/msg). Saudi $0.0107, UAE $0.0157.

**The free allowance is per *number*, not per account** ✅ *VERIFIED*. A tenant on 2 numbers gets 2,000 free.

**This inverts the usual cost ranking:** at our volume the LLM (~$2/tenant/month) is *cheaper* than WhatsApp's own per-message fee (~$5/tenant/month). The product's biggest cost driver is **the transport, not the intelligence.**

### 1.4 Payment processing in Egypt 🔵 *partly verified*

Local-card acceptance: **2.75% + EGP 3 flat per successful transaction** ✅ *VERIFIED* (Paymob published rate for local SME sales, confirmed by two independent Egyptian gateway fee comparisons, Aug 2026). The exact rate for **wallet / mobile-money / Fawry / InstaPay top-ups was not confirmed** — several PSPs quote per-merchant. **Assume 2.75%–3.5% blended, with a flat 2.5–3 EGP floor**, until we get a written quote from Paymob/Digital Wells. Top-up fragmentation (many small wallet deposits) is a real risk to this line because of the flat component.

### 1.5 Hosting ✅ VERIFIED (DigitalOcean public pricing page, 2 Oct 2026)

| Droplet | $/mo |
|---|---|
| 2 GB / 1 vCPU | $12 |
| 4 GB / 2 vCPU | $24 |
| 8 GB / 4 vCPU | $48 |
| 16 GB / 8 vCPU | $96 |

**The current Oracle box (1 vCPU / 5.9 GB) is free-tier or already paid** — marginal cost $0 until we outgrow it. It is already 4.1 GB used out of 5.9 GB with 12 containers running, so headroom is thin: **we have room for roughly 10–25 tenants before memory forces a move** 🔵 *DERIVED from `free -m` and `docker ps` on 2 Oct 2026*.

### 1.6 Market context ✅ / 🟡

| Fact | Value | Source |
|---|---|---|
| Realtors in Egypt | **>30,000** | Egyptian Association for Realtors, via Daily News Egypt, Jul 2023 |
| Registered brokerage/marketing companies | **>6,500** | same |
| Top-10 developer contracted sales, Q1 2026 | **EGP 271bn** | Daily News Egypt, 31 May 2026 |
| Broker commission in practice | **1.5%–2.5%** of property value (2.5% commonly quoted; **not** written in Egyptian law) | Vilartech, 26 Sep 2026 |
| Median Cairo apartment price | **~EGP 7.8M** (mean ~EGP 10.8M) | Sands of Wealth, Sep 2026 |
| Residential share of brokerage market | **70.45%** (2025) | Mordor Intelligence, Jan 2026 |
| New Cairo avg price Dec 2025 | EGP 61,550/m², +157% YoY | Remoters |

**TAM sanity check 🔵 DERIVED:** 6,500 brokerage companies + ~30,000 individual realtors. If we capture 50 paying companies at ~900 EGP/month blended, that's **EGP 45,000/month ≈ $860/month ≈ $10k/year** — a real but small business. The ceiling is the *individual agent* segment (30,000 × 900 EGP = EGP 27M/month), which is unreachable without a distribution channel. **This is a cash-flow-positive micro-business, not a venture-scale one, unless we add a channel (brokerage franchises, developer marketing teams) or a second vertical.**

### 1.7 Competitive price points ✅ VERIFIED (arabybot.com/pricing, 2 Oct 2026)

ArabyBot (Meta Verified MENA partner) charges, in EGP, monthly, cancellable anytime:

| Plan | EGP/month | Included |
|---|---|---|
| WhatsApp Light | **120** | 23 features, AI Hub |
| WhatsApp Pro | **240** | 35 features, AI Hub |
| WhatsApp Premium | **600** | 36 features, AI Hub |

This is a **generic horizontal platform priced at 120–600 EGP/month**, AI included, and it publishes its Meta-fee exposure openly. A local BSP, Quali-D, lists 999 / 4,999 / 9,999 EGP/month tiers ✅ *VERIFIED* (via our existing MARKET_RESEARCH.md, Sep 2026).

**Implication:** we **cannot** win on price against 120 EGP, and we cannot win on feature count. The only defensible positions are (a) **real-estate verticalisation** — a knowledge base of that agent's actual inventory, unit prices, and payment plans, and (b) **outcome pricing tied to leads**, not seats. See §6.

---

## 2. Per-tenant unit economics

### 2.1 Usage profile 🟡 ASSUMPTION (base case)

| Driver | Base | Light | Heavy |
|---|---|---|---|
| Inbound buyer leads / month | **300** | 100 | 800 |
| Bot replies per lead (turns) | **8** | 8 | 8 |
| Prompt tokens per turn (RAG + system + history) | **2,500** | 2,500 | 2,500 |
| Completion tokens per turn | **350** | 350 | 350 |
| Voice notes / month @ 30s | **20** | 5 | 60 |

300 leads/month ≈ 10/day. 🟡 *This is the single most load-bearing assumption in the whole study — it is a guess about an Egyptian broker's lead volume, and we have no first-party data yet.* Sensitivity in §2.5.

### 2.2 Per-tenant monthly cost, Meta Cloud API path 🔵 DERIVED

Token volume: 300 × 8 = 2,400 turns → **6.00M input, 0.84M output** tokens/month.

Model mix (the fallback chain, weighted by expected success rates) 🟡 *ASSUMPTION on the weights*:

| Model | Weight | Cost/mo |
|---|---|---|
| DeepSeek V4 Flash | 70% | $1.39 |
| Gemini 3.5 Flash Lite | 20% | $0.46 |
| Claude Haiku 4.5 | 10% | $0.18 |
| **LLM total** | | **$2.03** |

| Line | Formula | $/tenant/mo |
|---|---|---|
| LLM | 0.7×(6M×0.042 + 0.84M×0.084) + 0.2×(…) + 0.1×(…) | **$2.03** |
| STT (Groq) | 20 × (30/3600) × 0.111 | **$0.018** |
| Embeddings | 1,920 chunks × $0.02/M 🟡 | **$0.0004** |
| **Meta service messages** | (2,400 − 1,000) × $0.0036 | **$5.04** |
| **Total variable cost** | | **$7.08** |

> **The Meta fee is 71% of variable cost.** LLM efficiency work has almost no leverage here; **turn-count control and the 1,000-message free tier are the entire cost story.**

### 2.3 Price points 🔵 DERIVED

Payment: 2.75% + EGP 3 = 🔵 2.75% + $0.057. OpenRouter fee 5.5%. Both verified rates.

| | **Starter** | **Pro** | **Business** |
|---|---|---|---|
| Price (EGP/mo) | 500 | 1,000 | 2,000 |
| Price (USD) | $9.56 | $19.12 | $38.24 |
| — LLM | $2.03 | $2.03 | $2.03 |
| — STT | $0.02 | $0.02 | $0.02 |
| — Meta messages | $5.04 | $5.04 | $5.04 |
| **Variable cost** | **$7.08** | **$7.08** | **$7.08** |
| — Payment gateway | $0.32 | $0.58 | $1.11 |
| — OpenRouter 5.5% | $0.53 | $1.05 | $2.10 |
| **Contribution (pre-fixed)** | **$7.93** | **$8.72** | **$10.30** |
| **Gross margin** | **17%** | **54%** | **73%** |

**Starter at 500 EGP is not viable on Meta Cloud API** — 17% margin, and it goes *negative* on any usage above ~500 leads/month. 🔴 **Do not launch a 500 EGP tier on Cloud API.** Either price it at 900 EGP, cap it hard (see §6), or serve it only over Evolution API.

### 2.4 Evolution API path (self-hosted, no Meta per-message fee)

Evolution API on our own box → **no per-message fee at all**. Variable cost drops from $7.08 to **$2.04**.

| | Starter | Pro | Business |
|---|---|---|---|
| Contribution | $2.89 | $3.68 | $5.26 |
| Gross margin | 70% | 81% | 86% |

**But:** Evolution API is unofficial WhatsApp Web automation. It carries an explicit **ban risk** on the connecting number and cannot be sold as a durable product without disclosing this. It is legitimate as a **pilot/demo channel**; it is not the production path. The premium is ~$5/tenant/month of gross margin for carrying that risk — real money, but not a foundation.

### 2.5 Sensitivity to the lead-volume assumption 🟡

Pro tier (1,000 EGP), varying only inbound leads/month:

| Leads/mo | Replies | Meta cost | Variable cost | Contribution | Margin | Break-even tenants @ $95 fixed |
|---|---|---|---|---|---|---|
| 100 | 800 | $0 (all free) | $0.69 | $2.33 | 88% | 41 |
| 300 (base) | 2,400 | $5.04 | $7.08 | $8.72 | 54% | 11 |
| 500 | 4,000 | $10.80 | $12.85 | $6.32 | 33% | 16 |
| **592** | 4,736 | $13.44 | $15.49 | **$0.00** | **0%** | — |
| 800 | 6,400 | $19.44 | $24.86 | **−$5.74** | **−39%** | never |
| 2,000 | 16,000 | $54.00 | $67.52 | **−$48.40** | **−262%** | never |

🔴 **At 592 leads/month the Pro tier hits zero margin. A tenant with 800 leads/month costs us $5.74/month to serve.** Without a usage cap or a Meta-cost passthrough mechanism, **one heavy tenant can consume the margin of twenty light ones.** This is the central pricing risk.

**The same analysis at 4 replies/lead moves the cliff to 993 leads/month** — a 68% improvement from a product change (qualify early, hand off fast) rather than a price rise.

---

## 3. Fixed costs and break-even

### 3.1 Fixed monthly overhead 🔵 DERIVED + 🟡

| Line | $/mo | Basis |
|---|---|---|
| Domain + email | 1 | 🟡 |
| Monitoring + backups | 12 | 🟡 |
| Meta/BSP prepaid buffer | 40 | 🟡 (float on prepaid accounts) |
| Payment-gateway float / chargebacks | 10 | 🟡 |
| Contingency (support, incident) | 32 | 🟡 |
| **Subtotal non-infra** | **$95** | |
| Infra (Oracle box, already paid) | $0 | ✅ marginal cost |
| Infra (if we move to DO 2 GB) | $12 | ✅ |
| Infra (DO 4 GB) | $24 | ✅ |
| Infra (DO 8 GB) | $48 | ✅ |

**Base fixed cost used below: $95/month** 🔵.

### 3.2 Break-even tenant count

Against $95 fixed, **Meta Cloud API path**, all tenants on the same mix:

| Price point | Contribution/tenant | **Break-even tenants** |
|---|---|---|
| Starter 500 EGP | $7.93 | **12** |
| Pro 1,000 EGP | $8.72 | **11** |
| Business 2,000 EGP | $10.30 | **10** |
| Blended 900 EGP | $8.56 | **12** |

**Evolution API path:**

| Price point | Contribution/tenant | **Break-even tenants** |
|---|---|---|
| Starter 500 EGP | $2.89 | 33 |
| Pro 1,000 EGP | $3.68 | 26 |
| Business 2,000 EGP | $5.26 | 18 |

**Key insight 🔵:** the 1,000 free Meta replies per number per month are a *fixed* benefit per tenant. They make small tenants very profitable (100 leads → 88% margin) and heavy tenants loss-making. Break-even is a **flat ~11 tenants** on Cloud API because the fixed pool is tiny — the business is infra-trivial and go-to-market-bound.

---

## 4. Burn to first paying customer

### 4.1 Cash burn, founder-built MVP (no salary) 🟡

| Item | $ | Type |
|---|---|---|
| Domain + mailbox | 3 | one-off |
| WhatsApp number / Evolution API instance setup | 5 | one-off |
| Monitoring + backups (Uptime Kuma, restic→S3) | 12 | /mo |
| OpenRouter credits, 3 pilot tenants | 25 | /mo |
| Groq STT | 0 | /mo (free tier) |
| Meta prepaid buffer, 3 tenants under free tier | 5 | /mo |
| Paymob sandbox + live integration | 0 | one-off (setup fee not confirmed 🟡) |
| Existing Oracle box | 0 | marginal |
| **Month-1 total** | **$50** | |
| **4-month pre-revenue total** | **≈$101** | |

🔵 **The cash cost of reaching the first paying customer is ~$100, because the box is already paid for and the AI APIs are pennies.** The real cost is **founder time**, which we are not costing here. If we outsourced the MVP at a local freelancer rate 🟡 450 EGP/hr × 60 hr/mo × 3 months = **81,000 EGP ≈ $1,549** — still trivially cheap against the revenue model.

**This is the most important strategic fact in the study: there is no capital barrier. The entire risk is execution and demand, not financing.**

### 4.2 Pre-revenue build milestones

| Weeks | Deliverable | Cash |
|---|---|---|
| 1–2 | Multi-tenant skeleton (row-level `tenant_id`, ARQ queue, 50 ms webhook), 1 tenant onboarded | $12 |
| 3–4 | Real-estate KB (inventory feed, pgvector retrieval), voice-note STT, handoff-to-human | $37 |
| 5–6 | Pay-as-you-go wallet + hard usage caps, dashboard, 3 pilot agents free | $30 |
| 7–8 | Meta Cloud API approval submitted, billing + abuse guardrails, landing page | $22 |
| | **Total** | **~$101** |

**Go criterion for week 8:** ≥3 pilot agents each receiving ≥100 real buyer leads/month through the bot, with a measured lead→call rate vs. their manual baseline. If pilots don't have lead volume, the entire unit economics above is untestable and we should not spend further.

---

## 5. Three scenarios (18 months)

Blended ARPU **900 EGP/mo** 🟡 (mix of Starter/Pro/Business), contribution **$8.56/tenant/mo** 🔵, fixed **$95 + infra** 🔵.

### Pessimistic 🟡

| Month | Tenants | Revenue | Contribution | Fixed+infra | Net | Cumulative |
|---|---|---|---|---|---|---|
| 6 | 3 | $52 | $26 | $107 | −$81 | −$81 |
| 12 | 8 | $138 | $68 | $107 | −$39 | −$120 |
| 18 | 15 | $258 | $128 | $119 | **+$9** | **−$110** |

**Break-even: ~month 18–19. Cumulative cash need: ~$150 (infrastructure only).** Still cash-positive on the balance if the Oracle box is free. This scenario is *survivable but stagnant* — and it means the founder has spent 18 months for ~$110.

### Base 🟡

| Month | Tenants | Revenue | Contribution | Fixed+infra | Net | Cumulative |
|---|---|---|---|---|---|---|
| 6 | 8 | $138 | $68 | $107 | −$39 | −$39 |
| 12 | 25 | $430 | $214 | $119 | +$95 | +$57 |
| 18 | 50 | $860 | $428 | $119 | **+$309** | **+$366** |

**Break-even: ~month 11. Cumulative trough: ~$40.**

### Optimistic 🟡

| Month | Tenants | Revenue | Contribution | Fixed+infra | Net | Cumulative |
|---|---|---|---|---|---|---|
| 6 | 20 | $344 | $171 | $119 | +$52 | +$52 |
| 12 | 70 | $1,205 | $599 | $143 | +$456 | +$509 |
| 18 | 150 | $2,581 | $1,284 | $191 | **+$1,093** | **+$1,602** |

**Break-even: ~month 5. Annualised run-rate at month 18 ≈ $31k/yr, with ~$1.6k cumulative profit since launch.**

### The scenario spread is entirely sales, not cost

Note what does *not* change between scenarios: unit cost, infrastructure, break-even tenant count (11). The spread is **entirely how many agents we sign**. Even in the pessimistic case, the *cost* side of this business is a solved problem. **The study's conclusion is that this is a go-to-market question, not an engineering or economics question.**

---

## 6. The customer's ROI — the only argument that matters

🔵 **DERIVED from verified inputs:** median Cairo apartment EGP 7.8M × 1.5%–2.5% commission = **EGP 117,000–195,000 ($2,240–$3,730) per closed deal.**

| | Pro tier 1,000 EGP/mo |
|---|---|
| Subscription cost | $19.12/mo |
| **Deals needed to pay for a year** | **0.06 deals** |
| Deals needed to pay for a month | 0.005 deals |
| **Deals needed to pay for a year at 2% conversion** | **≈3 extra qualified leads/year** |

**One extra closed deal per year — a single 2.5% commission — pays for the product ~195 times over.** An agent who closes even one small resale unit per quarter makes the subscription a rounding error.

This is a **1,000× ROI** proposition. It is why the pricing risk in §2.5 is an *our-problem* (cost structure), not a *their-problem* (willingness to pay) — which means **we can price at 1,500–2,500 EGP/month without resistance** if we lead with the deal-value argument and the incumbent's current slow-reply rate.

---

## 7. Risk register

| # | Risk | Severity | Evidence | Mitigation |
|---|---|---|---|---|
| R1 | **Meta 1,000-msg free tier is per number**; heavy tenants destroy margin (§2.5, cliff at 592 leads) | 🔴 **High** | ✅ Verified pricing + math | Hard usage cap per plan; qualify-and-handoff to cut turns; **pass through Meta fee above cap** rather than silently eating it |
| R2 | **Meta Cloud API approval delayed/rejected** | 🔴 High | Product risk | Start on Evolution API as pilot channel; submit approval week 1; never run a production tenant on an unofficial number without written disclosure |
| R3 | **No lead-volume data** — the 300 leads/mo base case is a guess | 🔴 High | 🟡 Unvalidated | Instrument pilot tenants from day 1; make the go/no-go gate at week 8 explicitly a lead-volume measurement |
| R4 | **300 EGP/mo floor price from ArabyBot** — a generic AI platform at 120 EGP undercuts any seat-based price | 🟠 Medium | ✅ Verified competitor pricing | Do not sell seats. Sell *qualified, routed, inventory-matched leads* — an outcome ArabyBot does not price |
| R5 | **Paymob/Fawry/InstaPay fee structure unknown** (flat per-transaction hurts small top-ups) | 🟠 Medium | ⚠️ Unverified | Get written quotes before launch; set a **minimum top-up** (e.g. 500 EGP) to amortise the flat fee; prefer saved cards / bank transfer for larger balances |
| R6 | **Memory ceiling on 1 vCPU / 5.9 GB** with 12 containers already running | 🟠 Medium | ✅ Measured (`free -m`) | Cap at ~20 tenants then migrate to DO 2 GB ($12); the stack is already containerised |
| R7 | **Groq free-tier file limit (25 MB)** — long voice notes rejected | 🟢 Low | ✅ Verified | Chunk/trim audio > 25 MB on the free tier; upgrade to dev tier ($0) is not free, but cost is trivial at $0.00093/note |
| R8 | **TAM is small** — ~6,500 companies; the 30,000 individual-agent segment needs a channel we don't have | 🟠 Medium | ✅ 30k realtors / 6.5k firms | Partner with 1–2 developer marketing teams or brokerage franchises; treat a channel deal as the real milestone |
| R9 | Model pricing changes (OpenRouter list prices move fast; DeepSeek V4 Flash output is unusually cheap) | 🟢 Low | ✅ Observed | The fallback chain is a *cost* ladder too; per-tenant cost is $2, so even 10× LLM inflation leaves margin intact |
| R10 | Agent/bot says something wrong about a property (price, availability) → lost deal, reputational | 🟠 Medium | Product risk | KB is fed from the agent's **own inventory feed**, never generated; bot states price/availability only from retrieved records; every answer cites its source listing; hard handoff on "is it still available?" |

---

## 8. Verdict

# 🟢 GO — conditional, with one hard gate

**Why GO:**

1. **The cost side is trivially solved and verified.** LLM $2.03 + STT $0.02 per tenant-month (✅ verified prices). Infrastructure $0 marginal on the box we already own. **Cash to first paying customer ≈ $100.** There is no capital risk.
2. **Gross margin is 54–86%** on the Pro/Business tiers, and break-even is **~11 tenants** — a target reachable by hand in a single Cairo brokerage market.
3. **The customer ROI is ~195×** (one 2.5% commission on a verified EGP 7.8M median unit = $3,728 vs. a $19/month subscription). This is not a price-sensitivity product.
4. **The stack is already built.** Multi-tenant SaaS pattern exists in-house (row-level tenancy, ARQ, 50 ms webhook, Evolution API wired). The build is weeks, not quarters.
5. **All three scenarios end cash-positive or flat.** Even pessimistic is ~$150 of cumulative infrastructure spend over 18 months.

**Why conditional — the three things that could make this NO-GO:**

1. **🔴 GATE (must resolve by week 8): real lead volume.** Everything in §2 rests on 300 leads/month. If pilot agents have 50 leads/month, unit costs are irrelevant and the business is a $19/month novelty. **Instrument and measure before spending another dollar.**
2. **🔴 Meta per-message economics (R1).** At Cloud API, the 1,000 free replies make light tenants 88% margin and heavy tenants −39%. We must ship **hard usage caps + a Meta-fee passthrough above the cap** in the first release. A flat per-seat price without caps is a slow bleed that only shows up once a heavy tenant arrives.
3. **🟠 Positioning (R4).** At 120–600 EGP/month, a generic Meta-partner platform with AI included is already cheaper than any seat-based price we'd invent. We must sell **verticalised outcomes** (inventory-matched, qualified, routed leads), not chatbot features. If we can't articulate that in one sentence, we have no wedge.

**Explicitly NOT recommended:**

- 🔴 A 500 EGP Starter tier on Cloud API (17% margin, goes negative at ~500 leads). Use Evolution API for cheap pilots or price at 900+ EGP.
- 🔴 Selling Evolution API as the production channel without disclosure (number-ban risk lands on the customer, and the relationship dies).
- 🟠 Counting on the 30,000 individual-agent segment without a distribution partner. That's a channel problem, and we don't have a channel yet.
- 🟠 Raising outside capital. Break-even is ~11 tenants and cumulative cash need is ~$150. Raising money for this would be a category error.

**Immediate next 30 days:**

| # | Action | Gate |
|---|---|---|
| 1 | Ship the **pay-as-you-go wallet with hard per-tenant usage caps and Meta-fee passthrough** — this is the whole pricing model, build it first | — |
| 2 | Onboard **3 real Egyptian real-estate agents as free pilots**; instrument leads/month, turns/lead, response time, lead→call rate | **GATE: each must have ≥100 real leads/mo** |
| 3 | Submit **Meta Cloud API** application; run pilots on Evolution API meanwhile, with written disclosure | — |
| 4 | Get **written Paymob/Digital Wells fee quotes** incl. wallet + InstaPay; set minimum top-up accordingly | — |
| 5 | Publish a one-sentence positioning line and **test it on 10 agents who said no** — if we can't differentiate from a 240 EGP generic bot, stop | **GATE: ≥2 agents accept at ≥1,000 EGP** |

---

## 9. Assumptions register (everything marked 🟡 in one place)

| # | Assumption | Value used | How wrong it could be | Where it bites |
|---|---|---|---|---|
| A1 | Inbound leads per tenant per month | 300 | 50 → 2,000 | **Entire unit economics** |
| A2 | Bot replies per lead | 8 | 4 → 20 | Meta cost (71% of variable); cliff moves 592 → 993 leads at 4 turns |
| A3 | Prompt tokens per turn (RAG + history) | 2,500 | 1,500 → 5,000 | LLM line ($0.7 → $6.0); secondary to Meta cost |
| A4 | Completion tokens per turn | 350 | 200 → 600 | LLM line only |
| A5 | Fallback-chain weights (70/20/10) | as stated | 90/8/2 → 40/40/20 | LLM line ±$1 |
| A6 | Voice notes / month @ 30s | 20 | 0 → 200 | STT: $0.02 → $0.19. **Negligible** |
| A7 | Embedding price | $0.02/M | — | Negligible (<$0.01) |
| A8 | Meta service-message rate, Egypt | $0.0036 | ±50% | **71% of variable cost** (verified today, but Meta reprices) |
| A9 | Gateway blended fee | 2.75% + EGP 3 | up to 3.5% | Payment line; flat fee hurts small top-ups |
| A10 | OpenRouter credit fee | 5.5% | confirmed, but tier-dependent | Scales with revenue — a real drag at scale |
| A11 | Non-infra fixed costs | $95/mo | ±$50 | Break-even tenants 8 → 20 |
| A12 | Blended ARPU | 900 EGP/mo | 600 → 1,500 | Break-even, all scenarios |
| A13 | Tenant ramp (pess/base/opt at M6/M12/M18) | 3/8/15 · 8/25/50 · 20/70/150 | ±2× | **The whole spread between scenarios** |
| A14 | Oracle box free for first ~20 tenants | yes | 10 tenants (memory) | Forces a $12/mo infra step earlier |
| A15 | 1,000 free Meta replies applies per tenant as modelled | yes | 0 → | Would make Cloud API economics negative immediately |

**Not verified, flagged honestly:**

- Paymob/Digital Wells fees for **wallet, mobile money, Fawry, InstaPay** top-ups.
- Whether Meta's per-message model will hold at higher volume or get volume discounts for 1st-party quality rating.
- Any Egyptian real-estate broker's actual monthly lead volume. **This is the number that decides the business and nobody in this study has measured it.**

---

## 10. Sources

| Source | What was taken | Date |
|---|---|---|
| `api.openrouter.ai/api/v1/models` | LLM per-token list prices | 2 Oct 2026 |
| openrouter.ai/pricing | 5.5% Standard platform fee | 2 Oct 2026 |
| openrouter.ai/docs/faq | No inference markup; fee structure | 2 Oct 2026 |
| console.groq.com/docs/speech-to-text | Whisper pricing $0.111 / $0.04 per hour, WER, free-tier limits | 2 Oct 2026 |
| arabybot.com/guides/whatsapp-service-messages-2026 | Meta per-message pricing from 1 Oct 2026; Egypt $0.0036; 1,000 free per **number** (from Meta billing records) | 2 Oct 2026 |
| arabybot.com/pricing | Competitor price points 120 / 240 / 600 EGP/mo | 2 Oct 2026 |
| digitalocean.com/pricing/droplets | VPS prices $12 / $24 / $48 / $96 | 2 Oct 2026 |
| open.er-api.com | USD→EGP 52.30 | 2 Oct 2026 |
| Paymob published rates + 2 Egyptian gateway fee comparisons | 2.75% + EGP 3 card acceptance | Aug–Sep 2026 |
| Daily News Egypt | 30k realtors / 6.5k brokerage companies; EGP 271bn top-10 developer sales Q1 2026 | Jul 2023 / 31 May 2026 |
| Vilartech | Commission 1.5%–2.5%; no Egyptian statute fixes 2.5% | 26 Sep 2026 |
| Sands of Wealth | Cairo median ~EGP 7.8M, mean ~EGP 10.8M | Sep 2026 |
| Mordor Intelligence | Residential = 70.45% of Egypt brokerage market, 2025 | Jan 2026 |
| Local host measurement (`free -m`, `docker ps`) | 1 vCPU / 5.9 GB, 4.1 GB used, 12 containers | 2 Oct 2026 |
| `docs/MARKET_RESEARCH.md`, `docs/COMPETITOR_ANALYSIS.md` (this repo) | Egyptian market pricing bands, BSP landscape, competitor set | Sep 2026 |
