const CHEV_SVG =
  '<svg class="md3-select-chev" aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>';
const CHECK_SVG =
  '<svg class="md3-check-ico" aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>';

let activePortal = null;

function closePortal() {
  if (!activePortal) return;
  const { el, trigger, onKey } = activePortal;
  activePortal = null;
  document.removeEventListener("keydown", onKey, true);
  if (trigger) trigger.setAttribute("aria-expanded", "false");
  el.classList.add("closing");
  setTimeout(() => el.remove(), 140);
}

function selectedLabel(sel) {
  const opt = sel.selectedOptions?.[0] || sel.options?.[sel.selectedIndex];
  return opt ? opt.textContent || "" : "";
}

export function syncSelect(sel) {
  if (!sel || !sel.nextElementSibling?.classList?.contains("md3-select-trigger"))
    return;
  const valEl = sel.nextElementSibling.querySelector(".md3-select-val");
  if (valEl) valEl.textContent = selectedLabel(sel);
}

function openSelectMenu(sel, trigger) {
  closePortal();
  const isMobile = window.matchMedia("(max-width: 720px)").matches;
  const opts = [...sel.options];
  const title =
    sel.getAttribute("aria-label") ||
    sel.closest("label")?.childNodes?.[0]?.textContent?.trim() ||
    "Выберите вариант";

  const portal = document.createElement("div");
  portal.className = isMobile
    ? "md3-menu-portal md3-sheet-scrim"
    : "md3-menu-portal md3-menu-scrim";

  const panel = document.createElement("div");
  panel.className = isMobile ? "md3-sheet" : "md3-menu";
  panel.setAttribute("role", "listbox");
  panel.setAttribute("aria-label", title);

  if (isMobile) {
    const handle = document.createElement("div");
    handle.className = "md3-handle";
    const head = document.createElement("div");
    head.className = "md3-sheet-title";
    head.textContent = title;
    panel.append(handle, head);
  }

  const list = document.createElement("div");
  list.className = "md3-options";
  let focusedIdx = Math.max(0, opts.findIndex((o) => o.value === sel.value));

  const buttons = opts.map((opt, idx) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "md3-option";
    b.setAttribute("role", "option");
    const isSel = opt.value === sel.value;
    b.setAttribute("aria-selected", String(isSel));
    b.disabled = opt.disabled;
    const span = document.createElement("span");
    span.className = "md3-opt-label";
    span.textContent = opt.textContent || opt.value;
    b.appendChild(span);
    if (isSel) {
      b.insertAdjacentHTML("beforeend", CHECK_SVG);
    }
    b.addEventListener("click", () => {
      if (opt.disabled) return;
      sel.value = opt.value;
      syncSelect(sel);
      sel.dispatchEvent(new Event("change", { bubbles: true }));
      closePortal();
      trigger.focus({ preventScroll: true });
    });
    b.addEventListener("mouseenter", () => {
      focusedIdx = idx;
    });
    list.appendChild(b);
    return b;
  });

  panel.appendChild(list);
  portal.appendChild(panel);
  document.body.appendChild(portal);
  trigger.setAttribute("aria-expanded", "true");

  if (!isMobile) {
    const rect = trigger.getBoundingClientRect();
    const minW = Math.max(180, rect.width);
    panel.style.minWidth = `${minW}px`;
    const menuH = Math.min(340, panel.offsetHeight || 220);
    const menuW = Math.max(minW, panel.offsetWidth || minW);
    let top = rect.bottom + 6;
    if (top + menuH > window.innerHeight - 12 && rect.top > menuH + 12) {
      top = rect.top - menuH - 6;
    }
    let left = rect.left;
    if (left + menuW > window.innerWidth - 12) {
      left = Math.max(12, window.innerWidth - menuW - 12);
    }
    panel.style.top = `${Math.max(12, top)}px`;
    panel.style.left = `${Math.max(12, left)}px`;
  }

  buttons[focusedIdx]?.focus({ preventScroll: true });

  portal.addEventListener("click", (ev) => {
    if (ev.target === portal) {
      closePortal();
      trigger.focus({ preventScroll: true });
    }
  });

  const onKey = (ev) => {
    if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      closePortal();
      trigger.focus({ preventScroll: true });
    } else if (ev.key === "ArrowDown") {
      ev.preventDefault();
      focusedIdx = (focusedIdx + 1) % buttons.length;
      buttons[focusedIdx]?.focus();
    } else if (ev.key === "ArrowUp") {
      ev.preventDefault();
      focusedIdx = (focusedIdx - 1 + buttons.length) % buttons.length;
      buttons[focusedIdx]?.focus();
    }
  };
  document.addEventListener("keydown", onKey, true);
  activePortal = { el: portal, trigger, onKey };
}

