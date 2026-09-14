'use strict';

/* Velox AI — restaurant bot demo.
 *
 * The chat is scripted, not a live model: this page is a sales demo served
 * from Cloudflare Workers, so it must answer instantly and offline. What it
 * does demonstrate faithfully is the *shape* of the real bot — dialect-aware
 * intent routing, a multi-turn booking slot-filler, and replies that mirror
 * the customer's language.
 */

/* ------------------------------------------------------------------ *
 * Business data
 * ------------------------------------------------------------------ */

const BIZ = {
  phone: '+20 100 155 7788',
  hours: {
    ar: 'إحنا فاتحين كل يوم من 12 الضهر لـ 2 بعد الفجر.\nفي رمضان: من الإفطار لحد 3 الفجر.',
    en: "We're open daily from 12 PM to 2 AM.\nDuring Ramadan: from Iftar until 3 AM.",
  },
  branches: [
    { ar: 'المعادي — 9 شارع 9', en: 'Maadi — 9 Road 9' },
    { ar: 'الزمالك — 16 شارع البرازيل', en: 'Zamalek — 16 Brazil Street' },
    { ar: 'التجمع الخامس — 90 الشارع الشمالي', en: 'New Cairo — 90 North 90th Street' },
  ],
  delivery: {
    ar: 'أيوه بنوصّل 🛵\nعن طريق تطبيقات التوصيل، أو دليفري المطعم نفسه.\nالتوصيل من 35 لـ 50 دقيقة، والحد الأدنى للأوردر 100 جنيه.',
    en: 'Yes, we deliver 🛵\nThrough the delivery apps, or our own drivers.\nDelivery takes 35–50 minutes, minimum order 100 EGP.',
  },
  menu: [
    {
      ar: 'المشويات', en: 'Grills',
      items: [
        { ar: 'كباب حلبي', en: 'Aleppo Kebab', price: 180 },
        { ar: 'شيش طاووق', en: 'Shish Tawook', price: 150 },
        { ar: 'ريش ضاني', en: 'Lamb Chops', price: 260 },
        { ar: 'كفتة مشوية', en: 'Grilled Kofta', price: 140 },
        { ar: 'حمام محشي', en: 'Stuffed Pigeon', price: 220 },
      ],
    },
    {
      ar: 'المقبلات', en: 'Appetizers',
      items: [
        { ar: 'طحينة', en: 'Tahini', price: 30 },
        { ar: 'بابا غنوج', en: 'Baba Ghanoush', price: 35 },
        { ar: 'سلطة بلدي', en: 'Baladi Salad', price: 40 },
        { ar: 'ورق عنب', en: 'Vine Leaves', price: 70 },
        { ar: 'شوربة عدس', en: 'Lentil Soup', price: 45 },
      ],
    },
    {
      ar: 'الأرز', en: 'Rice',
      items: [
        { ar: 'أرز بخاري', en: 'Bukhari Rice', price: 60 },
        { ar: 'أرز معمر', en: 'Baked Rice', price: 75 },
        { ar: 'فتة', en: 'Fattah', price: 120 },
      ],
    },
    {
      ar: 'المشروبات', en: 'Drinks',
      items: [
        { ar: 'شاي', en: 'Tea', price: 20 },
        { ar: 'قهوة تركي', en: 'Turkish Coffee', price: 30 },
        { ar: 'عصير مانجو', en: 'Mango Juice', price: 45 },
        { ar: 'مشروبات غازية', en: 'Soft Drink', price: 25 },
        { ar: 'سوبيا', en: 'Sobia', price: 35 },
      ],
    },
    {
      ar: 'الحلويات', en: 'Desserts',
      items: [
        { ar: 'أم علي', en: 'Om Ali', price: 65 },
        { ar: 'رز بلبن', en: 'Rice Pudding', price: 45 },
        { ar: 'كنافة', en: 'Kunafa', price: 70 },
      ],
    },
  ],
};

/* ------------------------------------------------------------------ *
 * Arabic text handling
 * ------------------------------------------------------------------ */

/** Strip diacritics/tatweel and unify alef, yeh, teh-marbuta, waw, hamza. */
function normalize(text) {
  return String(text)
    .replace(/[ً-ْٰـ]/g, '')
    .replace(/[أإآٱ]/g, 'ا')
    .replace(/ى/g, 'ي')
    .replace(/ة/g, 'ه')
    .replace(/ؤ/g, 'و')
    .replace(/ئ/g, 'ي')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();
}

