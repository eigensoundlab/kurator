# Changelog

Full release notes for each version are in [`docs/releases`](docs/releases).

## Unreleased
- **Cinema 4D previews on every system:** .c4d files saved by R20 or later show the viewport
  preview stored in the file, also on macOS and Linux and without Cinema 4D installed (before,
  only the Windows thumbnail). Material swatches inside the file are never taken for the preview.

## 0.21.0 – Render passes and HDRIs, 3D Inspect, print output with spot colours and overprint
- **OpenEXR: every compression, multi-part files and passes.** PIZ, PXR24, B44, B44A, DWAA, DWAB and
  multi-part files through the OpenEXR library in imagecodecs (Python 3.12+). Render passes, AOVs,
  layers and views are grouped and paged in the viewer (`[` `]`) and listed in the side panel: colour
  tone-mapped, depth and data with automatic contrast, vectors around grey, Cryptomatte IDs as flat
  colours. Scanline EXRs read about twice as fast; passes are decoded once while you page.
- **HDR view** (E in the viewer, for EXR and Radiance HDR): exposure in stops (Auto), ACES / Reinhard
  / clipped, false colour by stops, values under the mouse, dynamic range; 2:1 panoramas to look
  around in.
- **HDRIs:** dynamic range and the brightest light (direction, share of the light) in the catalog; a
  chrome and a grey ball in the side panel; *Look around*.
- **HDRI light in 3D:** the 3D viewer's Lights menu lists the library's HDRIs - diffuse light,
  reflections by roughness, the HDRI behind - and *Render in Blender* uses the same HDRI as world.
  glTF metallic / roughness factors now count.
- **Inspect for 3D models** (side panel): mesh checks (holes, non-manifold edges, flipped
  triangles, normals against the winding, degenerate triangles, loose parts), scale in the file's
  units, UV islands, mirrored and overlapping UVs, UDIM tiles, texel density in px/m with each
  material's texture, and the UV layout over the texture. In the 3D viewer **I** colours the problem
  triangles, then the texel density as a heat map.
- **Output preview for print** (◧ Output, **I**, was ◧ Inks): every ink as a plate - CMYK, **spot
  colour channels** of Photoshop files and TIFFs, and **Ghostscript's separations** of PDF,
  Illustrator, EPS and PostScript files with every spot colour and **overprint** as it prints. Views:
  Print (inks mixed in print order on paper or a garment), Plates (in colour or as film), Total ink,
  **Overprint** (what overprinting changes), Gamut. For **screen printing** each ink can be hidden,
  recoloured, made opaque and reordered, with a white underbase.
- **PostScript (.ps)** previews and pages, and EPS previews, through Ghostscript 10.08.0 or newer
  (it fixed a sandbox escape); an older one only when allowed in ⚙ Settings. Ghostscript always
  runs sandboxed (`-dSAFER`), in a separate process with time and memory limits.
- **Photoshop files with spot colour channels** no longer show the first spot channel as
  transparency in their previews; multichannel files get a preview.
- **Folders:** right-click a folder → *Tag the files in it…* or *Part of a project* (live: later
  files join too), or drag the folder from the sidebar or the path bar onto a tag or a project.
- **Drive names** in Browse and the folder picker: *S980Pro2Tb (G:)*, *Local disk (C:)*, network
  shares. Empty CD/DVD and card-reader drives are left out, as in Explorer, and show up when a disc
  or card goes in.
- **Restart notice:** a Kurator whose files were updated while it kept running (update.bat, git
  pull) says *⟳ Restart Kurator for 0.x* in the status bar. In desktop app 0.19.0, which can't
  update Kurator itself, the update dialog explains the steps instead of offering *Update now*.
- **Cite Kurator:** the DOI badge and doi:10.5281/zenodo.24717200 in the README and CITATION.cff.

