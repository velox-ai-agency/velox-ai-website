# Velox-AI — توصيات البنية

> هذا الملف يحتوي على ملاحظات وتوصيات هندسية يجب مراجعتها أثناء تطوير المشروع.
> اقرأه قبل البدء في Phase 2 وبعدها.

---

## 🔴 أولوية عالية (قبل Phase 3)

### 1. Redis نقطة فشل وحدة
المشكلة: Redis يستخدم كـ Cache + Queue Broker + Debounce Buffer — instance واحد.
إذا سقط، الويبهوك حتى لا يستطيع الرد بـ 200 OK.

**الحل:**
- Redis Sentinel على الأقل (تلقائي failover)
- أو فصل الـ Queue على instance ثاني مستقل
- أو إضافة retry mechanism في الويبهوك لو الريدس مو متاح

### 2. حقل الـ dialect ديكور
المشكلة: نخزن "egyptian" و "gulf" في جدول الـ tenants لكن لا prompt engine يستخدمه.

**الحل:**
- إنشاء جدول `prompt_templates` (tenant_id, dialect, system_prompt, created_at)
- عند بناء الـ prompt، جلب الـ template المناسب للـ tenant + dialect
- لو لا يوجد template مخصص، استخدام default للـ dialect

### 3. لا Observability
المشكلة: لا طريقة لمعرفة إذا البوت توقف عند tenant معين.

**الحل:**
- Structured logging (JSON format) → يذهب إلى Loki أو CloudWatch
- Sentry للأخطاء
- metrics بسيطة: عدد الرسائل/الدقيقة، latency، error rate
- Healthcheck endpoint `/health` يفحص Redis + DB + 9Router

---

## 🟡 أولوية متوسطة (قبل Production)

### 4. Vector Dimension ثابت
المشكلة: 1536 مربوط بـ OpenAI `text-embedding-3-small`. لو أردنا نموذج آخر (Cohere = 1024، أو عربي محسّن)، سنحتاج migration.

**الحل:**
- إضافة عمود `embedding_model` في جدول الـ tenants
- أو جعل `EMBEDDING_DIMENSION` قابل للتغيير عبر الـ settings وإعادة توليد الـ embeddings عند التغيير

### 5. KnowledgeBase بدون File Ingestion
المشكلة: `content` كـ Text فقط — لا توجد طريقة لرفع PDF/CSV/منتجات.

**الحل:**
- endpoint `POST /api/knowledge/upload` يقبل ملفات
- استخدام مكتبة مثل `langchain` أو `llama-index` للـ chunking
- حفظ الـ chunks في جدول منفصل مع الـ embedding لكل chunk

### 6. لا Rate Limiting لكل tenant
المشكلة: tenant واحد مزعج يمكن أن يستهلك كل الـ worker pool.

**الحل:**
- Rate limiting في طبقة الويبهوك (قبل ARQ) — مثلاً 100 رسالة/دقيقة لكل tenant
- أو في FastAPI middleware باستخدام `slowapi`
- تخزين العداد في Redis

---

## 🟢 أولوية منخفضة (لاحقاً)

### 7. ARQ بسيط لكن محدود
المشكلة: No dead letter queue، No advanced retry backoff.

**الحل:**
- إضافة dead letter queue للرسائل الفاشلة
- Exponential backoff للـ retries
- Dashboard لمراقبة الـ failed jobs

### 8. Meta Cloud API
ملاحظة: الحصول على WhatsApp Business API في مصر/الخليج عملية طويلة (أسابيع). لا تفترض أنه جاهز فوراً.

**الحل:**
- ابدأ بـ Evolution API و Telegram للـ demos
- Meta Cloud API كـ Phase منفصل عندما يصبح الـ Business verified

### 9. لا Testing ولا CI/CD
المشكلة: خطأ واحد يمكن أن يعطل كل الـ tenants.

**الحل:**
- pytest + pytest-asyncio للاختبارات
- GitHub Actions للـ CI
- على الأقل: test webhook returns 200, test models create correctly, test DB connection

---

## ✅ نقاط القوة (حافظ عليها)

| العنصر | لماذا ممتاز |
|--------|-----------|
| FastAPI + ARQ + asyncpy | async بالكامل، أداء نظيف، سهولة صيانة |
| pgvector داخل Postgres | بدون vector DB منفصل — أبسط للـ SME scale |
| Row-level tenant_id | عملي وسريع — يمكن التهاجر لـ Citus لاحقاً |
| 9Router proxy layer | تحكم بالتكلفة وفallback بدون تعقيد الكود |
| Message Debouncing 2.5s | يفهم الـ Arabic messaging UX |

---

## 📋 Checklist قبل كل Phase

- [ ] Phase 2: Redis Sentinel أو retry mechanism
- [ ] Phase 2: prompt_templates table + dialect-aware prompts
- [ ] Phase 2: Structured logging
- [ ] Phase 3: Per-tenant rate limiting
- [ ] Phase 3: Healthcheck endpoint
- [ ] Phase 4: File ingestion + chunking pipeline
- [ ] Pre-production: Testing + CI/CD
- [ ] Pre-production: Meta Cloud API verification

---

## 📋 خطة التنفيذ المرحلية

### Phase 1 ✅ (تم)
- docker-compose.yml + project structure
- SQLAlchemy models (Tenant, Conversation, Message, KnowledgeBase)
- Database init script
- 9Router setup

### Phase 2 → Webhooks & Debouncing
**اسأل Claude Code:**
> "Phase 1 is working. Now implement Phase 2: Create the FastAPI application with /webhook/telegram and /webhook/evolution. Implement the 2.5-second Redis debouncing logic so multiple rapid incoming messages from the same phone number are grouped together and queued into ARQ. Ensure the webhook returns HTTP 200 OK immediately."

### Phase 3 → Worker & LLM Engine
**اسأل Claude Code:**
> "Now implement Phase 3: Build the ARQ worker (app/workers/message_worker.py). The worker should dequeue the task, construct the system prompt with Egyptian/Gulf dialect guidelines, call OpenRouter (with DeepSeek V4 Flash as primary and Gemini Flash as fallback), and send the reply back to Telegram/Evolution API. Test this end-to-end using my Telegram bot token."

### Phase 4 → Voice Notes & RAG
**اسأل Claude Code:**
> "Now implement Phase 4: Add Groq Whisper integration so incoming voice notes (.ogg) are transcribed to Arabic text before hitting the worker. Add a helper in app/services/rag.py to embed incoming queries and query the KnowledgeBase table using pgvector cosine similarity to ground the answers."