/** Normalised keyword list, so the tables below can be written naturally. */
const kw = (...words) => words.map(normalize);

/** Arabic-Indic digits to ASCII, so "٤ أفراد" parses like "4 افراد". */
function toAsciiDigits(text) {
  return String(text).replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660));
}

/** Latin letters in the message mean the customer is writing English. */
function detectLang(text) {
  const latin = (String(text).match(/[a-z]/gi) || []).length;
  const arabic = (String(text).match(/[؀-ۿ]/g) || []).length;
  if (latin === 0 && arabic === 0) return currentLang;
  return latin > arabic ? 'en' : 'ar';
}

/**
 * Latin keywords match on word boundaries so "hi" does not fire inside
 * "this" and "ok" does not fire inside "book". Arabic keywords stay plain
 * substring matches, because Arabic attaches prefixes and suffixes
 * ("والحجز", "احجزلي") that a boundary rule would miss.
 */
function matchAny(text, words) {
  return words.some((w) => {
    if (!/^[a-z0-9 ]+$/.test(w)) return text.includes(w);
    const escaped = w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp(`(^|[^a-z0-9])${escaped}($|[^a-z0-9])`).test(text);
  });
}

/* ------------------------------------------------------------------ *
 * Reply builders
 * ------------------------------------------------------------------ */

function menuReply(lang) {
  const lines = BIZ.menu.map((cat) => {
    const head = `*${lang === 'ar' ? cat.ar : cat.en}*`;
    const items = cat.items
      .map((i) => `• ${lang === 'ar' ? i.ar : i.en} — ${i.price} EGP`)
      .join('\n');
    return `${head}\n${items}`;
  });
  const outro = lang === 'ar'
    ? '\n\nتحب تحجز طاولة ولا تسأل عن صنف معين؟'
    : '\n\nWould you like to book a table, or ask about a specific dish?';
  return lines.join('\n\n') + outro;
}

function priceReply(lang) {
  const all = BIZ.menu.flatMap((c) => c.items.map((i) => i.price));
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  return lang === 'ar'
    ? `أسعارنا من ${lo} لـ ${hi} جنيه 💰\nالمشويات من 140 لـ 260، والمقبلات من 30 لـ 70، والمشروبات من 20 لـ 45.\n\nقولي عايز تعرف سعر إيه بالتحديد وأنا أقولك.`
    : `Our prices run from ${lo} to ${hi} EGP 💰\nGrills 140–260, appetizers 30–70, drinks 20–45.\n\nTell me which dish and I'll give you the exact price.`;
}

function hoursReply(lang) { return BIZ.hours[lang]; }

function locationReply(lang) {
  const list = BIZ.branches.map((b) => `📍 ${b[lang]}`).join('\n');
  return lang === 'ar'
    ? `عندنا 3 فروع:\n\n${list}\n\nأنهي فرع أقرب لك؟ وأقدر أحجزلك فيه على طول.`
    : `We have 3 branches:\n\n${list}\n\nWhich one is closest to you? I can book you in right away.`;
}

function deliveryReply(lang) { return BIZ.delivery[lang]; }

function thanksReply(lang) {
  return lang === 'ar'
    ? 'العفو! 🌟 لو احتجت أي حاجة تانية أنا موجود 24 ساعة.'
    : "You're welcome! 🌟 I'm here 24/7 if you need anything else.";
}

function fallbackReply(lang) {
  return lang === 'ar'
    ? `معلش، مش متأكد إني فهمت قصدك 🙏\nأقدر أساعدك في:\n• المنيو والأسعار\n• حجز طاولة\n• المواعيد\n• الفروع\n• الدليفري\n\nأو أكلملك حد من الفريق على ${BIZ.phone}.`
    : `Sorry, I'm not sure I got that 🙏\nI can help with:\n• Menu and prices\n• Booking a table\n• Opening hours\n• Branches\n• Delivery\n\nOr I can get someone from the team on ${BIZ.phone}.`;
}

/* ------------------------------------------------------------------ *
 * Booking — a multi-turn slot filler
 * ------------------------------------------------------------------ */

