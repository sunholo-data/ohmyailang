// Plays the recordings in demos.js as text. Used by the website and by shots.py.
{
  const { columns, rows, styles, text, demos } = window.DEMOS;
  const screen = document.getElementById('screen'), tabs = document.getElementById('tabs'), button = document.getElementById('play'), bar = document.getElementById('bar');
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const lines = Array.from({ length: rows }, () => screen.appendChild(document.createElement('div')));
  let demo = 0, at = 0, next = 0, last = 0, timer = 0;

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
  const length = () => demos[demo].frames.at(-1)[0] + 0.5;

  // Puts the screen as it is `t` seconds in.
  const seek = t => {
    const f = demos[demo].frames;
    if (t < at || !next) { next = 0; lines.forEach(l => l.replaceChildren()); }
    at = Math.min(t, length());
    while (next < f.length && f[next][0] <= at) show(f[next++]);
    bar.value = at / length();
  };
  const stop = () => { cancelAnimationFrame(timer); timer = 0; button.textContent = at >= length() ? 'Play again' : 'Play'; };
  const step = now => { seek(at + Math.min(now - last, 200) / 1000); last = now; if (at >= length()) stop(); else timer = requestAnimationFrame(step); };
  const play = () => { if (at >= length()) seek(0); last = performance.now(); button.textContent = 'Pause'; timer = requestAnimationFrame(step); };
  const choose = n => {
    cancelAnimationFrame(timer); timer = 0; demo = n; next = 0; at = 0;
    [...tabs.children].forEach((b, i) => b.setAttribute('aria-pressed', i === n));
    if (calm) { seek(length()); stop(); } else { seek(0); play(); }
  };
  demos.forEach((d, i) => { const b = tabs.appendChild(document.createElement('button')); b.textContent = d.title; b.onclick = () => choose(i); });
  button.onclick = () => timer ? stop() : play();
  bar.oninput = () => { stop(); seek(bar.value * length()); stop(); };
  window.player = { choose, seek, stop, length };
  choose(0);
}
