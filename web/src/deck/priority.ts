import type { Widget } from "../core/store";

export type Box = { x: number; y: number; w: number; h: number };

export type PriorityTier = 0 | 1 | 2 | 3 | 4 | 5;
export type PriorityShape = "hero" | "card" | "compact";

export type PriorityTrigger = {
	key: string;
	sig: string;
	tier: PriorityTier;
	shape: PriorityShape;
	color: string;
	urgent?: boolean;
	widget: Widget;
	matchesExisting: (w: Widget) => boolean;
};

export type InjectedTile = {
	key: string;
	sig: string;
	color: string;
	docked: boolean;
	urgent?: boolean;
	hero?: boolean;
	box: Box;
	widget: Widget;
};

export type TileHighlight = {
	color: string;
	sig: string;
	urgent?: boolean;
	hero?: boolean;
	dismissKey?: string;
};

export type PriorityPlan = {
	boxes: Map<string, Box>;
	injected: InjectedTile[];
	highlights: Map<string, TileHighlight>;
	extraRows: number;
};

export type PriorityOptions = {
	lowBattery?: number;
	leadMinutes?: number;
	maxSlots?: number;
};

const P0_TYPES = new Set(["agents.questions"]);
const P3_TYPES = new Set([
	"agents.sessions",
	"apple_reminders.tasks",
	"todoist.tasks",
	"notes.list",
	"meetings.controls",
	"mixer",
]);
const P3_PREFIXES = ["discord.", "obs.", "streamlabs.", "meetings."];
const P4_TYPES = new Set([
	"agents.usage",
	"calendar.agenda",
	"calendar.next",
	"calendar.month",
	"battery.list",
	"reminders.list",
]);
const P4_PREFIXES = [
	"github.",
	"gitlab.",
	"weather.",
	"markets.",
	"rss.",
	"media.",
	"spotify.",
	"sonos.",
	"hwinfo.",
	"sensors.",
	"network.",
	"docker.",
	"proxmox.",
	"nas.",
	"habits.",
	"trello.",
	"linear.",
	"jira.",
];
const P5_TYPES = new Set(["clock", "gallery", "value", "rings", "button", "slider", "html", "websites.status"]);

/** Priority tier of any widget type (0 = highest / urgent, 5 = lowest / ambient donor). */
export function tierOf(type: string): PriorityTier {
	if (P0_TYPES.has(type)) return 0;
	if (P3_TYPES.has(type) || P3_PREFIXES.some((p) => type.startsWith(p))) return 3;
	if (P4_TYPES.has(type) || P4_PREFIXES.some((p) => type.startsWith(p))) return 4;
	if (P5_TYPES.has(type)) return 5;
	return 5;
}

function localDayOf(now: Date): string {
	const y = now.getFullYear();
	const m = String(now.getMonth() + 1).padStart(2, "0");
	const d = String(now.getDate()).padStart(2, "0");
	return `${y}-${m}-${d}`;
}

function parseMinutes(day: string, hm: string): number | null {
	if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !/^\d{2}:\d{2}$/.test(hm)) return null;
	const dt = new Date(`${day}T${hm}:00`);
	return Number.isNaN(dt.getTime()) ? null : dt.getTime();
}