## 0.20.0 – Research and archives, TIFF and Photoshop layers, recording sessions from a phone
- **Lists of files (CSV / JSON).** The selection or the whole view as a table for a spreadsheet, R or
  pandas: path, size, dates and where each date came from, picture and sound facts, pixel size,
  camera, GPS position (EXIF or XMP sidecar), tags by group, source / author / licence, content id.
  Never over another file; in the background with progress.
- **SHA-256 checksums and verification.** Lists can carry a checksum per file and a `.sha256` file
  that `sha256sum -c` / `shasum -a 256 -c` checks without Kurator. Kurator keeps them (by path; its
  own moves and renames carry them along) and *Verify checksums* - for the selection or a whole folder
  - reports unchanged, changed, missing and unrecorded files; select the changed ones or accept them.
  The side panel shows a file's checksum and its last check.
- **Read-only folders.** Right-click a library folder → *Read-only (archive)*: Kurator still
  catalogues, previews, tags (in its catalog), lists, checksums and copies out of it, and changes
  nothing inside - no moves, renames, deletions, sidecars or new files.
- **TIFF for science and print.** 16- / 32-bit and float greys shown with automatic contrast when
  they use part of their range; float colour tone-mapped; ImageJ, OME-TIFF and GeoTIFF facts in the
  side panel (pixel size, channels, slices, objective, coordinate system, centre); multi-page TIFFs
  and hyperstacks page through in the viewer; pyramids of large scans, slides and GeoTIFFs make the
  previews; big TIFFs are never read into memory whole. tifffile and imagecodecs join the `formats`
  extra.
- **Photoshop layers and PSB.** The merged picture is read row by row (PSB too, 8 / 16 bit, CMYK
  through its profile); files saved without one show Photoshop's thumbnail until *Build the full
  picture* puts the layers together. The side panel lists the layers; the viewer shows each alone
  (`[` `]`); *Export layers…* saves PNGs or one OpenRaster file (Krita, GIMP, MyPaint). psd-tools
  joins the `formats` extra.
- **Cite Kurator:** `CITATION.cff` (GitHub's *Cite this repository*) and `.zenodo.json` (a DOI for
  every release on Zenodo).
- **Recording plans and sessions from a phone (Ballistic Foley Lab).** *Recording plan…* on a project
  (or *Recording plans…* on the grid and in ⚙ Settings): shots to record, each with tags, takes and an
  optional UCS category, sent to a phone as a QR code or link that opens Ballistic Foley Lab's Record
  view (the plan travels after `#plan=`, never to a server). A session saved there as a zip into a
  synced library folder is unpacked next to itself, each take gets its recording date and its keywords
  as tags in the right groups, takes count against the plan's shots, and the zip goes to the system
  trash. Only the files its list names, never over anything, each session once; other zips are left
  alone. ⚙ Settings → *Recording sessions* turns it off.
- **Kurator Capture sessions: photos, textures and sounds.** Session zips with `kurator-session.json`
  bring any file Kurator shows (photos, textures with their source photo, sounds), tagged from their
  sidecars and counted against the plan (a texture and its source are one take).
- **Backup folders filed where they lie.** A session folder with its list already beside its files (Kurator
  Capture's Google Drive backup, synced into the library) is tagged and counted when the scanner or the
  watcher sees its list; later backups add only their new files. Nothing in the folder is changed.
- **Plans for Kurator Capture.** A shot can be a sound, a photo or a texture; the plan dialog makes links
  for Kurator Capture or Ballistic (*The phone records with*), and ⚙ Settings has Kurator Capture's address.
- **Sessions straight from Ballistic Foley Lab on this computer.** *Send to Kurator* in Ballistic opens
  Kurator's `/receive` page and hands it the session (window to window: no browser permission, works
  in Safari), and the takes land in the library folder chosen in ⚙ Settings → *Recording sessions*,
  tagged and counted against their plan. Only Ballistic's address in Settings is answered. *Open
  Ballistic Foley Lab* (Settings) and *Open in Ballistic* (plans) tell Ballistic where Kurator is.
