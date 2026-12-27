/** Accessible native controls shared by the two cards; no framework required. */
export function labelControl(label, control, id) {
  control.id = id;
  label.htmlFor = id;
}
export function pressed(button, active) {
  button.setAttribute("aria-pressed", String(active));
}
/** HA delivers immutable states, and some dashboards clone unchanged snapshots. */
export function sameCardState(previous, next) {
  if (previous === next) return true;
  return Boolean(previous && next && previous.state === next.state
    && previous.last_updated === next.last_updated
    && JSON.stringify(previous.attributes) === JSON.stringify(next.attributes));
}

export function cardStatus(control, text, error = false) {
  const status = document.createElement("small");
  status.id = `${control.id}-status`;
  status.className = error ? "field-status field-error" : "field-status";
  status.setAttribute("role", "status");
  status.textContent = text;
  control.setAttribute("aria-describedby", status.id);
  return status;
}
export const cardControlsCss = `
  :host { display: block; min-width: 0; }
  .content { overflow-wrap: anywhere; }
  .field-status { color: var(--secondary-text-color); max-width: 22ch; }
  .field-error { color: var(--error-color, #a32222); }
  .toggle-btn.active {
    color: var(--primary-text-color, CanvasText);
    background: var(--secondary-background-color, Canvas);
    font-weight: 700;
    box-shadow: inset 0 -3px currentColor;
  }
  :is(button,input,select,summary,svg):focus-visible {
    outline: 2px solid var(--primary-text-color, CanvasText);
    outline-offset: -2px;
  }
  :is(button,input,select) { min-height: 40px; }
  summary { min-height: 44px; align-content: center; cursor: pointer; }
`;
const SVGNS = "http://www.w3.org/2000/svg";

/** Create an SVG element with attributes (skips undefined/null) + children. */
export function svg(tag, attrs, children) {
  const el = document.createElementNS(SVGNS, tag);
  if (attrs) {
    for (const k in attrs) {
      const v = attrs[k];
      if (v !== undefined && v !== null) el.setAttribute(k, v);
    }
  }
  if (children) for (const c of children) el.appendChild(c);
  return el;
}

export const AXIS_COLOR = "var(--secondary-text-color, #595959)";
export const GRID_COLOR = "var(--divider-color, #e0e0e0)";

export function axisLabel(parent, x, y, text, anchor = "middle", weight) {
  const label = svg("text", {
    x, y, fill: AXIS_COLOR, "font-size": "12", "text-anchor": anchor, "font-weight": weight,
  });
  label.textContent = text;
  parent.appendChild(label);
}

export function plotAxes(m, width, height, ticks, Y, format) {
  const group = svg("g");
  const bottom = m.top + height;
  const right = m.left + width;
  group.appendChild(svg("line", { x1: m.left, y1: m.top, x2: m.left, y2: bottom, stroke: AXIS_COLOR }));
  group.appendChild(svg("line", { x1: m.left, y1: bottom, x2: right, y2: bottom, stroke: AXIS_COLOR }));
  for (const tick of ticks) {
    const y = Y(tick);
    group.appendChild(svg("line", { x1: m.left, y1: y, x2: right, y2: y, stroke: GRID_COLOR }));
    axisLabel(group, m.left - 6, y + 3, format(tick), "end");
  }
  return group;
}

export function describeChart(chart, text) {
  chart.setAttribute("role", "img");
  chart.setAttribute("aria-label", text);
}

export function plotWidth(card, fallback) {
  // Both card bodies use 16px of padding on each side.
  const bodyWidth = card.shadowRoot.querySelector(".content")?.clientWidth;
  return Math.max(100, (bodyWidth || card.clientWidth || fallback + 32) - 32);
}
export function observePlotWidth(card, render) {
  if (!globalThis.ResizeObserver || card._plotObserver) return;
  let previous = card.clientWidth;
  card._plotObserver = new ResizeObserver(() => {
    const width = card.clientWidth;
    if (width <= 0 || width === previous) return;
    previous = width;
    render();
  });
  card._plotObserver.observe(card);
}
export function stopPlotWidth(card) {
  card._plotObserver?.disconnect();
  card._plotObserver = null;
}

export function inspectChart(chart, overlay, count, point, show, clear) {
  chart.setAttribute("tabindex", "0");
  let index = 0;
  let pinned = false;
  const pick = (event) => {
    const next = point(event);
    if (Number.isInteger(next)) index = next;
  };
  overlay.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "touch") pick(event);
  });
  overlay.addEventListener("pointerdown", (event) => {
    pinned = true;
    pick(event);
  });
  overlay.addEventListener("pointerleave", () => { if (!pinned) clear(); });
  overlay.addEventListener("pointercancel", () => { pinned = false; clear(); });
  chart.addEventListener("blur", () => { pinned = false; clear(); });
  chart.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      pinned = false;
      clear();
      return;
    }
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    pinned = true;
    index = Math.max(0, Math.min(count - 1, index + step));
    show(index);
  });
}

export function dataTable(title, headings, rows) {
  const details = document.createElement("details");
  details.id = "chart-data";
  const summary = document.createElement("summary");
  summary.textContent = title;
  details.appendChild(summary);
  const table = document.createElement("table");
  table.style.width = "100%";
  const caption = document.createElement("caption");
  caption.textContent = title;
  table.appendChild(caption);
  const head = document.createElement("tr");
  for (const heading of headings) {
    const th = document.createElement("th"); th.scope = "col"; th.textContent = heading;
    head.appendChild(th);
  }
  table.appendChild(head);
  const body = document.createElement("tbody");
  table.appendChild(body);
  const scroll = document.createElement("div");
  scroll.className = "table-scroll";
  scroll.style.overflowX = "auto";
  scroll.appendChild(table);
  details.appendChild(scroll);
  let populated = false;
  const populate = () => {
    if (!details.open || populated) return;
    populated = true;
    for (const values of rows()) {
      const row = document.createElement("tr");
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = String(value);
        row.appendChild(cell);
      }
      body.appendChild(row);
    }
  };
  details.addEventListener("toggle", populate);
  details.populateRows = populate;
  return details;
}

/** Keep keyboard position, expanded tables and their scrolling through a render. */
export function preserveUiState(root, render) {
  const controls = "button,input,select,summary,svg[tabindex]";
  const active = root.activeElement;
  const position = active ? Array.from(root.querySelectorAll(controls)).indexOf(active) : -1;
  const tables = Array.from(root.querySelectorAll("details"), (node) => {
    const scroll = node.querySelector(".table-scroll");
    return { id: node.id, open: node.open, x: scroll?.scrollLeft, y: scroll?.scrollTop };
  });
  const selection = active && typeof active.selectionStart === "number"
    ? [active.selectionStart, active.selectionEnd] : null;
  const result = render();
  root.querySelectorAll("details").forEach((node, index) => {
    const state = node.id ? tables.find((table) => table.id === node.id) : tables[index];
    if (!state?.open) return;
    node.open = true;
    node.populateRows?.();
    const scroll = node.querySelector(".table-scroll");
    if (scroll) {
      scroll.scrollLeft = state.x ?? 0;
      scroll.scrollTop = state.y ?? 0;
    }
  });
  if (position >= 0) {
    const target = active.id ? root.getElementById?.(active.id) : root.querySelectorAll(controls)[position];
    if (target?.tagName === active.tagName && typeof target.focus === "function") {
      target.focus({ preventScroll: true });
      if (selection && typeof target.setSelectionRange === "function") target.setSelectionRange(...selection);
    }
  }
  return result;
}