/** Collect currently active P0–P2 priority triggers from DashHub live state. */
export function detectTriggers(
	live: Record<string, any>,
	nowMs: number = Date.now(),
	opts: PriorityOptions = {}
): PriorityTrigger[] {
	const lowBattery = opts.lowBattery ?? 20;
	const leadMinutes = opts.leadMinutes ?? 10;
	const triggers: PriorityTrigger[] = [];

	// P0: Interactive AI Agent questions, choices, or command permission requests waiting for user response
	const approvals = live.agents_approvals as Record<string, any> | undefined;
	const approvalList = approvals ? Object.values(approvals).filter(Boolean) : [];
	const sessions = Array.isArray(live.agents?.sessions) ? live.agents.sessions : [];
	const waitingChoices = sessions.filter(
		(s: any) => s && s.status === "waiting" && Array.isArray(s.choices) && s.choices.length > 0 && !(s.approvals?.length)
	);
	if (approvalList.length > 0 || waitingChoices.length > 0) {
		const ids = [
			...approvalList.map((a) => `a:${String(a.id ?? "")}`),
			...waitingChoices.map((s: any) => `w:${String(s.agent ?? "")}:${String(s.id ?? "")}`),
		]
			.sort()
			.join(",");
		triggers.push({
			key: "prio:agents_questions",
			sig: `q:${ids}`,
			tier: 0,
			shape: "hero",
			color: "#ff8a00",
			urgent: true,
			widget: {
				id: "__prio_agents_questions",
				type: "agents.questions",
				only: "all",
				x: 0,
				y: 0,
				w: 12,
				h: 10,
			},
			matchesExisting: (w) => {
				if (w.type !== "agents.questions") return false;
				if (!w.only || w.only === "all") return true;
				const only = String(w.only).toLowerCase();
				return (
					approvalList.some((a) => String(a.app ?? "").toLowerCase().includes(only)) ||
					waitingChoices.some((s: any) => String(s.agent ?? "").toLowerCase() === only)
				);
			},
		});
	}

	// P1: Apple Reminders items due at current time (within [-15m, +leadMinutes]) or timed overdue today
	const ar = live.apple_reminders as Record<string, any> | undefined;
	if (ar?.connected && Array.isArray(ar.items)) {
		const nowDate = new Date(nowMs);
		const today = ar.day || localDayOf(nowDate);
		const leadMs = leadMinutes * 60_000;
		const gracePastMs = 15 * 60_000;
		const dueNow = ar.items.filter((it: any) => {
			if (!it || it.done || !it.day || !it.time) return false;
			const at = parseMinutes(it.day, it.time);
			if (at === null) return false;
			const diff = at - nowMs;
			return (diff <= leadMs && diff >= -gracePastMs) || (it.day === today && it.late === true);
		});
		if (dueNow.length > 0) {
			const top = dueNow[0];
			const color = typeof top.color === "string" && /^#[0-9a-f]{6}$/i.test(top.color) ? top.color : "#ff9f0a";
			const sig = `ar:${dueNow.map((i: any) => i.id).sort().join(",")}`;
			triggers.push({
				key: "prio:apple_reminders",
				sig,
				tier: 1,
				shape: "card",
				color,
				widget: {
					id: "__prio_apple_reminders",
					type: "apple_reminders.tasks",
					list: "all",
					focusDue: true,
					leadMinutes,
					show_due: true,
					show_empty: false,
					x: 0,
					y: 0,
					w: 6,
					h: 4,
				},
				matchesExisting: (w) =>
					w.type === "apple_reminders.tasks" && (!w.list || w.list === "all" || w.list === top.list_id),
			});
		}
	}

	// P1: Calendar event ongoing now or starting within leadMinutes
	const cal = live.calendar as Record<string, any> | undefined;
	if (cal?.configured) {
		const ongoing = Boolean(cal.now && cal.current);
		const soon = typeof cal.minutes_to_next === "number" && cal.minutes_to_next >= 0 && cal.minutes_to_next <= leadMinutes && Boolean(cal.next);
		if (ongoing || soon) {
			const ev = ongoing ? cal.current : cal.next;
			const color = typeof ev?.color === "string" && /^#[0-9a-f]{6}$/i.test(ev.color) ? ev.color : "#38bdf8";
			const sig = `cal:${ev?.uid || ev?.title || ""}:${ev?.start || ""}`;
			triggers.push({
				key: "prio:calendar",
				sig,
				tier: 1,
				shape: "card",
				color,
				widget: {
					id: "__prio_calendar",
					type: "calendar.next",
					x: 0,
					y: 0,
					w: 6,
					h: 4,
				},
				matchesExisting: (w) => w.type === "calendar.next" || w.type === "calendar.agenda",
			});
		}
	}

	// P2: Low battery device (< lowBattery%, not charging, online) — 1:1 compact cell!
	const bat = live.battery as Record<string, any> | undefined;
	if (Array.isArray(bat?.list)) {
		const lowestUnit = (d: any): number | null => {
			const vals: number[] = [];
			if (typeof d?.level === "number") vals.push(d.level);
			if (d?.parts && typeof d.parts === "object") {
				for (const k of ["left", "right", "case"]) {
					if (typeof d.parts[k] === "number") vals.push(d.parts[k]);
				}
			}
			return vals.length ? Math.min(...vals) : null;
		};
		const lowDevices = bat.list
			.map((d: any) => ({ d, minLevel: lowestUnit(d) }))
			.filter((entry): entry is { d: any; minLevel: number } =>
				Boolean(entry.d && !entry.d.offline && !entry.d.charging && entry.minLevel !== null && entry.minLevel < lowBattery)
			);
		if (lowDevices.length > 0) {
			lowDevices.sort((a: any, b: any) => a.minLevel - b.minLevel);
			const lowest = lowDevices[0];
			const color = lowest.minLevel <= 10 ? "#ff453a" : "#ff9f0a";
			const sig = `bat:${lowDevices.map(({ d }: any) => d.name).sort().join(",")}`;
			triggers.push({
				key: "prio:battery",
				sig,
				tier: 2,
				shape: "compact",
				color,
				widget: {
					id: "__prio_battery",
					type: "battery.list",
					onlyLow: true,
					low: lowBattery,
					x: 0,
					y: 0,
					w: 2,
					h: 2,
				},
				matchesExisting: (w) => w.type === "battery.list",
			});
		}
	}

	return triggers.sort((a, b) => a.tier - b.tier);
}

