# Hand-made art: every asset, and what to watch for

**Keep this list current.** Any change that adds, removes or changes something drawn (a room, furniture, a crew option, a decoration, a garment kind, a character icon) updates the counts here in the same change (see `CLAUDE.md`).

What Marcus would need to draw to replace all of Starship's graphics with his own style (vector, e.g. Illustrator), and what could break. **Not scheduled**: this is for later, once the building is done. Also relevant to a product version (`docs/future-product.md`): original art makes it distinctive and avoids licensing questions.

## How the art works today

- **Nothing is an image file yet** except the app icon. The rooms, furniture, decorations, crew faces and the Wardrobe mannequin are all drawn in code from simple shapes (`Carousel/Furniture.swift`, `Carousel/RoomInteriorView.swift`, `Carousel/Decor.swift`, `Crew/Avatar/AvatarView.swift`, `Rooms/Wardrobe/OutfitFigure.swift`). Icons are Apple's built-in SF Symbols (about 200 different ones).
- **So swapping isn't drop-in yet.** It needs a one-off change first, an "art hook": for every piece, the app uses Marcus's image if there is one and otherwise draws the code version. After that, replacing art is just adding files, and it can happen one room or one part at a time with nothing broken in between.
- The ship already sends an `art` field with each room's theme (`"placeholder"` today), which can become the switch between the code drawing and an art pack.

## The full list

Rough counts; "pieces" means separate drawings, each on its own artboard.

### 1. App and icons

| Asset | Count | Notes |
|---|---|---|
| App icon | 1 (in layers) | iOS 26 icons are layered (a background plus 1–4 foreground layers) and made in Apple's Icon Composer, which creates the dark, tinted and clear looks from the layers. |
| Room icons | 13 | Bridge, Navigation, Studio, Comms, Shuttle, Vault, Gym, Kitchen, Wardrobe, Quarters, Rec Room, Observatory, Library. Shown on name plates, lists and menus. |
| Other icons | ~200 | Buttons and labels everywhere (plus, chevrons, share, timer, trophy…). **Suggest keeping Apple's for the everyday ones** and only replacing the ones that give the app its character (maybe 20–30: rooms, crew, trophies, the Bridge cards). |
| Watch app icon | 1 | |
| Launch screen | colour only | Just a background colour today. Could carry a logo. |

### 2. The building and the rooms

| Asset | Count | Notes |
|---|---|---|
| Building pieces | ~4 | Roof, the hull band between rooms, the dividers, and the name plate frame. |
| Room shell | 1 shared, plus 13 back walls | Ceiling, side walls and floor are shared; each room has its own back-wall pattern. |
| Furniture | ~40 pieces across 13 rooms | About 2–5 each. Today: Bridge console with screens and a chair; Navigation's round table with the projection; Studio desk, screens and speaker; Comms desk, panels and dish; the Vault counter and gold bars; Gym weight rack and dumbbell; Kitchen counter; Wardrobe mirror and rail; Quarters bed with pillows and blanket; Rec Room sofa area and table; Observatory telescope and plants; Library shelves and books; Shuttle pieces. Shared helpers (chair, plant, screen) can be drawn once and reused. |
| Decorations (trophy rewards) | 8 | Plant, lamp, rug, trophy, globe, beanbag, fish tank, neon sign. Placed front left or back right in any room. |

### 3. Crew (the bust builder)

Colours are applied by the app (8 skin tones, 10 hair colours, 9 top colours, 8 backgrounds), so **each shape is drawn once, not once per colour**.

| Part | Pieces | Notes |
|---|---|---|
| Head shapes | 4 | Oval, round, square, long. Includes ears. |
| Neck and shoulders | 1 | |
| Tops (collars) | 6 | Crew neck, V-neck, uniform, hoodie, turtleneck, flight jacket (a trophy look). |
| Hair | 9 styles, ~13 pieces | Buzz, short, side part, curly, bob, long, bun, mohawk, afro. Bob, long and afro need a piece behind the head and one in front. |
| Eyes | 4 styles × 4 expressions = 16 | Round, almond, sleepy, wide; neutral, happy, focused, surprised. Or 4 eyes plus expression overlays. |
| Brows | 4 | Straight, arched, thick, thin (the app tilts them for expressions). |
| Mouths | 4 | One per expression. |
| Nose, cheeks | 2 | |
| Facial hair | 4 | Stubble, moustache, goatee, beard. |
| Eyewear | 5 | Round, square, visor, monocle, star shades (trophy). |
| Headwear | 7 | Cap, beanie, headset, beret, captain's hat, crown, space helmet (the last three are trophies). |
| Backdrop circle | 1 | |
| **Total** | **~70 pieces** | |

### 4. Wardrobe mannequin

The outfit figure is built from settings (kind, sleeves, neckline, fit, length, pattern and exact colour), so hand-drawing every combination isn't realistic. Two options:

- **Keep it drawn by the app** and just restyle it (line weight, shading, colours) to match. Least work.
- **Draw it in parts**, about 40 pieces:
  - the mannequin (head, body, hands);
  - sleeves: none, short and long;
  - necklines: crew, V, collar, hood, turtleneck and lapel;
  - lengths: short, regular and long;
  - bottoms: jeans, trackpants, chinos and trousers, and shorts;
  - shoes: sneakers, boots and dress shoes;
  - patterns: stripes, check and print, as tile-able overlays.

  The app would still do the colours and fit widths.