const booking = { active: false, step: null, date: '', time: '', guests: '', name: '' };

const BOOKING_PROMPTS = {
  date: {
    ar: 'تمام، نحجزلك 📅\nالنهاردة ولا بكرة؟ أو اكتب التاريخ اللي يناسبك.',
    en: "Great, let's book you in 📅\nToday or tomorrow? Or type the date you'd like.",
  },
  time: {
    ar: 'الوقت كام؟ عندنا مواعيد متاحة من 12 الضهر لـ 1 بعد الفجر.\nمثلاً: 8 بالليل.',
    en: 'What time? We have slots from 12 PM to 1 AM.\nFor example: 8 PM.',
  },
  guests: {
    ar: 'لكم فرد؟',
    en: 'For how many people?',
  },
  name: {
    ar: 'وباسم مين أحجز؟',
    en: 'And what name should I put the booking under?',
  },
};

function beginBooking(lang) {
  booking.active = true;
  booking.step = 'date';
  booking.date = booking.time = booking.guests = booking.name = '';
  return [BOOKING_PROMPTS.date[lang]];
}

function bookingSummary(lang) {
  if (lang === 'ar') {
    return `خلاص، ده ملخص الحجز ✅\n\n👤 الاسم: ${booking.name}\n📅 التاريخ: ${booking.date}\n🕐 الوقت: ${booking.time}\n👥 عدد الأفراد: ${booking.guests}\n\nأأكّد الحجز؟`;
  }
  return `Here's your booking ✅\n\n👤 Name: ${booking.name}\n📅 Date: ${booking.date}\n🕐 Time: ${booking.time}\n👥 Guests: ${booking.guests}\n\nShall I confirm it?`;
}

function bookingStep(raw, lang) {
  const text = normalize(toAsciiDigits(raw));

  if (matchAny(text, kw('الغاء', 'الغي', 'cancel', 'بلاش', 'مش عايز'))) {
    booking.active = false;
    booking.step = null;
    return [lang === 'ar'
      ? 'تمام، لغيت الحجز. لو غيرت رأيك أنا موجود 👍'
      : 'No problem, I cancelled it. I\'m here if you change your mind 👍'];
  }

  if (booking.step === 'date') {
    booking.date = raw.trim();
    booking.step = 'time';
    return [BOOKING_PROMPTS.time[lang]];
  }

  if (booking.step === 'time') {
    booking.time = raw.trim();
    booking.step = 'guests';
    return [BOOKING_PROMPTS.guests[lang]];
  }

  if (booking.step === 'guests') {
    const digits = (toAsciiDigits(raw).match(/\d+/) || [])[0];
    if (!digits) {
      return [lang === 'ar'
        ? 'معلش، اكتبلي العدد بالأرقام لو سمحت. مثلاً: 4'
        : 'Sorry, could you give me the number? For example: 4'];
    }
    booking.guests = digits;
    booking.step = 'name';
    return [BOOKING_PROMPTS.name[lang]];
  }

  if (booking.step === 'name') {
    booking.name = raw.trim();
    booking.step = 'confirm';
    return [bookingSummary(lang)];
  }

  if (booking.step === 'confirm') {
    const yes = matchAny(text, kw('ايوه', 'ايوا', 'نعم', 'تمام', 'اكد', 'ماشي', 'اوك', 'yes', 'ok', 'confirm', 'sure', 'yep'));
    booking.active = false;
    booking.step = null;
    if (yes) {
      return [lang === 'ar'
        ? `تم تأكيد حجزك ✅\n\n👤 ${booking.name}\n📅 ${booking.date} — 🕐 ${booking.time}\n👥 ${booking.guests} أفراد\n\nمستنيينك! لو حابب تعدّل أي حاجة، ابعتلي في أي وقت.`
        : `Your booking is confirmed ✅\n\n👤 ${booking.name}\n📅 ${booking.date} — 🕐 ${booking.time}\n👥 ${booking.guests} guests\n\nSee you then! Message me anytime to change anything.`];
    }
    return [lang === 'ar'
      ? 'تمام، من غير تأكيد. تحب تعدّل حاجة في الحجز؟'
      : "Okay, I haven't confirmed it. Would you like to change anything?"];
  }

  booking.active = false;
  return [fallbackReply(lang)];
}

/* ------------------------------------------------------------------ *
 * Intent router
 * ------------------------------------------------------------------ */

