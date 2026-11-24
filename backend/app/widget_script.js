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
const LINE = new Color("#463F48");
const TOP = new Color("#332C35");
const BOTTOM = new Color("#211D23");
const CACHE = FileManager.local().joinPath(FileManager.local().documentsDirectory(), "starship-widget.json");

async function load() {
  const request = new Request(`${STARSHIP}/api/widget`);
  request.headers = { Authorization: `Bearer ${KEY}` };
  request.timeoutInterval = 15;
  const data = await request.loadJSON();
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

function header(widget, data, family, fresh) {
  const head = widget.addStack();
  head.centerAlignContent();
  symbol(head, "flame.fill", 12, FLAME);
  head.addSpacer(4);
  kicker(head, family === "small" ? "Now" : "Your objective", FLAME);
  head.addSpacer();
  if (!fresh) { pill(head, "offline", MUTED); return; }
  const notes = attention(data);
  if (family === "small") {
    if (notes.length) { const dot = head.addStack(); dot.size = new Size(8, 8); dot.cornerRadius = 4; dot.backgroundColor = notes[0][1]; }
    return;
  }
  notes.slice(0, family === "large" ? 2 : 1).forEach(([label, color], index) => { if (index) head.addSpacer(4); pill(head, label, color); });
}

function objectiveBlock(widget, data, family) {
  const objective = data.objective;
  const big = { small: 17, medium: 19, large: 24 }[family] || 19;
  if (!objective) {
    text(widget, "All clear.", big, INK, "bold");
    text(widget, "Pick something you'd love to move forward.", 11, MUTED, "regular", 2);
    return;
  }
  text(widget, objective.title, big, INK, "bold", family === "small" ? 4 : family === "large" ? 3 : 2);
  widget.addSpacer(3);
  const meta = widget.addStack();
  meta.centerAlignContent();
  if (objective.quest) text(meta, objective.quest, family === "large" ? 12 : 11, GOLD, "semibold", 1);
  const detail = family === "small" ? "" : objective.detail;
  if (detail) text(meta, `${objective.quest ? "  ·  " : ""}${detail}`, family === "large" ? 12 : 11, MUTED, "medium", 1);
  if (family !== "small" && objective.steps_total) {
    widget.addSpacer(6);
    const row = widget.addStack();
    row.centerAlignContent();
    const track = row.addImage(progress(objective.steps_done / objective.steps_total, family === "large" ? 150 : 110, 5));
    track.imageSize = new Size(family === "large" ? 150 : 110, 5);
    row.addSpacer(7);
    text(row, `${objective.steps_done} of ${objective.steps_total} steps`, 10, MUTED, "semibold");
  }
  if (family === "large" && objective.next_step) {
    widget.addSpacer(6);
    const row = widget.addStack();
    row.centerAlignContent();
    symbol(row, "circle", 10, FAINT);
    row.addSpacer(6);
    text(row, `Next step: ${objective.next_step}`, 12, MUTED, "regular", 1);
  }
}

function comingRow(stack, item, size) {
  const row = stack.addStack();
  row.centerAlignContent();
  const when = row.addStack();
  when.size = new Size(size === "large" ? 62 : 54, 0);
  text(when, item.when || item.kind || "Soon", 10, item.when === "Today" ? FLAME : MUTED, "semibold");
  when.addSpacer();
  text(row, item.title, size === "large" ? 13 : 12, INK, "regular", 1);
  row.addSpacer();
}

function tallyBlock(stack, data, width, height, figureSize) {
  const block = stack.addStack();
  block.layoutVertically();
  kicker(block, "12 months");
  block.addSpacer(1);
  text(block, money(data.money.year_cents ?? data.money.this_month_cents), figureSize, INK, "heavy");
  block.addSpacer(4);
  if (data.money.bars && data.money.bars.length) {
    const image = block.addImage(bars(data.money.bars, width, height));
    image.imageSize = new Size(width, height);
  }
  return block;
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

  if (family === "accessoryInline") {
    text(widget, data && data.objective ? data.objective.title : "Starship", 12, Color.white(), "semibold");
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
    const head = widget.addStack();
    head.centerAlignContent();
    symbol(head, "flame.fill", 10, Color.white());
    head.addSpacer(3);
    text(head, data && data.objective && data.objective.quest ? data.objective.quest : "Objective", 10, Color.white(), "semibold");
    text(widget, data && data.objective ? data.objective.title : "All clear", 14, Color.white(), "bold", 2);
    return widget;
  }

  const gradient = new LinearGradient();
  gradient.colors = [TOP, BOTTOM];
  gradient.locations = [0, 1];
  widget.backgroundGradient = gradient;
  const pad = family === "small" ? 14 : 16;
  widget.setPadding(pad, pad, pad, pad);

  if (!data) {
    header(widget, { waiting: 0 }, family, true);
    widget.addSpacer();
    text(widget, "Can't reach Starship", 16, INK, "bold", 2);
    text(widget, "Check the Mac is on and Tailscale is connected.", 11, MUTED, "regular", 3);
    widget.addSpacer();
    return widget;
  }

  header(widget, data, family, fresh);
  widget.addSpacer(family === "small" ? 6 : 8);

  if (family === "small") {
    objectiveBlock(widget, data, "small");
    widget.addSpacer();
    const foot = widget.addStack();
    foot.bottomAlignContent();
    const figure = foot.addStack();
    figure.layoutVertically();
    kicker(figure, "12 months", FAINT);
    text(figure, money(data.money.year_cents ?? data.money.this_month_cents), 15, INK, "heavy");
    foot.addSpacer();
    if (data.money.bars && data.money.bars.length) {
      const image = foot.addImage(bars(data.money.bars, 52, 22));
      image.imageSize = new Size(52, 22);
    }
    return widget;
  }

  if (family === "medium") {
    objectiveBlock(widget, data, "medium");
    widget.addSpacer();
    const foot = widget.addStack();
    foot.bottomAlignContent();
    const left = foot.addStack();
    left.layoutVertically();
    kicker(left, "Coming up");
    left.addSpacer(3);
    const next = (data.up_next || []).slice(0, 2);
    if (next.length) next.forEach((item, index) => { if (index) left.addSpacer(2); comingRow(left, item, "medium"); });
    else text(left, "Nothing booked soon", 12, MUTED);
    foot.addSpacer(12);
    tallyBlock(foot, data, 84, 20, 17);
    return widget;
  }

  // Large (and the iPad's extra large).
  objectiveBlock(widget, data, "large");
  widget.addSpacer(12);
  divider(widget);
  widget.addSpacer(10);
  kicker(widget, "Coming up");
  widget.addSpacer(5);
  const next = (data.up_next || []).slice(0, 5);
  if (next.length) next.forEach((item, index) => { if (index) widget.addSpacer(6); comingRow(widget, item, "large"); });
  else text(widget, "Nothing booked in the next few days.", 12, MUTED);
  widget.addSpacer();
  const foot = widget.addStack();
  foot.bottomAlignContent();
  const figure = foot.addStack();
  figure.layoutVertically();
  kicker(figure, "Earned · 12 months");
  figure.addSpacer(1);
  text(figure, money(data.money.year_cents ?? data.money.this_month_cents), 26, INK, "heavy");
  const target = data.money.target_cents ? ` of ${money(data.money.target_cents)} target` : "";
  text(figure, `${money(data.money.this_month_cents)} this month${target}`, 10, MUTED);
  foot.addSpacer();
  if (data.money.bars && data.money.bars.length) {
    const image = foot.addImage(bars(data.money.bars, 132, 40));
    image.imageSize = new Size(132, 40);
  }
  return widget;
}

let result;
try {
  result = await load();
} catch (error) {
  result = cached();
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
