// Hero demo: the keys go down, the pill listens, the sentence is "dictated" into the message.
// Plays once on load; on desktop, holding Ctrl+Win on the page replays it for real.
(() => {
  const demo = document.querySelector('.demo');
  const textEl = document.getElementById('demoText');
  const barsEl = document.getElementById('bars');
  const timeEl = document.getElementById('pillTime');
  const hint = document.getElementById('demoHint');
  const keys = [...document.querySelectorAll('.key')];
  if (!demo || !textEl || !barsEl) return;

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lines = [
    'Hey Sam, the new build is ready. Can you try the export before Friday?',
    'Reminder: book the train for Thursday and send Priya the slides.',
    'Thanks for the quick fix. I tested it and it works, so let\'s ship it.',
  ];
  let lineIndex = 0;
  const BAR_COUNT = 22;
  const bars = Array.from({ length: BAR_COUNT }, () => barsEl.appendChild(document.createElement('i')));

  let state = 'idle';
  let raf = 0;
  let started = 0;
  let typing = 0;

  const setState = (s) => {
    state = s;
    demo.classList.toggle('is-listening', s === 'listening');
    demo.classList.toggle('is-writing', s === 'writing');
    demo.classList.toggle('is-pasted', s === 'pasted');
    keys.forEach((k) => k.classList.toggle('is-down', s === 'listening'));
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
    if (state === 'listening') return;
    clearTimeout(typing);
    setState('listening');
    started = performance.now();
    textEl.textContent = '';
    if (!raf && !reduced) raf = requestAnimationFrame(animate);
  };

  const write = () => {
    if (state !== 'listening') return;
    setState('writing');
    const words = lines[lineIndex].split(' ');
    lineIndex = (lineIndex + 1) % lines.length;
    setTimeout(() => {
      setState('pasted');
      timeEl.textContent = '';
      let i = 0;
      const next = () => {
        textEl.textContent = words.slice(0, ++i).join(' ');
        if (i < words.length) typing = setTimeout(next, reduced ? 0 : 55);
        else typing = setTimeout(() => setState('idle'), 900);
      };
      next();
    }, reduced ? 0 : 650);
  };

  // Autoplay once.
  if (!reduced) {
    textEl.textContent = '';
    setTimeout(listen, 700);
    setTimeout(write, 2900);
  }

  // Real keys: hold Ctrl+Win on the page (browsers report the Windows key as "Meta").
  const down = new Set();
  window.addEventListener('keydown', (e) => {
    down.add(e.code);
    const combo = e.ctrlKey && (e.metaKey || e.key === 'Meta');
    if (combo) {
      e.preventDefault();
      if (hint) hint.textContent = 'Listening. Let go to write it.';
      listen();
    }
  });
  window.addEventListener('keyup', (e) => {
    down.delete(e.code);
    if (state === 'listening' && (e.key === 'Meta' || e.key === 'Control' || e.key === 'OS')) {
      if (hint) hint.textContent = 'That\'s how it works in every app.';
      write();
    }
  });
  window.addEventListener('blur', () => { if (state === 'listening') write(); });
})();