/**
 * Rebalance a tall P3 neighbor sitting directly above or below `donor` if it occupies
 * more than half the grid height (`mid`), shrinking it to `mid` and expanding `donor`
 * into the released rows so `donor` has room to split cleanly.
 */
function rebalanceVerticalHalf(
	donorId: string,
	boxes: Map<string, Box>,
	visible: Widget[],
	gridRows: number
): void {
	const d = boxes.get(donorId);
	if (!d || gridRows < 6) return;
	const mid = Math.floor(gridRows / 2);

	for (const neighbor of visible) {
		if (neighbor.id === donorId) continue;
		const nb = boxes.get(neighbor.id);
		if (!nb) continue;
		// Same horizontal span (clean column pair)
		if (nb.x !== d.x || nb.w !== d.w) continue;
		if (nb.h <= mid) continue;

		// Case 1: Donor is above neighbor (e.g. Usage y=0..4, Sessions y=4..10 -> Sessions pushed to y=5..10, Usage grows to y=0..5)
		if (d.y + d.h === nb.y && nb.y < mid) {
			const delta = mid - nb.y;
			if (nb.h - delta >= 2) {
				boxes.set(donorId, { ...d, h: d.h + delta });
				boxes.set(neighbor.id, { ...nb, y: mid, h: nb.h - delta });
				return;
			}
		}

		// Case 2: Neighbor is above donor (e.g. Sessions y=0..6, Usage y=6..10 -> Sessions shrunk to y=0..5, Usage grows to y=5..10)
		if (nb.y + nb.h === d.y && nb.y + nb.h > mid) {
			const delta = nb.y + nb.h - mid;
			if (nb.h - delta >= 2) {
				boxes.set(neighbor.id, { ...nb, h: nb.h - delta });
				boxes.set(donorId, { ...d, y: mid, h: d.h + delta });
				return;
			}
		}
	}
}

/**
 * Clear the 3/4 hero rectangle and preserve widgets in the untouched 1/4 strip
 * at their original coordinates (clipping any widget that crosses the boundary).
 */
function clearHeroArea(
	baseBoxes: Map<string, Box>,
	existingId: string | undefined,
	stripEnd: number,
	horizontal: boolean
): Map<string, Box> {
	const out = new Map<string, Box>();
	for (const [id, b] of baseBoxes.entries()) {
		if (existingId && id === existingId) continue;
		if (horizontal) {
			if (b.x >= stripEnd) continue;
			out.set(id, b.x + b.w > stripEnd ? { ...b, w: stripEnd - b.x } : { ...b });
		} else {
			if (b.y >= stripEnd) continue;
			out.set(id, b.y + b.h > stripEnd ? { ...b, h: stripEnd - b.y } : { ...b });
		}
	}
	return out;
}

/**
 * Compute dynamic priority boxes, injected widgets, and border highlights on top of
 * a page's already-arranged layout (`baseBoxes`). Does not mutate `baseBoxes` or `page`.
 */
