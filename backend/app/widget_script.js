// Starship widget for Scriptable. Made by Starship, with your address and widget key filled in.
// Small: your objective. Medium: the objective, what's next and your 12-month tally.
// Large: all of that with more coming up. Lock screen: the objective, or who's waiting on you.
// Tapping the widget opens Starship.
const STARSHIP = __ADDRESS__;
const KEY = __KEY__;

const FLAME = new Color("#FF8A24");
const GOLD = new Color("#F4C92E");
const INK = new Color("#F3F0E9");
const MUTED = new Color("#A9A0AA");
const FAINT = new Color("#6E6570");
const GOLD_SOFT = new Color("#D2B878");
const LINE = new Color("#463F48");
const TOP = new Color("#332C35");
const BOTTOM = new Color("#211D23");
const CACHE = FileManager.local().joinPath(FileManager.local().documentsDirectory(), "starship-widget.json");

async function load() {
  const request = new Request(`${STARSHIP}/api/widget`);
  request.headers = { Authorization: `Bearer ${KEY}` };
  request.timeoutInterval = 15;
  const data = await request.loadJSON();
  if (request.response.statusCode === 401) { const error = new Error("old key"); error.oldKey = true; throw error; }
  if (request.response.statusCode !== 200) throw new Error(data.detail || `Starship answered ${request.response.statusCode}`);
  FileManager.local().writeString(CACHE, JSON.stringify(data));
  return { data, fresh: true };
}

function cached() {
  const files = FileManager.local();
  return files.fileExists(CACHE) ? { data: JSON.parse(files.readString(CACHE)), fresh: false } : null;
}

function money(cents) {
  const dollars = Math.round((cents || 0) / 100);
  return dollars >= 100000 ? `$${Math.round(dollars / 1000)}k` : `$${dollars.toLocaleString()}`;
}

function font(size, weight) {
  if (weight === "heavy") return Font.heavyRoundedSystemFont(size);
  if (weight === "bold") return Font.boldRoundedSystemFont(size);
  if (weight === "semibold") return Font.semiboldRoundedSystemFont(size);
  if (weight === "medium") return Font.mediumSystemFont(size);
  return Font.systemFont(size);
}

function text(stack, value, size, color, weight = "regular", lines = 1) {
  const line = stack.addText(String(value));
  line.font = font(size, weight);
  line.textColor = color;
  line.lineLimit = lines;
  line.minimumScaleFactor = 0.75;
  return line;
}

function kicker(stack, value, color = MUTED) {
  const line = text(stack, value.toUpperCase(), 9, color, "semibold");
  return line;
}

function symbol(stack, name, size, color) {
  const image = stack.addImage(SFSymbol.named(name).image);
  image.imageSize = new Size(size, size);
  image.tintColor = color;
  return image;
}

// Twelve months of money as small rounded bars, the latest one bright.
function bars(values, width, height) {
  const context = new DrawContext();
  context.size = new Size(width, height);
  context.opaque = false;
  context.respectScreenScale = true;
  const count = Math.max(values.length, 1);
  const gap = Math.max(2, Math.round(width / count / 4));
  const bar = (width - gap * (count - 1)) / count;
  values.forEach((value, index) => {
    const tall = Math.max(2, Math.round(value * height));
    const path = new Path();
    path.addRoundedRect(new Rect(index * (bar + gap), height - tall, bar, tall), Math.min(2, bar / 2), Math.min(2, bar / 2));
    context.addPath(path);
    context.setFillColor(index === values.length - 1 ? GOLD : new Color("#F4C92E", 0.38));
    context.fillPath();
  });
  return context.getImage();
}

// How far through the mission's steps, as a slim flame bar.
function progress(fraction, width, height) {
  const context = new DrawContext();
  context.size = new Size(width, height);
  context.opaque = false;
  context.respectScreenScale = true;
  const track = new Path();
  track.addRoundedRect(new Rect(0, 0, width, height), height / 2, height / 2);
  context.addPath(track);
  context.setFillColor(LINE);
  context.fillPath();
  const filled = Math.max(height, Math.round(width * Math.min(1, Math.max(0, fraction))));
  if (fraction > 0) {
    const bar = new Path();
    bar.addRoundedRect(new Rect(0, 0, filled, height), height / 2, height / 2);
    context.addPath(bar);
    context.setFillColor(FLAME);
    context.fillPath();
  }
  return context.getImage();
}

// A small rounded label, e.g. "2 to approve".
function pill(stack, value, color) {
  const box = stack.addStack();
  box.backgroundColor = new Color(color.hex, 0.18);
  box.cornerRadius = 7;
  box.setPadding(2, 6, 2, 6);
  text(box, value, 9, color, "semibold");
  return box;
}

