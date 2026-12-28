"use strict";

const one = (selector) => document.querySelector(selector);
const all = (selector) => Array.from(document.querySelectorAll(selector));
const set = (element, value) => {
  element.textContent = value;
};
const pressed = (items, item) =>
  items.forEach((el) => el.setAttribute("aria-pressed", String(el === item)));
const menu = one("#menu");
const nav = one("#navigation");
document.documentElement.classList.add("js");
function toggle(open) {
  menu.setAttribute("aria-expanded", String(open));
  menu.setAttribute(
    "aria-label",
    open ? "Close navigation" : "Open navigation",
  );
  nav.classList.toggle("expanded", open);
}
menu.addEventListener("click", () => {
  const opening = !nav.classList.contains("expanded");
  toggle(opening);
  if (opening) nav.querySelector("a").focus();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && nav.classList.contains("expanded")) {
    toggle(false);
    menu.focus();
  }
});
document.addEventListener("click", (event) => {
  if (!menu.contains(event.target)) toggle(false);
});
document.addEventListener("focusin", (event) => {
  if (!event.target.closest(".site-head")) toggle(false);
});
matchMedia("(min-width: 821px)").addEventListener("change", () =>
  toggle(false),
);

const rows = all("[data-record]");
function display(row, update = true) {
  if (!row) return;
  pressed(rows, row);
  const n = rows.indexOf(row) + 1;
  set(one("#number"), "Event " + n);
  set(one("#kind"), row.dataset.kind);
  set(one("#excerpt"), row.dataset.record);
  set(one("#note"), row.dataset.note);
  const link = one("#permalink");
  link.href = "#" + row.id;
  set(link, "Link to event " + n);
  one("#record").dataset.level = row.dataset.level;
  if (update) {
    if (location.hash !== link.hash) history.replaceState(null, "", link.hash);
    const record = one("#record");
    if (
      record.getBoundingClientRect().top < 0 ||
      record.getBoundingClientRect().bottom > innerHeight
    ) {
      record.scrollIntoView({ block: "nearest" });
    }
    row.scrollIntoView({ block: "nearest" });
  }
}
function navigate() {
  const row = rows.find((item) => "#" + item.id === location.hash);
  if (row) {
    display(row, false);
    one(".viewer").scrollIntoView({ block: "center" });
    row.scrollIntoView({ block: "nearest" });
    one("#excerpt").scrollIntoView({ block: "nearest" });
  } else if (location.hash === "#run" || !location.hash) {
    display(rows[1], false);
  }
}
rows.forEach((row, i) => {
  row.addEventListener("click", () => display(row));
  row.addEventListener("keydown", (e) => {
    const keys = {
      ArrowUp: i - 1,
      ArrowLeft: i - 1,
      ArrowDown: i + 1,
      ArrowRight: i + 1,
      Home: 0,
      End: rows.length - 1,
    };
    if (!Object.hasOwn(keys, e.key)) return;
    e.preventDefault();
    const target = rows[Math.max(0, Math.min(rows.length - 1, keys[e.key]))];
    display(target);
    target.focus({ preventScroll: true });
  });
});
one("#reset").addEventListener("click", () => {
  display(rows[0]);
  rows[0].focus({ preventScroll: true });
});
window.addEventListener("hashchange", navigate);
navigate();

const screens = all("[data-screen]");
const preview = one("#screen");
screens.forEach((button) =>
  button.addEventListener("click", () => {
    pressed(screens, button);
    preview.alt = button.dataset.alt;
    preview.src = button.dataset.screen + ".png";
    set(one("#caption"), button.dataset.caption);
  }),
);
const viewer = one("#viewer");
one("#enlarge").addEventListener("click", () => {
  const shot = document.createElement("img");
  shot.alt = preview.alt;
  shot.src = preview.src;
  viewer.querySelector("div").replaceChildren(shot);
  viewer.showModal();
});
one("#close").addEventListener("click", () => viewer.close());
viewer.addEventListener("click", (e) => {
  if (e.target === viewer) viewer.close();
});
viewer.addEventListener("close", () =>
  one("#enlarge").focus({ preventScroll: true }),
);