function respond(raw, lang) {
  if (booking.active) return bookingStep(raw, lang);

  const text = normalize(toAsciiDigits(raw));

  if (matchAny(text, kw('منيو', 'قائمة', 'الاصناف', 'اصناف', 'menu', 'food', 'اكل', 'عندكم ايه'))) {
    return [menuReply(lang)];
  }
  if (matchAny(text, kw('سعر', 'اسعار', 'بكام', 'price', 'prices', 'how much', 'cost'))) {
    return [priceReply(lang)];
  }
  if (matchAny(text, kw('احجز', 'حجز', 'طاولة', 'ترابيزة', 'book', 'booking', 'reserve', 'table', 'reservation'))) {
    return beginBooking(lang);
  }
  if (matchAny(text, kw('مواعيد', 'فاتح', 'مفتوح', 'تفتحوا', 'تقفلوا', 'بتقفلوا', 'open', 'hours', 'closing', 'وقت العمل'))) {
    return [hoursReply(lang)];
  }
  if (matchAny(text, kw('فروع', 'فرع', 'عنوان', 'فين', 'مكان', 'location', 'address', 'branch', 'where'))) {
    return [locationReply(lang)];
  }
  if (matchAny(text, kw('دليفري', 'توصيل', 'ديلفري', 'delivery', 'deliver', 'order online'))) {
    return [deliveryReply(lang)];
  }
  if (matchAny(text, kw('رقم', 'تليفون', 'موبايل', 'phone', 'call', 'number', 'contact'))) {
    return [lang === 'ar'
      ? `تقدر تكلمنا على ${BIZ.phone} 📞\nأو أحجزلك هنا على طول، أسرع.`
      : `You can reach us on ${BIZ.phone} 📞\nOr I can book you in right here — faster.`];
  }
  if (matchAny(text, kw('شكرا', 'متشكر', 'تسلم', 'thanks', 'thank you', 'shukran'))) {
    return [thanksReply(lang)];
  }
  if (matchAny(text, kw('سلام', 'اهلا', 'مرحبا', 'hi', 'hello', 'hey', 'good morning', 'صباح'))) {
    return [lang === 'ar'
      ? 'أهلاً بيك في مطعم النخيل 🌴\nتحب تشوف المنيو، تحجز طاولة، ولا تسأل عن حاجة تانية؟'
      : 'Welcome to Al Nakhil Grill 🌴\nWould you like the menu, a table booking, or something else?'];
  }

  return [fallbackReply(lang)];
}

/* ------------------------------------------------------------------ *
 * Live brain
 *
 * Replies come from the real backend tenant, over the same API the
 * WhatsApp and Telegram channels use. The scripted engine further down is
 * NOT the demo — it is the offline fallback, and it only runs when the API
 * cannot be reached. Every bubble it produces is labelled as scripted, so a
 * visitor is never shown canned text and told it is the model talking.
 * ------------------------------------------------------------------ */

const API_BASE = 'https://velox.veloxai.work';
const TENANT = 'demo-restaurant';

/* The chain answers in a few seconds when it is warm, and the measured tail
   runs to ~47s when it is not. This is a ceiling on waiting, not an expected
   duration: past it the visitor is better served by the fallback than by a
   spinner. */
const REQUEST_TIMEOUT_MS = 60000;

/* Matches the real product's 10s acknowledgement, so the demo shows the same
   behaviour a customer would get on WhatsApp: never silent, however slow. */
const ACK_AFTER_MS = 10000;

let offline = false;

/** Ask the real backend. Throws on any failure — the caller falls back. */
async function askBrain(message) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_BASE}/api/chat/${TENANT}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message }),
      signal: controller.signal,
    });
    if (!response.ok) {
      // 429 means the demo's hourly budget for this visitor is spent, which
      // is a different story from the API being down. Both end in the
      // fallback, but only one of them is worth retrying soon.
      const error = new Error(`HTTP ${response.status}`);
      error.status = response.status;
      throw error;
    }
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

/** Show a short "still working" bubble if the model is slow to answer. */
function scheduleAcknowledgement() {
  return setTimeout(() => {
    if (busy) addBubble(currentLang === 'ar' ? 'ثانية واحدة، بجهزلك الرد 🙏' : 'One moment, putting your answer together 🙏', 'bot');
  }, ACK_AFTER_MS);
}