export function applyPriority(
	widgets: Widget[],
	baseBoxes: Map<string, Box>,
	gridCols: number,
	gridRows: number,
	triggers: PriorityTrigger[],
	dismissed: Record<string, string>,
	stacked: boolean,
	maxSlots: number = 2
): PriorityPlan {
	const boxes = new Map<string, Box>();
	for (const [id, b] of baseBoxes.entries()) boxes.set(id, { ...b });
	const injected: InjectedTile[] = [];
	const highlights = new Map<string, TileHighlight>();

	if (!triggers.length) {
		return { boxes, injected, highlights, extraRows: 0 };
	}

	const activeTriggers = triggers.filter((tr) => dismissed[tr.key] !== tr.sig);
	if (!activeTriggers.length) {
		return { boxes, injected, highlights, extraRows: 0 };
	}

	// P0 hero prompt (agent choices / command approvals): clear the 3/4 area and mount it right there.
	const heroTrigger = activeTriggers.find((tr) => tr.shape === "hero");
	if (heroTrigger) {
		const existing = widgets.find((w) => heroTrigger.matchesExisting(w));
		if (stacked) {
			const heroH = Math.max(6, Math.round(gridRows * 0.75));
			const heroBox: Box = { x: 0, y: 0, w: gridCols, h: heroH };
			const shifted = new Map<string, Box>();
			for (const [id, b] of boxes.entries()) {
				if (existing && id === existing.id) continue;
				shifted.set(id, { ...b, y: b.y + heroH });
			}
			if (existing) {
				shifted.set(existing.id, heroBox);
				highlights.set(existing.id, {
					color: heroTrigger.color,
					sig: heroTrigger.sig,
					urgent: true,
					hero: true,
					dismissKey: heroTrigger.key,
				});
			} else {
				injected.push({
					key: heroTrigger.key,
					sig: heroTrigger.sig,
					color: heroTrigger.color,
					docked: false,
					urgent: true,
					hero: true,
					box: heroBox,
					widget: { ...heroTrigger.widget, ...heroBox },
				});
			}
			return { boxes: shifted, injected, highlights, extraRows: heroH };
		}

		// Landscape: keep left 1/4 untouched, clear right 3/4 (matches user screenshot: x=4..16 on a 16x10 grid).
		// Portrait: keep top 1/4 untouched, clear bottom 3/4.
		const landscape = gridCols >= gridRows;
		const heroW = landscape ? Math.max(2, Math.min(gridCols - 1, Math.round(gridCols * 0.75))) : gridCols;
		const heroH = landscape ? gridRows : Math.max(2, Math.min(gridRows - 1, Math.round(gridRows * 0.75)));
		const stripEnd = landscape ? gridCols - heroW : gridRows - heroH;
		const heroBox: Box = landscape
			? { x: stripEnd, y: 0, w: heroW, h: gridRows }
			: { x: 0, y: stripEnd, w: gridCols, h: heroH };
		const nextBoxes = clearHeroArea(baseBoxes, existing?.id, stripEnd, landscape);

		if (existing) {
			nextBoxes.set(existing.id, heroBox);
			highlights.set(existing.id, {
				color: heroTrigger.color,
				sig: heroTrigger.sig,
				urgent: true,
				hero: true,
				dismissKey: heroTrigger.key,
			});
		} else {
			injected.push({
				key: heroTrigger.key,
				sig: heroTrigger.sig,
				color: heroTrigger.color,
				docked: false,
				urgent: true,
				hero: true,
				box: heroBox,
				widget: { ...heroTrigger.widget, ...heroBox },
			});
		}
		return { boxes: nextBoxes, injected, highlights, extraRows: 0 };
	}

	if (!widgets.length) {
		return { boxes, injected, highlights, extraRows: 0 };
	}

	// Phone portrait stack: insert active triggers cleanly at the top, shifting existing stack down
	if (stacked) {
		let offsetY = 0;
		for (const tr of activeTriggers) {
			const existing = widgets.find((w) => tr.matchesExisting(w));
			if (existing) {
				highlights.set(existing.id, { color: tr.color, sig: tr.sig });
				continue;
			}
			if (injected.length >= maxSlots) continue;
			const h = tr.shape === "compact" ? 2 : 4;
			const box: Box = { x: 0, y: offsetY, w: gridCols, h };
			injected.push({
				key: tr.key,
				sig: tr.sig,
				color: tr.color,
				docked: false,
				box,
				widget: { ...tr.widget, ...box },
			});
			offsetY += h;
		}
		if (offsetY > 0) {
			for (const [id, b] of boxes.entries()) boxes.set(id, { ...b, y: b.y + offsetY });
		}
		return { boxes, injected, highlights, extraRows: offsetY };
	}

	const usedDonors = new Set<string>();
	const dockedPerDonor = new Map<string, number>();

	for (const tr of activeTriggers) {
		const existing = widgets.find((w) => tr.matchesExisting(w));
		if (existing) {
			highlights.set(existing.id, { color: tr.color, sig: tr.sig });
			continue;
		}
		if (injected.length >= maxSlots) continue;

		// Pick the lowest-priority donor tile (P5 -> P4 -> P3), tie-breaking by largest area.
		const candidates = widgets
			.filter((w) => {
				const b = boxes.get(w.id);
				if (!b) return false;
				if (tr.shape === "compact") return b.w >= 2 && b.h >= 2;
				return !usedDonors.has(w.id) && b.w >= 4 && b.h >= 2;
			})
			.sort((a, b) => {
				const td = tierOf(b.type) - tierOf(a.type);
				if (td !== 0) return td;
				const ba = boxes.get(a.id)!;
				const bb = boxes.get(b.id)!;
				return bb.w * bb.h - ba.w * ba.h;
			});

		const donor = candidates[0];
		if (!donor) continue;

		if (tr.shape === "compact") {
			const d = boxes.get(donor.id)!;
			// Clean non-overlapping 1:1 carve when donor is a strip (h<=3 or w<=3)
			if (d.h <= 3 && d.w >= 4 && !usedDonors.has(donor.id)) {
				const slotW = 2;
				boxes.set(donor.id, { ...d, w: d.w - slotW });
				const box: Box = { x: d.x + d.w - slotW, y: d.y, w: slotW, h: d.h };
				usedDonors.add(donor.id);
				injected.push({ key: tr.key, sig: tr.sig, color: tr.color, docked: false, box, widget: { ...tr.widget, ...box } });
			} else if (d.w <= 3 && d.h >= 4 && !usedDonors.has(donor.id)) {
				const slotH = 2;
				boxes.set(donor.id, { ...d, h: d.h - slotH });
				const box: Box = { x: d.x, y: d.y + d.h - slotH, w: d.w, h: slotH };
				usedDonors.add(donor.id);
				injected.push({ key: tr.key, sig: tr.sig, color: tr.color, docked: false, box, widget: { ...tr.widget, ...box } });
			} else {
				// Large tile (w>=4, h>=4): carve a 1:1 (2x2) docked corner cell without slicing the entire bottom width
				const count = dockedPerDonor.get(donor.id) ?? 0;
				const slotW = Math.min(2, d.w);
				const slotH = Math.min(2, d.h);
				const x = Math.max(d.x, d.x + d.w - slotW * (count + 1));
				const box: Box = { x, y: d.y + d.h - slotH, w: slotW, h: slotH };
				dockedPerDonor.set(donor.id, count + 1);
				injected.push({ key: tr.key, sig: tr.sig, color: tr.color, docked: true, box, widget: { ...tr.widget, ...box } });
			}
			continue;
		}

		// Full card injection (P0 / P1): first try 50% vertical rebalance with an oversized P3 neighbor, then split donor in half
		rebalanceVerticalHalf(donor.id, boxes, widgets, gridRows);
		const d = boxes.get(donor.id)!;
		usedDonors.add(donor.id);

		if (d.h >= 4) {
			const slotH = Math.max(2, Math.floor(d.h / 2));
			boxes.set(donor.id, { ...d, h: d.h - slotH });
			const box: Box = { x: d.x, y: d.y + d.h - slotH, w: d.w, h: slotH };
			injected.push({ key: tr.key, sig: tr.sig, color: tr.color, docked: false, box, widget: { ...tr.widget, ...box } });
		} else if (d.w >= 6) {
			const slotW = Math.max(3, Math.floor(d.w / 2));
			boxes.set(donor.id, { ...d, w: d.w - slotW });
			const box: Box = { x: d.x + d.w - slotW, y: d.y, w: slotW, h: d.h };
			injected.push({ key: tr.key, sig: tr.sig, color: tr.color, docked: false, box, widget: { ...tr.widget, ...box } });
		} else if (tierOf(donor.type) === 5) {
			// Small ambient P5 tile: temporarily replace its slot cleanly
			const box: Box = { ...d };
			boxes.delete(donor.id);
			injected.push({ key: tr.key, sig: tr.sig, color: tr.color, docked: false, box, widget: { ...tr.widget, ...box } });
		}
	}

	return { boxes, injected, highlights, extraRows: 0 };
}
