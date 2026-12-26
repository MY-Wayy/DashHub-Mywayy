const { html, hooks, live: state = window.DashHub.state, registerWidget, Icon, t, Empty } = window.DashHub;

const ARC = "M13.6 71 A42 42 0 1 1 86.4 71";
const GAP = 8;
// Ideal cell size of each look and how much it is preferred when several fit.
const KINDS = [["ring", 96, 104, 1], ["row", 220, 60, 0.95], ["chip", 64, 56, 0.7]];

const PART_SPECS = [
  ["left", "battery.left", "L"],
  ["right", "battery.right", "R"],
  ["case", "battery.case", "C"],
];

function plan(width, height, count) {
  let best = { score: 0, kind: "chip", cols: 1 };
  for (let cols = 1; cols <= count; cols++) {
    const rows = Math.ceil(count / cols);
    const cw = (width - GAP * (cols - 1)) / cols;
    const ch = (height - GAP * (rows - 1)) / rows;
    for (const [kind, w, h, weight] of KINDS) {
      const score = Math.min(cw / w, ch / h, 1) * weight;
      if (score > best.score) best = { score, kind, cols };
    }
  }
  return best;
}

function layout(width, height, list) {
  for (let shown = list.length; shown > 1; shown--) {
    const best = plan(width, height, shown);
    if (best.score >= 0.4) return { ...best, shown };
  }
  return { ...plan(width, height, 1), shown: 1 };
}

// A callback ref, because the element is missing while there is no device to list.
function useSize() {
  const [el, setEl] = hooks.useState(null);
  const [size, setSize] = hooks.useState(null);
  hooks.useLayoutEffect(() => {
    if (!el) return;
    const watch = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize((old) => (old && old.width === width && old.height === height ? old : { width, height }));
    });
    watch.observe(el);
    return () => watch.disconnect();
  }, [el]);
  return [setEl, size];
}

function PartGlyph({ part }) {
  if (part === "case") {
    return html`
      <svg class="bt-glyph" viewBox="0 0 24 24" aria-hidden="true">
        <rect x="4" y="5" width="16" height="14" rx="4.5" fill="none" stroke="currentColor" stroke-width="1.8" />
        <line x1="4.5" y1="10.5" x2="19.5" y2="10.5" stroke="currentColor" stroke-width="1.5" />
        <circle cx="12" cy="14" r="1.1" fill="currentColor" />
      </svg>`;
  }
  const flip = part === "right" ? "scale(-1, 1) translate(-24, 0)" : undefined;
  return html`
    <svg class="bt-glyph" viewBox="0 0 24 24" aria-hidden="true">
      <g transform=${flip}>
        <path d="M10.5 4.5a4.5 4.5 0 0 1 4.5 4.5v1.6a3 3 0 0 1-2.5 2.95V19.5a1.5 1.5 0 0 1-3 0v-6.7A4.5 4.5 0 0 1 10.5 4.5Z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" />
        <circle cx="9.2" cy="8.5" r="1" fill="currentColor" />
      </g>
    </svg>`;
}

function hasParts(d) {
  return Boolean(d?.parts && typeof d.parts === "object" && PART_SPECS.some(([k]) => typeof d.parts[k] === "number"));
}

function lowestPart(d) {
  if (!hasParts(d)) return d.level;
  const vals = PART_SPECS.map(([k]) => d.parts[k]).filter((v) => typeof v === "number");
  return vals.length ? Math.min(...vals) : d.level;
}

function PartsDevice({ d, low }) {
  const parts = d.parts ?? {};
  const anyLow = PART_SPECS.some(([k]) => typeof parts[k] === "number" && parts[k] <= low && !d.offline);
  return html`
    <li class=${`bt-item bt-multi${anyLow ? " low" : ""}${d.offline ? " off" : ""}`} title=${d.name}>
      <span class="bt-icon"><${Icon} name=${d.icon} size=${18} /></span>
      <span class="bt-name">${d.name}</span>
      <div class="bt-parts">
        ${PART_SPECS.map(([key, labelKey, code]) => {
          const val = typeof parts[key] === "number" ? parts[key] : null;
          const warn = val !== null && val <= low && !d.offline;
          return html`
            <div key=${key} class=${`bt-part${warn ? " low" : ""}${val === null ? " na" : ""}`}>
              <div class="bt-part-dial">
                <svg class="bt-part-arc" viewBox="0 0 100 78" aria-hidden="true">
                  <path d=${ARC} pathLength="100" />
                  ${val !== null && val > 0 && html`<path class="bt-part-fill" d=${ARC} pathLength="100" stroke-dasharray=${`${val} 100`} />`}
                </svg>
                <span class="bt-part-glyph"><${PartGlyph} part=${key} /></span>
              </div>
              <span class="bt-part-val">${val !== null ? t("battery.level", { level: val }) : "—"}</span>
              <span class="bt-part-lbl" data-short=${code}>${t(labelKey)}</span>
            </div>`;
        })}
      </div>
    </li>`;
}

function Device({ d, low }) {
  if (hasParts(d)) return html`<${PartsDevice} d=${d} low=${low} />`;
  const warn = d.level <= low && !d.charging && !d.offline;
  return html`
    <li class=${`bt-item${warn ? " low" : ""}${d.offline ? " off" : ""}`} title=${d.name}>
      <span class="bt-icon"><${Icon} name=${d.icon} size=${20} /></span>
      <span class="bt-name">${d.name}</span>
      <span class="bt-level" data-fit>
        ${d.charging && html`<span class="bt-bolt"><${Icon} name="bolt" size=${14} /></span>`}
        ${d.offline && html`<span class="bt-off">${t("battery.disconnected")}</span>`}${t("battery.level", { level: d.level })}
      </span>
      <span class="bt-track"><span class="bt-fill" style=${{ width: `${d.level}%` }} /></span>
      <svg class="bt-arc" viewBox="0 0 100 78" aria-hidden="true">
        <path d=${ARC} pathLength="100" />
        ${d.level > 0 && html`<path class="bt-arc-fill" d=${ARC} pathLength="100" stroke-dasharray=${`${d.level} 100`} />`}
      </svg>
    </li>`;
}

function Batteries({ w = {} } = {}) {
  const b = state.value.battery ?? {};
  const low = Number(w.low) > 0 ? Number(w.low) : 20;
  const raw = b.list ?? [];
  const list = w.onlyLow
    ? raw.filter((d) => d && !d.offline && !d.charging && lowestPart(d) < low)
    : raw;
  const [ref, size] = useSize();
  if (!list.length) {
    return html`<${Empty} icon="battery" title=${t("battery.no_wireless_devices")} hint=${t("battery.connected_mice_headsets_and_controllers_show")} />`;
  }
  const fit = size ? layout(size.width, size.height, list) : { kind: "row", cols: 1, shown: list.length };
  const shown = fit.shown < list.length
    ? [...list].sort((a, c) => Number(!!a.offline) - Number(!!c.offline) || lowestPart(a) - lowestPart(c)).slice(0, fit.shown)
    : list;
  return html`
    <div class="bt-box" ref=${ref}>
      <ul class=${`bt bt-${fit.kind}`} style=${{ "--cols": fit.cols, "--rows": Math.ceil(shown.length / fit.cols) }}>
        ${shown.map((d) => html`<${Device} key=${d.name} d=${d} low=${low} />`)}
      </ul>
      ${fit.shown < list.length && html`<span class="bt-more">+${list.length - fit.shown}</span>`}
    </div>`;
}

registerWidget("battery.list", Batteries);