/** Switch to the scripted engine and say so, visibly. */
function goOffline(reason) {
  offline = true;
  modeBanner.hidden = false;
  modeText.dataset.reason = reason || 'unreachable';
  applyLang(currentLang);
}

function goOnline() {
  offline = false;
  modeBanner.hidden = true;
  applyLang(currentLang);
}

/* ------------------------------------------------------------------ *
 * UI
 * ------------------------------------------------------------------ */

const chatLog = document.getElementById('chatLog');
const composer = document.getElementById('composer');
const userInput = document.getElementById('userInput');
const chips = document.getElementById('chips');
const langToggle = document.getElementById('langToggle');
const modeBanner = document.getElementById('modeBanner');
const modeText = document.getElementById('modeText');
const modeRetry = document.getElementById('modeRetry');

let currentLang = 'ar';
let busy = false;

const CHIP_UTTERANCE = {
  menu: { ar: 'عايز أشوف المنيو', en: 'Can I see the menu?' },
  book: { ar: 'عايز أحجز طاولة', en: 'I want to book a table' },
  hours: { ar: 'المطعم فاتح لحد امتى؟', en: 'What are your opening hours?' },
  location: { ar: 'فين فروعكم؟', en: 'Where are your branches?' },
  delivery: { ar: 'بتوصلوا دليفري؟', en: 'Do you deliver?' },
  voice: { ar: '🎙️ رسالة صوتية', en: '🎙️ Voice note' },
};

function now() {
  const d = new Date();
  const h = d.getHours();
  const m = String(d.getMinutes()).padStart(2, '0');
  const suffix = currentLang === 'ar' ? (h < 12 ? 'ص' : 'م') : (h < 12 ? 'AM' : 'PM');
  const hour12 = h % 12 === 0 ? 12 : h % 12;
  return `${hour12}:${m} ${suffix}`;
}

function scrollToEnd() {
  chatLog.scrollTop = chatLog.scrollHeight;
}

/** Render "*bold*" markers and newlines from reply text. */
function formatReply(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\*([^*]+)\*/g, '<b>$1</b>');
}

function addBubble(text, who, scripted) {
  const msg = document.createElement('div');
  msg.className = `msg ${who}`;

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.innerHTML = formatReply(text);

  const time = document.createElement('span');
  time.className = 'time';
  time.textContent = now();
  bubble.appendChild(time);

  if (scripted) {
    // Marks text the scripted engine produced. It has to be visible on the
    // bubble itself and not only in the banner: a bubble can outlive the
    // banner, and a screenshot of canned text with no marking on it is
    // exactly the thing this label exists to prevent.
    msg.classList.add('scripted');
    const tag = document.createElement('span');
    tag.className = 'scripted-tag';
    tag.textContent = STRINGS['scripted.tag'][currentLang];
    bubble.appendChild(tag);
  }

  msg.appendChild(bubble);
  chatLog.appendChild(msg);
  scrollToEnd();
  return bubble;
}

function addVoiceBubble(seconds) {
  const msg = document.createElement('div');
  msg.className = 'msg user';

  const bubble = document.createElement('div');
  bubble.className = 'bubble';

  const voice = document.createElement('div');
  voice.className = 'voice';

  const play = document.createElement('span');
  play.className = 'voice-play';
  play.textContent = '▶';

  const wave = document.createElement('span');
  wave.className = 'wave';
  for (let i = 0; i < 18; i += 1) {
    const bar = document.createElement('i');
    bar.style.height = `${6 + Math.round(Math.random() * 14)}px`;
    wave.appendChild(bar);
  }

  const len = document.createElement('span');
  len.className = 'voice-len';
  len.textContent = `0:${String(seconds).padStart(2, '0')}`;

  voice.append(play, wave, len);
  bubble.appendChild(voice);

  const time = document.createElement('span');
  time.className = 'time';
  time.textContent = now();
  bubble.appendChild(time);

  msg.appendChild(bubble);
  chatLog.appendChild(msg);
  scrollToEnd();
}