function attention(data) {
  const notes = [];
  if (data.waiting) notes.push([`${data.waiting} to approve`, FLAME]);
  const crew = data.crew || { count: 0, names: [] };
  if (crew.count === 1) notes.push([`${crew.names[0]} messaged`, GOLD]);
  else if (crew.count > 1) notes.push([`${crew.count} crew messages`, GOLD]);
  return notes;
}

const yearCents = data => (data.money && (data.money.year_cents ?? data.money.this_month_cents)) || 0;

function header(widget, data, family, fresh, oldKey) {
  const head = widget.addStack();
  head.centerAlignContent();
  symbol(head, "flame.fill", family === "large" ? 14 : 12, FLAME);
  head.addSpacer(4);
  const now = data && data.now;
  const MODE = { work: "At work", event: "Now", soon: "Up next", free: "Free now", rest: "Done for today" };
  kicker(head, now ? (family === "small" ? (MODE[now.mode] || "Now") : now.headline) : "Now", FLAME);
  head.addSpacer();
  if (oldKey) { pill(head, "new key", GOLD); return; }
  if (!fresh) { pill(head, "offline", MUTED); return; }
  const notes = attention(data);
  if (family === "small") {
    if (notes.length) { const dot = head.addStack(); dot.size = new Size(8, 8); dot.cornerRadius = 4; dot.backgroundColor = notes[0][1]; }
    return;
  }
  notes.slice(0, family === "large" ? 2 : 1).forEach(([label, color], index) => { if (index) head.addSpacer(4); pill(head, label, color); });
  // Money sits up here as a quiet figure once there is some, so it never takes room from the work.
  if (!notes.length && yearCents(data) > 0) {
    text(head, money(yearCents(data)), 11, GOLD, "heavy");
    head.addSpacer(3);
    text(head, "12 mo", 9, FAINT, "semibold");
  }
}

// The objective: quest first (so you know what it's for), then the mission, big.
function objectiveBlock(stack, objective, sizes) {
  if (!objective) {
    text(stack, "All clear", sizes.title, INK, "heavy");
    stack.addSpacer(2);
    text(stack, "Nothing waiting. Pick something you'd love to move forward.", sizes.detail, MUTED, "regular", 3);
    return;
  }
  if (objective.quest) { text(stack, objective.quest, sizes.quest, GOLD, "semibold", 1); stack.addSpacer(2); }
  text(stack, objective.title, sizes.title, INK, "heavy", sizes.lines);
  if (objective.steps_total) {
    stack.addSpacer(6);
    const row = stack.addStack();
    row.centerAlignContent();
    const track = row.addImage(progress(objective.steps_done / objective.steps_total, sizes.bar, 5));
    track.imageSize = new Size(sizes.bar, 5);
    row.addSpacer(6);
    text(row, `${objective.steps_done}/${objective.steps_total}`, 10, MUTED, "semibold");
  }
  const detail = objective.detail || (objective.ongoing ? "Ongoing" : objective.status === "in_progress" ? "Under way" : "");
  if (detail) {
    stack.addSpacer(5);
    const row = stack.addStack();
    row.centerAlignContent();
    if (objective.status === "in_progress" && !objective.detail) { const mark = row.addStack(); mark.size = new Size(6, 6); mark.cornerRadius = 3; mark.backgroundColor = FLAME; row.addSpacer(5); }
    text(row, detail, sizes.detail, detail.startsWith("Overdue") ? FLAME : MUTED, "semibold", 1);
  }
}

// The optional thing alongside: "In between, if you get a moment", "Then", "After this".
function asideRow(stack, aside, size, compact = false) {
  stack.addSpacer(compact ? 6 : 8);
  const box = stack.addStack();
  box.layoutVertically();
  box.backgroundColor = new Color("#FFFFFF", 0.05);
  box.cornerRadius = 8;
  box.setPadding(5, 8, 5, 8);
  kicker(box, aside.label, FAINT);
  text(box, aside.title, size, INK, "semibold", 1);
  if (aside.quest && aside.kind !== "note" && !compact) text(box, aside.quest, size - 2, GOLD_SOFT, "medium", 1);
}