export function enhanceSelects(root = document) {
  if (!root || !root.querySelectorAll) return;
  root.querySelectorAll("select").forEach((sel) => {
    if (sel.dataset.md3Ready === "1") {
      syncSelect(sel);
      return;
    }
    sel.dataset.md3Ready = "1";
    sel.classList.add("md3-native-select");
    sel.tabIndex = -1;
    sel.setAttribute("aria-hidden", "true");

    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "md3-select-trigger";
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute(
      "aria-label",
      sel.getAttribute("aria-label") || "Выбор",
    );
    if (sel.disabled) trigger.disabled = true;

    const val = document.createElement("span");
    val.className = "md3-select-val";
    val.textContent = selectedLabel(sel);
    trigger.appendChild(val);
    trigger.insertAdjacentHTML("beforeend", CHEV_SVG);

    const toggle = (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (sel.disabled) return;
      if (activePortal && activePortal.trigger === trigger) {
        closePortal();
      } else {
        openSelectMenu(sel, trigger);
      }
    };
    trigger.addEventListener("click", toggle);

    const wrapLabel = sel.closest("label");
    if (wrapLabel && wrapLabel.dataset.md3Label !== "1") {
      wrapLabel.dataset.md3Label = "1";
      wrapLabel.addEventListener("click", (ev) => {
        if (ev.target.closest(".md3-select-trigger")) return;
        toggle(ev);
      });
    }

    sel.addEventListener("change", () => syncSelect(sel));
    sel.insertAdjacentElement("afterend", trigger);
  });
}

export function md3Confirm({
  title = "Подтвердите действие",
  message = "",
  confirmText = "Подтвердить",
  cancelText = "Отмена",
  tone = "primary",
} = {}) {
  return new Promise((resolve) => {
    const scrim = document.createElement("div");
    scrim.className = "md3-dialog-scrim";

    const dlg = document.createElement("div");
    dlg.className = "md3-dialog";
    dlg.setAttribute("role", "alertdialog");
    dlg.setAttribute("aria-modal", "true");

    const h = document.createElement("h3");
    h.className = "md3-dialog-title";
    h.textContent = title;
    dlg.appendChild(h);

    if (message) {
      const p = document.createElement("p");
      p.className = "md3-dialog-text";
      p.textContent = message;
      dlg.appendChild(p);
    }

    const actions = document.createElement("div");
    actions.className = "md3-dialog-actions";

    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "md3-btn-text";
    cancelBtn.textContent = cancelText;

    const okBtn = document.createElement("button");
    okBtn.type = "button";
    okBtn.className =
      tone === "danger" ? "md3-btn-filled md3-danger" : "md3-btn-filled";
    okBtn.textContent = confirmText;

    actions.append(cancelBtn, okBtn);
    dlg.appendChild(actions);
    scrim.appendChild(dlg);
    document.body.appendChild(scrim);
    okBtn.focus({ preventScroll: true });

    let done = false;
    const finish = (val) => {
      if (done) return;
      done = true;
      document.removeEventListener("keydown", onKey, true);
      scrim.classList.add("closing");
      setTimeout(() => scrim.remove(), 140);
      resolve(val);
    };
    const onKey = (ev) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopPropagation();
        finish(false);
      }
    };
    document.addEventListener("keydown", onKey, true);
    cancelBtn.addEventListener("click", () => finish(false));
    okBtn.addEventListener("click", () => finish(true));
    scrim.addEventListener("click", (ev) => {
      if (ev.target === scrim) finish(false);
    });
  });
}

export function md3Prompt({
  title = "Введите значение",
  message = "",
  placeholder = "",
  defaultValue = "",
  confirmText = "Готово",
  cancelText = "Отмена",
} = {}) {
  return new Promise((resolve) => {
    const scrim = document.createElement("div");
    scrim.className = "md3-dialog-scrim";

    const dlg = document.createElement("form");
    dlg.className = "md3-dialog";
    dlg.setAttribute("role", "dialog");
    dlg.setAttribute("aria-modal", "true");

    const h = document.createElement("h3");
    h.className = "md3-dialog-title";
    h.textContent = title;
    dlg.appendChild(h);

    if (message) {
      const p = document.createElement("p");
      p.className = "md3-dialog-text";
      p.textContent = message;
      dlg.appendChild(p);
    }

    const input = document.createElement("input");
    input.type = "text";
    input.className = "md3-dialog-input";
    input.placeholder = placeholder;
    input.value = defaultValue;
    dlg.appendChild(input);

    const actions = document.createElement("div");
    actions.className = "md3-dialog-actions";

    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "md3-btn-text";
    cancelBtn.textContent = cancelText;

    const okBtn = document.createElement("button");
    okBtn.type = "submit";
    okBtn.className = "md3-btn-filled";
    okBtn.textContent = confirmText;

    actions.append(cancelBtn, okBtn);
    dlg.appendChild(actions);
    scrim.appendChild(dlg);
    document.body.appendChild(scrim);
    input.focus({ preventScroll: true });
    input.select();

    let done = false;
    const finish = (val) => {
      if (done) return;
      done = true;
      document.removeEventListener("keydown", onKey, true);
      scrim.classList.add("closing");
      setTimeout(() => scrim.remove(), 140);
      resolve(val);
    };
    const onKey = (ev) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        ev.stopPropagation();
        finish(null);
      }
    };
    document.addEventListener("keydown", onKey, true);
    cancelBtn.addEventListener("click", () => finish(null));
    dlg.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const v = input.value.trim();
      finish(v || null);
    });
    scrim.addEventListener("click", (ev) => {
      if (ev.target === scrim) finish(null);
    });
  });
}