function showTyping() {
  const msg = document.createElement('div');
  msg.className = 'msg bot';
  msg.dataset.typing = '1';

  const bubble = document.createElement('div');
  bubble.className = 'bubble';

  const dots = document.createElement('div');
  dots.className = 'typing';
  dots.innerHTML = '<i></i><i></i><i></i>';

  bubble.appendChild(dots);
  msg.appendChild(bubble);
  chatLog.appendChild(msg);
  scrollToEnd();
}

function hideTyping() {
  const el = chatLog.querySelector('[data-typing]');
  if (el) el.remove();
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Bot replies one bubble at a time, with a typing pause proportional to length. */
async function replyWith(messages, options) {
  const scripted = !!(options && options.scripted);
  busy = true;
  setChipsDisabled(true);
  for (const text of messages) {
    showTyping();
    await wait(Math.min(1500, 380 + text.length * 16));
    hideTyping();
    addBubble(text, 'bot', scripted);
    await wait(180);
  }
  busy = false;
  setChipsDisabled(false);
  userInput.focus();
}

function setChipsDisabled(disabled) {
  chips.querySelectorAll('.chip').forEach((c) => { c.disabled = disabled; });
}

/** Add the reply that came from the real tenant, plus the documents it used. */
function addBrainReply(data) {
  const bubble = addBubble(data.reply, 'bot');
  if (data.sources && data.sources.length) {
    const tag = document.createElement('span');
    tag.className = 'sources';
    // Naming the documents is the point of the whole demo: it shows the
    // answer came from the business's own files rather than from the model's
    // imagination. Escaped through textContent, since a title is
    // customer-authored.
    tag.textContent = `${STRINGS['sources.label'][currentLang]}: ${data.sources.join(' · ')}`;
    bubble.appendChild(tag);
  }
}

async function send(text) {
  if (!text || busy) return;
  addBubble(text, 'user');
  const lang = detectLang(text);

  if (offline) {
    // Already known to be offline — do not make the visitor wait for a
    // timeout that has already been proven to fail.
    await replyWith(respond(text, lang), { scripted: true });
    return;
  }

  busy = true;
  setChipsDisabled(true);
  showTyping();
  const ackTimer = scheduleAcknowledgement();

  try {
    const data = await askBrain(text);
    hideTyping();
    addBrainReply(data);
    if (offline) goOnline();
  } catch (error) {
    hideTyping();
    // 429 is the demo's own budget, not a broken API: the visitor can be
    // told to try later, but the page is not offline and should not claim
    // to be. Every other failure (network, timeout, 5xx) is the fallback's
    // cue, and the banner says so.
    goOffline(error.status === 429 ? 'busy' : 'unreachable');
    await replyWith(respond(text, lang), { scripted: true });
    return;
  } finally {
    clearTimeout(ackTimer);
    busy = false;
    setChipsDisabled(false);
    userInput.focus();
  }
}

async function sendVoice() {
  if (busy) return;
  addVoiceBubble(7);
  await wait(400);
  const lang = currentLang;
  // Voice notes are a real product feature, but the demo chat endpoint takes
  // text only, so this is a preview of the experience rather than a live
  // transcription. It is labelled like every other scripted bubble.
  const transcription = lang === 'ar'
    ? '«عايز أحجز طاولة بكرة الساعة 9 بالليل لأربعة أفراد»'
    : '"I\'d like to book a table tomorrow at 9 PM for four people"';
  const lead = lang === 'ar'
    ? `سمعت رسالتك 🎙️\n${transcription}`
    : `Got your voice note 🎙️\n${transcription}`;
  await replyWith([lead, BOOKING_PROMPTS.date[lang]], { scripted: true });
  booking.active = true;
  booking.step = 'date';
}

/* ------------------------------------------------------------------ *
 * Language switching
 * ------------------------------------------------------------------ */

const STRINGS = {
  'tag': { ar: 'عرض توضيحي', en: 'Live demo' },
  'hero.eyebrow': { ar: 'بوت واتساب بالذكاء الاصطناعي', en: 'AI WhatsApp bot' },
  'hero.title': {
    ar: 'مطعمك يرد على كل عميل، في ثوانٍ، بدون ما حد يرفع سماعة',
    en: 'Your restaurant answers every customer in seconds, with no one picking up the phone',
  },
  'hero.lede': {
    ar: 'البوت بيفهم العامية المصرية والخليجية، بيعرض المنيو بالأسعار، بيحجز الطاولات، وبيرد على الأسئلة المتكررة 24 ساعة. جرّب المحادثة — اكتب أي حاجة.',
    en: 'The bot understands Egyptian and Gulf dialect, shows your menu with prices, books tables, and answers repetitive questions 24/7. Try the chat — type anything.',
  },
  'chat.title': { ar: 'مطعم النخيل', en: 'Al Nakhil Grill' },
  'chat.status': { ar: 'متصل · بيرد من معلومات المطعم', en: 'Online · answers from the restaurant\'s own files' },
  'sources.label': { ar: 'المصدر', en: 'Source' },
  'scripted.tag': { ar: 'سكربت — مش رد حقيقي', en: 'scripted — not a live reply' },
  'mode.offline': {
    ar: 'وضع تجريبي بدون اتصال — الردود دي مكتوبة جاهزة، مش من البوت.',
    en: 'Offline demo mode — these replies are canned, not from the bot.',
  },
  'mode.busy': {
    ar: 'وصلت لحد الرسائل المسموح بيها في الساعة. الردود الجاهزة شغالة لحد ما تجرّب تاني.',
    en: 'Hourly message limit reached. Canned replies are on until you retry.',
  },
  'mode.retry': { ar: 'جرّب الاتصال تاني', en: 'Retry the live bot' },
  'chip.menu': { ar: '📋 المنيو', en: '📋 Menu' },
  'chip.book': { ar: '📅 احجز طاولة', en: '📅 Book a table' },
  'chip.hours': { ar: '🕐 المواعيد', en: '🕐 Hours' },
  'chip.location': { ar: '📍 الفروع', en: '📍 Branches' },
  'chip.delivery': { ar: '🛵 الدليفري', en: '🛵 Delivery' },
  'chip.voice': { ar: '🎙️ رسالة صوتية', en: '🎙️ Voice note' },
  'composer.placeholder': { ar: 'اكتب رسالتك…', en: 'Type your message…' },
  'side.title': { ar: 'اللي البوت بيعمله فعلاً', en: 'What the bot actually does' },
  'cap.dialect.title': { ar: 'يفهم العامية', en: 'Understands dialect' },
  'cap.dialect.body': {
    ar: 'مصري وخليجي، مش فصحى جوجل. بيفهم «عايز احجز» و«ابغى طاولة».',
    en: 'Egyptian and Gulf, not textbook Arabic. It gets "عايز احجز" and "ابغى طاولة".',
  },
  'cap.menu.title': { ar: 'منيو بالأسعار', en: 'Menu with prices' },
  'cap.menu.body': {
    ar: 'بيعرض الأصناف والأسعار من الملف اللي بترفعه، وبيتحدّث فوراً لما تغيّره.',
    en: 'It serves dishes and prices from the file you upload, and updates the moment you change it.',
  },
  'cap.booking.title': { ar: 'حجز طاولات', en: 'Table bookings' },
  'cap.booking.body': {
    ar: 'بيجمع التاريخ والوقت وعدد الأفراد بنفسه، ويأكّد الحجز في محادثة واحدة.',
    en: 'It collects date, time and party size on its own, and confirms in a single conversation.',
  },
  'cap.voice.title': { ar: 'رسائل صوتية', en: 'Voice notes' },
  'cap.voice.body': {
    ar: 'العميل يبعت فويس نوت بالعربي، البوت يفهمه ويرد عليه عادي.',
    en: 'A customer sends an Arabic voice note; the bot transcribes it and replies as usual.',
  },
  'cap.lang.title': { ar: 'عربي وإنجليزي', en: 'Arabic and English' },
  'cap.lang.body': {
    ar: 'بيرد بنفس لغة العميل، وبيحوّل لموظف بشري لو السؤال خارج نطاقه.',
    en: 'It replies in the customer\'s own language, and hands off to a human when a question is out of scope.',
  },
  'cta.title': { ar: 'عايز البوت ده لمطعمك؟', en: 'Want this bot for your restaurant?' },
  'cta.body': {
    ar: 'بيتظبط على منيو مطعمك ومواعيده وفروعه في يوم واحد.',
    en: 'Set up with your own menu, hours and branches in a single day.',
  },
  'cta.btn': { ar: 'كلّمنا على واتساب', en: 'Message us on WhatsApp' },
  'cta.telegram': { ar: 'جرّبه على تليجرام', en: 'Try it on Telegram' },
  'cta.admin': { ar: 'لوحة تحكم العميل', en: 'Client dashboard' },
  'steps.title': { ar: 'بيشتغل إزاي', en: 'How it works' },
  'step1.title': { ar: 'ابعت ملف مطعمك', en: 'Send your restaurant file' },
  'step1.body': {
    ar: 'المنيو، المواعيد، الفروع، أي أسئلة متكررة — ملف واحد.',
    en: 'Menu, hours, branches, any recurring questions — one file.',
  },
  'step2.title': { ar: 'اربط رقم الواتساب', en: 'Connect your WhatsApp number' },
  'step2.body': {
    ar: 'رقمك الحالي، أو رقم جديد مخصص للطلبات. من غير ما تغيّر حاجة.',
    en: 'Your current number, or a new one dedicated to orders. Nothing else changes.',
  },
  'step3.title': { ar: 'البوت يشتغل', en: 'The bot goes live' },
  'step3.body': {
    ar: 'بيرد على العملاء على طول، وبيوريك كل محادثة في لوحة التحكم.',
    en: 'It answers customers right away, and shows you every conversation in the dashboard.',
  },
  'footer.powered': { ar: 'مدعوم بـ', en: 'Powered by' },
  'footer.tail': {
    ar: '— أتمتة بالذكاء الاصطناعي للمطاعم في مصر والخليج',
    en: '— AI automation for restaurants across Egypt and the Gulf',
  },
  'footer.note': {
    ar: 'الردود بتيجي من البوت الحقيقي على معلومات مطعم النخيل التجريبية. الأسماء والأسعار أمثلة فقط — والردود المكتوبة بتظهر عليها علامة «سكربت».',
    en: 'Replies come from the real bot, answering from Al Nakhil\'s demo knowledge. Names and prices are examples only — canned replies are marked "scripted".',
  },
};

function applyLang(lang) {
  currentLang = lang;
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';

  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const entry = STRINGS[el.dataset.i18n];
    if (entry) el.textContent = entry[lang];
  });

  document.querySelectorAll('[data-i18n-placeholder]').forEach((el) => {
    const entry = STRINGS[el.dataset.i18nPlaceholder];
    if (entry) el.placeholder = entry[lang];
  });

  langToggle.textContent = lang === 'ar' ? 'English' : 'العربية';
  langToggle.lang = lang === 'ar' ? 'en' : 'ar';

  // The banner's wording depends on why the fallback engaged, which is state
  // rather than copy, so it is set here instead of by data-i18n.
  if (modeText) {
    const key = modeText.dataset.reason === 'busy' ? 'mode.busy' : 'mode.offline';
    modeText.textContent = STRINGS[key][lang];
  }
  if (modeRetry) modeRetry.textContent = STRINGS['mode.retry'][lang];
}

