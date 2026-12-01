# Kurator

[![DOI](https://zenodo.org/badge/github/1443489136.svg)](https://doi.org/10.5281/zenodo.24717200)

A fast, local asset manager for artists and game developers - and for researchers' pictures,
scans and recordings. Browse thousands of sketches, renders, icons, textures and sounds, then tag,
sort and move them comfortably. Every file keeps its **original date and metadata**.

> Status: **v0.21 (alpha).** Browsing, tagging with groups (subjects, projects, status, source), safe
> moving, copying, renaming and deleting with undo, move rules, XMP sidecars, live folder updates,
> backups to disks and to the cloud (Google Drive and others via rclone), vector/document/art-app
> previews, sound files with a **waveform view, loudness, tempo and key**, 3D models (previews and a
> 3D viewer with matcaps and cavity, **Inspect: UV layout, texel density, scale and mesh checks**),
> **Blender files: material report and renders**, video,
> projects you work inside, similar images, version stacks, colour and shape filters, a timeline,
> sprite sheets and texture atlases, a **lit preview for 2D art with normal/glow/depth maps**, **print
> output previews (separations with spot colours and overprint, screen printing, ink limit, proofing,
> PDF boxes)**, **Unity sprite import
> settings**, **Basis Universal KTX2 textures**, **OpenEXR with render passes, an HDR view and HDRIs
> (also as light in the 3D viewer)**, **PDF page browsing**, **TIFF pages,
> pyramids and scientific data**, **Photoshop layers (PSD / PSB)**, **source / author / licence** per
> file, **lists of files (CSV / JSON) with SHA-256 checksums and verification**, **read-only folders**
> for archives, **training-dataset export**, recording plans and sessions from a phone, a **right-click menu with Open with**
> (also sounds as one REAPER project, pictures as layers in Krita), sounds to and from
> **[SFX Workbench](https://eigensoundlab.github.io/SFXWorkbench/)**, a **desktop app** for Windows,
> macOS and Linux that **installs Kurator by itself**, update notices, optional **Playhead analysis**
> of sounds, and optional local AI (search pictures *and sounds* by description, find similar, tag
> suggestions from a pool you choose, Ollama or any OpenAI-compatible vision server) work.
> See the [Roadmap](#roadmap) and the [Changelog](CHANGELOG.md).

**Author:** Daniel Sandner. See [eigensound.com](https://eigensound.com/) (sound research) and
[sandner.art](https://sandner.art/) (AI/ML techniques for art and science).
**License:** [Apache 2.0](LICENSE). **Repository:** https://github.com/eigensoundlab/kurator

## Install and run

**The easiest way: the desktop app.** Download the installer for your system from the
[latest release](https://github.com/eigensoundlab/kurator/releases/latest) (*Assets*: Windows
`…_x64-setup.exe`, macOS `…_universal.dmg`, Linux `….AppImage` or `.deb`), start it and click
**Install Kurator**. The app gets its own Python and everything Kurator needs (about 80 MB, a few
minutes) - no Python, Terminal or scripts. Later versions update with one button. See
[docs/desktop.md](docs/desktop.md).

**With Python, or from a clone of this repository:**

You need **Python 3.11+** (3.12+ recommended; on Windows it's needed to read file creation dates).
Python 3.10 reached its end of life in October 2026 and is no longer supported.
Kurator installs into its **own virtual environment** in `.venv`, so your system Python and its
packages are never touched.

| | Windows | Linux / macOS |
|---|---|---|
| Install (or repair) | double-click `install.bat` | `./install.sh` |
| Start | `kurator.bat` | `./kurator.sh` |
| Start with a folder | `kurator.bat --library "D:\Art"` | `./kurator.sh --library ~/Art` |
| Update | `update.bat` | `./update.sh` |
| Add the optional AI features | `install.bat ai` | `./install.sh ai` |
| Add the optional 3D add-on | `install.bat 3d` | `./install.sh 3d` |
| Start over with another Python | `install.bat fresh` | `./install.sh fresh` |

- **Install** creates `.venv`, installs the **newest compatible versions** of all dependencies, then
  runs [`pip-audit`](https://pypi.org/project/pip-audit/) to check them for known vulnerabilities
  (`tools/audit_deps.py`: every installed package except Kurator itself, which isn't on PyPI).
- **HEIC and PDF support** (pi-heif, pypdfium2) and the add-ons are ready-made packages, added one
  at a time: when one has no build for your Python or system yet - a brand-new Python (3.15 when it
  came out), or pypdfium2 on macOS older than 13 - Kurator is installed without it and the end of the
  install says what is missing, why, and how to get it. The installers pick the newest Python with
  builds for everything (3.14 before 3.15). On a Mac, macOS stands in: it decodes HEIC itself (`sips`)
  and Quick Look makes PDF previews (without page navigation).
- **Update** does `git pull` (if you cloned the repository) and then the same upgrade + audit. Once
  the AI features are installed, updates keep them. **Kurator tells you when a newer version is
  out** (*⬆ Kurator 0.21.0* in the status bar: what is new, how to update; the desktop app updates
  with one button). It asks GitHub once a day - the only request it makes on its own; ⚙ Settings
  → *Updates* turns it off.
- **`ai`** adds PyTorch and open_clip (2–3 GB). On Windows with an NVIDIA card, the script installs
  the CUDA build of PyTorch (the default one from PyPI is CPU-only there) and checks that the GPU
  works. On Linux the default PyTorch already includes CUDA; on Apple Silicon it uses Metal.
- **`3d`** adds DracoPy and Pixar's usd-core (about 60 MB) to read **Draco-compressed glTF** and
  **binary USD** (`.usd`, `.usdc`, USDZ with binary content). Both run in a separate process (see
  Security). Meshopt-compressed glTF needs nothing extra.
- Get the code with `git clone https://github.com/eigensoundlab/kurator` or download a release ZIP.

**Desktop app:** Kurator in its own window instead of a browser tab, with real file drops (also of
folders), dragging files out into other programs and the system's right-click menu. On a computer
without Kurator it **installs Kurator itself** (its own Python included); otherwise it starts and
stops the Kurator you installed with the scripts above. Installers for Windows, macOS (10.15 and
newer) and Linux are attached to the releases; see [docs/desktop.md](docs/desktop.md). The browser
works just as well - the app is optional.

The browser opens at `http://127.0.0.1:8765/`. Library folders are remembered, and you can add more
from the sidebar: type or paste a path and press *Add*, or press *Add…* with the field empty to
click through your folders. Upgrading keeps your catalog: it is migrated automatically, nothing is re-indexed.

| Option | Meaning |
|---|---|
| `--library PATH` | add a library folder (repeatable) |
| `--data-dir PATH` | catalog + thumbnail cache location (default: `%LOCALAPPDATA%\Kurator`, `~/Library/Application Support/Kurator`, `~/.local/share/kurator`) |
| `--port N` | default 8765 |
| `--workers N` | indexing processes (default: CPU cores − 1) |
| `--no-scan` | don't rescan on start |
| `--no-watch` | don't watch folders for changes (use *Rescan* instead) |
| `--no-ai` | don't offer the AI features even if they are installed |

### Keeping the catalog up to date

**Only changed files are processed**, never the whole catalog:

- **Live:** Kurator watches your library folders. New, edited, renamed, moved and deleted images show
  up within a few seconds, and only the affected folders are re-checked. Copying 1,000 files results
  in one small update.
- **On start / Rescan:** every folder is compared with the catalog by file size and modification
  time. Unchanged files cost one quick check each (about 3,000 files in 0.1 s). Only new or edited
  files are decoded again.
- An **edited** file keeps its tags and gets a new thumbnail. A file **moved or renamed in
  Explorer** gets its tags back automatically (matched by content).
- Network shares and some file systems don't report changes. Use *Rescan* there. The ⚙ Settings
  dialog shows which folders are watched.

**Quitting:** close the window, or press Ctrl+C in it. Kurator stops within a second or two, even in
the middle of indexing: what's done is saved, the rest continues at the next start. (Windows then
asks *Terminate batch job (Y/N)?*; either answer is fine.)

**Your files are never modified** by indexing, browsing or tagging. Files only change place when you
use **Move to…**, which shows a preview first and can be undone. Removing a library folder only
removes it from the catalog.

## What it does now

- **Indexes in parallel** (one process per core) and shows thumbnails **immediately**: anything on
  screen that isn't indexed yet gets its thumbnail on demand, first.
- **Many formats** with previews, including vector files, PDFs, art-app documents and sound (see
  [File types](#file-types-and-the-type-filter)).
- **Dates:** each file gets the most trustworthy date, and the app remembers where it came from:

  | Source | Badge |
  |---|---|
  | EXIF DateTimeOriginal, XMP CreateDate, Krita document date, PNG "Creation Time", .xmp sidecar | `IN FILE` |
  | EXIF DateTime (last save) | `SAVED` |
  | Date in the file name (`2019-04-12 …`, `IMG_20190412_…`, `Screenshot 2021-11-03 at …`) | `FILENAME` |
  | File system created / modified time | `GUESS` |

  The *Guessed dates only* filter lists the files whose date could be lost when copying, so you can
  fix them before moving anything.
- **Metadata kept and shown:** EXIF (camera, software, artist…), XMP, PNG text chunks, and **AI
  generation parameters** (A1111/Forge/Fooocus `parameters`, ComfyUI `prompt`/`workflow`, InvokeAI,
  NovelAI).
- **Folder tree** with counts, *include subfolders* toggle, name search, type filter and sorting by
  date, name, folder, type, size or dimensions.
- **Browse any folder** on any drive (sidebar *Browse*: type or paste a path and press *Open*, or
  *Open…* with the field empty to click through your folders) without adding it to the library. Only that folder's files are catalogued, and it is forgotten after 14 days unused.
  **+ Add to library** in the path bar indexes it with all subfolders, reusing work already done.
- **Pinned folders**: ☆ on any folder (library or not) puts it at the top of the sidebar.
- **Drives by name:** *Browse* and the folder picker show a drive's label, as Explorer does -
  *S980Pro2Tb (G:)*, *Local disk (C:)*, a network share as *art (\\nas) (Z:)*.
- **Animated GIF / WebP / APNG** play in the viewer, in the side panel, and on hover in the grid
  (toggle with *▶ Hover*). There are no licence issues: the GIF patents expired in 2004 and WebP is
  BSD-licensed.
- **Show in Explorer / Finder** and **Open folder here** from the side panel.

### File types and the type filter

The **All types ▾** button in the toolbar opens a list of every supported extension, in groups,
with checkboxes and presets (*Finished images* = JPG/PNG/WebP, *Work files*, *Vector*, *Audio*…).
Nothing ticked means all types. The choice is remembered.

| Group | Extensions | Preview |
|---|---|---|
| Images | jpg jpeg jfif jpe png webp gif bmp **tif tiff** avif **heic heif** jp2 j2k jpx qoi ico icns pcx sgi rgb ppm pgm pbm pnm | full (HEIC via pi-heif, decode only); TIFF: pages, pyramids, 16/32-bit and float data ([below](#tiff-and-photoshop-files)) |
| Work files | **psd psb** (merged picture and layers), kra, ora, **procreate**, **clip** (Clip Studio), afphoto, xcf, sai, sai2, mdp, pdn | the embedded preview the app saved; Affinity/SAI/… show a card unless Windows has a thumbnail for them |
| Vector | **svg svgz** (resvg), **ai** (PDF-based Illustrator files), **eps** (embedded preview; Ghostscript 10.08+ if installed), **cdr** (embedded thumbnail), afdesign, fig, sketch, xd | rendered or embedded |
| Documents | **pdf** (first page; the viewer pages through all of them, pdfium), **ps** (PostScript: Ghostscript 10.08+ if installed; pages in the viewer), **indd** (XMP thumbnail), afpub, sla | first page / embedded |
| Game textures | tga, dds, blp, **ktx2**, **exr**, **hdr** | full; KTX2: uncompressed, BC1–7, **Basis Universal ETC1S and UASTC** (Kurator's own decoder), ETC2/EAC and ASTC (3D add-on), Zstd/zlib supercompression, newer Basis formats through the `basisu` tool if installed; OpenEXR (every compression, multi-part, passes; [below](#hdr-pictures-openexr-passes-and-hdris)) and Radiance HDR tone-mapped |
| Video | **mp4 m4v mov webm ogv** (play in Kurator), mkv avi wmv flv mpg mpeg m2ts mts ts 3gp mxf vob | a frame + hover scrubbing (needs ffmpeg) |
| 3D models | **glb gltf obj fbx stl ply dae 3mf 3ds off usda usdz vox**, **usd usdc** (3D add-on), **blend** (also .blend1), ma mb max c4d ztl zpr abc 3dm skp lwo hip spp sbs sbsar | rendered by Kurator / Blender's saved thumbnail / embedded (3MF, SketchUp, Cinema 4D R20+) / Windows |
| Audio | wav, mp3, ogg, oga, opus, flac, m4a, aac, aif/aiff/aifc, caf, w64, rf64, wma | waveform |

- **Licences:** everything is permissively licensed (pdfium BSD/Apache, resvg MIT, libheif via
  pi-heif LGPL as a separate library, libsndfile LGPL as a separate library, tifffile and
  imagecodecs BSD, psd-tools MIT). There is no GPL code.
  CorelDRAW, Affinity and InDesign files are never parsed beyond their embedded previews.
- **Basis Universal textures:** ETC1S and UASTC need nothing extra. The newest Basis formats
  (UASTC HDR, XUASTC) and HDR ASTC need the official `basisu` tool from the Basis Universal
  releases on GitHub. Put it on the PATH, or set `KURATOR_BASISU` to its path.
- **Windows thumbnails:** for formats Kurator cannot read itself, it asks Windows for the thumbnail
  that the installed application provides (e.g. Affinity, CorelDRAW), if any.
- SVG files are shown sandboxed (no scripts), even in the viewer.
- SVG sizes in mm, cm, in or pt (Inkscape's default) render correctly. A drawing whose page has no
  size (width 0) shows everything it contains. **⚙ Settings → SVG: show all objects** grows the
  page of every drawing to take in objects lying outside it, in previews and in the viewer. In the
  viewer, right-click → *Show what is outside the page* switches between the two for the session.

### Sound files

Sound files sit in the same grid as images, with a **waveform** as the thumbnail and the length in
the corner. The side panel has a player and shows length, sample rate, channels, bit depth, **peak and
RMS level**, tags (ID3, Vorbis, MP4), **Broadcast WAV** (bext: description, originator, date,
time reference) and **iXML**. A UCS category in the file name (`DOORWood_Creak…`) is recognised.
The BWF origination date counts as the file's date.

**Sounds play when you click them or move onto them with the arrow keys**, like in sound-library
apps, so you can audition a folder quickly. The **♪ Auto-play** switch in the status bar (shown when
the view has sounds) or **P** turns this off; then Space plays.

| Key / mouse | |
|---|---|
| Click, arrow keys | select and play |
| ▶ on a waveform | play / stop without changing the selection |
| Space | play / stop the focused sound |
| P | auto-play on / off |
| O | open in your audio editor |

**Waveform view:** clicking a sound shows its waveform with a **playhead** in the side panel; Enter
(or double-click) opens it full size with a time ruler. Click anywhere to play from there, drag to
scrub, use the wheel to zoom into a part, **Shift+wheel** (or a sideways swipe) to move along it, and
double-click to see the whole sound again. The menu in the corner switches between styles:

| Style | Shows |
|---|---|
| Peak + RMS | the classic look: peaks, with the average level inside |
| Min / max, clipping | exact sample extremes; samples at full scale are marked red |
| Level (dB) | a logarithmic scale from −60 to 0 dBFS with guides, so quiet tails are visible |
| Stereo lanes | each channel in its own lane |
| Spectrogram | frequencies over time (log scale up to 10 kHz) |

| Playhead analysis | optional, see below |

The choice is remembered.

**Rows for long sounds:** the **Rows** menu next to the style menu sets a row height (in the viewer
320 to 80 px, in the side panel 140 to 64 px). A long sound then wraps onto as many rows as fit, like
lines of text:
- every row covers the same time, starting at round times (5 s, 10 s, 30 s, 1 min, 5 min…), and has
  its own time ruler in the viewer; the menu's tooltip says how many rows there are and how long each is;
- every row holds at least 5 seconds, so short effects stay on one row;
- clicking, selecting (also across rows), hovering, zooming and the playback cursor work on every row,
  in every style, the spectrogram and Playhead analysis included;
- *One row* is the full-height view of earlier versions. The panel and the viewer remember their own.

In the side panel, **drag the bottom edge** of the sound preview to make it taller or shorter;
double-click the edge to go back to the normal height.

When rows or zoom need more detail than the whole-sound overview has, the part on screen is read
again, finer: the waveform down to single samples, the spectrogram with the same colours as the
overview. Spectrograms cover the whole sound, however long (M4A, AAC and WMA: 10 minutes per
picture; zoom in for the rest).

**Playhead analysis (optional, experimental).** [Playhead](https://github.com/eigensoundlab/playhead)
is an analysis library by the same author. It describes a sound with more than a waveform:
- curves for loudness, activity, arousal, harshness, tension and spectral surprise;
- sound events with Schaeffer-style types (impulse, iterative, sustained; tonal or noisy);
- beats, downbeats and sections for music;
- descriptors borrowed from other fields: impulsiveness (spectral kurtosis), time arrow,
  burstiness, and decay and material class.

The method is described in Sandner, D. (2026), *Playhead Beyond the Waveform: Cross-Field
Descriptors for Sound Design* [Preprint], Zenodo,
[doi:10.5281/zenodo.24008128](https://doi.org/10.5281/zenodo.24008128).

- **Switch it on** in ⚙ Settings → Sounds → *Playhead analysis (experimental)*. It is off by
  default. While it is off, Kurator behaves as before.
- **View:** *Playhead analysis* in the waveform's style menu. The sound is analysed in the browser
  (a module worker, so the page stays responsive). Expect about half a second for a short effect
  and 3–4 s per minute of music.
  - Sounds over two minutes are analysed at 22.05 kHz mono; only the first 10 minutes are
    analysed.
  - Kurator decodes the sound, so every format it reads works (also AIFF, WMA and others the
    browser can't open).
  - Results are kept in the data folder, keyed by the file and the Playhead version, so a new
    Playhead build analyses again.
- **Look ▾** next to the style menu chooses how Playhead draws the analysis: its ready-made looks
  (*Sound character* and *Hits and surprise* for effects, *Structure* and *Rhythm* for music…).
  Looks a sound can't use are greyed out. *Custom…* takes a look code such as
  `wave,sections,lane:structureNovelty~signed,lane:localPulse,ticks:downbeats`.
  - Views of rhythm and form (Playhead 0.3.0) in place of the waveform: *Tempogram* and
    *Repetition* for music, *Modulation spectrogram* and *Curve rhythms* for any sound.
  - The *Bar raster* (a row per bar, top to bottom) folds time into rows, which the viewer's
    cursor, selection and rows can't follow, so it is offered for the grid thumbnails only.
  - The legend beside the strip comes from Playhead.
  - *Tell us if this helps* opens a short form in the Playhead repository with the look filled in.
    Nothing is sent from Kurator.
- **Side panel → Playhead:**
  - effects: events and their types, decay and material, time arrow, burstiness;
  - music: tempo, the section letters (e.g. `ABACA`), loudness range.
  - *Analyse with Playhead* when there is no analysis yet. Opening the panel never starts one.
  - *Markers…* saves sections as regions and sound events, bar lines or onsets as markers: a
    REAPER Region/Marker Manager CSV, Audacity labels, or tab-separated like `playhead markers`.
- **Analyse many sounds** (⚙ Settings → Sounds → *Analyse sounds…*, or in **Look ▾**): the sounds
  not analysed yet, the current view, or all of them again.
  - With the **Playhead command line** installed (`playhead` on the PATH, or the environment variable
    `KURATOR_PLAYHEAD` pointing to it), Kurator runs it in the background, a few sounds at a time,
    and feeds it the samples it decodes. The dialog can be closed meanwhile.
  - Without it, the browser analyses them one after another (keep the tab open).
- **Look ▾ → Sound character** filters analysed sounds: *Hit-like* / *Swell-like* (time arrow),
  *Bursty* / *Regular*, *Metal-like* / *Glass-like* / *Damped*, *Long ring* / *Short decay*,
  *Tonal* / *Noisy*, *Harsh* and *Impulsive* (the top quarter of your analysed sounds), *Steady beat*,
  *Sections*, *Analysed* / *Not analysed*. Choices in one line are alternatives; lines combine. The
  tooltips give the exact rule.
- **Sort by** *Harshness*, *Impulsiveness*, *Ring time*, *Burstiness* or *Loudness range* (sounds
  without a value go last; ring time only where Playhead trusts its decay estimate).
- **Playhead strips as thumbnails** (⚙ Settings → Sounds, with a look of your choice, the bar raster
  included): analysed sounds show a small Playhead strip in the grid instead of the waveform.
- Kurator draws only through Playhead's own `drawStrip()`, so a new Playhead build changes the look
  by replacing one file (`kurator/static/js/vendor/playhead-core.mjs`, see the README there).
  The usual waveform styles stay the default.

**Loudness, tempo and key:** every sound gets its integrated **loudness (LUFS, ITU-R BS.1770 /
EBU R128)** and its loudest moment. Sounds of 8 seconds and longer also get an estimated **tempo
(BPM)** and **key**, shown as *estimated* in the side panel (they are guesses from the audio, like in
DJ software). Sort by *Length*, *Tempo* or *Loudness*, and filter by tempo, key and length in
**Look ▾**.

**Cut a region out:** in the full-size view, **drag** across the waveform to select a region
(Shift+click moves its nearer edge). The bar under it plays the selection (**Space**), loops it,
zooms to it, and **Save as new file…** (**E**) writes it as a new sound next to the original or into
any folder: WAV 16/24/32-bit float, FLAC, Ogg Vorbis, MP3 or the original's format, with short
equal-power fades against clicks and optional peak normalising. The original is never changed.

**Long sounds are orange:** anything from 30 seconds up (music, ambiences, dialogue) gets a warm
orange waveform, short effects stay blue, so the two are easy to tell apart at a glance.

Formats the browser cannot play (AIFF, CAF, WMA…) are still indexed and shown; *Open* plays them in
your default application. Reading M4A/AAC/WMA needs `ffmpeg` on the PATH; without it they're listed
without a waveform.

### AI tagging and search (optional, all local)

Install with `install.bat ai` / `./install.sh ai`, then use the **AI** button. Nothing is uploaded:
the models run on your computer. The first use of a model downloads it once from Hugging Face.

1. **Prepare images and sounds.** Kurator computes a compact "fingerprint" (an embedding from
   **SigLIP 2**) for each image, from the thumbnail cache, and one from **LAION CLAP** for each
   sound (from up to three 10-second windows). It is done once per file; a GPU makes it many times
   faster than a CPU. Choose *fast* (Base, 0.4 GB), *better* (Large, 1.8 GB) or *best* (So400m, 4.5 GB;
   fine on a 16 GB card) for images, and the CLAP model (general sounds and music, or music and
   speech, 0.8 GB) or *off* for sounds.
2. **Search by description:** type `?` and a description in the search box, e.g.
   `?pencil sketch of a dragon with wings` or `?rain on a tin roof`, `?wooden door creak`,
   `?sad solo piano`. Pictures and sounds come in one list, best first (each ranked by how much it
   stands out among its own kind).
3. **Find similar:** select an image or a sound and press **S** (or *≈ similar* in the panel).
4. **Tag pools** answer the question "which of *these* tags fits?". A pool is a set of tags the AI
   may choose from (e.g. *human / robot / creature / icon* for a characters folder). It never
   invents other tags. For each pool you choose:
   - **Mode:** one tag per image (human *or* robot) or several allowed.
   - **Method:**
     - *Image–text model*: works right away, no examples needed. Short descriptions per tag
       ("a pencil sketch of a person; a character turnaround") help a lot with sketches.
     - *Learn from my tags*: trains a small classifier on the images you have already tagged with
       the pool's tags (a few dozen per tag are enough) and reports its accuracy. Retrain any time;
       it takes seconds. Sub-tags count for their parent.
     - *Vision-language model*: asks a local vision model such as Gemma 3 or Qwen-VL with a fixed
       answer list, so it can only answer with your tags or "none of these". It can also write a
       **caption** per image (for training datasets). The model runs in **Ollama**
       (`ollama pull gemma3:12b`) or any **OpenAI-compatible server**: llama.cpp's `llama-server`
       (with `--mmproj`), LM Studio's local server, vLLM, LocalAI, Jan. Choose it under
       *AI → Vision model server* (address, optional API key, *Check*).
   - **Run on** the selection or the current view. In *one tag per image* mode, images that already
     have a tag from the pool are skipped.
5. **Review.** Suggestions are not tags until you accept them. They show as hollow dots in the grid
   and as dashed chips in the panel. *Review them* shows only images with suggestions; select and
   press **A** to accept or **Shift+A** to reject. Rejections are remembered, so the same wrong
   suggestion doesn't come back, and they teach *Learn from my tags* what a tag is not. You can also
   accept all suggestions above a score. Accepted tags are marked ✦ and can be undone with Ctrl+Z.
6. **Training datasets** (*AI → Training dataset → Export…*, works without the AI add-on too):
   - the selection or the view becomes pictures with caption `.txt` files and a `metadata.jsonl`.
     This is the layout kohya-ss, OneTrainer, ai-toolkit, SimpleTuner and diffusers read.
   - **Captions:** the AI captions, tags (choose the tag groups), or both, with an optional
     trigger word.
   - **Duplicates:** identical files and near-duplicates go in once (the biggest copy).
   - **Size and format:** optional downscaling, PNG/JPEG/WebP, transparency kept or flattened.
   - **Split:** train/validation with a seed.
   - `kurator_dataset.json` records every file's origin, caption, source, author and licence.

Embeddings are stored in `embeddings.db` (one per image content and model; duplicates share one),
next to the catalog.

### Video

Videos are catalogued like everything else, with their **recording date** (phones and cameras store
it in the file), length, resolution, frame rate and codecs.

- **Thumbnails** show a frame and the length. **Move the mouse across a video** in the grid to run
  through 8 frames of it (hover scrubbing, uses the *▶ Hover* switch).
- **Enter** plays MP4 (H.264), WebM, Ogg and most MOV files in the viewer: Space pauses,
  Shift+← → jumps 5 s, ← → go to the next file. Other formats (MKV, AVI…) open in your player with
  **O**.
- Previews need **ffmpeg** (free): on Windows `winget install ffmpeg`, on macOS `brew install ffmpeg`,
  on Linux your package manager. Restart Kurator, then *Rescan*. Kurator finds it on the PATH, or set
  `KURATOR_FFMPEG` to its folder. Without ffmpeg, Windows still shows its own video thumbnails, and
  MP4/MOV files still get their length, size and recording date.
- Big videos are read in chunks, never loaded into memory as a whole.

### 3D models

3D files are catalogued like images: tag them, move them, back them up, filter with the **3D models**
group of the type filter.

- **Previews** are rendered by Kurator itself (no Blender or other 3D software needed): a 3/4 view with
  flat shading and outlines, **with the base-colour textures** of glTF/GLB, OBJ and FBX models
  (embedded or next to the model), material colours, vertex colours and MagicaVoxel palettes. A
  million triangles take a few seconds, once. Big models take turns while indexing (two or three
  at a time; `KURATOR_HEAVY_JOBS` changes that), so many processor cores no longer run out of
  memory; if memory still runs short, the preview is made with fewer triangles and the file is
  tried again on the next scan.
- **Blender** files show the thumbnail Blender saved with the file (Blender 2.5 to 5.x, also
  compressed files and `.blend1` backups), plus the number of objects, meshes and materials.
- **3MF** files from slicers and CAD keep their own thumbnail; **SketchUp** files their embedded
  preview. **Cinema 4D** files (R20 and later) show the viewport preview C4D saves in the file, on
  every system and without Cinema 4D installed; files saved without one, and older files, keep a
  card. Maya, 3ds Max, ZBrush, Alembic, Rhino and Substance files show the thumbnail Windows has
  for them (when the application is installed), or a card.
- **3D viewer:** Enter or double-click opens a live view: drag to turn, right-drag (or Shift+drag) to
  move, wheel to zoom, 0 or double-click to reset. ← → go to the next file as usual. A progress
  bar shows while a big model loads; **← Back** (top left) or Esc returns to the grid.
  - **Textures:** base colour, normal, emissive, occlusion and metal/roughness maps (glTF; OBJ
    `map_Kd`, `map_Bump`/`norm`, `map_Ke`…; FBX diffuse, normal and emissive textures, also
    embedded ones). PNG, JPEG, WebP, TGA, DDS, TIFF, BMP, PSD, KTX2 (also Basis Universal, glTF
    `KHR_texture_basisu`), EXR and HDR textures work. The
    geometry shows first, the textures follow.
  - **View:** *Lit*, *Base colour (flat)*, *Clay* (no textures), *Matcap*, *Random colours* (one per
    part), *Normals*, *UV checker*. Click a map in the list to see only that map on the model.
  - **Matcaps** (Clay, Studio grey, Red wax, Jade, Skin, Chrome, Toon; **M** goes through them) and
    **Cavity** (**C**: ridges lighter, hollows darker, from the surface's curvature) - as in
    Blender's solid view. A right-click that doesn't move the model opens the menu with all of these.
  - **Lights:** Studio, Sun and sky, Rim light, Headlight, Soft - and **the HDRIs in your library**
    (2:1 EXR / HDR panoramas): the model is lit from every direction, reflections follow each
    material's roughness, and *Show it behind* puts the HDRI in the background. **Alt+drag** turns
    the lights or the HDRI, **L** switches to the next. *Smooth* uses the file's normals; *DirectX
    normals* flips the green channel of normal maps made for DirectX/Unreal. glTF metallic and
    roughness factors count, so a chrome ball looks like chrome.
- **Inspect** (side panel, for 3D models; opening it checks every triangle - a big model takes a few
  seconds): what game and production pipelines trip over.
  - **Mesh:** closed or not, open edges (holes, or an open surface's border), non-manifold edges,
    neighbours facing opposite ways, triangles whose normals point against their winding,
    degenerate triangles, loose parts.
  - **Scale:** the bounding box in the file's units (glTF and Blender: metres; FBX and 3MF say), with
    a warning when the size is far from what an object usually is.
  - **UVs:** islands, mirrored islands, overlapping UV area (fine for mirrored or stacked parts;
    lightmaps and baking need unique UVs), space used, UVs outside 0-1 and UDIM tiles, triangles with
    no UV area - and the **UV layout over the material's texture**, overlapping triangles red,
    mirrored blue.
  - **Texel density:** texture pixels per metre (and per cm) with each material's own base colour
    texture (1024 px assumed without one): the median and the spread over the surface.
  - In the 3D viewer, **I** (or the View menu) colours the **problems** on the model - each triangle
    exactly; choose everything, overlapping UVs, mirrored UVs or mesh problems - then the **texel
    density** as a heat map (blue fewer, red more pixels than the model's median or a target of
    256-4096 px/m) with a fine checker that shows stretching.
- **Textures assigned or not:** the side panel lists the maps a model uses, in red the ones that
  aren't found. Textures referenced with a path from another computer (`C:\Users\artist\...`) or
  another extension are looked up by name next to the model and in `textures/`, `Textures/`,
  `maps/`, `materials/`. **Look ▾ → 3D models** filters *with textures*, *without textures* and
  *textures missing on disk*.
- **Blender files in 3D:** when Blender is installed (found on the PATH, in the usual install
  folders, or via `KURATOR_BLENDER`), Enter on a `.blend` file converts it once in the background
  to glTF and shows it in the 3D viewer; later views are instant. Blender runs with
  `--disable-autoexec`, so scripts stored in a .blend file never run.
- **Materials** (button in the viewer, or right-click): what each material of a `.blend` is made
  of - image textures (size, packed, **missing** files), procedural nodes, plain values - and what
  the 3D view shows of it: glTF carries image textures and values, so procedural inputs say *not in
  the preview - bake it to a texture*, and textures through a Color Ramp or similar *the preview
  shows the plain texture*. Also the meshes as exported (triangles, vertices, **UV maps**, modifiers),
  camera, lights and world.
- **◐ Render** (or right-click → *Render in Blender*): a picture made by Blender, with procedural
  materials, the file's lights and world, from the file's camera (or a three-quarter view of
  everything visible; untick *From the file's camera*). **EEVEE** is quick and needs a graphics card
  (without one Cycles renders instead); **Cycles** is path traced and slower. Files without lights
  get a neutral studio on a clear background. The render shows in place of the 3D view (zoom, pick
  colours; Esc or ⟲ 3D goes back), is kept for the next time, and *Save the render as a picture*
  puts a PNG next to the `.blend` (Ctrl+Z deletes it).
- **Texture sets:** maps named like `rock_albedo.png`, `rock_normal_4k.png`, `rock_roughness.png`
  are recognised as one set. The side panel shows the set (click a map to jump to it), the files a
  model uses (OBJ materials and textures, glTF buffers and images, textures named in FBX/3DS/DAE),
  and the models that use a texture.
- **Side panel:** triangles, vertices, dimensions and units, meshes, materials, animations, the
  application that wrote the file, and the **texture files** the model uses. FBX, COLLADA and 3MF
  creation dates count as the file's date.
- **Compressed glTF:** meshopt (`EXT_meshopt_compression`, e.g. from gltfpack) is decoded by Kurator
  itself; **Draco** (`KHR_draco_mesh_compression`) and **binary USD** need the optional 3D add-on
  (`install.bat 3d`). Without it they're listed with a card and a note saying so.
- **Turntable on hover:** move the mouse across a 3D thumbnail and the model turns (12 views, made
  while indexing; uses the *▶ Hover* switch like videos). `KURATOR_TURNTABLE=0` skips them.
- Very dense models are simplified for previews (vertex clustering: the surface stays closed).
- `.obj` files that are compiled program code (Visual Studio and other compilers use the same
  extension) are recognised and shown as *program code, not 3D*; inside code projects their
  `obj/` folders aren't indexed at all.

### 2D art with normal, glow and depth maps

Sprites and illustrations for 2D lighting (Godot, Unity 2D lights, Sprite DLight, Laigter) come with
companion maps: `hero.png` + `hero_normal.png`, `hero_glow.png`, `hero_ao.png`, `hero_depth.png`,
`hero_sky.png`… Kurator recognises them when they sit in the same folder and have the picture's
proportions:

| Suffix | Used as |
|---|---|
| `_normal` `_nrm` `_n` | normal map (lighting) |
| `_glow` `_emission` `_emissive` `_e` | glow: shines with a soft halo |
| `_ao` `_occlusion` | ambient occlusion |
| `_depth` `_height` `_parallax` `_p` | depth: parallax, and lighting when there's no normal map |
| `_specular` `_spec` `_s` | shine |
| `_sky` `_bg` `_background` | a layer behind the picture |
| `_diffuse` `_albedo` `_color` | the picture itself (when there's no plain `hero.png`) |

Other suffixes count as extra layers when they match the picture's size exactly, but never version
names like `_v2`, `_final` or `_old`.

- The side panel shows **2D maps** (click one to jump to it), **☀ lit preview**, and **▤ stack
  maps** (the grid then shows only the picture, with its maps stacked under it).
- In the viewer, **☀ Lit** (or **L**) turns on the lit preview: a point light follows the mouse,
  the normal map shapes the light, glow shines, AO darkens the ambient light, the depth map shifts
  the picture as the mouse moves, a sky/background layer sits behind it. Sliders for light height,
  reach, ambient, glow and parallax; warm, white, cool or torch light; *Flip green* for DirectX
  normal maps. The tabs show each map on its own.

### Projects: work inside one

A project (*Game A*, *Client B*, *Artbook*) is a container that can span all your library folders.
Pick it in the **project switcher** at the top left (or click it under *Projects* in the sidebar)
and Kurator works **inside** it: the folder tree shows only folders with project files, tag counts
are counted inside the project, and every filter (folders, tags, types, dates, search, AI search)
narrows the project down. Click the project again, or × in the path bar, to leave it.

**What belongs to a project:**

- **Files you add by hand:** drag selected images onto the project (sidebar, tag bar or the
  project chip in the path bar), press **+**, use the project's hotkey (1–9) or click it in the tag
  bar.
- **Its own hotkeys** (*Edit…* → *Hotkeys in this project*): a tag set for the project. While it is
  open, keys 1–9 apply the project's tags instead of the global ones (e.g. *1 Characters, 2 Props,
  3 Backgrounds* for a game, *1 Sketch, 2 Final* for a book); keys left on *global* keep their usual
  tag. The tag bar and the sidebar show the keys that apply now.
- **Its own settings:** with a project open, the Move / Copy, Resample, Join / sheet, Rename and
  Clean-up dialogs remember their settings and folders for that project (e.g. its delivery folder,
  its texture size), and its [quick destinations](#quick-destinations-d-then-19) replace the global
  ones.
- **Things it includes automatically** (*Edit…* on the project), kept up to date as you work:
  - **tags**: everything tagged *Creatures*, including *Creatures/Dragons*, now and later;
  - **folders**: everything in `D:\Game A\Concepts`, including new files;
  - **other projects**: *Game A* can include *Game A – DLC*, which keeps its own contents.

**Two modes**, switched in the path bar:

| Mode | Shows | Use it to |
|---|---|---|
| **In project** | only the project's files | browse, tag, sort and move what's in it; **−** takes the selection out |
| **Add from library** | the whole library, project files marked ◆ | find more files for it; **+** or dragging adds them |

Files that are in the project only because of an automatic rule can't be removed one by one; *Edit…*
the rule instead (Kurator says so when you press −). Undo (Ctrl+Z) works for adding and removing.
Move rules, backup folders (`{project}`), backup scopes and *No project* all count automatic members
too. XMP sidecars only list projects you added by hand.

A typical round: open *Game A* → *Add from library* → open a folder of new work → select → **+** →
back to *In project* → tag and sort.

### Exporting a project to a game

*Export…* on an open project copies its files into your game project, sorted by type:

| Layout | Goes to |
|---|---|
| Unity | `Assets/<Project>/Sprites`, `Textures`, `Models/<model>/`, `Audio`, `Video`, `_Source` |
| Godot | `assets/<project>/sprites`, `textures`, `models/<model>/`, … with lower-case names |
| Unreal | `SourceArt/<Project>/Textures`, `Meshes`, `Audio`, `Movies` (to import from) |
| By type | `<Project>/Images`, `Textures`, `Models`, `Audio`, `Video`, `Source`, `Documents` |

- **Models bring their textures and materials** (OBJ `.mtl` and maps, glTF buffers and images,
  textures named in FBX/3DS/DAE, a texture set named like the model) at the **same relative paths**,
  so they import with their textures.
- Optional subfolders by subject (`Sprites/Creatures/Dragons`), or only the selected files.
- **Preview first**, then copy. Run it again later: only new and changed files are copied. Identical
  files are copied once. A `kurator_export.json` lists every file and where it came from.
- Exports copy, never move. The destination can't be inside a library folder (the copies would
  be catalogued twice).

### Saved views, duplicates and similar images

- **☆ Save view** in the path bar remembers the current folder, project, tags, types, search and sort
  under a name in the sidebar (*Saved views*), e.g. "Game A – creatures without status".
- **Duplicates** (in the sidebar when there are any) lists files whose exact content exists in more
  than one place, next to each other. The side panel shows *Also in* with the other locations.
  **Clean up…** in the path bar keeps one copy of each: the one with the most tags, the oldest or
  newest, the shortest path, the one inside a folder you choose, or the one in the open project. The
  others go to the trash ([Deleting files](#deleting-files-del)), the kept copy can get their tags,
  and Ctrl+Z brings everything back. Only files in the view (or the selection) are removed; the copy
  that stays may be elsewhere, and the preview says so.
- **Similar images** (sidebar) groups pictures that look nearly the same: resized, re-saved as JPEG,
  slightly edited, exported twice. Groups are shown one after the other, every other group with an
  orange frame; choose *nearly identical*, *very similar* or *similar* in the path bar. It works inside
  the current folder, project and filters. (A 64-bit picture fingerprint is made while indexing;
  for an existing catalog Kurator makes them from the thumbnails the first time you open the view.)

### Look filter: colours, shape, size, transparency (and sounds)

**Look ▾** in the toolbar narrows any view:

- **Colours:** 12 hues plus black, gray and white. A picture matches when the colour covers a good
  part of it (pick several for *any of them*). The side panel shows each picture's main colours;
  click one to copy its hex code.
- **Shape:** landscape, portrait, square, panorama (2:1 and wider), tall (1:2 and taller).
- **Size:** at least 512 / 1024 / 2048 / 4096 px on the long side. **Has transparency.**
- **Sounds:** tempo from–to, key, length from–to (seconds).

The active look filters show as one chip in the path bar, are kept in saved views, and *Clear filters*
removes them. Colours of an existing catalog are filled in from the thumbnails in the background a
little after the start.

### Timeline

When the grid is sorted by **date**, a timeline appears on its right edge: years and months where
their pictures start, with a bar showing how many each month holds. Hover to see the month and count,
click to jump to the start of a month, drag to move through the years quickly.

### Version stacks

Sketch → lineart → colour, or v01 → v02 → final: **stack** them and the grid shows one item, the
newest on top, with ▤ and the number of versions.

- Select the versions and press **Ctrl+G** (or *Stack as versions* in the side panel). **Stack by
  name** finds the groups for you inside the selection, per folder: `hero_sketch`, `hero_lineart`,
  `hero_color`, `hero_v2`, `hero (1)`, `hero copy` belong together.
- Click **▤** on a thumbnail to see all versions, oldest first. The side panel lists the versions
  (click to jump) and has *put on top* to choose which one represents the stack.
- If a filter matches only an older version (e.g. a tag only the lineart has), that version is shown.
- **Ctrl+Shift+G** unstacks. *Stacks* in the toolbar switches between stacked and all files.
  Stacks only group what you see; files stay where they are.

### Compare

Select 2–4 images and press **C**: they appear side by side, and zooming (wheel) or moving (drag)
moves all of them together, so the same detail stays lined up. **S** (two images) switches to a
swipe view: one over the other, the divider follows the mouse. **0** fits, **1** is 100%, Esc goes back.

### Join images, contact sheets, sprite sheets and atlases (J)

**J** (or *Join / sheet…* in the status bar) works on the selection (or the whole view), in grid order:

- **Join images:** side by side, stacked, or in a grid; every image scaled to the smallest or largest
  height/width; gap; background colour or transparent; optional result width/height. PNG, JPEG or WebP.
- **Contact sheet:** A4/A3/A5/Letter/Tabloid (portrait or landscape, 100–300 dpi) or any pixel size;
  columns; captions (name, date, tags); title; page numbers; background. One PDF, or PNG/JPEG pages.
- **Sprites / atlas** (for games):
  - **Texture atlas:** the images packed tightly (MaxRects), transparent borders trimmed, padding and
    edge **extrusion** against bleeding, optional power-of-two size, maximum size and scale.
  - **Sprite sheet:** equal cells in a grid for animation frames (columns, a fixed cell size if you
    like). Animated GIF / WebP / APNG files are split into their frames.
  - Saves a **PNG and a JSON** file in the TexturePacker *JSON Hash* layout (frame rectangles, trim
    offsets, source sizes, and `animations` for frame groups), which Phaser, PixiJS, Godot and Unity
    importers read.
  - **Godot 4 resources (.tres):** a *SpriteFrames* resource with the animations (for
    AnimatedSprite2D, at the frame rate you set), and for atlases one *AtlasTexture* per sprite (trim
    margins included). Saved inside a Godot project, the paths are `res://` paths; elsewhere they
    are relative, so the files can be copied into a project together.
- A live preview shows the result before saving. New files never overwrite existing ones; save into
  a library folder and they appear in the grid.

### Resampled copies (I or "Resample…")

Smaller (or larger) versions of the selected pictures, as **new files**; the originals are never
changed.

- **Size:** longest side, percent, width, height, fit inside a box, or an exact size (the proportions
  may change, e.g. 512 × 512 textures). Quick choices: 50 %, 25 %, 4096 … 512 px, *Pixel art ×2 / ×4*.
  Pictures already smaller than the size are left out, unless *Also enlarge* is on.
- **Filter:** Lanczos (sharp), bicubic, bilinear, area average (smooth reductions), **nearest
  neighbour** for pixel art (whole pixels).
- **Format:** as the original (PNG, JPEG, WebP, TIFF, BMP, GIF, TGA; layered and other work files
  such as PSD, Krita, SVG or HEIC become PNG), or PNG / JPEG / WebP with a quality. 16-bit greys
  (height maps) stay 16-bit in PNG and TIFF.
- **Where:** next to the originals, in a subfolder next to each (e.g. `resampled/`), or in one folder.
  The name ending is yours: `_{w}x{h}` (default: `hero_512x256.png`), `@{pct}`, or nothing.
- Colour profiles and EXIF (with the original date) are kept, and the copy gets the original's file
  time, so it sorts next to it. Animated GIF / WebP / PNG keep every frame and its timing.
- In the library the copies appear at once with the original's **tags, source, author and licence**.
  It runs in the background with progress; **Ctrl+Z** deletes the copies again (only those you
  haven't changed since).

### Filters: how they combine

The path bar above the grid always shows what you're looking at: the project, the folder, and one
chip per filter (× removes it, *Clear filters* removes all but the project).

| Action | Result |
|---|---|
| Click a folder | That folder (and its subfolders if *Subfolders* is on). Tag filters stay. |
| Click a tag | **Everything with it**, in the whole library (or in the open project) |
| Ctrl+click a tag | Narrow the current view: *Icons* within this folder |
| Alt+click a tag or project | Hide items with it: everything **except** what's already in *Game B* |
| *No project*, *Untagged*… | What's left to sort (Ctrl+click: only in this folder) |

### Tags

- **Tag groups** keep different kinds of information apart:

  | Group | Example | Per image |
  |---|---|---|
  | **Subjects** (what it shows) | Creatures, Equipment/Weapons, Icons | any number |
  | **Projects** (where it's used) | Game A, Client B, Artbook | any number |
  | **Status** | concept, WIP, final | one (setting *final* replaces *WIP*) |
  | **Source** | own, reference, AI-generated | one |

  - Filters combine across groups: open *Game A*, then click *Icons* to get the icons used in Game A
    (see [Projects](#projects-work-inside-one) and [Filters](#filters-how-they-combine)).
  - Each group has its own "none" view: *Untagged*, *No project*, *No status*.
  - Finished projects can be **archived**: hidden from the tag bar, still searchable.
  - Folder layouts use the Subjects group. Projects, status and source are available as the
    `{project}`, `{status}` and `{source}` tokens in move rules and backup folders, e.g.
    `{project}/{tagpath}`.
  - In sidecars they become `Projects|Game A`, `Status|final`, etc., and are imported back into
    the right group.
- **Hierarchical tags:** `Creatures`, `Creatures/Dragons`, `Items/Weapons`. Filtering by a parent
  includes its children, and renaming a parent renames its children.
- **Hotkeys 1–9** add or remove a tag on the selection (or the focused image, or the image open in
  the viewer). Each new tag gets the next free hotkey; change it with ✎ in the Tags list. A project
  can have [its own hotkeys](#projects-work-inside-one) while it is open.
- **0 or Q** repeats the **last tag you used** (by hotkey, tag bar, T or dragging), so a tag without
  a hotkey is one key away while you sort. It is the first chip in the tag bar. In the viewer **Q**
  does it (0 fits the picture there).
- On keyboards that type letters on the number row (Czech, Slovak…) the number keys work without
  Shift.
- **T** opens a quick dialog to tag with any name; new names are created as tags.
- **Whole folders:** right-click a folder → *Tag the files in it…* (with its subfolders; Ctrl+Z
  takes it back), or drag the folder from the sidebar or the path bar onto a tag. Onto a
  **project**, or with *Part of a project*, the folder becomes part of the project **live**: files
  added to it later join by themselves (right-click again to take it out).
- **Tag bar** above the status bar: click a tag to apply it. Each chip shows whether *all*, *some* or
  *none* of the selection has the tag.
- **Untagged** in the sidebar lists what's left to sort. Images you tag there are dimmed instead of
  disappearing; press **R** to drop them. Ctrl+click tags to combine filters.
- **Tags survive moves done outside Kurator** (Explorer, other apps). If a file disappears from one
  place and the same content appears elsewhere, its tags are re-attached by content hash. Removing a
  library folder keeps its tags for when it comes back.

### Print and desktop publishing

- **Colour profiles:** pictures with an embedded ICC profile (CMYK print files, Adobe RGB, ProPhoto,
  Gray) are shown through that profile (LittleCMS), as they print or as Photoshop shows them.
- **Side panel:** colour mode, profile and bit depth; **print size** at the picture's own resolution
  and at 300 ppi. For PDF and Illustrator files: page size (trim box) and **bleed**, PDF version,
  **PDF/X** conformance and output intent, **spot colours** (e.g. *PANTONE 185 C*) and **fonts**.
- **◧ Output** (viewer, **I**): every ink a file prints with, one plate each, and the ink amounts
  under the mouse.
  - **Where the inks come from:** the C, M, Y, K of CMYK pictures; **spot colour channels** of
    Photoshop files (PSD / PSB, also multichannel) and of Photoshop's TIFFs, with their colour and
    solidity; and for **PDF, Illustrator, EPS and PostScript** files Ghostscript's separations (when
    you installed it, below) - every spot colour on the page, with **overprint** as it prints.
  - **Print:** the inks mixed in print order on the paper or a **garment** (white, black, heather
    grey, navy, red, kraft or any colour). Each ink can be hidden, recoloured, made opaque or
    transparent and moved earlier or later - for **screen printing**: a white printed first, opaque
    plastisol over a dark shirt, a **white underbase** made from the colours. Varnish and die lines
    are plates but don't print in the preview.
  - **Plates:** one ink, in its colour or **as film** (black = ink). **Total ink** with an
    adjustable **ink limit** (300 % coated, 260–280 % uncoated, 240 % newsprint; above it turns
    red). **Overprint** (PDF, AI, EPS, PS): renders the page again with every ink knocking out and
    marks where overprinting changes what prints - a black that should overprint, a white set to
    overprint by mistake. **Gamut** for proofed RGB pictures.
- **Soft proofing for RGB pictures:** choose a CMYK profile of your printing condition in ⚙ Settings
  → Print (Kurator lists the profiles installed by Adobe apps, ECI/FOGRA or printer drivers, or give
  a path). ◧ Output then shows the plates as they'd be separated, total ink, and **Gamut** (green:
  colours the press can't reach) - also for an RGB Photoshop file with spot channels.
- **Ghostscript** (optional, AGPL, never bundled - install it from ghostscript.com or your package
  manager): EPS and **PostScript** previews (the viewer pages through .ps files) and the separations
  above. Kurator uses **10.08.0 or newer** - it fixed a sandbox escape in PostScript files
  (CVE-2026-101258). An older one only if you allow it in ⚙ Settings → Print, for a Linux package
  with the fixes backported. `KURATOR_GHOSTSCRIPT` names the program (`off`: never).
- **▭ Boxes** draws the trim (green) and bleed (red) boxes over a PDF page in the viewer.
- **PDF pages:** the viewer pages through multi-page PDFs and Illustrator files (`[` `]` or Page
  Up/Down, or type a page number). Zooming in renders the page again, so it stays sharp.

### HDR pictures: OpenEXR passes and HDRIs

- **Every OpenEXR:** uncompressed, RLE, ZIP and ZIPS are read by Kurator itself, a stride at a
  time for thumbnails of big files; **PIZ, PXR24, B44, B44A, DWAA, DWAB and multi-part files** go
  through the OpenEXR library in imagecodecs (Python 3.12 or newer - the installers and the desktop
  app use 3.14). Deep EXRs show a card that says so.
- **Passes** (render passes, AOVs, layers, views): channels are grouped by part and by name -
  *diffuse.R/G/B* is one colour pass, *Z* is depth, *N.X/Y/Z* a vector, *CryptoObject00* an ID
  matte. The side panel lists them; the viewer pages through them (`[` `]`, *Pass*). Colour is
  tone-mapped, depth and data are shown from lowest to highest (an empty background left out),
  vectors around grey, Cryptomatte IDs as flat colours. Renders keep their transparency.
- **The HDR view** (**E** or *☼ HDR* in the viewer): the float data itself, tone-mapped in the
  browser - **exposure** in stops (*Auto*: middle grey at the scene's average), ACES, Reinhard or
  clipped, **false colour** by stops around middle grey, the **values under the mouse** (R, G, B,
  luminance, stops), the dynamic range and the brightest value. It follows the pass shown.
- **HDRIs** (2:1 panoramas): *Look around* turns the panorama around you (drag; wheel to zoom).
  The side panel shows a **chrome and a grey ball** lit by it, the dynamic range in stops, and
  where the brightest light (the sun) is and how much of all the light it gives.
- **In 3D:** any HDRI of the library lights the 3D viewer (see *Lights* under 3D models), and
  *Render in Blender* then uses the same HDRI as the world, turned the same way.

### TIFF and Photoshop files

- **Scientific TIFF:** 16- and 32-bit greys that use only part of their range (a 12-bit camera in a
  16-bit file, temperatures or heights in floats) are shown with **automatic contrast**, as ImageJ /
  Fiji opens them; data that fills its range (16-bit height maps) stays linear. The side panel says
  how a picture is shown (*Shown: 200 – 3680 as black – white*) - the file is never changed.
- **What the file says:** ImageJ and **OME-TIFF** pixel size, z step, channels, slices and time
  points, channel names, objective and microscope; **GeoTIFF** coordinate system, pixel size and
  centre (a GeoTIFF in latitude / longitude gives its centre as the GPS position in lists).
- **Pages:** multi-page TIFFs page through in the viewer (`[` `]`); hyperstacks are labelled
  *C2 Z5* (or with the channel's name). Zooming into a large TIFF renders it again, sharper.
- **Large files:** a big TIFF is never read into memory whole. Previews come from the reduced-size
  copies stored inside (pyramids of scans and slides, GeoTIFF overviews, OME SubIFDs) - they are
  not pages - and big uncompressed pages are sampled from disk.
- **Float colour** (32-bit renders) is tone-mapped like EXR; it and rarer compressions need
  tifffile and imagecodecs, which the installer adds (without them the card says so).
- **Photoshop PSD and PSB:** Kurator reads the merged picture itself, row by row, so a
  several-gigabyte PSB costs little memory (8 / 16 bit; RGB, CMYK through the file's profile,
  greyscale). Files saved without one (*Maximize Compatibility* off) show Photoshop's small
  thumbnail; **Build the full picture** (side panel) puts the layers together on request - the
  file is not changed.
- **Layers:** the side panel lists them as Photoshop does (groups, hidden layers, opacity, blend
  modes, masks); click one, or use `[` `]` in the viewer, to see each layer on its own.
  **Export layers…** (side panel or right-click) saves them as PNG files - cut to their pixels or
  the whole canvas, numbered from the bottom so sorting by name gives the stacking order - or as one
  **OpenRaster** file for Krita, GIMP and MyPaint, with groups, positions, opacity and blend modes.

### Source, author and licence

- The side panel's **Source & licence** holds where a file came from (a URL, a shop, a book), who
  made it, and its licence.
  - Common licences are suggested (CC0, CC BY…, Own work, All rights reserved…), with a link to the
    licence text.
  - With several files selected, *Copy to the N selected* sets them all.
- **Search:** `source:artstation`, `author:jane`, `licence:cc-by`, and `licence:none` for what still
  needs a licence. Plain words in the search box look in these fields too.
- The fields are stored in **XMP sidecars** (`dc:source`, `dc:creator`, `dc:rights`,
  `xmpRights:WebStatement`), in project-export and dataset manifests, and follow files moved
  outside Kurator.

### Lists, checksums and read-only folders (research data and archives)

- **List of files** (right-click → *List and checksums*, the empty grid, or *Files ▾*): the
  selection or everything in the view as **CSV** (opens in Excel and LibreOffice, reads in R and
  pandas) or **JSON**. One row per file: path, size, modified date, the file's date *and where it
  came from* (in the file, file name, a guess), picture size, pixel size, pages, bit depth, sound
  length, sample rate, channels, loudness, tempo and key, camera, **GPS position** (EXIF or an XMP
  sidecar), tags by group, source, author, licence and its link, content id. An existing list is
  never overwritten.
- **SHA-256 checksums:** tick *SHA-256 checksum of each file* and the list gets one per file, plus a
  **.sha256** file beside it that `sha256sum -c` (Linux, Git Bash) or `shasum -a 256 -c` (macOS)
  checks without Kurator. Kurator keeps the checksums too (by path; its own moves and renames carry
  them along); unchanged files are not read again.
- **Verify checksums** (selection, or right-click a folder → *Verify checksums in this folder*):
  reads the files again - *unchanged*, *changed*, *missing* (moved or deleted outside Kurator, or a
  drive not connected), *without a checksum*. Select the changed files, accept the changes (record
  again), or record the files that have none. The side panel shows a file's SHA-256 and its last
  check. It finds bit rot, a sync gone wrong or an accidental save.
- **Read-only folders:** right-click a library folder → **Read-only (archive)**. Kurator still
  catalogues, previews, tags (in its own catalog), searches, lists and checksums it and copies out of
  it, but changes nothing inside: moves, renames and deletions leave its files out (*read-only
  folder*), no XMP sidecars, no new files or folders. The sidebar marks it.
- **Cite Kurator** in a paper: see [below](#cite-kurator).

### Game projects and code repositories

Kurator keeps its catalog and all previews in its own data folder (see ⚙ Settings → *About*). It
never puts thumbnails, caches or database files into your library folders, so adding a Unity,
Godot or Unreal project or a git repository to the library leaves it exactly as it was. (Only things
you do yourself write there: moves, and XMP sidecars if you turn them on.)

- **Generated folders aren't indexed:** Unity's `Library/`, `Temp/`, `Logs/`, `obj/`, `Build/`;
  Unreal's `Intermediate/`, `Saved/`, `DerivedDataCache/`, `Binaries/`; build output (`obj/`,
  `bin/`, `Debug/`, `Release/`, `target/`, `out/`) next to Visual Studio, CMake, Cargo, Gradle or
  Maven projects; Python virtual environments; hidden folders (`.git`, `.godot`, `.import`, `.vs`…).
  Live updates ignore them too, so an engine rewriting its cache costs nothing.
- **Unity sprite import settings:** for pictures inside a Unity project, *Unity import…* in the side
  panel writes their `.meta` files the way the Inspector would: texture type Sprite, pixels per unit,
  filter (Point for pixel art), compression, mip maps, and the picture's `_normal` / `_mask` maps
  linked as secondary textures for 2D lights. Existing `.meta` files keep their GUID and every other
  setting; **Undo** puts the old files back (they are kept in Kurator's data folder). Sprite sheets and
  atlases saved into a Unity project get a `.meta` with the sprites already sliced (Sprite Mode
  *Multiple*, trimmed sprites keep their pivot). Unity re-imports when its window gets focus.
- **Moves keep engine references working:** a file's Unity `.meta` (its GUID, which scenes and
  prefabs refer to) and Godot `.import`/`.uid` files move with it, like XMP sidecars, and undo
  brings them back.

### Moving files (M or "Move to…")

1. Choose a destination inside the library; missing folders are created. Optional:
   **year subfolders** (`…/Creatures/2019/`) and **date in the file name**
   (`2019-04-12_dragon.png`, only when the name has no date yet).
2. **Preview** lists every file with its new name and location. Nothing moves before you confirm.
3. **Move**:
   - Same disk: an instant rename, and every timestamp, including Windows creation time, is kept.
   - Other disk: the file is copied, its modified and creation times are restored, and the copy is
     verified byte-for-byte (hash) before the original is deleted.
   - Existing files are never overwritten: name clashes get ` (2)`.
   - `.xmp` sidecars move along.
   - Tags, dates and metadata stay attached, because the catalog entry is updated in place.
4. **Ctrl+Z** moves everything back.

### Copying files (K or "Copy to…")

The same dialog as *Move*, for copies; the originals stay where they are.

- **Any folder**, also outside the library: a delivery folder, a USB stick, a client's share. Year
  subfolders and the date in the file name work as for moves. Copying into the same folder makes
  `name (2).png`.
- Modified and creation times are kept, and **every copy is verified byte-for-byte**. Existing files
  are never overwritten.
- `.xmp` sidecars are copied along. Unity `.meta` and Godot `.import`/`.uid` files are **not**: they
  hold the asset's GUID, and a copy needs its own (the engine makes one).
- **Inside the library** the copies appear in the grid at once, with the original's **tags, source,
  author and licence** (switch that off in the dialog) and its previews (same content: nothing to
  index again).
- **Ctrl+Z** deletes the copies again, but only those still exactly as copied.
- **For delivery** (in the dialog), for sending work to a client, a shop or a print service:
  - **Remove private details:** the GPS location, camera and lens serial numbers, the camera owner,
    maker notes, the EXIF thumbnail (it can show the uncropped original), XMP and IPTC (editing
    history, document ids), comments, and PNG text chunks - **AI generation parameters and ComfyUI
    workflows** live there. Colour profile, orientation, resolution, dates and camera model stay.
  - **Write the author and licence** from *Source & licence* into the files (XMP; EXIF Artist and
    Copyright; PNG Author / Copyright), with the licence's link.
  - **As one zip archive** with a name you give, instead of loose files (pictures are stored, not
    compressed again). Ctrl+Z deletes the zip.
  - JPEG, PNG and WebP are changed in their metadata only: the picture data is copied byte for byte,
    then decoded once to make sure it is intact. Other files are copied as they are; sidecars stay
    home.

### Choosing folders

Every destination field (Move, Copy, Resample, Join / sheets, Export, Datasets, sound regions,
quick destinations) has **Browse…**: click through drives and folders, make a **new folder**, or
pick one of the **recent destinations** (shared by all of them, kept in the catalog) or a pinned
folder. ☆ in the list pins a folder (also in the sidebar), × forgets it. Typing a path still works,
with the same folders suggested.

### Dropping files onto Kurator

Drag files from Explorer, Finder or another app onto Kurator:

- **Onto a tag or project** (sidebar, tag bar, the project chip in the path bar): they get it.
  **Onto the grid:** they get the open project and the tags the view is filtered by.
- **Files already in the library** are recognised by name, size and modified time and tagged where
  they are. (A web page never sees where a dropped file is, only its name, size, time and bytes.)
- **New files** (a download, an image from a website or a chat) are **copied into a folder** you
  choose - remembered per project - keeping their modified time, then indexed and tagged.
- One confirmation shows both groups; **Don't ask again** skips it (⚙ Settings → *Dropping files*
  brings it back). **Ctrl+Z** takes the tags off and deletes the copied files.
- **New files go where you look:** dropped onto the grid of a library folder, into that folder;
  otherwise the folder used last in the project, else *Inbox* in your first library folder. A
  folder outside the library gets a ticked *Add this folder to the library*, so the files show,
  tagged - unticked they are only copied there.
- **A tag or project shows all its files**, also those in a folder you only browsed (*Open…*):
  its count already included them.
- Folders are left out: add them with *Add…* in the sidebar.
- **In the desktop app** the paths are known: library files are found by path, new files are
  copied from where they are (nothing is uploaded), and **dropped folders can be added to the
  library**. Selected thumbnails can also be dragged **out** of the window into other programs
  (Windows, macOS).

### Right-click menu and Open with

Right-click a **thumbnail** for Open, **Open with** (a submenu of programs), Show in Explorer /
Finder, Copy path, **Copy picture** (full size, also from PSD, EXR, Krita, SVG…), Copy to…, Move
to…, Send to a quick destination…, Rename…, Resample…, **Regenerate preview** and Delete… - for the
right-clicked file, or for the selection if it is part of it. **In the viewer** the menu fits the
shown file: on a picture *Copy colour #rrggbb* (under the pointer), fit / 100 %, background,
pixel-art zoom, lit preview, inks, an SVG's content beyond its page, PDF pages; on a 3D model
shading, matcap, lights, cavity, smooth shading; on a video play / pause, 5 seconds back or on,
**Save this frame as a picture** (next to the video, Ctrl+Z deletes it); on a sound play / pause
and export the selection - then the file commands for this file only. On a **folder**
(sidebar, path bar): Open, Show in Explorer / Finder, Copy path, Pin, copy or move the selected
files there, add it to or remove it from the library. On a **tag or project**: show it, narrow the
view to it, hide its files, add it to or remove it from the selected items, edit it. On the empty
grid: Select all, Invert selection. Text fields keep their usual menu. In the desktop app the menu
is the system's own.

**Open with** lists the programs Kurator finds where their installers put them - Krita, Photoshop,
GIMP, Affinity, Pixelmator Pro, Aseprite, Paint.NET, Inkscape, Blender (for `.blend`), Audacity,
REAPER, VLC - for the kinds of files they open. *Open with → Programs…* (or ⚙ Settings → *Open
with*) hides found ones and adds any other program: its `.exe`, `.app` or command, and which files
it is offered for. Only programs on this list can be started.

Several files **in one piece**: selected sounds → *REAPER: one track each* (a REAPER project with a
track per sound, all starting at 0); selected pictures → *Krita: as layers of one picture* (also
GIMP, MyPaint): one OpenRaster file with a layer per picture, the first on top - quicker than
opening each file and copying it over. The project or picture is written to Kurator's cache (kept a
week): save it from the program where you want it.

### SFX Workbench: sounds out, results back

[SFX Workbench](https://eigensoundlab.github.io/SFXWorkbench/) is a web app for game sound effects
(stretch, re-pitch, vary, morph, layer, generate). Right-click sounds → **Send to SFX Workbench…**:
they open there, from any folder, tag or project. Whatever you save there (the output, the source,
variations, slices, loops) comes back **as new files**: into the folder you choose (by default next
to the first sound), never over another file, tagged **SFX Workbench** (Source group) plus the open
project and the tags the view is filtered by, with the sound it was made from as its *source*. On a
folder, tag, project or the empty grid, **New sounds in SFX Workbench…** opens it empty, for
generated sounds. Kurator shows *From SFX Workbench: …* when something arrives.

Kurator gives SFX Workbench a private link: a random key in the part of the address after `#`,
which browsers never send to the web server. Only pages from SFX Workbench's address can use it,
only for those sounds and that one folder; it ends a day after its last use (⚙ Settings → *SFX
Workbench* → *End all links*), and Kurator keeps only its hash. Chrome and Edge ask once whether
SFX Workbench may *connect to apps on this device*: allow it. Firefox works too; Safari does not
let web pages reach apps on the computer. Your own copy of SFX Workbench works as well (⚙ Settings
→ *SFX Workbench* → *Address*: its web address or the path of `sfx-workbench.html`).

SFX Workbench keeps a sound's metadata (Broadcast WAV, iXML, XMP) in what it makes from it, so a
result that comes back also gets the keywords of its recording: its subjects, project and status as
tags (its source stays *SFX Workbench*).

### Recording plans and sessions from a phone (Kurator Capture, Ballistic Foley Lab)

[Kurator Capture](https://eigensoundlab.github.io/kurator-capture/) is a phone app (a web app that
works offline) for the field: sounds, reference photos and textures, each with the plan's shot, quick
tags, notes and, if asked for, the place. Everything stays on the phone until you save, share or back it
up. A session comes to Kurator as one zip (Save or Share it into a synced library folder) or as its
**Google Drive backup**: each session is a folder in *Kurator Capture* in your Drive with the files,
their `.xmp` sidecars and `kurator-session.json`. With Google Drive for desktop syncing that folder into
a library folder, Kurator files it where it lies: the new files get their tags and count against the
plan, and nothing there is moved or changed. Textures come with their source photo and their real size
(in the sidecar and the list). Plans open in Kurator Capture or in Ballistic (*The phone records with*
in the plan dialog); a shot can say whether it is a sound, a photo or a texture.

[Ballistic Foley Lab](https://eigensoundlab.github.io/ballistic/) has a **Record** view made for a
phone: a plan's shots to tick off, quick tags, one big button. Each take is a WAV with its date,
project, tags, notes, input device and, if asked for, its place inside (bext, iXML, XMP).

- **Plans:** right-click a project → **Recording plan…**, or the empty grid → **Recording plans…**
  (also ⚙ Settings → *Recording sessions*). A plan has a name, a project, quick tags and shots,
  each with tags (from your subjects), how many takes, and an optional UCS category (the take's file
  name then starts with it, which Kurator recognises). Scan the **QR code** with the phone, or send
  it the **link**: the plan opens in Record. The plan travels in the part of the address after
  `#plan=`, which browsers never send to the web server. Plans made on the phone come back with
  their sessions; *Paste a link…* takes one from another device.
- **Sessions:** *Save session* on the phone writes one zip (the takes, a `.xmp` sidecar each, and
  `ballistic-session.json`). Save or share it into a folder this computer syncs - Syncthing, iCloud
  Drive, Google Drive, OneDrive - that is in the library. Kurator notices it (folder watcher, or the
  next scan), unpacks it next to itself into a folder of the same name, gives each take its
  recording date as its modified time and its keywords as tags in the right groups (subjects,
  *Projects*, *Status*, *Source*), counts the takes against the plan's shots (*Done* in the plan),
  and moves the zip to the system trash. *Recording session unpacked: …* says so.
- **On this computer:** *Send to Kurator* in Ballistic (Record, or *Send all to Kurator* under Your
  sounds) hands the session straight over: Ballistic opens Kurator's small **/receive** page in a tab
  and passes the zip to it, window to window, and that page gives it to Kurator. A web page cannot call
  Kurator at 127.0.0.1 itself (Safari blocks that, Chrome and Firefox ask for permission), but it can
  open it. The takes go into the folder in ⚙ Settings → *Recording sessions* (by default *Ballistic
  Foley Lab* in the first library folder), unpacked and tagged as above. Only pages from Ballistic's
  address in Settings get an answer. *Open Ballistic Foley Lab* there (or *Open in Ballistic* in a
  plan) tells Ballistic Kurator's address, which matters when Kurator runs on another port.
- **More takes of a session** join the folder of its first zip: takes already there are skipped, a
  different file with a taken name gets a free one (*Take 1 2.wav*). A take Kurator has from the
  session it was recorded in is not added again when it comes with Your sounds.
- Only the files the session's list names are unpacked, by their plain names, never over anything,
  and each zip only once (where the zip cannot go to the trash, it stays). Other zips are left
  alone. ⚙ Settings → *Recording sessions* turns unpacking and receiving off and sets Ballistic's
  address.

### Quick destinations (D, then 1–9)

Folders with a number that copy or move the selection at once, without a dialog:

- **D** opens *Send to…* with the numbered folders; press the number. **E** there (or *Files ▾ →
  Quick destinations…*) edits them: a folder, *Copy* or *Move*, and a name, e.g. *1 Delivery (copy)*,
  *2 Rejects (move)*, *3 References (copy)*.
- **Global**, and **per project**: a project's own destinations replace the global ones with the same
  number while it is open (like its [hotkeys](#projects-work-inside-one)).
- Copies follow the rules of *Copy to…* (any folder, tags kept in the library), moves those of *Move
  to…* (inside the library). Ctrl+Z undoes them.

### Renaming files (F2)

- A **name pattern** with parts: `{name}` (the current name), `{n}` (a counter: start, step, digits,
  or `{n:3}`), `{date}` (`2024-05-31`, or `{date:%Y%m%d}`), `{year}` `{month}` `{day}` `{time}`, `{tag}`
  and `{tags}` (subject tags), `{project}`, `{folder}`, `{w}` `{h}`, `{author}`. Ready-made patterns:
  *Date first*, *Folder + number*, *Tag + number*…
- **Find / replace** (also with regular expressions) and **case** (lower, UPPER, Title).
- The counter follows the order of the grid; files stay in their folders and keep their extension.
  Names can be **swapped or renumbered in place** (renamed in two steps). Clashes get ` (2)` and are
  shown in the live preview.
- Sidecars follow (XMP, Unity `.meta`, Godot `.import`), the catalog entry stays (tags, dates,
  stacks), and **Ctrl+Z** renames everything back.

### Deleting files (Del)

- **Del** (or *Files ▾ → Delete…*) asks once, then deletes the selection with its sidecars, to:
  - **the system's Recycle Bin / Trash** (default). Restore files there and Kurator gives them their
    tags back (parked by content hash). On Windows, network shares and USB sticks have no Recycle
    Bin, so files from there go to Kurator's trash folder instead (the message says so).
  - or **Kurator's trash folder** (⚙ Settings → Delete): Kurator's data folder when it is on the same
    disk, otherwise a hidden `.kurator-trash` folder at the top of that disk. Deleting is a rename
    (instant, everything kept), emptied after N days (30 by default) or with *Empty now*.
- **Ctrl+Z** brings files back either way - from the Recycle Bin (Windows), the desktop trash (Linux)
  or the Trash (macOS, found by name, size and time) - with their catalog entries, tags, source /
  author / licence and stacks, without indexing them again. Kurator never deletes anything for good
  except when you empty its trash folder.

### Move rules (Shift+M or "Rules…")

Sort by tag in one step. For example:

| Tag | Destination template |
|---|---|
| `Creatures` | `D:\Art\Creatures\{subtag}\{year}` |
| `Equipment` | `D:\Art\Equipment\{subtag}` |
| `Icons` | `D:\Art\Icons` |

- The **first rule** whose tag (or a sub-tag of it) a file has decides where it goes; reorder rules
  with ↑ ↓.
- Tokens: `{year}` `{month}` `{day}` (from the file's date), `{tag}`, and `{subtag}`
  (`Creatures/Dragons` → `Dragons`). Empty parts are dropped.
- Apply rules to the selection or the current view. You get the same preview as with Move, the same
  date preservation, and one Ctrl+Z to undo everything.

### XMP sidecars and keyword import (⚙ Settings)

- **Write sidecars:** `photo.jpg` gets `photo.jpg.xmp` holding its tags (`dc:subject`,
  Lightroom-style `lr:hierarchicalSubject`, digiKam `TagsList`) and its creation date. Lightroom,
  Bridge, darktable and digiKam can read them, so your tagging work is never locked into Kurator.
  You can write them on demand, or automatically whenever tags change.
- Source, author and licence go into the sidecar too.
- **Images are never modified.** Sidecars created by other programs (Lightroom, darktable,
  digiKam, Bridge) are left alone, unless you tick *Also update sidecars of other programs*:
  - Kurator then adds its keywords to their keyword lists;
  - their own keywords and everything else (develop settings, ratings, history) stay as they were;
  - source, author and licence are added only where the sidecar has none;
  - a copy of each such sidecar goes to `xmp-backup` in Kurator's data folder before its first
    change.
- No sidecars are written inside **Unity, Godot or Unreal projects or git repositories**: Unity would
  make `.meta` files for them and git would list them as new files. The dialog says how many were
  left out.
- **Dates survive copies:** when re-indexing a file whose own timestamps were lost (copy, cloud
  sync), its sidecar's date is used (badge: `IN FILE`, source "sidecar").
- **Import keywords:** keywords already stored with your files become tags. This covers embedded XMP
  (Photoshop, Lightroom…; in WAV files the `_PMX` chunk, as Adobe apps, Ballistic Foley Lab and SFX
  Workbench write it), **Windows Explorer tags**, and `.xmp` sidecars.

### Backup (B or the "Backup" button)

A **backup set** defines three things:

- **What:** the whole library, or only some tags.
- **How:** original folders, or **tag folders** (`Equipment/Weapons/sword.png`).
- **Where:** one or more **targets**, such as external disks, NAS folders, or **cloud accounts**
  (see below).

How runs work:

- **Plan first.** Every run shows how many files are new, changed, missing from the backup or need
  to move inside it. It also shows **free space now, bytes to write, and free space after, for each
  target**. You confirm before anything is copied.
- **Incremental.** Only new or changed files are copied. Nothing is copied twice: a re-tagged file
  is *moved* inside the backup, and a file moved in Explorer is recognised by its content.
- **Several drives.** New files go to the first target with room ("fill in order") or to the one
  with the most free space. A *keep free* reserve per target protects each disk. Kurator records
  which file is on which target, so later runs and restores work across all of them. The plan warns
  you if two targets are on the same physical disk.
- **Tag folders.** The template uses `{tagpath}` `{tag}` `{subtag}` `{year}` `{month}`, e.g.
  `{tagpath}/{year}`. A file with several tags goes to its first tag (move-rule order, then A–Z).
  Untagged files go to `_untagged/` with their original folders. Name clashes get a short,
  stable suffix.
- **Safe.**
  - Every copy is written under a temporary name and verified (read back, checksum compared).
  - Dates are kept, including the Windows creation date.
  - Nothing in a backup is ever deleted. Replaced versions go to `_kurator_archive/<date>/`, and
    in *mirror* mode so do files removed from the library.
  - An interrupted run resumes where it stopped.
- **Readable without Kurator.** Each target holds `_kurator/manifest.jsonl` (every file's original
  location, creation date and its source, tags and checksum) and a snapshot of the catalog. Your
  `.xmp` sidecars are copied along.
- **Restore** puts missing files back where they were, or copies a whole set into a folder. It never
  overwrites, and it restores dates too.
- **Coverage.** The Backup dialog shows how many library files are in no backup yet, or changed
  since their last one.
- **When:** a set can **remind you** every day, week or month. A *Backup due* button then shows in
  the status bar. A set can also **back up by itself** while Kurator is open, when its disk is
  connected.
- **Identical files are stored once.** If the same image sits in several folders, the backup holds
  one copy and the others point to it (in the manifest too); a restore puts it back in every
  folder. If one of them is edited later, it gets its own copy and the rest stay safe. The setting
  *Store identical files once* is on by default.

#### Cloud targets (Google Drive, OneDrive, Dropbox, NAS…)

Cloud targets go through [rclone](https://rclone.org) (free, MIT licence). Install it once:
`winget install Rclone.Rclone` on Windows, `brew install rclone` on macOS, or your package
manager on Linux. Then in *Backup → New backup set → target type "Cloud"*:

- **Connect Google Drive…** opens Google's sign-in page in your browser.
  - Kurator asks only for the `drive.file` permission, so it can see **only the files it creates**,
    not the rest of your Drive.
  - Your login is stored in rclone's config, never by Kurator.
- **Other services:** run `rclone config` once in a terminal (OneDrive, Dropbox, pCloud, B2,
  SFTP/NAS, …). They then appear in the list.
- **Several accounts:** connect each Google account (e.g. `gdrive`, `gdrive2`) and add each as a
  target of the same set. New files are spread over them by free space, and the quota of each
  account is checked before every run (`rclone about`).
- **How uploads work:**
  - 4 uploads run in parallel.
  - Each one is verified against the provider's checksum (MD5 on Google Drive).
  - Re-tagging moves files on the server side instead of uploading them again.
  - Restores download and verify the files.
- **Daily limit:** when Google's daily upload limit (750 GB) is reached, the run stops cleanly.
  Just run it again the next day.
- **Encryption:** for client-side encryption, create an rclone `crypt` remote and use it as the
  target. Google then can't read your files, but you can't browse them on the web either.

### Browsing and selection

The **selection** (a set of items) is separate from the **focus** (the item you are looking at).
Scrolling, filtering, previewing, opening the viewer or switching folders never clears your
selection. If a filter hides some selected items, the status bar says so: *"152 selected · 40 hidden
by filter"*.

| Keys / mouse | Action |
|---|---|
| Click · Ctrl+click · Shift+click | select one · toggle · range |
| Drag on the grid | rectangle select (Ctrl/Shift = add); auto-scrolls at the edges |
| Drag selected images | drop them on a tag or project to add it |
| Arrows, PgUp/PgDn, Home/End | move focus; the selection follows only if it's a single item |
| Ctrl+arrows | move focus without touching the selection |
| Shift+arrows | extend selection |
| X or Ctrl+Space | toggle the focused item |
| Ctrl+A · Ctrl+I · Esc | select all · invert · clear |
| **Ctrl+Z / Ctrl+Y** | **undo / redo: selection changes, tag changes and moves** (undoing a copy deletes the copies) |
| 1 … 9 · T | tag hotkeys (a project can have its own) · tag with any name |
| 0 or Q | the last tag used, again |
| M · Shift+M · K | move selection to a folder · move rules · copy selection to any folder |
| D, then 1…9 | send the selection to a quick destination (copy or move) |
| F2 · Del | rename (pattern, counter, find / replace) · delete to the trash (undoable) |
| Drop files from Explorer / Finder | onto a tag or project, or the grid: tagged in place if in the library, else copied into a folder and tagged |
| J · I | join / contact sheet / sprite sheet / atlas · resampled copies |
| B | backup |
| O | open in the default application |
| S · A · Shift+A | AI: find similar · accept suggestions · reject suggestions |
| + · − | with a project open: add the selection to it · take it out (otherwise: thumbnail size) |
| P | auto-play sounds on focus |
| R | refresh (drop items that no longer match the filter) |
| Backspace | parent folder |
| Space | quick look: tap to open, **hold to peek** and release to return (on a sound: play/stop) |
| Enter / double-click | viewer |
| Mouse back / forward, Alt+← / Alt+→ | back: closes the viewer, then the folders, tags and projects you visited · forward |
| Right-click | a menu for thumbnails, folders, tags, the grid - and in the viewer for the shown file |
| Ctrl+wheel, + / − | thumbnail size |
| / | search (start with `?` to search by description with AI) |
| **Viewer:** ← → · X · 1…9 / T / Q · wheel/drag · 0 / Z · B · N | prev/next · toggle selection · tag the shown image (Q: last tag) · zoom/pan · fit / toggle 100% · background (dark/gray/light/checker) · pixel-art zoom |
| **3D viewer:** L · M · C | next light · matcap (next one) · cavity |

*Show only selected* in the status bar works as a temporary basket view.

## Performance

Measured in a 2-core cloud VM with headless Chromium:

| | |
|---|---|
| Grid with **102,000 items** | 60 DOM cells, scroll median 16.8 ms/frame (60 fps) |
| Select all / invert / undo at 100k | 25 ms / 8 ms / <1 ms |
| Item list for 100k (sorted, filtered) | ~0.4 s, 0.9 MB gzipped |
| Indexing | ~100 files/s **per worker process** (scales with cores) |
| Re-scan of an unchanged library | 3,000 files in 0.08 s |
| First thumbnails on a never-indexed folder | 0.34 s |

How it does this:
- **Virtualized grid:** only visible rows exist in the page, cells are recycled, and the layout is
  arithmetic (no waiting for images).
- **Fast thumbnails:** JPEGs decode at reduced scale (libjpeg DCT scaling). Placeholders use the
  image's average colour.
- **Packed WebP thumbnails in SQLite**, keyed by content hash, instead of 100k small files.
  Moved, renamed or duplicate files reuse them. URLs are content-addressed, so the browser caches
  them forever.
- **Abandoned downloads are cancelled** when cells scroll out of view.

## Architecture

```
kurator/
  __main__.py      CLI, starts the server (loopback only)
  server.py        FastAPI: /api/state, /api/folders, /api/items, /api/items/{id}, /t/{id} thumbs, /f/{id} originals
  scanner.py       folder walk + parallel processing (process pool, falls back to threads)
  processing.py    per file: content hash (BLAKE2b), decode, metadata, date, WebP thumbnails
  dates.py         date resolution and its trust order
  db.py            catalog.db (files, roots, tags, operations) + thumbs.db (blob cache), WAL, migrations
  tags.py          tag hierarchy, hotkeys, apply/toggle
  fileops.py       safe moves, copies, renames + undo, Windows creation time, folder listing, reveal, drops
  apps.py          Open with: finds art, 3D and sound programs; programs added in Settings
  handoff.py       several files in one piece: a REAPER project (a track per sound), an OpenRaster picture (layers)
  sfxlink.py       the SFX Workbench link: a private, origin-locked token; sounds out, results back as new files
  plans.py         recording plans for Ballistic Foley Lab: stored, packed into #plan= links, takes per shot
  sessions.py      recording sessions from Ballistic Foley Lab: zips in library folders unpacked and tagged
  updates.py       is there a newer release (asks GitHub once a day), how this Kurator is updated
  trash.py         delete to the system trash or Kurator's trash folder, restore (undo)
  dupes.py         keep one copy of each duplicate
  delivery.py      copies for delivery: metadata cleaned / credited without re-encoding
  rules.py         move rules: tag -> destination template
  projects.py      projects with automatic sources (tags, folders, other projects)
  assets.py        texture sets, model companions, project export to game folders
  similar.py       picture fingerprints (dHash) and grouping of similar images
  stacks.py        version stacks
  sheets.py        contact sheets and joined images
  resample.py      resampled copies (sizes, filters, formats, animation, background job)
  maps2d.py        companion maps of 2D art (normal, glow, AO, depth, layers)
  projectdirs.py   engine projects and repositories: generated folders, sidecar rules
  unity.py         Unity .meta files: sprite import settings, sliced sprite sheets, undo
  printinfo.py     ICC conversion, CMYK inks, soft proofing, PDF print facts
  output.py        the Output view: every ink as a plane (CMYK, spot channels, Ghostscript's separations), spot colours, print simulation
  ghostscript.py   optional Ghostscript (10.08+): found, checked, run sandboxed - EPS / PostScript previews, separations
  pdfpages.py      PDF pages for the viewer (sizes, rendering at any size, page boxes)
  basisu.py        Basis Universal ETC1S + UASTC decoder (port of the official transcoder)
  fileinfo.py      source / author / licence per file, licence names and links, search terms
  inventory.py     lists of files (CSV / JSON), SHA-256 checksums: record, verify, .sha256 files
  readonly.py      read-only library folders: Kurator changes nothing in them
  tiff.py          TIFF: pages, pyramids, scientific data shown with contrast, ImageJ / OME / GeoTIFF facts
  exr.py           OpenEXR: every compression (OpenEXR in imagecodecs), multi-part files, passes and how each is shown
  hdrdata.py       float data for the HDR view, HDRI facts, spherical harmonics, chrome / grey balls, 3D environments
  psdfile.py       Photoshop PSD / PSB: merged picture row by row, thumbnail, layers (psd-tools), OpenRaster
  dataset.py       training datasets: captions, dedupe, resize, train/val split
  atlas.py         sprite sheets and packed texture atlases (+ TexturePacker JSON)
  audio_analysis.py  loudness (BS.1770), tempo, key, waveform data and spectrograms (whole or a part)
  playhead_index.py  Playhead documents: store, catalog summaries, filters / sorts, command-line job
  blender.py       optional: .blend -> glTF, material report, renders through an installed Blender (no auto-run scripts)
  xmp.py           XMP sidecars (write), keyword import (XMP incl. WAV _PMX, Windows tags, sidecars)
  watcher.py       live folder watching (watchdog), debounced re-check of changed folders
  backup.py        backup sets, planner (layouts, spreading over targets, space), runner, restore
  backup_targets.py  targets: local folders, cloud (rclone remote control API)
  rclone.py        rclone detection, one background daemon (loopback + random password), Google Drive connect
  handlers/        one module per file family; add a module to support a new format
    image.py       Pillow formats (+ HEIC) + EXIF/XMP/PNG text/AI parameters; TIFF through tiff.py
    photoshop.py   PSD / PSB previews (psdfile.py)
    krita.py       .kra / .ora
    artapps.py     Procreate, Clip Studio, CorelDRAW (embedded previews)
    vector.py      SVG (resvg), PDF/AI (pdfium), EPS and PostScript (Ghostscript), InDesign
    audio.py       sound: tags, BWF/iXML, levels, waveform (soundfile)
    model3d.py     3D: rendered previews, Blender thumbnails, embedded/Windows previews
    video.py       video: ffmpeg/ffprobe frames, hover strip, metadata; MP4 box reader
    placeholder.py formats without a readable preview (Windows thumbnail or a card)
    common.py      embedded XMP/zip previews, Windows shell thumbnails, macOS sips / Quick Look, cards
  mesh3d/          3D geometry without a 3D library
    formats.py     readers: glTF/GLB, OBJ, FBX, STL, PLY, DAE, 3MF, 3DS, OFF, USDA, VOX
    render.py      numpy z-buffer rasteriser for thumbnails (textures sampled per pixel)
    pack.py        geometry, materials and maps for the 3D viewer
    checks.py      Inspect: mesh checks, scale, UV islands / overlaps / mirrored, texel density, UV layout pictures
    meshopt.py     EXT_meshopt_compression decoder (pure Python/numpy)
    (handlers/ktx2.py: KTX2 textures; handlers/hdr.py: OpenEXR and Radiance HDR)
    native.py      Draco and binary USD decoders, run in a separate process (optional add-on)
  ai/              optional (install.bat ai)
    embed.py       SigLIP 2 / open_clip image+text embeddings, lazy load, GPU fp16, idle unload
    sound.py       LAION CLAP sound+text embeddings (transformers), 10 s windows at 48 kHz
    service.py     embeddings.db, search, similar, tag pools, training, suggestions, review
    vlm.py         Ollama and OpenAI-compatible clients with a fixed-answer JSON schema
  static/          the UI: plain ES modules, no build step, no npm dependencies
    js/ctxmenu.js          the right-click menu (the page's, or the system's in the desktop app)
    js/sfxdlg.js           Send to SFX Workbench, and the note when something comes back
    js/blenddlg.js         a .blend file's materials, meshes and scene (read by Blender)
    js/inventorydlg.js     lists of files, recording and verifying checksums
    js/psdui.js            Photoshop layers in the side panel, Export layers, Build the full picture
    js/exrui.js            EXR passes and the HDRI section of the side panel
    js/hdrview.js          the HDR view (WebGL 2): exposure, tone mapping, false colour, values, panoramas
    js/inspectui.js        Inspect for 3D models in the side panel (checks, UV layout)
    js/printview.js        the Output view: plates, print simulation, total ink, overprint, gamut; PDF boxes
    js/updatedlg.js        "a newer Kurator": what is new, Update now in the desktop app
    js/shell.js            what the desktop app adds: drops with paths, dragging out, native menus
    js/playhead.js         optional Playhead analysis: documents, worker queue, batches, grid strips
    js/playhead-worker.js  the analysis in a module worker
    js/phlibdlg.js         "Analyse sounds with Playhead" (command line or browser)
    js/phmarkers.js        markers for REAPER / Audacity from a Playhead analysis
    js/vendor/             playhead-core.mjs (Playhead 0.3.0, unchanged; checksum in its README)
tests/             pytest: dates, indexing, API + security, tags, moves, rules, sidecars, watching
tools/             sample library generator, indexing benchmark, browser UI checks, install_extras.py
                   (HEIC/PDF and add-ons one package at a time), pin_python.py (the desktop app's Python)
install / update / kurator  (.bat for Windows, .sh for Linux/macOS)
desktop/           the desktop app (Tauri 2, Rust): installs Kurator if needed (src/install.rs), starts
                   it, shows it, stops it (docs/desktop.md)
.github/           CI (tests on Windows/Linux/macOS + pip-audit, weekly; desktop builds) and Dependabot
```

**Handlers** are the extension point. Each handler declares extensions and returns
`(image for thumbnail, metadata dict, embedded dates)` and belongs to a group for the type filter.
Audio handlers return a waveform as the thumbnail. 3D handlers (`.blend` embedded preview,
Blender-rendered previews for `.glb/.fbx/.obj`) will plug in the same way.

## Security

- The server binds to **127.0.0.1 only**.
- Requests with a foreign `Host` header are rejected (DNS-rebinding protection). So are state-changing
  requests without the app's own `Origin`, and anything marked `Sec-Fetch-Site: cross-site`. A website
  you visit cannot use the API.
- **Strict Content-Security-Policy** (`script-src 'self'`, no eval, no inline scripts), `nosniff`,
  and `frame-ancestors 'none'`. All file metadata is rendered as text, never as HTML.
- Only files in the catalog can be served. Size limits protect against decompression bombs (Pillow,
  400 MP) and zip bombs (`.kra`).
- **Dependencies:** FastAPI, Starlette, Uvicorn, Pillow (13.0+), h11, watchdog, numpy, resvg-py,
  soundfile, tinytag, zstandard and Send2Trash; pypdfium2 and pi-heif when there is a ready-made
  build for your system (plus PyTorch and open_clip for the AI add-on), at their newest versions as
  of November 2026; `pip-audit` reports no known vulnerabilities. The installers never compile a
  package. Without pypdfium2 / pi-heif a Mac uses its own `qlmanage` and `sips` (run as separate
  processes with a time limit, on the file's path, output to a temporary folder).
- Blender (optional) converts .blend files with `--factory-startup --disable-autoexec`: no add-ons,
  scripts or drivers from the file run.
- The optional Draco (DracoPy) and USD (usd-core) decoders are native code, so they run in a
  short-lived separate process (`python -I`, time limit). A malformed file can only end that process,
  never Kurator; the file is then listed with a note.
- 3D files are parsed by Kurator's own readers with size limits; XML-based formats with a DTD are
  refused, and a model may only pull extra files (glTF buffers, OBJ materials) from its own folder.
- PDFs are rendered by pdfium without JavaScript; SVGs by resvg (no scripts, no external
  resources). The AI add-on talks only to the vision model server you choose (Ollama or an
  OpenAI-compatible server, normally on your own computer; its API key is never sent to the
  browser), and downloads model weights from Hugging Face on first use.
- **Playhead analysis** (optional, off by default) runs in the browser. The Playhead library is a
  vendored, unchanged file with a recorded checksum, loaded only when the feature is on. Kurator
  sends it decoded samples from its own server and stores the results (checked against the
  `playhead-analysis` schema, at most 8 MB each, at most 2 GB in all) in its data folder. Nothing
  leaves your computer. The *Tell us if this helps* link only opens a GitHub form in your browser.
  The optional Playhead command line is only run when you start an analysis of many sounds: it is
  found on the PATH or through `KURATOR_PLAYHEAD`, gets samples on stdin, and its output is checked
  like the browser's.
- Basis Universal, EXR and HDR files are decoded by Kurator's own Python code with size limits
  (a fuzz test feeds it damaged files). The optional `basisu` tool runs as a separate process
  with a time limit, on a temporary copy. The frontend has
  **zero** third-party dependencies.
- **OpenEXR and HDR files** are only read. Kurator's own code reads Radiance HDR and the common EXR
  compressions with size limits; PIZ, DWA, B44, PXR24 and multi-part EXRs are decoded by the
  OpenEXR library (C++, inside imagecodecs) in Kurator's process - a part only up to 1.5 GB of
  pixels, and deep files not at all. HDRIs reach Blender only by their catalog id, never as a path
  from the page.
- **Ghostscript** (optional, yours) runs only at 10.08.0 or newer unless you allow an older one,
  always with `-dSAFER` (no file access beyond the file and its output, no commands), as a separate
  process in a new empty folder, with a time limit and (Linux, macOS) a memory limit, never through
  a shell, and without `GS_OPTIONS` / `GS_LIB` from the environment.
- **TIFF and Photoshop files** are only read, never written: by Pillow, Kurator's own reader for
  Photoshop's merged picture (row by row, with the sizes the header gives), and the optional
  tifffile / imagecodecs / psd-tools. OME-XML with a DTD or entities is refused; a big TIFF without a
  smaller copy inside is decoded only up to 800 megapixels. A merged picture Kurator builds from
  layers is kept in its data folder (`psd-merged`).
- **Updates:** Kurator asks `api.github.com` for the latest release once a day (nothing is sent but
  the request); ⚙ Settings → *Updates* turns it off. Errors in the page are written to Kurator's own
  log (the console, or `kurator-server.log` in the desktop app), nowhere else.
- **Desktop app:** its window shows only its start page and Kurator; other pages open in your
  browser. Kurator's page may use only file drops, dragging files out, the system's menu, the
  clipboard and the Open dialog, granted for `http://127.0.0.1:<port>` alone. Open with starts only
  programs that were found or that you added, by their place on that list, never a path from a
  request.
- **SFX Workbench link:** the only part of the API another site can use. Requests must come from
  SFX Workbench's own address (CORS for that origin only, Local Network Access in Chrome) and carry a
  random token Kurator made for chosen sounds; Kurator keeps only its hash. The token gives reading
  those sounds and saving new sound files into one library folder - nothing else, never over another
  file - and ends a day after its last use (⚙ Settings → *SFX Workbench* → *End all links*). It
  travels in the address after `#`, which browsers don't send to the web server.
- **Installing from the desktop app:** the Python it downloads is checked against SHA-256 checksums
  built into the app (`desktop/src-tauri/python-runtime.json`); a different file is refused. The
  Kurator code comes from this repository's release over HTTPS. Archives are unpacked only inside the
  app's folder (no `..`, no links in the code download). Downloads use the system's certificates and
  proxy settings.
- **Staying current:** `update.bat` / `update.sh` upgrade every dependency to its newest compatible
  version and run `pip-audit`. On GitHub, CI runs the audit on every push and weekly, and Dependabot
  proposes updates. See [SECURITY.md](SECURITY.md) for reporting vulnerabilities.

## Development

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"                                # tests + pip-audit
pytest
python tools/make_sample_library.py /tmp/samplelib --count 3000   # messy test library
python tools/bench_index.py /tmp/samplelib /tmp/kdata               # indexing benchmark
kurator --data-dir /tmp/kdata --library /tmp/samplelib
KURATOR_RCLONE=/path/to/rclone pytest tests/test_rclone.py         # cloud tests (skipped without rclone)
pip install -e ".[ui-tests]" && playwright install chromium         # optional browser tests
python tools/ui_check.py 8765 /tmp/ui
pip install -e ".[ai]" && pytest tests/test_ai.py                    # AI tests (offline, random weights)
cd desktop && npm ci && npm run tauri dev                            # the desktop app (Rust + Node.js, docs/desktop.md)
```

## Roadmap

1. ~~Core: indexer, dates, thumbnail cache, virtual grid, selection model, panel, viewer~~ ✅
2. ~~Tags: hierarchy, hotkeys, filters, untagged view, re-link after outside moves~~ ✅
3. ~~Moves with preview, date preservation across disks, undo; browse + pin folders~~ ✅
4. ~~Move rules, XMP sidecars, keyword import, live folder watching, install/update scripts~~ ✅;
   ~~saved searches (saved views), a source/licence field, merging into other programs' sidecars~~ ✅
   Still open: optionally writing the date into the file itself (ExifTool), only when you choose
   to.
5. ~~Backup to disks/folders: incremental, verified, several targets, tag-folder layout, restore~~ ✅
6. ~~Cloud backup via rclone (Google Drive, several accounts, quota check); tag groups and projects;
   project export into game folders; backup reminders and automatic backups~~ ✅
7. ~~File type filter; vector, PDF, HEIC, PSD and art-app previews~~ ✅
8. ~~AI (optional): SigLIP 2 search and find similar, tag pools (zero-shot, trained on your tags,
   vision-language models), captions, review queue; near-duplicates; dataset export;
   OpenAI-compatible servers (llama.cpp, LM Studio, vLLM)~~ ✅
9. ~~Audio: waveforms, player, auto-play, tags, BWF/iXML, UCS, levels~~ ✅
   LUFS, BPM and key and the waveform view followed in 0.11.
10. ~~3D: previews for glTF/FBX/OBJ/STL/3MF/VOX and more, Blender thumbnails, 3D viewer, texture
    sets, Draco glTF, turntables on hover~~ ✅
    Next: Blender-rendered previews when Blender is installed.
11. ~~Video: frame thumbnails, hover scrubbing, recording dates, playback~~ ✅;
    ~~projects as the top filter, with automatic sources~~ ✅
12. ~~Texture sets, project export to Unity/Godot/Unreal, saved views, exact duplicates (also stored
    once in backups), Blender files in 3D, long sounds in orange~~ ✅
13. ~~Similar images, version stacks, compare mode, join images and contact sheets~~ ✅
14. ~~Waveform view with playhead and styles, LUFS/BPM/key, colour / shape / transparency filters,
    timeline, sprite sheets and texture atlases~~ ✅
15. ~~Textured 3D viewer with lights and map views, texture detection, 2D lit preview with companion
    maps, SVG sizes, engine projects left untouched~~ ✅
16. ~~Meshopt and Draco glTF, binary USD, turntables on hover, cutting regions out of sounds,
    Godot SpriteFrames/AtlasTexture export~~ ✅
17. ~~KTX2 textures, text-to-sound search (CLAP), Unity sprite import settings, print views (inks,
    ink limit, soft proofing, PDF boxes, spot colours, fonts)~~ ✅
18. ~~Basis Universal (ETC1S/UASTC) KTX2 textures, OpenEXR and Radiance HDR, multi-page PDF
    browsing, source/author/licence, training datasets, OpenAI-compatible vision servers, merging
    into other programs' sidecars, backup schedule~~ ✅
    ~~PIZ, DWA and B44 EXR, multi-part files and passes~~ ✅ 0.21
19. ~~Playhead analysis of sounds (optional): a Playhead view with looks, a Playhead section in the
    side panel, analyses kept per file and Playhead version~~ ✅
    ~~Library-wide analysis (command line or browser), filtering and sorting by sound character,
    Playhead strips as grid thumbnails, REAPER / Audacity markers; rows for long sounds~~ ✅ 0.17
    Next: a small study, with consent, of whether the strips and filters help people find sounds;
    curves as REAPER envelopes. (PureRef's board format isn't open, so boards are best made by
    dragging images into PureRef.)
20. ~~File tools: copy (also for delivery: private details out, credit in, zip), resampled copies,
    batch rename, delete to the system trash or Kurator's trash folder with undo, duplicate
    clean-up, quick destinations, a folder picker with recent destinations, the last tag on 0 / Q,
    hotkeys and settings per project~~ ✅ 0.18
21. ~~Desktop app (Tauri): native window, drops with paths, drag files out, right-click menu, Open with,
    installers~~ ✅ 0.19; ~~the app installs Kurator itself, update notices, SFX Workbench link, Blender
    material report and renders~~ ✅ 0.19.1
22. ~~Recording plans and sessions from a phone (Ballistic Foley Lab, Kurator Capture); research and
    archives: lists of files (CSV / JSON), SHA-256 checksums and verification, read-only folders,
    citation metadata; TIFF pages, pyramids and scientific data; Photoshop layers and PSB~~ ✅ 0.20
23. ~~OpenEXR: every compression, multi-part files, render passes; an HDR view (exposure, false colour,
    values); HDRIs: facts, chrome and grey balls, look around, light in the 3D viewer and in
    Blender renders~~ ✅ 0.21
24. ~~*Inspect* for 3D (UV layout over the texture, overlapping and mirrored UVs, texel density,
    scale and mesh checks); an output preview for print (separations, spot colours, overprint,
    screen printing; PostScript through Ghostscript)~~ ✅ 0.21
25. **Next:** SFX Workbench in a window of the desktop app; LogLuv TIFF and FITS (astronomy) if
    asked for.

## Cite Kurator

If Kurator helps your research, please cite it:

> Sandner, D. (2026). *Kurator* (Version 0.21.0) [Computer software]. Zenodo.
> https://doi.org/10.5281/zenodo.24717200

- [**doi:10.5281/zenodo.24717200**](https://doi.org/10.5281/zenodo.24717200) stands for all
  versions and always leads to the newest. Every release also has a DOI of its own (listed on that
  Zenodo page): cite that one to name the exact version you used.
- GitHub's *Cite this repository* (right sidebar) gives APA and BibTeX from
  [`CITATION.cff`](CITATION.cff); Zenodo reads [`.zenodo.json`](.zenodo.json) for each release.
- Author: Daniel Sandner, ORCID [0000-0002-1041-814X](https://orcid.org/0000-0002-1041-814X).
- Playhead analysis is described in
  [doi:10.5281/zenodo.24008128](https://doi.org/10.5281/zenodo.24008128).

## License

Copyright 2026 Daniel Sandner. Licensed under the [Apache License, Version 2.0](LICENSE); see also
[NOTICE](NOTICE).
