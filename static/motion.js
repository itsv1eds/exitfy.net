const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const mobile = matchMedia(
  "(max-width: 760px), (pointer: coarse) and (max-height: 600px)",
);
const dialog = document.querySelector("dialog");
const root = document.documentElement;
const viewport = window.visualViewport;
let anchor,
  animation,
  dragging,
  scrollPosition,
  dismissing = false;

function fitSheet() {
  if (!anchor || !dialog.open) return;
  dialog.scrollTop = 0;
  const normalZoom = viewport && Math.abs(viewport.scale - 1) < 0.01;
  const height = normalZoom ? viewport.height : window.innerHeight;
  if (height <= 0) return;
  dialog.style.setProperty("--sheet-height", height + "px");
  const bottom = height + (normalZoom ? viewport.offsetTop : 0);
  dialog.style.setProperty(
    "--sheet-gap",
    Math.max(0, innerHeight - bottom) + "px",
  );
}

function lockSheet() {
  scrollPosition = { top: scrollY, left: scrollX, behavior: "instant" };
  root.classList.add("sheet-open");
  fitSheet();
  window.addEventListener("resize", fitSheet);
  window.addEventListener("orientationchange", fitSheet);
  viewport?.addEventListener("resize", fitSheet);
  viewport?.addEventListener("scroll", fitSheet);
}

function unlockSheet() {
  if (!scrollPosition) return;
  window.removeEventListener("resize", fitSheet);
  window.removeEventListener("orientationchange", fitSheet);
  viewport?.removeEventListener("resize", fitSheet);
  viewport?.removeEventListener("scroll", fitSheet);
  dialog.style.removeProperty("--sheet-height");
  dialog.style.removeProperty("--sheet-gap");
  root.classList.remove("sheet-open");
  if (scrollY !== scrollPosition.top || scrollX !== scrollPosition.left)
    window.scrollTo(scrollPosition);
  scrollPosition = null;
}

function play(element, frames, duration, easing = "cubic-bezier(.2,.8,.2,1)") {
  if (!element?.animate || reduced.matches) return;
  return element.animate(frames, { duration, easing });
}