### Rough total

About **190 pieces** for a full custom look (icons 15–35, building and rooms ~65, crew ~70, Wardrobe ~40), or about **150** if the Wardrobe stays drawn by the app.

## What could break, and what to consider when drawing

1. **Keep colours separate.** Anything the app recolours (skin, hair, tops, clothes, room accent lights) must be its own flat, single-colour shape. Draw shading and highlights as separate black or white see-through layers on top. If colours are baked in, every colour combination has to be drawn separately (8 skins × 10 hair colours…).
2. **One artboard and anchor for all crew parts.** Every part must be drawn on the same square artboard (e.g. 1000×1000), lined up so the parts stack exactly. Watch that:
   - **hair and hats have to fit all four head shapes**, so draw them to sit on a shared hairline, or draw a version per head shape;
   - **hats sit over hair**, so either draw a flattened "hat hair" version or leave the hair's top area where a hat can cover it.
3. **Perspective in the rooms.** Each room is a box seen from the front, and the back wall slides a little as the carousel turns, for depth. Furniture needs:
   - the same one-point perspective, with the vanishing point at the middle of the back wall;
   - the back wall and furniture as separate layers, so the parallax still works.

   I'd make a template artboard with the room's box and vanishing point marked.
4. **Leave the reserved spots clear:**
   - the display on the back wall (it shows live text, roughly the top 60% of the back wall);
   - front right, where the crew member stands;
   - front left and back right, for decorations.
5. **Lighting is done by the app.** Rooms get a coloured light from the ceiling in the room's own colour, a wash for the time of day (morning, day, evening, night), and darken when dimmed. Draw in neutral mid-tones without strong baked-in light or shadow, and keep each room's accent details (light strips, glowing bits) on their own layer so they take the room's colour.
6. **Small sizes.** Rooms are about 300 points wide on the carousel. Crew show as small as about 28 points in lists, up to about 150 points. Icons are 17–28 points. Fine lines vanish at those sizes: no hairlines, and check every piece at its smallest size. The rooms also appear large and blurred behind room screens, so they must look fine soft too.
7. **Export settings (Illustrator):**
   - Export as SVG, or PDF.
   - Outline all strokes into fills, and expand everything.
   - No live effects (drop shadows, blurs), blend modes, clipping masks, gradient meshes, embedded images or text. Xcode's vector support is basic, and those get lost or render wrongly.
   - Plain linear and radial gradients are fine, sparingly.
   - Trim each artboard to a fixed, consistent size.
8. **Name files by the app's keys**, e.g. `hair-afro-back.svg`, `headwear-captain.svg`, `furniture-gym-rack.svg`, `decor-tank.svg`. The app finds art by these names.
9. **Never rename or remove an option's key.** Crew looks, decorations and clothes are saved on the ship by key (`afro`, `captain`, `tank`, `jeans`). If a key disappears, saved crew looks fall back to a random look. Adding new options is always fine. Changing a label (what Marcus sees) is fine too.
10. **Custom icons go through Apple's SF Symbols app.** Export a symbol template, draw in it in Illustrator, and import it back as a custom symbol. Then the icons line up with text, grow with the text size setting, and take colours like the built-in ones. Draw at least the Regular weight; Light and Bold make them match text weights.
11. **Dark backgrounds.** Everything sits on near-black navy, so check contrast. Dark outlines may disappear.
12. **Animation later.** If rooms or crew should move (blinking, breathing, a steaming mug), Rive is already approved (`CLAUDE.md`). Drawing in separate parts now keeps that possible.
13. **Nothing else is affected.** The web app and the Scriptable widget don't use this art. The Watch app only uses colours and its icon. Accessibility labels come from code, so they don't change.

## File size and speed

Not a worry for this kind of art.

- **Size.** A flat vector piece like a hat or a chair is usually 2–20 KB as an SVG, so about 190 pieces come to roughly 1–4 MB before Xcode compresses them. For comparison, the app's own code is already several MB, and most App Store apps are 50–200 MB.
- **What Xcode does with them.** With "Preserve Vector Data" switched on in the asset catalog, Xcode keeps the vector and also makes sharp ready-drawn versions for the phone's screen. Each phone only downloads the versions for its own screen.
- **Speed.** The app already draws each room from a few dozen shapes, many times a second while the carousel turns. Drawing your pieces instead is about the same work, and the app can draw each room or crew face once and reuse it.
- **What does make files heavy or slow:**
  - Textured, brush-like or hand-sketched strokes become thousands of tiny points in an SVG. They can reach hundreds of KB per piece and draw slowly.
  - For texture (paper grain, pencil shading), use one small, tile-able PNG overlay shared across pieces rather than vector texture.
  - Clean up before export: simplify paths (Object › Path › Simplify), and in the SVG export options use 2 decimal places and "Minify".
- **SVG or PNG.** SVG is smaller and stays sharp at any size for flat, shape-based art. PNG only wins for painterly or heavily textured art, and then it needs 2× and 3× versions for different screens.

## A sensible order, when the time comes

1. The art hook (code, one-off), with a test room to prove the layers line up.
2. App icon and the 13 room icons: small, and the biggest visible change.
3. Crew: one full set of parts.
4. Rooms, one at a time, starting with the Bridge.
5. Decorations, then the Wardrobe (or restyle the code version).
