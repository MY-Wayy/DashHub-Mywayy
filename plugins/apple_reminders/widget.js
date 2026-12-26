const {
  html,
  hooks,
  live: state = window.DashHub.state,
  editing,
  registerWidget,
  run,
  guess,
  Key,
  Icon,
  Empty,
  openSheet,
  t,
  locale,
} = window.DashHub;

const formats = new Map();

function fmt(kind, options, day, time = "00:00") {
  const key = `${locale()} ${kind}`;
  if (!formats.has(key)) formats.set(key, new Intl.DateTimeFormat(locale(), options));
  return formats.get(key).format(new Date(`${day}T${time}`));
}

const clock = (time) => fmt("time", { hour: "2-digit", minute: "2-digit" }, "2000-01-01", time);
const dated = (day) => fmt("date", { day: "numeric", month: "short" }, day);
const away = (day, from) => Math.round((new Date(`${day}T12:00`) - new Date(`${from}T12:00`)) / 864e5);

function whenText(item, today) {
  if (!item.day || !today) return "";
  const n = away(item.day, today);
  const tm = item.time ? clock(item.time) : "";
  const day =
    n === 0
      ? tm
        ? ""
        : t("apple_reminders.today")
      : n === 1
        ? t("apple_reminders.tomorrow")
        : n === -1
          ? t("apple_reminders.yesterday")
          : dated(item.day);
  return [day, n < -1 ? "" : tm].filter(Boolean).join(" ");
}

function prioMarks(p) {
  return p === 1 ? "!!!" : p === 2 ? "!!" : p === 3 ? "!" : "";
}

function toggleItem(w, root, item) {
  if (editing.value) return;
  const idx = (root.items ?? []).findIndex((x) => x.id === item.id);
  const sent = run(w, item.done ? "apple_reminders.uncomplete" : "apple_reminders.complete", { id: item.id });
  if (idx >= 0) guess(["apple_reminders", "items", idx, "done"], !item.done, sent);
}

function isDueNow(item, today, leadMinutes = 10) {
  if (!item || item.done || !item.day || !item.time) return false;
  const at = new Date(`${item.day}T${item.time}:00`).getTime();
  if (Number.isNaN(at)) return false;
  const diff = at - Date.now();
  return (diff <= leadMinutes * 60_000 && diff >= -15 * 60_000) || (item.day === today && item.late === true);
}

function groupedSections(root, listFilter, showEmpty, focusDue = false, leadMinutes = 10) {
  const lists = root.lists ?? [];
  const items = root.items ?? [];
  const byList = new Map();
  for (const it of items) {
    if (listFilter !== "all" && it.list_id !== listFilter) continue;
    if (focusDue && !it.done && !isDueNow(it, root.day, leadMinutes)) continue;
    if (!byList.has(it.list_id)) byList.set(it.list_id, []);
    byList.get(it.list_id).push(it);
  }
  const sections = [];
  const seen = new Set();
  for (const l of lists) {
    if (listFilter !== "all" && l.id !== listFilter) continue;
    seen.add(l.id);
    const rows = byList.get(l.id) ?? [];
    if (!rows.length && (!showEmpty || focusDue || listFilter !== "all")) continue;
    sections.push({ id: l.id, name: l.name, color: l.color || "", count: focusDue ? rows.filter((r) => !r.done).length : l.count, items: rows });
  }
  for (const [lid, rows] of byList.entries()) {
    if (seen.has(lid)) continue;
    const first = rows[0];
    sections.push({
      id: lid,
      name: first?.list || t("apple_reminders.name"),
      color: first?.color || "",
      count: rows.filter((r) => !r.done).length,
      items: rows,
    });
  }
  return sections;
}

function Row({ w, root, item, showDue }) {
  const side = item.done ? t("apple_reminders.undo") : showDue ? whenText(item, root.day) : "";
  const marks = prioMarks(item.priority);
  const dotStyle = item.color ? { "--ar-color": item.color } : undefined;
  const label = t(item.done ? "apple_reminders.undo_item" : "apple_reminders.complete_item", {
    task: [item.text, item.list, side].filter(Boolean).join(", "),
  });
  return html`
    <li key=${item.id}>
      <${Key}
        class=${`ar-item${item.done ? " ar-done" : ""}${item.late && !item.done ? " ar-late" : ""}`}
        style=${dotStyle}
        label=${label}
        onPress=${() => toggleItem(w, root, item)}
      >
        <span class="ar-tick">${item.done && html`<${Icon} name="check" size=${15} />`}</span>
        <span class="ar-text">
          ${marks && html`<em class=${`ar-prio ar-p${item.priority}`}>${marks}</em>`}
          ${item.text}
        </span>
        ${side && html`<span class="ar-when">${side}</span>`}
      <//>
    </li>
  `;
}