- **More takes of a session join its folder:** a later zip of the same session (synced or sent) adds
  only the new takes to the first one's folder; a take already in Kurator is not added twice, and a
  different file with a taken name gets a free one.
- **Keywords inside WAV files:** *Import keywords* also reads the XMP of WAV files (the `_PMX` chunk,
  wherever it sits in the file).
- **SFX Workbench results keep their recording's keywords:** subjects, project and status from the XMP
  SFX Workbench now keeps; the source stays *SFX Workbench*.

## 0.19.1 – The desktop app installs Kurator, SFX Workbench link, Blender materials and renders
- **The desktop app installs Kurator.** On a computer without Kurator, *Install Kurator* on its start
  page downloads its own Python (3.14, checksum-pinned) and the Kurator code of the app's version,
  and runs Kurator's installer with it - no Python, Terminal or script needed; the steps and download
  progress show. It lives in the app's data folder (catalog and settings stay where they are). A
  newer app brings that Kurator up to its version on start; *Update now* installs the newest release
  the same way. The CI installs Kurator this way on Windows, macOS and Linux in every desktop build.
  The app now runs on macOS 10.15 and newer (was 11). Installers accept `KURATOR_PYTHON`.
- **Installing never stops at one missing package.** HEIC (pi-heif) and PDF (pypdfium2) support moved
  to a `formats` extra that the installers add one package at a time, ready-made builds only: on a
  brand-new Python (3.15: no pi-heif yet) or macOS older than 13 (no pypdfium2) Kurator installs
  without it and says what is missing, why and how to get it - instead of a compiler error. The
  installers prefer Python 3.14…3.11 over a newer one (Windows: `py -3.14` before `py -3`); `fresh`
  rebuilds `.venv`. On a Mac without those packages, macOS decodes HEIC (`sips`) and Quick Look
  renders PDF and Illustrator previews.
- **SFX Workbench link:** right-click sounds → *Send to SFX Workbench…* opens them in the web app;
  what is saved there comes back as new files (never over another), tagged *SFX Workbench* plus
  the project / view tags, with the sound it was made from as its source. *New sounds in SFX
  Workbench…* on folders, tags and the grid. A private, origin-locked link that ends a day after
  its last use; ⚙ Settings → *SFX Workbench* (address, end all links). Needs SFX Workbench with
  the Kurator link (its next version).
- **Blender files:** *Materials* in the viewer - per material what feeds base colour, roughness,
  normal…: image textures (size, missing files), procedural nodes or values, and whether the 3D
  view shows it (procedural: bake it); meshes as exported with UV maps and modifiers. **◐ Render**
  (EEVEE, or Cycles) shows the file as Blender renders it - from its camera or a three-quarter
  view, with a neutral studio when it has no lights - and can be saved as a PNG next to it.
- **Open with, in one piece:** sounds → *REAPER: one track each* (a project with a track per
  sound); pictures → *Krita: as layers of one picture* (also GIMP, MyPaint; an OpenRaster file).
- **Updates:** *⬆ Kurator x.y.z* in the status bar when a newer version is out - what is new, how to
  update; in the desktop app **Update now** (stops Kurator, runs `update.bat` / `update.sh`, starts
  it again). Kurator asks GitHub once a day; ⚙ Settings → *Updates* turns it off or looks now.
- The viewer stays on its file when the list reloads while it is open (a saved video frame or
  render, indexing finishing).
- The status line keeps refreshing even if painting it fails once, and catches up as soon as the
  window is back in view. Errors in the page go to Kurator's log (`[page] …`); the desktop app has
  developer tools (Ctrl+Shift+I).
- Desktop CI: release tags `v0.19.0`, `0.19.0` and `v.0.19.0` are all understood; *Run workflow*
  can attach the installers to an existing release.

