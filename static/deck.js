const stage = document.querySelector(".stage");
const buttons = document.querySelector(".turns");
const track = document.querySelector("#latest");
let index = 0,
  drag = null,
  offset = 0,
  blocked = false,
  unblock;
let slides = [],
  step = 0,
  frame = 0,
  range = 4;
const cards = () => slides;
const enabled = () => track.classList.contains("fan");
function measure() {
  step = slides[0]?.offsetWidth * 1.155 || 0;
  range = step ? Math.min(4.2, stage.clientWidth / (2 * step) + 0.95) : 0;
  layout();
}
function layout() {
  frame = 0;
  const n = slides.length;
  if (!step || !n) return;
  const delta = offset / step;
  const fadeStart = Math.max(1.2, range - 1.15);
  const fadeSpan = Math.max(0.5, range - fadeStart);
  for (let i = 0; i < n; i++) {
    const card = slides[i];
    let d = i - index + delta;
    if (n > 4) d -= Math.round(d / n) * n;
    const a = Math.abs(d);
    const visible = a < range;
    const wasVisible = !card.inert;
    if (wasVisible !== visible) {
      card.inert = !visible;
      card.style.visibility = visible ? "visible" : "hidden";
    }
    if (!drag) {
      const active = index === i;
      if (card.classList.contains("current") !== active)
        card.classList.toggle("current", active);
      const button = card.firstElementChild;
      const tab = active ? 0 : -1;
      if (button.tabIndex !== tab) button.tabIndex = tab;
    }
    if (!visible) continue;
    const dx = (d * step).toFixed(1);
    const dy = (a * a * step * 0.083).toFixed(1);
    const angle = (d * 9.5).toFixed(2);
    const scale = (1 - Math.min(0.12, 0.06 * a)).toFixed(3);
    const edge = a > fadeStart ? Math.max(0, 1 - (a - fadeStart) / fadeSpan) : 1;
    card.style.opacity = ((1 - a * 0.13) * edge).toFixed(3);
    card.style.transform = `translate3d(${dx}px,${dy}px,0) rotate(${angle}deg) scale(${scale})`;
  }
}
function choose(next, focus = false) {
  const all = cards();
  if (!all.length) return;
  const keepFocus = document.activeElement
    .closest(".choice button")
    ?.classList.contains("inspect")
    ? ".inspect"
    : document.activeElement.closest(".choice button")
      ? ".notify"
      : null;
  const direction = next - index;
  index = (next + all.length) % all.length;
  offset = 0;
  layout();
  update(index, direction);
  if (keepFocus)
    buttons.querySelector(keepFocus)?.focus({ preventScroll: true });
  if (focus) all[index].querySelector(".open").focus({ preventScroll: true });
}
let update = () => {};
export function selectIndex(next) {
  const all = cards();
  if (!all.length) return;
  const target = (next + all.length) % all.length;
  if (target === index) return;
  choose(target);
}
export function arrange(start, onChange) {
  if (drag) {
    drag = null;
    blocked = false;
    track.classList.remove("dragging");
  }
  clearTimeout(unblock);
  blocked = false;
  if (frame) cancelAnimationFrame(frame);
  slides = Array.from(track.children);
  index = start;
  offset = 0;
  update = onChange;
  track.classList.add("placing");
  measure();
  choose(start);
  requestAnimationFrame(() =>
    requestAnimationFrame(() => track.classList.remove("placing")),
  );
}
track.addEventListener("refresh", () => {
  if (cards().length) update(index);
});
buttons.firstElementChild.onclick = () => choose(index - 1);
buttons.lastElementChild.onclick = () => choose(index + 1);
new ResizeObserver(measure).observe(stage);
new MutationObserver(measure).observe(stage.closest(".showcase"), {
  attributes: true,
  attributeFilter: ["hidden"],
});
stage.addEventListener(
  "click",
  (e) => {
    if (!enabled()) return;
    const btn = e.target.closest("[data-id],[data-sub]");
    if (!btn) return;
    const i = Number(btn.dataset.id ?? btn.dataset.sub);
    if (blocked || (i !== index && !btn.hasAttribute("data-sub"))) {
      e.stopPropagation();
      if (!blocked) choose(i);
    }
  },
  true,
);
stage.addEventListener("pointerdown", (e) => {
  if (!enabled() || !e.isPrimary || e.button !== 0) return;
  clearTimeout(unblock);
  blocked = false;
  drag = {
    x: e.clientX,
    y: e.clientY,
    id: e.pointerId,
    time: performance.now(),
  };
});
stage.addEventListener("pointermove", (e) => {
  if (drag?.id !== e.pointerId) return;
  const dx = e.clientX - drag.x;
  if (!blocked) {
    if (Math.abs(e.clientY - drag.y) > Math.abs(dx) + 6) {
      drag = null;
      return;
    }
    if (Math.abs(dx) < 9) return;
    blocked = true;
    stage.setPointerCapture(e.pointerId);
    track.classList.add("dragging");
  }
  const limit = step;
  offset =
    Math.sign(dx) *
    (Math.min(Math.abs(dx), limit) +
      Math.min(18, Math.max(0, Math.abs(dx) - limit) * 0.12));
  if (!frame) frame = requestAnimationFrame(layout);
});
function release(e) {
  if (drag?.id !== e.pointerId) return;
  if (frame) cancelAnimationFrame(frame);
  frame = 0;
  const flick = performance.now() - drag.time < 210 && Math.abs(offset) > 18;
  drag = null;
  track.classList.remove("dragging");
  if (blocked) {
    choose(
      index -
        (e.type === "pointerup" && (flick || Math.abs(offset) > 35)
          ? Math.sign(offset)
          : 0),
    );
    unblock = setTimeout(() => (blocked = false), 150);
  }
}
window.addEventListener("pointerup", release);
window.addEventListener("pointercancel", release);
document.addEventListener("keydown", (e) => {
  if (
    !["ArrowLeft", "ArrowRight"].includes(e.key) ||
    !enabled() ||
    stage.closest("[hidden]") ||
    stage.getBoundingClientRect().bottom < 0 ||
    (e.target !== document.body && !e.target.closest(".showcase")) ||
    document.querySelector("dialog[open]") ||
    e.target.closest("input,textarea,select") ||
    e.altKey ||
    e.ctrlKey ||
    e.metaKey
  )
    return;
  if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
    e.preventDefault();
    choose(index + (e.key === "ArrowLeft" ? -1 : 1), stage.contains(e.target));
  }
});