function Board({ w, root, bare = false }) {
  const locked = w.list && w.list !== "all" ? w.list : null;
  const [picked, setPicked] = hooks.useState("all");
  const [busy, setBusy] = hooks.useState(false);

  const lists = root.lists ?? [];
  const focusDue = Boolean(w.focusDue);
  const leadMinutes = Number(w.leadMinutes) > 0 ? Number(w.leadMinutes) : 10;
  const activeFilter = locked || (picked !== "all" && lists.some((l) => l.id === picked) ? picked : "all");
  const visiblePills = focusDue ? [] : lists.filter((l) => w.show_empty || l.count > 0 || l.id === activeFilter);
  const sections = groupedSections(root, activeFilter, Boolean(w.show_empty), focusDue, leadMinutes);
  const showGroupHeadings = activeFilter === "all";
  const showDue = w.show_due !== false;

  const activeList = activeFilter !== "all" ? lists.find((l) => l.id === activeFilter) : null;
  const heading = activeList ? activeList.name : t("apple_reminders.name");
  const totalCount = focusDue
    ? sections.reduce((sum, s) => sum + s.count, 0)
    : activeList ? activeList.count : root.total ?? 0;

  const onRefresh = async (e) => {
    e?.stopPropagation?.();
    if (editing.value || busy) return;
    setBusy(true);
    try {
      await run(w, "apple_reminders.refresh", {});
    } finally {
      setBusy(false);
    }
  };

  const openFull = () => !editing.value && openSheet(RemindersSheet, { w });

  return html`
    <div class="ar">
      ${!bare && html`
        <div class="ar-head">
          <button type="button" class="ar-title-btn" onClick=${openFull} aria-label=${t("apple_reminders.open_sheet")}>
            ${activeList?.color
              ? html`<span class="ar-dot" style=${{ background: activeList.color }}></span>`
              : html`<${Icon} name="list" size=${18} />`}
            <span class="ar-name">${heading}</span>
            ${totalCount > 0 && html`<b class="ar-total">${totalCount}</b>`}
          </button>
          <${Key}
            class=${`ar-act${busy ? " ar-spin" : ""}`}
            label=${t("apple_reminders.refresh")}
            onPress=${onRefresh}
          >
            <${Icon} name="refresh" size=${18} />
          <//>
        </div>
      `}
      ${!locked && visiblePills.length > 1 && html`
        <div class="ar-pills" data-noswipe role="tablist" aria-label=${t("apple_reminders.list")}>
          <button
            type="button"
            role="tab"
            aria-selected=${activeFilter === "all"}
            class=${`ar-pill${activeFilter === "all" ? " on" : ""}`}
            onClick=${() => setPicked("all")}
          >
            <span>${t("apple_reminders.all_lists")}</span>
            <em>${root.total ?? 0}</em>
          </button>
          ${visiblePills.map((l) => html`
            <button
              key=${l.id}
              type="button"
              role="tab"
              aria-selected=${activeFilter === l.id}
              class=${`ar-pill${activeFilter === l.id ? " on" : ""}`}
              onClick=${() => setPicked(l.id)}
            >
              ${l.color && html`<i class="ar-dot" style=${{ background: l.color }}></i>`}
              <span>${l.name}</span>
              <em>${l.count}</em>
            </button>
          `)}
        </div>
      `}
      ${sections.some((s) => s.items.length > 0) || (w.show_empty && sections.length > 0)
        ? html`
            <ul class="ar-list" data-noswipe>
              ${sections.map((sec) => html`
                ${showGroupHeadings && html`
                  <li key=${`#g:${sec.id}`} class="ar-group">
                    <span class="ar-dot" style=${sec.color ? { background: sec.color } : undefined}></span>
                    <span class="ar-group-name">${sec.name}</span>
                    <b class="ar-group-count">${sec.count}</b>
                  </li>
                `}
                ${sec.items.length
                  ? sec.items.map((item) => html`<${Row} key=${item.id} w=${w} root=${root} item=${item} showDue=${showDue} />`)
                  : html`<li key=${`#e:${sec.id}`} class="ar-empty-sec">${t("apple_reminders.no_items")}</li>`}
              `)}
            </ul>
          `
        : html`
            <div class="ar-nothing">
              <${Empty} icon="check" title=${t("apple_reminders.all_done")} hint=${activeList ? activeList.name : ""} />
            </div>
          `}
    </div>
  `;
}

function RemindersSheet({ w }) {
  const root = state.value.apple_reminders;
  const locked = w?.list && w.list !== "all" ? w.list : null;
  const activeList = locked ? (root?.lists ?? []).find((l) => l.id === locked) : null;
  return html`
    <div class="sheet-body ar-sheet">
      <h2 class="sheet-title">${activeList ? activeList.name : t("apple_reminders.name")}</h2>
      ${root?.connected && html`<div class="ar-inside"><${Board} w=${w} root=${root} bare /></div>`}
    </div>
  `;
}

function Tasks({ w = {} }) {
  const root = state.value.apple_reminders;
  const lang = locale();
  return hooks.useMemo(() => {
    if (!root) {
      return html`<${Empty} icon="list" title=${t("apple_reminders.loading")} />`;
    }
    if (!root.connected) {
      const denied = root.status === "denied" || root.status === "restricted" || root.status === "write_only";
      return html`
        <${Empty}
          icon="alert"
          title=${t(denied ? "apple_reminders.permission_denied" : "apple_reminders.not_connected")}
          hint=${denied ? t("apple_reminders.permission_hint") : root.problem || ""}
        />
      `;
    }
    if (w.focusDue || ((w.w ?? 6) > 2 && (w.h ?? 5) > 2)) {
      return html`<${Board} w=${w} root=${root} />`;
    }
    const locked = w.list && w.list !== "all" ? w.list : null;
    const activeList = locked ? (root.lists ?? []).find((l) => l.id === locked) : null;
    const n = activeList ? activeList.count : root.total ?? 0;
    const name = activeList ? activeList.name : t("apple_reminders.name");
    const late = (root.items ?? []).some((i) => !i.done && i.late && (!locked || i.list_id === locked));
    return html`
      <${Key}
        class=${`ar-count${late ? " ar-late" : ""}`}
        label=${t("apple_reminders.open_sheet")}
        onPress=${() => !editing.value && openSheet(RemindersSheet, { w })}
      >
        ${n ? html`<b>${n}</b>` : html`<${Icon} name="check" size=${30} />`}
        <span class="ar-label" data-fit="0.7">${name}</span>
      <//>
    `;
  }, [root, w, lang]);
}

registerWidget("apple_reminders.tasks", Tasks);
