// Harness: load demo.js with a stubbed DOM and exercise the pure logic
// (Arabic normalisation, intent routing, the booking slot-filler).
//
//   node test-demo.js
//
// Lives outside public/ so it is never uploaded as a static asset.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

function stubEl() {
  return {
    addEventListener() {},
    appendChild() {},
    remove() {},
    focus() {},
    querySelectorAll() { return []; },
    querySelector() { return null; },
    closest() { return null; },
    style: {},
    dataset: {},
    classList: { add() {}, remove() {} },
    set innerHTML(_) {},
    set textContent(_) {},
    set placeholder(_) {},
    get innerHTML() { return ''; },
    textContent: '',
    placeholder: '',
  };
}

const documentStub = {
  getElementById: () => stubEl(),
  querySelectorAll: () => [],
  createElement: () => stubEl(),
  documentElement: { lang: 'ar', dir: 'rtl' },
  addEventListener() {},
};

const ctx = {
  document: documentStub,
  window: { addEventListener() {} },
  setTimeout, clearTimeout, console, Date, Math, String, RegExp, Promise, JSON,
};
ctx.globalThis = ctx;
vm.createContext(ctx);

const src = fs.readFileSync(path.join(__dirname, 'public', 'demo.js'), 'utf8');
vm.runInContext(src, ctx, { filename: 'demo.js' });

let pass = 0;
let fail = 0;
function check(label, actual, expect) {
  const ok = typeof expect === 'function' ? expect(actual) : actual === expect;
  if (ok) { pass += 1; console.log(`  ok   ${label}`); }
  else { fail += 1; console.log(`  FAIL ${label}\n         got: ${JSON.stringify(actual)}`); }
}

console.log('\nnormalize()');
check('unifies alef', ctx.normalize('أحجز'), 'احجز');
check('teh marbuta -> heh', ctx.normalize('قائمة'), 'قايمه');
check('strips diacritics', ctx.normalize('أَهْلاً'), 'اهلا');
check('lowercases latin', ctx.normalize('Hello'), 'hello');

console.log('\ndetectLang()');
check('arabic text', ctx.detectLang('عايز احجز'), 'ar');
check('english text', ctx.detectLang('I want to book'), 'en');

console.log('\nintent routing (Arabic)');
check('menu', ctx.respond('عايز أشوف المنيو', 'ar')[0], (t) => t.includes('المشويات') && t.includes('180'));
check('price', ctx.respond('بكام الكباب؟', 'ar')[0], (t) => t.includes('جنيه'));
check('hours', ctx.respond('المطعم فاتح لحد امتى؟', 'ar')[0], (t) => t.includes('الضهر'));
check('branches', ctx.respond('فين فروعكم؟', 'ar')[0], (t) => t.includes('المعادي'));
check('delivery', ctx.respond('بتوصلوا دليفري؟', 'ar')[0], (t) => t.includes('بنوصّل'));
check('thanks', ctx.respond('شكرا يا باشا', 'ar')[0], (t) => t.includes('العفو'));
check('greeting', ctx.respond('أهلاً', 'ar')[0], (t) => t.includes('النخيل'));
check('fallback', ctx.respond('عندكم واي فاي؟', 'ar')[0], (t) => t.includes('مش متأكد'));

console.log('\nintent routing (English, word boundaries)');
check('menu', ctx.respond('Can I see the menu?', 'en')[0], (t) => t.includes('Grills'));
check('"this" is not a greeting', ctx.respond('I want this one', 'en')[0], (t) => t.includes("not sure"));
check('greeting', ctx.respond('hello there', 'en')[0], (t) => t.includes('Al Nakhil'));
check('hours', ctx.respond('what are your opening hours?', 'en')[0], (t) => t.includes('open daily'));

console.log('\nbooking slot-filler (multi-turn)');
check('starts booking', ctx.respond('عايز أحجز طاولة', 'ar')[0], (t) => t.includes('النهاردة ولا بكرة'));
check('asks time', ctx.respond('بكرة', 'ar')[0], (t) => t.includes('الوقت كام'));
check('asks guests', ctx.respond('8 بالليل', 'ar')[0], (t) => t.includes('لكم فرد'));
check('rejects non-numeric guests', ctx.respond('كتير', 'ar')[0], (t) => t.includes('بالأرقام'));
check('accepts arabic-indic guests', ctx.respond('٤', 'ar')[0], (t) => t.includes('باسم مين'));
check('shows summary', ctx.respond('أحمد', 'ar')[0], (t) => t.includes('أحمد') && t.includes('أأكّد'));
check('confirms', ctx.respond('تمام', 'ar')[0], (t) => t.includes('تم تأكيد'));
check('booking is over', ctx.respond('عايز أشوف المنيو', 'ar')[0], (t) => t.includes('المشويات'));