## 0.19.0 – Desktop app, right-click menu, Open with
- **Desktop app** (optional, `desktop/`, Tauri 2, app id `com.eigensound.kurator`): Kurator in its
  own window. It finds your Kurator folder (or asks once), starts Kurator without a console window -
  or uses one already running - and stops it when closed, also if the app crashes. In the window:
  **file drops with paths** (library files found by path, new ones copied from where they are,
  **folders added to the library** by dropping them), **dragging files out** into other programs
  (Windows, macOS), the system's **right-click menu**, links in the default browser, downloads to
  Downloads, one window that remembers its size and place. See [docs/desktop.md](docs/desktop.md).
- **Right-click menu** (browser and app) on thumbnails, folders, the path bar, tags, projects and the
  empty grid: Open, Open with, Show in Explorer / Finder, Copy path, Copy to…, Move to…, Send to…,
  Rename…, Resample…, Delete…; copy or move the selection into a folder, pin, add to / remove from
  the library; add a tag to / remove it from the selection, edit it; Select all.
- **Open with:** Krita, Photoshop, GIMP, Affinity, Pixelmator Pro, Aseprite, Paint.NET, Inkscape,
  Blender, Audacity, REAPER and VLC are found where their installers put them and offered for the
  files they open; add any other program (⚙ Settings → Open with → Programs…).
- Yes/no questions (remove a library folder, delete a tag, a backup set, a tag pool, empty the trash
  folder) are asked in the page instead of the browser's box, which the macOS app doesn't have.
- `--quit-on-stdin-close`: Kurator quits when its standard input closes (how the app runs it).
- **Back / Forward** (mouse buttons, Alt+← →): Back closes the viewer, then returns through the
  folders, tags, projects and searches you visited. In the app, Back no longer leaves Kurator for
  a page saying *cross-site request blocked*.
- **The viewer's right-click menu** fits the file: *Copy colour #rrggbb* under the pointer, fit /
  100 %, background, pixel-art zoom, lit preview, inks, an SVG's content beyond its page, PDF pages;
  3D shading, matcap, lights, cavity; video play / pause, 5 s back or on, **Save this frame as a
  picture**; sound play / pause, export the selection - then Open, Open with, Copy path, Copy to,
  Move to, Rename, Resample, Delete for the shown file only.
- **Copy picture** (thumbnails, viewer): the picture full size on the clipboard, from any kind of
  picture Kurator reads. **Regenerate preview** makes thumbnails and previews again.
- **3D viewer like Blender's solid view:** *Matcap* (Clay, Studio grey, Red wax, Jade, Skin, Chrome,
  Toon; **M**), *Random colours* per part, *Base colour (flat)*, and **Cavity** (**C**): ridges
  lighter, hollows darker, from each vertex's curvature.
- **Drops land in the library:** onto the grid of a library folder they go into that folder; else
  the project's last folder, else *Inbox* in the first library folder. A folder outside the library
  gets a ticked *Add this folder to the library*, so the files show with their tags.
- **A tag or project shows all its files**, also those in folders you only browsed (its count
  already included them).
- While indexing, the status line names a file that takes long (*working on big.blend (2 min 10 s)*).
- **CI:** the desktop app is built for Windows, macOS (Apple silicon + Intel) and Linux on every
  change to it, started against Kurator (`--selftest`), and attached to published releases; macOS is
  signed and notarized once the Apple secrets are set.

## 0.18.1 – Drop files onto Kurator; fixes
- **Dropping files onto Kurator** (from Explorer, Finder, a browser): onto a tag or project they get
  it; onto the grid, the open project and the filtered tags. Files already in the library are found
  by name, size and time and tagged in place; new ones are copied into a folder you choose (per
  project) with their time, then tagged. One confirmation with *Don't ask again* (⚙ Settings →
  Dropping files); Ctrl+Z.
- **Fix:** case-only renames (shot1.png → SHOT1.png) on case-insensitive disks (macOS) no longer get
  " (2)".
- **CI:** failed tests are summed up on the run's Summary page - every failing job's OS, Python,
  test names, messages and tracebacks on one page, ready to copy.

