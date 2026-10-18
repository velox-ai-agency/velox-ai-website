# TASK: Restaurant demo → product hardening (2026-09-14)

**Context:** The demo at https://restaurant-demo.tawasul.workers.dev is verified live (assets 200, CORS correctly scoped to the demo origin, real brain answering from the `demo-restaurant` KB via https://velox.veloxai.work/api/chat/demo-restaurant). Independent spot-checks passed: menu with prices ✓, booking ✓, out-of-menu dish → refuses to invent + handoff ✓, Wi-Fi question now answers with the real password (`nakhil2026`) ✓.

Your delivery left 4 open items. Do them **in order**. No refactoring beyond them.

---

## 1) FIX the zero-retrieval invention bug (the one you flagged)

- `rag.build_knowledge_block` must **ALWAYS** emit the closed-book rule ("لا تخترع أي تفاصيل غير مذكورة هنا… لو مش متأكد حوّل لموظف خدمة العملاء") — even when retrieval is empty. When retrieval is empty, omit only the retrieved facts, **never** the rule.
- Add a regression test: empty-retrieval question → reply contains **no invented specifics** (no passwords/phones/addresses) and **does** contain a handoff offer.
- Prove it: run `scripts/verify_rag.py` + the rag/replies tests. Then deploy and live-test `عندكم واي فاي؟` against a KB state where wifi is absent (temp test tenant or temp removal — restore after).

## 2) WIRE the Telegram CTA for real

- Bot `velox_ai_bot0_bot` is live but bound to a different tenant. Bind it to `demo-restaurant` so it answers with the restaurant KB + booking flow (same brain as the web chat).
- Live-test and capture: `/start` → Arabic greeting; `المنيو؟` → real menu; unknown question → handoff.
- The demo page CTA must open this bot.

## 3) GIT hygiene

- Rename the misspelled folder `restaurant-demp/` → `restaurant-demo/` (directory only; Worker name in `wrangler.jsonc` stays `restaurant-demo`).
- Commit everything (site + tests + scripts) with a clear message.
- The admin token in `public/index.html` stays public **by design**. Add a one-line README note: rotation = `scripts/portal_link.py --tenant demo-restaurant --rotate`.

## 4) FINAL REPORT (short, this exact shape)

- What changed (bullet list)
- Test counts (pass/fail)
- Live URLs: site + Telegram bot
- 3 real web-chat answers + 3 real Telegram answers you captured (verbatim, short)
- Anything you deliberately left untouched and why

---

## Constraints

- Known pre-existing flaky tests in debounce/replies files: ignore unless they block a job, then fix minimally.
- Do NOT rotate the admin token. Do NOT add new dependencies. Do NOT change public pricing rules (no public prices anywhere — quote flow only).
- Keep the demo live at https://restaurant-demo.tawasul.workers.dev at all times (deploy after each job, verify 200s).
- Budget guards (300/hr tenant, 40/hr per IP) stay as-is.

**When all 4 jobs are done and deployed, stop and output the Final Report.**