const choices = all("[data-answer]");
const feedback = {
  6: "Yes. The row count check verified eight rows on this input. You would need a separate check to verify the contents.",
  7: "The worker is making the claim here. Which earlier event tested it?",
  8: "Exit 0 describes how the process ended. A program can exit cleanly and still return the wrong number of rows.",
};
choices.forEach((button) =>
  button.addEventListener("click", () => {
    pressed(choices, button);
    const n = button.dataset.answer;
    set(one("#feedback"), feedback[n]);
    const link = one(".verdict a");
    link.hidden = false;
    link.href = "#event-" + n;
    set(link, "Review event " + n);
  }),
);

let confirmation;
for (const button of all("[data-copy]")) {
  button.addEventListener("click", async () => {
    const code = document.getElementById(button.dataset.copy);
    const notice = one("#copied");
    clearTimeout(confirmation);
    try {
      await navigator.clipboard.writeText(code.textContent);
      set(notice, "Copied to clipboard.");
      const icon = button.querySelector("use");
      icon.setAttribute("href", "#check");
      setTimeout(() => icon.setAttribute("href", "#copy"), 1600);
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      set(notice, "Selected the command. Use your keyboard to copy it.");
    }
    confirmation = setTimeout(() => set(notice, ""), 3000);
  });
}

// A static field of contour lines behind the example, independent of the recorded data.
const canvas = one("#strata");
const ink = canvas.getContext("2d");
function draw() {
  if (!ink) return;
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  const scale = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  ink.scale((w * scale) / 820, (h * scale) / 740);
  const field = ink.createLinearGradient(130, 0, 550, 740);
  field.addColorStop(0, "#0a473c");
  field.addColorStop(0.55, "#0b6052");
  field.addColorStop(1, "#064035");
  ink.fillStyle = field;
  ink.fillRect(0, 0, 820, 740);
  ink.fillStyle = "#d5efd752";
  for (let x = 12; x < 820; x += 23)
    for (let y = 11; y < 740; y += 23) ink.fillRect(x, y, 1.2, 1.2);
  // Vary the pitch and height of the cross sections so the distant curves gather.
  for (let i = 0; i < 106; i++) {
    const t = i / 105;
    ink.beginPath();
    ink.moveTo(-50, 140 + 350 * t);
    ink.bezierCurveTo(
      210,
      -150 + 930 * t,
      398,
      552 - 700 * t,
      615,
      42 + 72 * t,
    );
    ink.bezierCurveTo(774, -290 + 900 * t, 875, 280 - 150 * t, 940, 240);
    ink.strokeStyle =
      "rgba(157,236,198," + (0.2 + Math.sin(t * Math.PI) * 0.44) + ")";
    ink.lineWidth = i % 10 === 0 ? 1.45 : 0.77;
    ink.stroke();
  }
  for (let i = 0; i < 118; i++) {
    const t = i / 117;
    ink.beginPath();
    ink.moveTo(-80, 635 + 313 * t);
    ink.bezierCurveTo(
      125,
      160 + 760 * t,
      368,
      916 - 76 * t,
      580,
      593 - 230 * t,
    );
    ink.bezierCurveTo(
      660,
      467 - 110 * t,
      766,
      330 + 536 * t,
      933,
      337 + 160 * t,
    );
    ink.strokeStyle =
      "rgba(187,241,184," + (0.22 + Math.sin(t * Math.PI) * 0.59) + ")";
    ink.lineWidth = i % 10 === 0 ? 1.35 : 0.84;
    ink.stroke();
  }
}
draw();
if ("ResizeObserver" in window) new ResizeObserver(draw).observe(canvas);