## 0.18.0 – Copy, resample, rename, delete: file tools, quick destinations, delivery
- **Copy to… (K):** the Move dialog for copies, to any folder (also outside the library). Dates
  kept, every copy verified, never overwrites; XMP sidecars come along, Unity `.meta` / Godot
  `.import` don't (a copy needs its own GUID). In the library the copies appear at once with the
  original's tags, source, author and licence. Ctrl+Z deletes the copies that are unchanged.
- **For delivery** (Copy to…): remove private details (GPS, serial numbers, owner, maker notes,
  EXIF thumbnail, XMP / IPTC history, PNG text with AI prompts and ComfyUI workflows), write the
  author and licence in, or make one zip - JPEG, PNG and WebP without re-encoding.
- **Resample… (I):** resized copies - longest side, percent, width, height, fit, exact size;
  Lanczos, bicubic, bilinear, area average or nearest neighbour (pixel art); as the original or
  PNG / JPEG / WebP; next to the originals, in a subfolder or in one folder; colour profile, EXIF
  date, file time and animation kept; tags carried over; background job; Ctrl+Z.
- **Rename (F2):** a pattern with `{name}` `{n}` `{date}` `{tag}` `{project}` `{folder}` `{w}` `{h}`…,
  find / replace (also regular expressions), case; live preview; swaps and renumbering in place;
  sidecars follow; Ctrl+Z.
- **Delete (Del):** to the system's Recycle Bin / Trash (default) or Kurator's trash folder on the
  same disk (⚙ Settings → Delete, emptied after N days). Ctrl+Z brings files back with their
  catalog entries and tags; files restored from the system trash by hand get their tags back. On
  Windows, drives without a Recycle Bin (network, USB) use Kurator's trash folder.
- **Clean up duplicates** (Duplicates view): keep the copy with the most tags, the oldest / newest,
  the shortest path, the one in a folder or in the open project; it gets the others' tags; Ctrl+Z.
- **Quick destinations (D, then 1–9):** numbered folders that copy or move the selection at once;
  global, and per project in their place.
- **Choosing folders:** *Browse…* next to every destination field (drives, folders, new folder) and
  one list of recent destinations for all of them (pin, forget). The sidebar's *Add* / *Open* use a
  typed or pasted path, or open the picker when the field is empty (*Add…* / *Open…*).
- **Tagging:** **0 or Q** repeats the last tag used (Q in the viewer; first chip in the tag bar);
  **hotkeys per project** (*Edit…* on a project) replace the global keys while it is open; number
  keys work without Shift on Czech, Slovak and similar keyboards.
- **Per-project settings:** Move / Copy, Resample, Join / sheet, Rename and Clean-up remember their
  settings and folders per project. **Files ▾** in the status bar gathers the file tools.
- **Playhead 0.3.0** (the vendored library, unchanged; checksum in its README): *Tempogram* and
  *Repetition* for music, *Modulation spectrogram* and *Curve rhythms* for any sound in the Look
  menu; the *Bar raster* is offered for grid thumbnails only.
- **Fixes:** after an update the browser could keep running old scripts (the UI's files now ask
  every time, a 304 when unchanged); Escape in a dialog opened from another closes only that one;
  the KTX2 zstd test on Python 3.14 and the CMYK profile test on macOS.
- Catalog schema 12 (migrated on start). New dependency: Send2Trash (BSD-3) - run update.bat /
  update.sh.

## 0.17.0 – Rows for long sounds, Playhead across the library
- **Rows for long sounds:** a *Rows* menu sets a row height (viewer and side panel); a long sound
  wraps onto rows of equal, round time spans, each with its own ruler. Click, select (also across
  rows), hover, zoom and playback work on every row, in every style.
- **Side panel:** drag the bottom edge of the sound preview to change its height (remembered).
- **Detail where needed:** rows and zoom read the part on screen again, finer (waveform down to
  single samples; spectrogram with matching colours). Spectrograms cover the whole of long sounds.
  Shift+wheel moves along a zoomed sound. Playback redraws only the cursor.
