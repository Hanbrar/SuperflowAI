// Hero demo (a preview with pre-written sentences, no microphone).
// Plays once on load. Visitors press and hold the record bar (mouse, touch, or Space/Enter)
// to "talk"; letting go types the next sample sentence into the message.
(() => {
  const demo = document.querySelector('.demo');
  const textEl = document.getElementById('demoText');
  const barsEl = document.getElementById('bars');
  const timeEl = document.getElementById('pillTime');
  const hint = document.getElementById('demoHint');
  const pill = document.getElementById('pill');
  const keys = [...document.querySelectorAll('.key')];
  if (!demo || !textEl || !barsEl || !pill) return;

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lines = [
    'Hey Sam, the new build is ready. Can you try the export before Friday?',
    'Reminder: book the train for Thursday and send Priya the slides.',
    'Thanks for the quick fix. I tested it and it works, so let\'s ship it.',
    'Can we move the call to 3:30? I\'m stuck in another meeting until then.',
  ];
  const HINT_IDLE = hint ? hint.textContent : '';
  let lineIndex = 0;
  const BAR_COUNT = 22;
  const bars = Array.from({ length: BAR_COUNT }, () => barsEl.appendChild(document.createElement('i')));

  let state = 'idle';
  let raf = 0;
  let started = 0;
  let pressedAt = 0;
  let timers = [];

  const later = (fn, ms) => timers.push(setTimeout(fn, ms));
  const clearTimers = () => { timers.forEach(clearTimeout); timers = []; };
  const setHint = (t) => { if (hint) hint.textContent = t; };

  const setState = (s) => {
    state = s;
    demo.classList.toggle('is-listening', s === 'listening');
    demo.classList.toggle('is-writing', s === 'writing');
    demo.classList.toggle('is-pasted', s === 'pasted');
    keys.forEach((k) => k.classList.toggle('is-down', s === 'listening'));
    pill.setAttribute('aria-pressed', s === 'listening' ? 'true' : 'false');
    if (s === 'idle') timeEl.textContent = 'Hold';
    if (s === 'writing') timeEl.textContent = '';
  };

  const step = (n) => Math.max(2, Math.round(n / 3) * 3); // pixel-stepped heights

  const animate = (now) => {
    const t = now / 1000;
    bars.forEach((b, i) => {
      let h = 2;
      if (state === 'listening') {
        const speech = 0.5 + 0.5 * Math.sin(t * 7 + i * 0.6) * Math.sin(t * 2.3 + i * 0.21);
        h = step(4 + speech * 26 * (0.6 + Math.random() * 0.4));
      } else if (state === 'writing') {
        h = step(6 + 10 * (0.5 + 0.5 * Math.sin(t * 9 - i * 0.5)));
      }
      b.style.height = `${h}px`;
    });
    if (state === 'listening') {
      const s = Math.floor((now - started) / 1000);
      timeEl.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
    }
    raf = requestAnimationFrame(animate);
  };

  const listen = () => {
    clearTimers();
    setState('listening');
    started = performance.now();
    timeEl.textContent = '0:00';
    textEl.textContent = '';
    if (!raf && !reduced) raf = requestAnimationFrame(animate);
  };

  const write = () => {
    if (state !== 'listening') return;
    setState('writing');
    const words = lines[lineIndex].split(' ');
    lineIndex = (lineIndex + 1) % lines.length;
    later(() => {
      setState('pasted');
      let i = 0;
      const next = () => {
        textEl.textContent = words.slice(0, ++i).join(' ');
        if (i < words.length) later(next, reduced ? 0 : 55);
        else later(() => { setState('idle'); setHint(HINT_IDLE); }, 900);
      };
      next();
    }, reduced ? 0 : 600);
  };

  // --- press and hold the record bar ---------------------------------------
  const press = () => {
    if (state === 'listening') return;
    pressedAt = performance.now();
    setHint('Listening. Let go to write it.');
    listen();
  };
  const release = () => {
    if (state !== 'listening') return;
    const held = performance.now() - pressedAt;
    setHint('In the app, this is what you said, typed wherever your cursor is.');
    // A quick tap still shows the whole thing: keep "listening" for a moment.
    if (held < 700) later(write, 1300 - held);
    else write();
  };

  pill.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    try { pill.setPointerCapture(e.pointerId); } catch (_) { /* older browsers */ }
    press();
  });
  pill.addEventListener('pointerup', release);
  pill.addEventListener('pointercancel', release);
  pill.addEventListener('lostpointercapture', release);
  pill.addEventListener('contextmenu', (e) => e.preventDefault()); // no long-press menu on phones
  pill.addEventListener('keydown', (e) => {
    if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) { e.preventDefault(); press(); }
  });
  pill.addEventListener('keyup', (e) => {
    if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); release(); }
  });
  pill.addEventListener('blur', release);

  // --- autoplay once so the hero shows what happens --------------------------
  setState('idle');
  if (!reduced) {
    textEl.textContent = '';
    // listen() clears pending timers, so schedule the write only after it has started
    later(() => { pressedAt = performance.now(); listen(); later(write, 2200); }, 700);
  }
})();