function collapsed() {
  if (!anchor || anchor === dialog)
    return { transform: "translateY(25px) scale(.96)", opacity: 0 };
  const box = anchor.getBoundingClientRect();
  const bounds = dialog.getBoundingClientRect();
  if (!box?.width || box.bottom < 0 || box.top > innerHeight)
    return { transform: "translateY(25px) scale(.96)", opacity: 0 };
  const ratio = Math.max(0.2, Math.min(0.86, box.width / bounds.width));
  const x = box.left + box.width / 2 - bounds.left - bounds.width / 2;
  const y = box.top + box.height / 2 - bounds.top - bounds.height / 2;
  return {
    transform: "translate(" + x + "px," + y + "px) scale(" + ratio + ")",
    opacity: 0.1,
  };
}
export function reveal(source) {
  anchor = source?.querySelector?.(".cover") || source || dialog;
  lockSheet();
  const start = collapsed();
  animation = play(
    dialog,
    [start, { transform: "none", opacity: 1 }],
    305,
    "cubic-bezier(.21,.85,.25,1.04)",
  );
  play(
    dialog.querySelector(".info-body"),
    [
      { opacity: 0, transform: "translateY(12px)" },
      { opacity: 1, transform: "none" },
    ],
    320,
  );
}
export function dismiss() {
  if (!dialog.open || dismissing) return;
  if (!anchor || reduced.matches || !dialog.animate) {
    dialog.close();
    return;
  }
  dismissing = true;
  const from = getComputedStyle(dialog).transform;
  animation?.cancel();
  dialog.style.transform = "";
  dialog.classList.add("leaving");
  animation = play(
    dialog,
    [{ transform: from, opacity: 1 }, collapsed()],
    185,
    "cubic-bezier(.5,0,.4,1)",
  );
  animation.onfinish = () => dialog.close();
}
dialog.addEventListener("cancel", (e) => {
  if (anchor) {
    e.preventDefault();
    dismiss();
  }
});
dialog.addEventListener("close", () => {
  unlockSheet();
  animation?.cancel();
  dialog.style.transform = "";
  dialog.classList.remove("leaving");
  dismissing = false;
  anchor = animation = dragging = null;
});
dialog.addEventListener("pointerdown", (e) => {
  const canDismiss = mobile.matches && !!e.target.closest(".info-art");
  const canFlip =
    dialog.classList.contains("feed-sheet") &&
    !!e.target.closest(".info-art");
  if (
    (!canDismiss && !canFlip) ||
    !anchor ||
    dismissing ||
    !e.isPrimary ||
    e.button !== 0 ||
    e.target.closest("button,a")
  )
    return;
  animation?.cancel();
  dragging = {
    id: e.pointerId,
    x: e.clientX,
    y: e.clientY,
    start: performance.now(),
    distance: 0,
    dx: 0,
    axis: "",
    canDismiss,
    canFlip,
  };
  dialog.setPointerCapture(e.pointerId);
});
dialog.addEventListener("pointermove", (e) => {
  if (dragging?.id !== e.pointerId) return;
  const dx = e.clientX - dragging.x;
  const dy = e.clientY - dragging.y;
  if (!dragging.axis) {
    if (Math.hypot(dx, dy) < 8) return;
    if (dragging.canFlip && Math.abs(dx) > Math.abs(dy) * 1.15) {
      dragging.axis = "x";
    } else if (dragging.canDismiss && dy > 0) {
      dragging.axis = "y";
    } else {
      dragging = null;
      return;
    }
  }
  if (dragging.axis === "x") {
    dragging.dx = dx;
    if (!reduced.matches) {
      const shift = Math.max(-90, Math.min(90, dx * 0.42));
      const art = dialog.querySelector(".info-art");
      if (art) art.style.transform = "translateX(" + shift + "px)";
    }
    return;
  }
  const distance = (dragging.distance = Math.max(0, dy));
  if (!reduced.matches)
    dialog.style.transform = "translateY(" + distance * 0.84 + "px)";
});
function release(e) {
  if (dragging?.id !== e.pointerId) return;
  const { distance, dx, axis, start } = dragging;
  dragging = null;
  if (axis === "x") {
    const art = dialog.querySelector(".info-art");
    const from = art?.style.transform || "";
    if (art) art.style.transform = "";
    const fast = Math.abs(dx) > 24 && performance.now() - start < 220;
    if (e.type === "pointerup" && (Math.abs(dx) > 52 || fast)) {
      dialog.dispatchEvent(
        new CustomEvent("sheetflip", { detail: { dir: dx < 0 ? 1 : -1 } }),
      );
      return;
    }
    if (art && from && !reduced.matches)
      play(art, [{ transform: from }, { transform: "none" }], 180);
    return;
  }
  if (
    e.type === "pointerup" &&
    (distance > 90 || (distance > 38 && performance.now() - start < 210))
  ) {
    dismiss();
    return;
  }
  const from = dialog.style.transform;
  dialog.style.transform = "";
  if (from && !reduced.matches)
    animation = play(dialog, [{ transform: from }, { transform: "none" }], 220);
}
export function flipMotion(dir) {
  if (!dir || reduced.matches) return;
  const offset = Math.sign(dir) * 28;
  for (const el of dialog.querySelectorAll(".info-art, .info-body")) {
    play(
      el,
      [
        { transform: "translateX(" + offset + "px)", opacity: 0.35 },
        { transform: "none", opacity: 1 },
      ],
      200,
    );
  }
}
for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
  dialog.addEventListener(type, release);

export function changeCaption(direction) {
  if (!direction) return;
  for (const node of document.querySelectorAll(".choice .byline,.choice p"))
    play(
      node,
      [
        {
          transform: "translateX(" + Math.sign(direction) * 9 + "px)",
          opacity: 0.24,
        },
        { transform: "none", opacity: 1 },
      ],
      215,
    );
}

const logo = document.querySelector(".mascot");
logo.addEventListener("click", () => {
  if (reduced.matches || !logo.animate || logo.querySelector(".spark")) return;
  for (let i = 0; i < 20; i++) {
    const spark = document.createElement("i");
    spark.className = "spark";
    spark.setAttribute("aria-hidden", "true");
    const a = (2 * Math.PI * i) / 20;
    const dx = Math.cos(a) * (88 + ((i * 19) % 45));
    const dy = Math.sin(a) * (44 + ((i * 13) % 24));
    logo.append(spark);
    const at = (d, s) =>
      "translate(" +
      dx * d +
      "px," +
      dy * d +
      "px) rotate(" +
      d * 70 +
      "deg) scale(" +
      s +
      ")";
    const flight = play(
      spark,
      [
        { transform: at(0.42, 0), opacity: 0 },
        { transform: at(0.74, i % 3 ? 0.7 : 1.2), opacity: 0.95, offset: 0.36 },
        { transform: at(1, 0), opacity: 0 },
      ],
      610 + ((i * 63) % 380),
      "ease-out",
    );
    flight.onfinish = () => spark.remove();
  }
});
