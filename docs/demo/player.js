// Plays recordings of a terminal as text. Used by both pages of the website and by pictures.ail.
{
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // A recording of `rows` lines in `screen`, with a button to play it and a bar to move through it.
  window.film = ({ screen, button, bar }, { rows, styles, text }, stopped = () => {}) => {
    const lines = Array.from({ length: rows }, () => screen.appendChild(document.createElement('div')));
    let frames = [], at = 0, next = 0, last = 0, timer = 0;

    const piece = (t, [fg, bg, extra], one) => {
      const s = document.createElement('span');
      if (one && '▀▄█'.includes(t)) {  // drawn, so that no gaps show between the rows
        const [a, b] = { '▀': [fg, bg], '▄': [bg, fg], '█': [fg, fg] }[t];
        s.style.background = `linear-gradient(${a || 'transparent'} 50%, ${b || 'transparent'} 50%)`;
      } else {
        s.textContent = t;
        if (fg) s.style.color = fg;
        if (bg) s.style.background = bg;
      }
      if (one) s.className = 'one';
      if (extra & 1) s.style.fontWeight = 700;
      if (extra & 2) s.style.fontStyle = 'italic';
      if (extra & 4) s.style.textDecoration = 'underline';
      return s;
    };
    // Letters that a font may draw too wide or too narrow get a cell of their own.
    const drawn = text.map(runs => runs.flatMap(([t, n]) => t.split(/([^\u0000-\u024f\u2010-\u2026])/u).filter(Boolean).map(p => [p, n, !/^[\u0000-\u024f\u2010-\u2026]/u.test(p)])));
    const show = frame => { for (let i = 0; i < frame[1].length; i += 2) lines[frame[1][i]].replaceChildren(...drawn[frame[1][i + 1]].map(([t, n, one]) => piece(t, styles[n], one))); };
    const length = () => frames.at(-1)[0] + 0.5;
    const ended = () => at >= length();

    // Puts the screen as it is `t` seconds in.
    const seek = t => {
      if (t < at || !next) { next = 0; lines.forEach(l => l.replaceChildren()); }
      at = Math.min(t, length());
      while (next < frames.length && frames[next][0] <= at) show(frames[next++]);
      bar.value = at / length();
    };
    const stop = () => { cancelAnimationFrame(timer); timer = 0; button.textContent = ended() ? 'Play again' : 'Play'; };
    const step = now => {
      seek(at + Math.min(now - last, 200) / 1000);
      last = now;
      if (ended()) { stop(); stopped(); } else timer = requestAnimationFrame(step);
    };
    const play = () => { cancelAnimationFrame(timer); if (ended()) seek(0); last = performance.now(); button.textContent = 'Pause'; timer = requestAnimationFrame(step); };
    const load = f => { cancelAnimationFrame(timer); timer = 0; frames = f; next = 0; at = 0; };
    button.onclick = () => { if (timer) stop(); else play(); stopped(); };
    bar.oninput = () => { stop(); seek(bar.value * length()); stop(); stopped(); };
    return { load, seek, play, stop, length, calm };
  };

  if (window.DEMOS) {
    const { demos } = window.DEMOS, tabs = document.getElementById('tabs');
    const f = film({ screen: document.getElementById('screen'), button: document.getElementById('play'), bar: document.getElementById('bar') }, window.DEMOS);
    const choose = n => {
      f.load(demos[n].frames);
      [...tabs.children].forEach((b, i) => b.setAttribute('aria-pressed', i === n));
      if (calm) { f.seek(f.length()); f.stop(); } else { f.seek(0); f.play(); }
    };
    demos.forEach((d, i) => { const b = tabs.appendChild(document.createElement('button')); b.textContent = d.title; b.onclick = () => choose(i); });
    window.player = { ...f, choose };
    choose(0);
  }
}
