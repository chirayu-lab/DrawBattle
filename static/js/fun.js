// Shared fun: floating doodles, confetti, toasts.
(function () {
  const doodles = document.createElement("div");
  doodles.className = "doodles";
  doodles.setAttribute("aria-hidden", "true");
  ["✏️","⭐","🎨","🖍️","✨","🌈","🍕","🚀","🐧","🦄"].forEach((e, i) => {
    const s = document.createElement("span");
    s.textContent = e;
    s.style.cssText = `left:${(i * 37 + 6) % 94}%;top:${(i * 53 + 8) % 88}%;font-size:${24 + (i % 4) * 8}px;` +
      `--r:${(i % 2 ? 1 : -1) * (8 + i * 3)}deg;animation-delay:${-i * 0.9}s`;
    doodles.appendChild(s);
  });
  document.body.prepend(doodles);

  window.fx = {
    confetti(n = 70) {
      const box = document.createElement("div");
      box.className = "confetti";
      const colors = ["#7959ed", "#ff7a93", "#ffc93c", "#3ed6a0", "#52b4ff"];
      for (let i = 0; i < n; i++) {
        const p = document.createElement("i");
        p.style.cssText = `left:${Math.random() * 100}%;background:${colors[i % 5]};` +
          `animation-duration:${1.8 + Math.random() * 1.8}s;animation-delay:${Math.random() * .5}s`;
        box.appendChild(p);
      }
      document.body.appendChild(box);
      setTimeout(() => box.remove(), 4500);
    },
    toast(text) {
      const t = document.createElement("div");
      t.className = "toast";
      t.textContent = text;
      document.body.appendChild(t);
      setTimeout(() => t.remove(), 2800);
    },
    floatEmoji(emoji, name) {
      const el = document.createElement("div");
      el.className = "float-emoji";
      el.style.left = 10 + Math.random() * 80 + "%";
      el.style.setProperty("--r", (Math.random() * 40 - 20) + "deg");
      el.innerHTML = `${emoji}<small></small>`;
      el.querySelector("small").textContent = name;
      document.body.appendChild(el);
      setTimeout(() => el.remove(), 2300);
    }
  };
})();