/* ------------------------------------------------------------------ *
 * Wiring
 * ------------------------------------------------------------------ */

composer.addEventListener('submit', (event) => {
  event.preventDefault();
  const text = userInput.value.trim();
  if (!text) return;
  userInput.value = '';
  send(text);
});

chips.addEventListener('click', (event) => {
  const chip = event.target.closest('.chip');
  if (!chip || busy) return;
  const key = chip.dataset.say;
  if (key === 'voice') { sendVoice(); return; }
  const utterance = CHIP_UTTERANCE[key][currentLang];
  send(utterance);
});

langToggle.addEventListener('click', () => {
  applyLang(currentLang === 'ar' ? 'en' : 'ar');
  userInput.focus();
});

modeRetry.addEventListener('click', () => {
  goOnline();
  send(currentLang === 'ar' ? 'السلام عليكم' : 'Hello');
});

/* Seed the conversation once the page is up.

   This greeting is UI copy, not an answer: it states nothing about the
   business, so it is not marked scripted. Everything the bot says about
   prices, hours or branches comes from the live tenant. */
window.addEventListener('load', () => {
  applyLang('ar');
  replyWith([
    'أهلاً بيك في مطعم النخيل 🌴\nأنا المساعد الذكي بتاع المطعم.',
    'اسألني عن المنيو والأسعار، المواعيد، الفروع، أو الدليفري — وردي بييجي من معلومات المطعم نفسها.\nتحب نبدأ بإيه؟',
  ]);
});