// One mission in a list: its title, and underneath, the quest it belongs to.
function missionRow(stack, mission, sizes) {
  const row = stack.addStack();
  row.topAlignContent();
  const dot = row.addStack();
  dot.layoutVertically();
  dot.addSpacer(sizes.dotTop);
  const mark = dot.addStack();
  mark.size = new Size(6, 6);
  mark.cornerRadius = 3;
  mark.backgroundColor = mission.status === "in_progress" ? FLAME : FAINT;
  row.addSpacer(7);
  const words = row.addStack();
  words.layoutVertically();
  text(words, mission.title, sizes.title, INK, "semibold", 1);
  text(words, mission.quest + (mission.status === "in_progress" ? "  ·  under way" : ""), sizes.quest, GOLD_SOFT, "medium", 1);
  row.addSpacer();
}

function comingRow(stack, item, size) {
  const row = stack.addStack();
  row.centerAlignContent();
  const when = row.addStack();
  when.size = new Size(size === "large" ? 70 : 58, 0);
  text(when, item.when || item.kind || "Soon", 11, item.when === "Today" ? FLAME : MUTED, "semibold");
  when.addSpacer();
  text(row, item.title, size === "large" ? 14 : 12, INK, "medium", 1);
  row.addSpacer();
}

function divider(widget) {
  const line = widget.addStack();
  line.size = new Size(0, 1);
  line.backgroundColor = LINE;
  line.addSpacer();
}