- **Playhead across the library** (optional): *Analyse sounds…* with the Playhead command line in the
  background, or in the browser; summaries in the catalog; **Look ▾ → Sound character** (hit or swell,
  bursty, metal-like, long ring, tonal, harsh, impulsive…); sorts by harshness, impulsiveness, ring
  time, burstiness, loudness range; **Playhead strips as grid thumbnails**; **markers** for REAPER
  and Audacity.
- **Fixes:** blank thumbnails of M4A files with their index at the end; `0.00 s` on the ruler of long
  sounds; spectrogram frequency labels of 48 kHz files.

## 0.16.0 – Playhead analysis of sounds (optional)
- **Playhead analysis** ([Playhead](https://github.com/eigensoundlab/playhead) 0.2.0, off by
  default; ⚙ Settings → Sounds): a new waveform style that shows Playhead's curves, events,
  beats and sections, analysed in the browser. A **Look** menu chooses among Playhead's looks or a
  pasted look code. The legend comes from Playhead, and a feedback link carries the look.
- **Side panel → Playhead:** events and their types, decay and material, time arrow, burstiness;
  tempo, section letters and loudness range for music.
- Kurator decodes the samples (`/api/audio/{id}/samples`), so every format it reads can be
  analysed. Results are stored per file and Playhead version (`/api/audio/{id}/playhead`).
- The usual waveform styles stay the default; Kurator draws only through `Playhead.drawStrip()`.

## 0.15.0 – Basis Universal textures, HDR pictures, PDF pages, datasets, licences
- **Basis Universal KTX2** (ETC1S and UASTC, also inside glTF via `KHR_texture_basisu`) decoded by
  Kurator itself - a Python port of the official transcoder, checked pixel for pixel against it.
  Thumbnails use the smallest mip level that is big enough. The newest Basis formats (UASTC HDR,
  XUASTC) and HDR ASTC go through the official `basisu` tool when it is installed.
- **HDR pictures:** OpenEXR (`.exr`: uncompressed, RLE, ZIP; scanline and tiled; layers, depth) and
  Radiance `.hdr`, tone-mapped.
- **PDF pages** in the viewer: `[` `]` or Page Up/Down, type a page number; zooming in renders the
  page sharper.
- **Vision models through any OpenAI-compatible server** (llama.cpp, LM Studio, vLLM...) besides
  Ollama, for tag suggestions and captions.
- **Training datasets:** pictures + caption `.txt` + `metadata.jsonl` (kohya-ss, OneTrainer,
  ai-toolkit, diffusers), captions from AI captions and/or tags, trigger word, duplicates and
  near-duplicates left out, resizing, format, train/validation split.
- **Source, author and licence** per file: panel fields, search (`licence:none`, `author:...`),
  XMP sidecars, export and dataset manifests; they follow files moved outside Kurator.
- **XMP:** keywords can be merged into sidecars written by Lightroom, darktable, digiKam or Bridge
  (their keywords and everything else stay; a copy is kept first).
- **Backup schedule:** a reminder every N days, or backups that run by themselves while Kurator is
  open and the disk is connected.

## 0.14.0 – print views, text-to-sound search, Unity import settings, KTX2
- **Print:** previews through embedded ICC profiles (CMYK, Adobe RGB…); colour mode, profile, print
  size; PDF page/trim/bleed, PDF/X, output intent, spot colours, fonts; **◧ Inks** (C/M/Y/K
  plates, total ink with a limit, ink readout), **soft proofing** with a CMYK profile (proof,
  plates, gamut warning), **▭ Boxes** for PDF trim and bleed.
- **Text-to-sound search** with LAION CLAP (AI add-on): `?rain on a tin roof` finds sounds, together
  with pictures; **S** finds sounds that sound alike.
- **Unity sprite import settings** (.meta, keeps GUIDs, links _normal/_mask maps, undo); sprite
  sheets and atlases saved into Unity projects come pre-sliced.
- **KTX2 textures:** uncompressed, BC1–7, ETC2/EAC and ASTC, Zstd/zlib; Basis Universal shows a card.
- Fixes: a .blend in the side panel could raise *'int' object is not iterable*; the side preview no
  longer jumps when the sharper picture or the scrollbar arrives; macOS test on case-insensitive disks.

## 0.13.0 – compressed glTF, binary USD, turntables, sound regions, Godot resources
- **Meshopt-compressed glTF** read by Kurator itself; **Draco glTF** and **binary USD**
  (`.usd`/`.usdc`, USDZ) with the optional 3D add-on (`install.bat 3d`), decoded in a separate
  process. USD materials (UsdPreviewSurface) bring their textures, also from inside USDZ.
- **Turntable on hover:** move the mouse across a 3D thumbnail to turn the model.
- **Hole-free simplification** of very dense models for previews (vertex clustering).
- **Waveform selection:** drag to select, Space plays it, loop, zoom to it, **save as a new file**
  (WAV/FLAC/Ogg/MP3, fades, normalising).
- **Godot 4 resources** from the sprites dialog: SpriteFrames with the animations, AtlasTexture per
  sprite.
- CI installs the 3D add-on, so Draco and USD are tested on Windows, macOS and Linux.

## 0.12.0 – textured 3D, lights, 2D lit preview, SVG sizes, engine projects
- **3D viewer with textures:** base colour, normal, emissive, occlusion and metal/roughness maps
  from glTF/GLB, OBJ and FBX (also embedded); views *Lit*, *Base colour*, *Clay*, *Normals*,
  *UV checker* and single maps; light presets, Alt+drag turns the lights, smooth shading from the
  file's normals.
- **Textured thumbnails**, and **texture detection**: the panel lists each model's maps and the
  missing ones; *Look ▾* filters models with, without or with missing textures.
- **2D companion maps** (`_normal`, `_glow`, `_ao`, `_depth`, `_sky`…): lit preview with a light
  that follows the mouse, glow halo, parallax, background layers; stack the maps under the picture.
- **Fixed:** out-of-memory errors when indexing big GLB files on many-core machines; `.obj` files
  that are compiled code; Inkscape SVGs ("invalid size": mm units, zero-size pages).
- **SVG: show all objects** (setting) grows the page to take in objects outside it.
- **Engine projects and repositories:** generated folders (Unity `Library/`, Unreal
  `Intermediate/`, build output, virtual environments) aren't indexed; Unity `.meta` and Godot
  `.import` files move with their assets; no XMP sidecars inside projects.
- Files that failed to index are tried again once after an update, and after memory errors.

## 0.11.0 – waveform view, sound analysis, look filters, timeline, sprite sheets and atlases
- **Waveform view** for sounds: playhead, click to play from there, drag to scrub, zoom, time ruler;
  styles: peak + RMS, min/max with clipping, level in dB, stereo lanes, spectrogram.
- **Loudness (LUFS), tempo (BPM) and key** for sounds; sort and filter by them and by length.
- **Look ▾ filter:** colours, shape (landscape, portrait, square, panorama, tall), size, transparency.
  Main colours in the side panel.
- **Timeline** beside the grid when sorted by date: drag through years and months.
- **Sprite sheets and texture atlases** (J → *Sprites / atlas*): packing, trim, padding, extrusion,
  power-of-two; animated GIF/WebP/APNG split into frames; PNG + TexturePacker JSON.
- The toolbar wraps on narrower windows instead of pushing the side panel off screen; an empty
  *Save into* no longer saves into the start folder.

## 0.10.0 – similar images, version stacks, compare, join and contact sheets
- **Similar images:** groups of near-identical pictures (resized, re-saved, slightly edited), three
  strictness levels, inside any folder, project or filter.
- **Version stacks:** sketch → lineart → colour shown as one item; Ctrl+G, *Stack by name*, ▤ to see
  all versions, *put on top*.
- **Compare** 2–4 images with synced zoom and pan, plus an A/B swipe view.
- **Join images** (horizontal, vertical, grid; target size, gap, background) and **contact sheets**
  (PDF or PNG/JPEG pages; page sizes, columns, captions, title), with a live preview.
- Fixes for the test suite on macOS and Windows (case-insensitive disks, path separators); Blender
  conversion uses a script file instead of a long command line.

## 0.9.0 – export to games, texture sets, duplicates
- **Project export** into Unity, Godot or Unreal folder layouts (or by type); models bring their
  textures and materials at the same relative paths; re-runs copy only what changed.
- **Texture sets** recognised by name; the side panel shows sets, what a model uses, and the models
  that use a texture.
- **Duplicates view**, and backups store identical files once (restores put them back everywhere).
- **Saved views** in the sidebar.
- `.blend` files open in the 3D viewer when Blender is installed (scripts switched off).
- Loading progress for 3D models, a *Back* button in the viewer, orange waveforms for long sounds.
- Install/update: a clean vulnerability report without the "kurator could not be audited" line.

## 0.8.0 – projects you work inside, and video
- **Projects as the top filter:**
  - Pick a project in the switcher (or the sidebar) and all folders, tags and filters work inside it.
  - Two modes: *In project* and *Add from library* (members marked ◆, **+** / **−** to add and remove).
  - Projects can include tags, folders and other projects automatically (live).
  - Move rules, backup folders, backup scopes and *No project* count those automatic members too.
- **Video:**
  - MP4/MOV/WebM/MKV/AVI and more, with recording dates, length, resolution and codecs.
  - Frame thumbnails and hover scrubbing (with ffmpeg).
  - Playback in the viewer for MP4, WebM, Ogg and most MOV files.
  - MP4/MOV dates and sizes are read without ffmpeg too.
- Previews are made again when ffmpeg is installed later, and the browser doesn't keep stale ones.
- Videos are hashed in chunks, so they never fill the memory.

## 0.7.0 – 3D models
- Rendered previews and a WebGL 3D viewer for glTF/GLB, OBJ, FBX, STL, PLY, DAE, 3MF, 3DS, OFF,
  USDA/USDZ and VOX.
- Blender thumbnails (also compressed, 5.x and `.blend1`); embedded 3MF and SketchUp previews.
- Clear filter rules (click / Ctrl+click / Alt+click); drag selected images onto tags and projects;
  *Remove from project*.
- Sounds play on click and arrow keys (auto-play switch), ▶ on waveforms.
- Quitting no longer waits for indexing to finish.

## 0.6.0 – file types, sounds, local AI
- Type filter with groups and presets. New previews for HEIC, PSD, Procreate, Clip Studio, SVG,
  PDF, Illustrator, EPS, CorelDRAW and InDesign, with Windows thumbnails as the fallback.
- Sound files: waveforms, player, BWF/iXML/ID3 metadata, levels, UCS categories.
- Optional local AI: search by description, find similar, tag pools (image–text model, trained on
  your tags, or Gemma via Ollama), review queue.
- Requires Python 3.11+.

## Earlier versions (0.1 – 0.5)
- Fast virtual grid for 100,000+ images, selection separate from focus, viewer, undo for selections,
  tags and moves.
- Dates kept and resolved from EXIF/XMP/PNG/file names, with the source shown. Metadata including AI
  generation parameters.
- Hierarchical tags with hotkeys; tag groups (subjects, projects, status, source).
- Safe moves with preview and undo; move rules with date tokens.
- XMP sidecars and keyword import; live folder watching; browsing and pinning any folder.
- Backups to disks and the cloud (rclone: Google Drive and others, several accounts), spread
  over several targets, original or tag-folder layout, verified, restorable.
- Install / update scripts with their own environment and a vulnerability check.
