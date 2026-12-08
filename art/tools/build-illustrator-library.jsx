// Builds "Starship Art Library.ai" from the exported current art (art/current/, made by export-current-art.sh).
// Run it in Illustrator (File > Scripts > Other Script…). It never overwrites an existing library: if one is
// there, the new file gets the date in its name. See docs/art-assets.md for how the library works.
//
// Layers, top to bottom:
//   Labels (not exported)   names, file names and notes above each artboard, and section titles
//   Previews (not exported) the mix-and-match boards: live symbol instances, back to front
//   YOUR ART                an editable copy of every piece. Crew, room, decoration and clothing pieces are
//                           symbols, so editing one updates every preview that uses it
//   Templates               guides: vanishing lines, keep-clear spots, head outlines, the mannequin
//   Reference (not exported) things the app draws itself (lights, look options, the icon sheet)
//   Current art (hidden)    the untouched originals, to compare against
//   Backgrounds (not exported) the app's dark navy behind every artboard

#target illustrator

(function () {
    var here = File($.fileName).parent;            // art/tools
    var art = here.parent;                          // art
    var current = Folder(art.fsName + "/current");
    var manifestFile = File(current.fsName + "/manifest.json");
    if (!manifestFile.exists) {
        alert("No exported art found in " + current.fsName + ".\nRun art/tools/export-current-art.sh first.");
        return;
    }
    manifestFile.encoding = "UTF-8";
    manifestFile.open("r");
    var manifest = eval("(" + manifestFile.read() + ")");
    manifestFile.close();

    app.userInteractionLevel = UserInteractionLevel.DONTDISPLAYALERTS;
    app.preferences.PDFFileOptions.pDFCropToBox = PDFBoxType.PDFMEDIABOX;
    app.preferences.PDFFileOptions.pageToOpen = 1;
    app.coordinateSystem = CoordinateSystem.DOCUMENTCOORDINATESYSTEM;

    // ---- Layout numbers (points) ----
    var GAP = 60, LABEL = 96, GROUP_TITLE = 70, SECTION_TITLE = 150, BLOCK_GAP = 140, MAX_BLOCK = 3800, MAX_ROW = 15000;
    var START_X = -7500, START_Y = 7600;

    var doc = app.documents.add(DocumentColorSpace.RGB, 1200, 760);
    doc.rulerOrigin = [0, 0];

    function rgb(hex) {
        var c = new RGBColor();
        c.red = parseInt(hex.substr(1, 2), 16); c.green = parseInt(hex.substr(3, 2), 16); c.blue = parseInt(hex.substr(5, 2), 16);
        return c;
    }
    var NAVY = rgb("#0D0F1A"), WHITE = rgb("#FFFFFF"), GREY = rgb("#8A8FA3"), GOLD = rgb("#F5B83D"), INK = rgb("#1C1C21");

    function layer(name) {
        var l = doc.layers.add();
        l.name = name;
        return l;
    }
    // Made bottom first: each new layer goes on top.
    var backgrounds = layer("Backgrounds (not exported)");
    var original = layer("Current art (hidden)");
    var reference = layer("Reference (not exported)");
    var templates = layer("Templates");
    var yours = layer("YOUR ART");
    var previews = layer("Previews (not exported)");
    var labels = layer("Labels (not exported)");
    try { doc.layers.getByName("Layer 1").remove(); } catch (e) {}

    var fontBold = null, fontRegular = null, fontMono = null;
    try { fontBold = app.textFonts.getByName("HelveticaNeue-Bold"); } catch (e) {}
    try { fontRegular = app.textFonts.getByName("HelveticaNeue"); } catch (e) {}
    try { fontMono = app.textFonts.getByName("Menlo-Regular"); } catch (e) {}

    function text(into, contents, x, y, size, colour, font) {
        var t = into.textFrames.add();
        t.contents = contents;
        var a = t.textRange.characterAttributes;
        a.size = size;
        a.fillColor = colour;
        if (font) { try { a.textFont = font; } catch (e) {} }
        t.position = [x, y];
        return t;
    }
    function paragraph(into, contents, x, y, width, height, size, colour, font) {
        var box = into.pathItems.rectangle(y, x, width, height);
        var t = into.textFrames.areaText(box);
        t.contents = contents;
        var a = t.textRange.characterAttributes;
        a.size = size;
        a.fillColor = colour;
        if (font) { try { a.textFont = font; } catch (e) {} }
        return t;
    }

    // ---- Placing the art ----
    var symbols = {}, refs = {};

    function place(file, into, x, y, w, h, format) {
        var f = File(current.fsName + "/" + file + "." + (format || "pdf"));
        if (!f.exists) return null;
        var placed = into.placedItems.add();
        placed.file = f;
        placed.position = [x, y];
        if (format === "png") { placed.width = w; placed.height = h; placed.position = [x, y]; }
        placed.embed();
        var group = into.pageItems[0];
        if (group.typename !== "GroupItem") { group.name = file; return group; }
        // An invisible box the size of the artboard, so every piece keeps its place when stacked or exported.
        var box = group.pathItems ? group.pathItems.rectangle(y, x, w, h) : null;
        if (box) { box.filled = false; box.stroked = false; box.name = "registration (keep)"; box.move(group, ElementPlacement.PLACEATEND); }
        group.name = file;
        return group;
    }
    function asSymbol(group, name, into, x, y) {
        var symbol = doc.symbols.add(group);
        symbol.name = name;
        var item = into.symbolItems.add(symbol);
        item.position = [x, y];
        group.remove();
        symbols[name] = symbol;
        return item;
    }
    var templateSymbols = {};
    function templateInstance(name, x, y, w, h) {
        if (!templateSymbols[name]) {
            var g = place(name, templates, x, y, w, h);
            if (!g) return;
            var symbol = doc.symbols.add(g);
            symbol.name = name;
            g.remove();
            templateSymbols[name] = symbol;
        }
        var item = templates.symbolItems.add(templateSymbols[name]);
        item.position = [x, y];
    }

    // ---- Board layout: sections hold groups; each group is a block of boards in rows ----
    function blockSize(group) {
        var x = 0, rowH = 0, w = 0, h = GROUP_TITLE;
        for (var i = 0; i < group.entries.length; i++) {
            var e = group.entries[i];
            if (x > 0 && x + e.width > MAX_BLOCK) { h += rowH + GAP; x = 0; rowH = 0; }
            x += e.width + GAP;
            rowH = Math.max(rowH, e.height + LABEL);
            w = Math.max(w, x - GAP);
        }
        return { w: Math.max(w, 420), h: h + rowH };
    }

    var cursorY = START_Y, boards = 0;
    function addBoard(e, x, y) {
        var rect = [x, y, x + e.width, y - e.height];
        var board = boards === 0 ? doc.artboards[0] : doc.artboards.add(rect);
        board.artboardRect = rect;
        board.name = e.file;
        boards++;
        var bg = backgrounds.pathItems.rectangle(y, x, e.width, e.height);
        bg.fillColor = NAVY; bg.stroked = false;

        text(labels, e.name, x, y + LABEL - 10, 13, WHITE, fontBold);
        var role = e.role === "art" ? "" : e.role === "mix" ? "  (preview)" : e.role === "template" ? "  (guide)" : "  (reference)";
        text(labels, e.file + (e.role === "art" ? ".svg" : "") + role, x, y + LABEL - 30, 8, e.role === "art" ? GOLD : GREY, fontMono);
        if (e.note) paragraph(labels, e.note, x, y + LABEL - 44, Math.max(e.width, 200), 40, 8, GREY, fontRegular);

        if (e.role === "mix") {
            for (var i = 0; i < e.layers.length; i++) {
                var key = e.layers[i];
                if (symbols[key]) { previews.symbolItems.add(symbols[key]).position = [x, y]; }
                else if (refs[key]) { var copy = refs[key].duplicate(previews, ElementPlacement.PLACEATBEGINNING); copy.position = [x, y]; }
            }
            // Keep back-to-front order: the first listed piece ends up at the back.
            return;
        }
        var group = place(e.file, e.role === "art" ? original : reference, x, y, e.width, e.height, e.format);
        if (!group) return;
        if (e.role === "art") {
            var mine = group.duplicate(yours, ElementPlacement.PLACEATBEGINNING);
            if (e.symbol) asSymbol(mine, e.file, yours, x, y);
        } else {
            refs[e.file] = group;
            if (e.role === "template") { group.opacity = 100; }
        }
        if (e.template) templateInstance(e.template, x, y, e.width, e.height);
    }

    // ---- "Start here" board ----
    var intro = { file: "start-here", name: "Start here", role: "reference", width: 1200, height: 760, note: "" };
    addBoard(intro, START_X, cursorY);
    paragraph(labels, [
        "STARSHIP ART LIBRARY",
        "",
        "Every artboard is one piece of the app's art, named exactly as its finished file (the gold name). Redraw any piece in your own style; the rest keep working.",
        "",
        "HOW TO WORK",
        "• Draw on the YOUR ART layer. It starts as an editable copy of today's art, so you can duplicate and edit instead of starting from scratch.",
        "• Crew parts, room pieces, decorations and clothes are symbols: double-click one to edit it. Every \"all together\" and \"mix and match\" preview that uses it updates live.",
        "• Keep each piece inside its artboard and leave the invisible \"registration (keep)\" box alone: it's what keeps pieces lined up when they stack.",
        "• Templates show the guides: vanishing lines and keep-clear spots in rooms, all four head shapes for crew, the mannequin for clothes.",
        "• Use the swatches: key colours (Skin, Hair, Top, Cloth, room colours) are recoloured by the app, so draw those parts in exactly that colour, flat. Shading goes on top as separate black or white see-through shapes.",
        "• The original art is on the hidden \"Current art\" layer if you want to compare.",
        "",
        "WHEN YOU EXPORT (later, once the app can load your files)",
        "Hide every layer except YOUR ART, then export the artboards with gold names as SVG. Skip anything marked preview, guide or reference. docs/art-assets.md has the full rules.",
    ].join("\r"), START_X + 50, cursorY - 50, 1100, 660, 15, WHITE, fontRegular);
    cursorY -= 760 + BLOCK_GAP;

    // ---- Sections ----
    for (var s = 0; s < manifest.sections.length; s++) {
        var section = manifest.sections[s];
        text(labels, section.title.toUpperCase(), START_X, cursorY, 48, GOLD, fontBold);
        paragraph(labels, section.note, START_X, cursorY - 64, 3600, 70, 12, GREY, fontRegular);
        cursorY -= SECTION_TITLE + 30;
        var x = START_X, rowH = 0;
        for (var g = 0; g < section.groups.length; g++) {
            var group = section.groups[g];
            if (!group.entries.length) continue;
            var size = blockSize(group);
            if (x > START_X && x + size.w > START_X + MAX_ROW) { cursorY -= rowH + BLOCK_GAP; x = START_X; rowH = 0; }
            if (group.title) text(labels, group.title, x, cursorY, 22, WHITE, fontBold);
            if (group.note) paragraph(labels, group.note, x, cursorY - 28, Math.max(size.w, 420), 34, 9, GREY, fontRegular);
            var bx = x, by = cursorY - GROUP_TITLE - LABEL, brow = 0;
            for (var i = 0; i < group.entries.length; i++) {
                var e = group.entries[i];
                if (bx > x && bx + e.width > x + MAX_BLOCK) { by -= brow + GAP; bx = x; brow = 0; }
                addBoard(e, bx, by);
                bx += e.width + GAP;
                brow = Math.max(brow, e.height + LABEL);
            }
            x += size.w + BLOCK_GAP;
            rowH = Math.max(rowH, size.h);
        }
        cursorY -= rowH + BLOCK_GAP * 2;
    }

    // ---- Swatches ----
    var swatchGroups = {};
    for (var w = 0; w < manifest.swatches.length; w++) {
        var sw = manifest.swatches[w];
        if (!swatchGroups[sw.group]) { swatchGroups[sw.group] = doc.swatchGroups.add(); swatchGroups[sw.group].name = sw.group; }
        var swatch = doc.swatches.add();
        swatch.name = sw.name;
        swatch.color = rgb(sw.hex);
        swatchGroups[sw.group].addSwatch(swatch);
    }

    // ---- Finish ----
    templates.opacity = 60;
    original.visible = false;
    original.locked = true;
    reference.locked = true;
    templates.locked = true;
    labels.locked = true;
    backgrounds.locked = true;
    previews.locked = true;
    doc.activeLayer = yours;

    var folder = Folder(Folder("~").fsName + "/Library/Mobile Documents/com~apple~CloudDocs/Starship Art");
    if (!Folder(folder.parent.fsName).exists) folder = Folder(art.fsName + "/library");
    if (!folder.exists) folder.create();
    var target = File(folder.fsName + "/Starship Art Library.ai");
    // Only for testing the script: a one-off save location, cleared so it can't stick to later runs.
    if ($.global.STARSHIP_LIBRARY_TARGET) { target = File($.global.STARSHIP_LIBRARY_TARGET); $.global.STARSHIP_LIBRARY_TARGET = undefined; }
    if (target.exists) {
        var d = new Date();
        var stamp = d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2);
        target = File(folder.fsName + "/Starship Art Library (new " + stamp + ").ai");
    }
    doc.saveAs(target, new IllustratorSaveOptions());
    return "Saved " + target.fsName + " with " + boards + " artboards.";
})();