function build(result, family) {
  const widget = new ListWidget();
  widget.url = STARSHIP;
  // iPhone decides exactly when widgets refresh; this asks for every 15 minutes or so.
  widget.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000);
  const data = result && result.data;
  const fresh = !!(result && result.fresh);
  const objective = data && data.objective;

  if (family === "accessoryInline") {
    text(widget, objective ? objective.title : "Starship", 12, Color.white(), "semibold");
    return widget;
  }
  if (family === "accessoryCircular") {
    widget.addAccessoryWidgetBackground = true;
    const notes = data ? (data.waiting || 0) + ((data.crew && data.crew.count) || 0) : 0;
    const center = widget.addStack();
    center.layoutVertically();
    center.centerAlignContent();
    const top = center.addStack(); top.addSpacer(); symbol(top, "flame.fill", notes ? 14 : 22, Color.white()); top.addSpacer();
    if (notes) { const bottom = center.addStack(); bottom.addSpacer(); text(bottom, notes, 16, Color.white(), "bold"); bottom.addSpacer(); }
    return widget;
  }
  if (family === "accessoryRectangular") {
    text(widget, objective && objective.quest ? objective.quest.toUpperCase() : "STARSHIP", 10, Color.white(), "semibold");
    text(widget, objective ? objective.title : "All clear", 15, Color.white(), "heavy", 2);
    return widget;
  }

  const gradient = new LinearGradient();
  gradient.colors = [TOP, BOTTOM];
  gradient.locations = [0, 1];
  widget.backgroundGradient = gradient;
  widget.setPadding(family === "small" ? 14 : 15, family === "small" ? 14 : 16, family === "small" ? 14 : 15, family === "small" ? 14 : 16);

  if (!data || result.oldKey) {
    header(widget, { waiting: 0 }, family, true, result && result.oldKey);
    widget.addSpacer();
    if (result && result.oldKey) {
      text(widget, "Paste in the new script", 18, INK, "heavy", 2);
      widget.addSpacer(3);
      text(widget, "This script's key was replaced. Copy the newest one from Starship's Settings into Scriptable.", 12, MUTED, "regular", 4);
      widget.addSpacer();
      return widget;
    }
    text(widget, "Can't reach Starship", 18, INK, "heavy", 2);
    widget.addSpacer(3);
    text(widget, "Check the Mac is on and Tailscale is connected.", 12, MUTED, "regular", 3);
    widget.addSpacer();
    return widget;
  }

  const missions = data.missions || [];
  header(widget, data, family, fresh, result.oldKey);
  const now = data.now;
  const focus = now && now.primary ? Object.assign({}, now.primary,
    objective && now.primary.mission_id && now.primary.mission_id === objective.mission_id ? { steps_done: objective.steps_done, steps_total: objective.steps_total, status: objective.status } : {})
    : objective;
  const aside = now && now.secondary;
  // Whatever is already shown above shouldn't open the list below as well.
  const shown = new Set([focus && focus.mission_id, aside && aside.mission_id].filter(Boolean));
  const listed = missions.filter(mission => !shown.has(mission.mission_id));

  if (family === "small") {
    widget.addSpacer(6);
    objectiveBlock(widget, focus, { quest: 12, title: 25, lines: 3, detail: 11, bar: 70 });
    widget.addSpacer();
    if (aside) {
      kicker(widget, aside.label, FAINT);
      text(widget, aside.title, 12, INK, "semibold", 1);
    } else if (listed[0]) {
      kicker(widget, "Then", FAINT);
      text(widget, listed[0].title, 12, INK, "semibold", 1);
      // With a progress bar above, there's only room for the quest when it's a different one.
      if (!(objective && objective.steps_total) || (objective && listed[0].quest !== objective.quest)) text(widget, listed[0].quest, 10, GOLD_SOFT, "medium", 1);
    }
    return widget;
  }

  if (family === "medium") {
    widget.addSpacer(7);
    const body = widget.addStack();
    body.topAlignContent();
    const left = body.addStack();
    left.layoutVertically();
    left.size = new Size(listed.length ? 142 : 0, 0);
    objectiveBlock(left, focus, { quest: 13, title: aside ? 22 : 27, lines: aside ? 1 : 3, detail: 12, bar: 90 });
    if (aside) asideRow(left, aside, 12, true);
    left.addSpacer();
    if (listed.length) {
      body.addSpacer(12);
      const rule = body.addStack();
      rule.size = new Size(1, 100);
      rule.backgroundColor = LINE;
      body.addSpacer(12);
      const right = body.addStack();
      right.layoutVertically();
      kicker(right, "Next up");
      right.addSpacer(5);
      listed.slice(0, 3).forEach((mission, index) => { if (index) right.addSpacer(6); missionRow(right, mission, { title: 13, quest: 10, dotTop: 5 }); });
      right.addSpacer();
    }
    widget.addSpacer();
    return widget;
  }

  // Large (and the iPad's extra large): the objective with its next steps, what's next across quests, what's booked, and money.
  widget.addSpacer(10);
  objectiveBlock(widget, focus, { quest: 15, title: 34, lines: 2, detail: 13, bar: 150 });
  if (aside) asideRow(widget, aside, 13);
  // The large widget has room for about seven rows below the objective; share them out so nothing gets squeezed off.
  const coming = data.up_next || [];
  // Money gets its own footer only when nothing is booked; otherwise it's the quiet figure in the header.
  const hasMoney = yearCents(data) > 0 && !coming.length;
  const showingObjective = objective && focus && focus.mission_id && focus.mission_id === objective.mission_id;
  const steps = (showingObjective ? objective.steps || [] : []).slice(0, aside ? 1 : coming.length ? 1 : hasMoney ? 2 : 3);
  const comingShown = coming.slice(0, 2);
  const missionRoom = Math.max(2, 5 - steps.length - (comingShown.length ? comingShown.length + 1 : 0) - (hasMoney ? 1 : 0) - (focus && focus.steps_total ? 1 : 0) - (aside ? 2 : 0));
  if (steps.length) {
    widget.addSpacer(8);
    steps.forEach((step, index) => {
      if (index) widget.addSpacer(3);
      const row = widget.addStack();
      row.centerAlignContent();
      symbol(row, "circle", 11, FAINT);
      row.addSpacer(7);
      text(row, step, 13, MUTED, "medium", 1);
    });
  }
  widget.addSpacer(12);
  divider(widget);
  widget.addSpacer(10);
  if (listed.length) {
    kicker(widget, "Next up");
    widget.addSpacer(6);
    listed.slice(0, missionRoom).forEach((mission, index) => { if (index) widget.addSpacer(8); missionRow(widget, mission, { title: 15, quest: 11, dotTop: 6 }); });
  }
  if (comingShown.length) {
    widget.addSpacer(12);
    kicker(widget, "Coming up");
    widget.addSpacer(5);
    comingShown.forEach((item, index) => { if (index) widget.addSpacer(5); comingRow(widget, item, "large"); });
  }
  widget.addSpacer();
  if (hasMoney) {
    const foot = widget.addStack();
    foot.bottomAlignContent();
    const figure = foot.addStack();
    figure.layoutVertically();
    kicker(figure, "Earned · 12 months");
    text(figure, money(yearCents(data)), 22, INK, "heavy");
    foot.addSpacer();
    if (data.money.bars && data.money.bars.length) {
      const image = foot.addImage(bars(data.money.bars, 120, 32));
      image.imageSize = new Size(120, 32);
    }
  }
  return widget;
}

let result;
try {
  result = await load();
} catch (error) {
  result = cached();
  // Starship is reachable but this script's key was replaced: say so, rather than "offline".
  if (error.oldKey) result = { ...(result || {}), oldKey: true };
}
const family = config.widgetFamily || "medium";
const widget = build(result, family);
if (config.runsInWidget || config.runsInAccessoryWidget) {
  Script.setWidget(widget);
} else {
  // Run from the Scriptable app: preview the size you're most likely to use.
  await widget.presentMedium();
}
Script.complete();