console.log('\nbooking cancel');
ctx.respond('احجز طاولة', 'ar');
check('cancels', ctx.respond('الغاء', 'ar')[0], (t) => t.includes('لغيت'));

console.log('\n"book" must not read as a confirm-yes ("ok" boundary)');
ctx.respond('I want to book a table', 'en');
check('english booking prompt', ctx.respond('tomorrow', 'en')[0], (t) => t.includes('What time'));
ctx.respond('9 PM', 'en');
ctx.respond('4', 'en');
check('english summary', ctx.respond('Sara', 'en')[0], (t) => t.includes('Sara'));
check('english confirm', ctx.respond('yes', 'en')[0], (t) => t.includes('confirmed'));

console.log('\nevery shipped chip utterance resolves to a real intent');
const CHIPS = [
  ['menu', 'عايز أشوف المنيو', 'Can I see the menu?', 'المشويات', 'Grills'],
  ['book', 'عايز أحجز طاولة', 'I want to book a table', 'النهاردة ولا بكرة', "let's book you in"],
  ['hours', 'المطعم فاتح لحد امتى؟', 'What are your opening hours?', 'الضهر', 'open daily'],
  ['location', 'فين فروعكم؟', 'Where are your branches?', 'المعادي', 'Maadi'],
  ['delivery', 'بتوصلوا دليفري؟', 'Do you deliver?', 'بنوصّل', 'we deliver'],
];
for (const [key, ar, en, arNeedle, enNeedle] of CHIPS) {
  check(`chip ${key} / ar`, ctx.respond(ar, 'ar')[0], (t) => t.includes(arNeedle));
  // "book" opens the slot-filler, leaving booking active; reset by cancelling.
  if (key === 'book') ctx.respond('الغاء', 'ar');
  check(`chip ${key} / en`, ctx.respond(en, 'en')[0], (t) => t.includes(enNeedle));
  if (key === 'book') ctx.respond('cancel', 'en');
}

/* ------------------------------------------------------------------ *
 * The live path.
 *
 * The fallback above is only half the widget now: replies normally come from
 * the backend, and the scripted engine runs only when that fails. That path
 * needs its own harness, because the assertions that matter are about a real
 * network call — which URL is hit, what is rendered when it succeeds, and
 * whether the visitor is told when it does not.
 *
 * A recording DOM stands in for the page, and setTimeout is collapsed: delays
 * under the acknowledgement threshold (10s) fire immediately so the tests do
 * not sleep, while the acknowledgement timer itself never fires — which is
 * exactly its behaviour when an answer arrives quickly.
 * ------------------------------------------------------------------ */

function recEl(tag) {
  const el = {
    tagName: tag,
    children: [],
    className: '',
    dataset: {},
    style: {},
    hidden: false,
    _text: '',
    _ph: '',
    parent: null,
    appendChild(child) { this.children.push(child); child.parent = this; return child; },
    remove() {},
    focus() {},
    addEventListener() {},
    querySelectorAll() { return []; },
    querySelector() { return null; },
    closest() { return null; },
    get textContent() { return this._text; },
    set textContent(value) { this._text = value; this.children = []; },
    get placeholder() { return this._ph; },
    set placeholder(value) { this._ph = value; },
    get innerHTML() { return this._html || ''; },
    set innerHTML(value) { this._html = value; },
  };
  const classes = new Set();
  el.classList = {
    add(name) { classes.add(name); },
    remove(name) { classes.delete(name); },
    contains(name) { return classes.has(name); },
  };
  return el;
}

/** Build a context whose DOM records what the widget renders. */
function liveContext(fetchImpl) {
  const registry = new Map();
  const byId = (id) => {
    if (!registry.has(id)) registry.set(id, recEl(id));
    return registry.get(id);
  };
  const realSetTimeout = setTimeout;
  const live = {
    document: {
      getElementById: byId,
      querySelectorAll: () => [],
      createElement: recEl,
      documentElement: { lang: 'ar', dir: 'rtl' },
      addEventListener() {},
    },
    window: { addEventListener() {} },
    setTimeout: (fn, delay) => (delay >= 10000 ? 0 : realSetTimeout(fn, 0)),
    clearTimeout: (id) => clearTimeout(id),
    fetch: fetchImpl,
    AbortController,
    console, Date, Math, String, RegExp, Promise, JSON, Error, Set,
  };
  live.globalThis = live;
  vm.createContext(live);
  vm.runInContext(src, live, { filename: 'demo.js' });
  live.__el = byId;
  // The real page ships the banner with the `hidden` attribute; a stub built
  // from scratch has no markup to read that from, so it is set here to match.
  byId('modeBanner').hidden = true;
  return live;
}

