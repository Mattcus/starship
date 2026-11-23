// Starship widget for Scriptable. Made by Starship, with your address and widget key filled in.
// Small and medium home screen widgets show your next action; medium and large add what's coming up.
// Lock screen widgets show just the next action. Tapping the widget opens Starship.
const STARSHIP = __ADDRESS__;
const KEY = __KEY__;

const FLAME = new Color("#FF9A2E");
const INK = new Color("#F3F0E9");
const MUTED = new Color("#A39BA6");
const BACKGROUND = new Color("#2A252C");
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
  return `$${Math.round((cents || 0) / 100).toLocaleString()}`;
}

function text(stack, value, size, color, weight = "regular", lines = 1) {
  const line = stack.addText(value);
  line.font = weight === "bold" ? Font.boldSystemFont(size) : weight === "semibold" ? Font.semiboldSystemFont(size) : Font.systemFont(size);
  line.textColor = color;
  line.lineLimit = lines;
  line.minimumScaleFactor = 0.8;
  return line;
}

function build(result, family) {
  const widget = new ListWidget();
  widget.url = STARSHIP;
  // iPhone decides exactly when widgets refresh; this asks for every 15 minutes or so.
  widget.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000);
  const data = result && result.data;
  const objective = data && data.objective;

  if (family.startsWith("accessory")) {
    text(widget, objective ? objective.title : "Starship", 14, Color.white(), "semibold", 2);
    if (family === "accessoryRectangular" && data && data.up_next[0]) text(widget, `Next: ${data.up_next[0].title}`, 12, Color.white(), "regular", 1);
    return widget;
  }

  widget.backgroundColor = BACKGROUND;
  widget.setPadding(14, 14, 14, 14);
  const head = widget.addStack();
  head.centerAlignContent();
  const flame = head.addImage(SFSymbol.named("flame.fill").image);
  flame.imageSize = new Size(14, 14);
  flame.tintColor = FLAME;
  head.addSpacer(5);
  text(head, "STARSHIP", 10, MUTED, "semibold");
  head.addSpacer();
  if (data && data.waiting) text(head, `${data.waiting} waiting`, 10, FLAME, "semibold");
  widget.addSpacer(8);

  if (!data) {
    text(widget, "Can't reach Starship", 15, INK, "bold", 2);
    text(widget, "Check the Mac is on and Tailscale is connected.", 11, MUTED, "regular", 3);
    return widget;
  }

  text(widget, objective ? objective.title : "Nothing waiting. Pick something you'd love to move forward.", family === "small" ? 16 : 18, INK, "bold", family === "small" ? 4 : 2);
  if (objective && objective.detail && family !== "small") text(widget, objective.detail, 11, MUTED, "regular", 1);

  if (family !== "small" && data.up_next.length) {
    widget.addSpacer(8);
    for (const item of data.up_next.slice(0, family === "large" ? 3 : 2)) {
      const row = widget.addStack();
      text(row, item.title, 12, INK, "regular", 1);
      row.addSpacer();
      if (item.when) text(row, item.when, 11, MUTED);
    }
  }

  widget.addSpacer();
  const foot = widget.addStack();
  const target = data.money.target_cents ? ` of ${money(data.money.target_cents)}` : "";
  text(foot, `${money(data.money.this_month_cents)}${target} this month`, 10, MUTED);
  foot.addSpacer();
  if (!result.fresh) text(foot, "offline", 10, FLAME, "semibold");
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
  await widget.presentMedium();
}
Script.complete();