/** All text rendered inside a node, depth-first.
 *
 * Reads `_html` as well as `_text`: addBubble writes the reply through
 * innerHTML (to render the bold markers), so a stub that only tracked
 * textContent would report an empty bubble and hide a real regression.
 */
function textOf(node) {
  let out = (node._text || '') + ' ' + (node._html || '');
  for (const child of node.children || []) out += ' ' + textOf(child);
  return out;
}

/** The bubbles the widget drew, oldest first. */
function bubbles(env) {
  return env.__el('chatLog').children.filter((c) => c.className.startsWith('msg'));
}

/** A fetch that resolves with a JSON body. */
function okFetch(body, onCall) {
  return (url, init) => {
    if (onCall) onCall(url, init);
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  };
}

/** A fetch that fails the way an unreachable API does. */
function deadFetch(onCall) {
  return (url, init) => {
    if (onCall) onCall(url, init);
    return Promise.reject(new TypeError('Failed to fetch'));
  };
}

async function testLivePath() {
console.log('\nlive path: a real reply from the backend');
{
  let seenUrl = null;
  let seenBody = null;
  const env = liveContext(okFetch(
    { reply: 'الكباب الحلبي بـ 180 جنيه.', sources: ['منيو مطعم النخيل والأسعار'], model: 'openai/gpt-oss-20b' },
    (url, init) => { seenUrl = url; seenBody = init.body; },
  ));
  await env.send('بكام الكباب؟');
  const drawn = bubbles(env);
  const bot = drawn[drawn.length - 1];
  check('posts to the tenant chat endpoint', seenUrl, 'https://velox.veloxai.work/api/chat/demo-restaurant');
  check('sends the message as JSON', seenBody, '{"message":"بكام الكباب؟"}');
  check('renders the model reply', textOf(bot), (t) => t.includes('الكباب الحلبي بـ 180 جنيه'));
  check('names the source documents', textOf(bot), (t) => t.includes('منيو مطعم النخيل والأسعار'));
  check('a live reply is NOT marked scripted', bot.classList.contains('scripted'), false);
  check('the banner stays hidden while live', env.__el('modeBanner').hidden, true);
}

console.log('\nlive path: the API is unreachable');
{
  let calls = 0;
  const env = liveContext(deadFetch(() => { calls += 1; }));
  await env.send('بكام الكباب؟');
  const drawn = bubbles(env);
  const bot = drawn[drawn.length - 1];
  check('falls back to the scripted answer', textOf(bot), (t) => t.includes('أسعارنا من'));
  check('the fallback bubble IS marked scripted', bot.classList.contains('scripted'), true);
  check('the offline banner is shown', env.__el('modeBanner').hidden, false);
  check('the banner says it is not the bot', textOf(env.__el('modeText')), (t) => t.includes('مش من البوت'));
  check('the visitor was told what failed', env.__el('modeText').dataset.reason, 'unreachable');

  const before = calls;
  await env.send('وفين فروعكم؟');
  check('an offline widget does not retry the API', calls, before);
}

console.log('\nlive path: a 429 is not an outage');
{
  const env = liveContext(() => Promise.resolve({
    ok: false, status: 429, json: () => Promise.resolve({ detail: 'too many messages' }),
  }));
  await env.send('بكام الكباب؟');
  check('a spent budget still falls back', textOf(bubbles(env).pop()), (t) => t.includes('أسعارنا من'));
  check('and says the limit was hit, not that it is offline',
    env.__el('modeText').dataset.reason, 'busy');
  check('the banner wording follows the reason',
    textOf(env.__el('modeText')), (t) => t.includes('حد الرسائل'));
}

console.log('\nlive path: recovering');
{
  let alive = false;
  const env = liveContext((url, init) => (alive
    ? okFetch({ reply: 'أهلاً بيك!', sources: [], model: 'm' })(url, init)
    : deadFetch()(url, init)));
  await env.send('مرحبا');
  check('offline after the failure', env.__el('modeBanner').hidden, false);
  alive = true;
  env.goOnline();
  check('retry clears the banner', env.__el('modeBanner').hidden, true);
  await env.send('بكام الكباب؟');
  const last = bubbles(env).pop();
  check('a live reply after recovery is unmarked', last.classList.contains('scripted'), false);
  check('and shows the recovered answer', textOf(last), (t) => t.includes('أهلاً بيك'));
}

}

testLivePath().then(() => {
  console.log(`\n${pass} passed, ${fail} failed\n`);
  process.exit(fail ? 1 : 0);
});
