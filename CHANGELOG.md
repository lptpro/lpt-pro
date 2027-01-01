# Changelog

## 0.26.0
- **Play all** (next to Loop in the video player): the videos play one after another, in the
  order the album shows them (with its filters and Oldest first). Photos and Live Photo clips
  are skipped. With Loop on, it starts again from the first after the last; with Loop off it
  stops after the last. While it's on, ← / → jump to the previous / next video at any time.
  Remembered.
- No black flash when a video opens: its album tile shows until the video's first picture is
  there.
- Connecting an iPhone: after "Unlock your iPhone" LPT Pro keeps trying by itself (before, it
  stopped until the iPhone was unplugged and plugged back in), and while it waits for you to
  tap "Trust" it says so ("Waiting for your iPhone…") instead of showing nothing.

## 0.25.12
- Linux: the iPhone USB service (usbmuxd) can get stuck, for example when an iPhone is plugged in
  while locked. LPT Pro now tells a stuck service apart from a stopped one ("The iPhone USB
  service isn’t responding"), and its button restarts the service. Before, it only "started" it,
  which did nothing while the stuck service was still running.

## 0.25.11
- Linux: LPT Pro starts with OpenGL switched off, so nothing in it can reach for OpenGL. On PCs
  where OpenGL can't start, even Qt's own video-frame conversion did, and the program closed
  when a video played. Choosing "Smooth" in the viewer's ⋯ menu turns OpenGL back on from the
  next start (only if it works on that PC).

## 0.25.10
- Build fix only: the tool that collects the license texts for the downloads released a broken
  version (6.0), which stopped the 0.25.9 builds. The build now uses the previous version.
  The program itself is the same as 0.25.9.

## 0.25.9
- Linux: the viewer now draws photos and videos itself by default (no graphics card or OpenGL
  needed), so it can't be closed by OpenGL problems on older or graphics-card-less PCs. The
  viewer's ⋯ menu is now on Linux too: "Smooth" (graphics card) can be chosen there.
- Windows: the ⋯ menu also offers this "Simple" display.

## 0.25.8
- Album mode with a big backup used more and more memory while you browsed (over 1 GB after a few
  minutes with 38,000 items). It now keeps only the most recent 600 tiles in memory; others
  come back from the preview folder on the disk when you scroll to them. Video tiles made in the
  background are saved for later instead of all being loaded at once.
- Windows: crash.log is no longer written. On Windows it also recorded harmless messages
  that Windows handles itself, which looked like crashes but weren't.

## 0.25.7
- Linux: opening a photo or video could close LPT Pro on PCs where the graphics card's OpenGL
  can't start ("Could not initialize GLX"). LPT Pro now tries the graphics-card video display
  once in a separate, short-lived copy of itself; if that fails, the viewer draws videos itself.
  Zoom, drag and right-click work there too.
- Right-click on a zoomed photo shows the whole photo again (as for videos).

## 0.25.6
- Linux: Album mode could close the program after a few seconds, and MOV videos had no tiles.
  - Videos are now decoded on the processor on Linux too (as on Windows), the stable route
    with every graphics driver.
  - Album mode makes video tiles with the FFmpeg tool, in its own process: quick, and a
    problem with one video can't close LPT Pro.
  - The system's FFmpeg is now started with the system's own libraries (the packaged Linux
    version pointed it at LPT Pro's bundled ones).
- Pressing Refresh while the album was still loading could close the program. Fixed.
- If LPT Pro ever closes unexpectedly, it leaves a note in crash.log (next to lptpro.log) for
  a bug report.

## 0.25.5
- No more black flash when stepping to the next photo or video in the viewer: the picture you're
  looking at stays until the next one is ready ("Loading…" appears only if that takes a moment).

## 0.25.4
- Zoom into a video while it plays: the mouse wheel zooms around the cursor (up to 800 %),
  drag to move around when zoomed in, right-click (or double-click, or the 0 key) shows the
  whole picture again. Each video starts showing the whole picture.

## 0.25.3
- Album mode stays on what you're looking at when you change a filter, "Oldest first", "Hide
  Live Photo videos" or the tile size: the photo or video you last opened (if it's on screen),
  else the one in the middle, stays where it was. A hidden Live Photo video gives way to its
  photo; a tile that's filtered out, to the nearest by date.

## 0.25.2
- Album mode keeps your place: Refresh, dates found a moment after opening, MP4 copies being
  made, and starring in the Favorites view no longer send the album back to the top.

## 0.25.1
- Album mode: "Oldest first" shows the oldest photos and videos at the top (newest first stays
  the default). LPT Pro remembers the choice.

## 0.25.0
- Make MP4 copies of your videos (Album mode): MOV videos get an MP4 copy (H.264) that plays on
  practically any TV, computer, phone or browser. The MOV originals are always kept; each MP4
  goes next to its MOV, with the same date and place.
  - Two sizes: Full size, or Smaller (1080p, about a quarter of the space).
  - All videos that don't have an MP4 yet, or just the ones you select (right-click works too).
  - Tiles show MP4 ✓, MP4 WAITING or MAKING MP4; Show → "Videos with / without MP4".
  - Pause, Stop, or close LPT Pro at any time: the list of waiting videos is saved after every
    video, so even after a power cut LPT Pro offers to continue where it left off.
  - Live Photo clips (and clips under 4 seconds) are left as they are.
  - iPhone HDR videos are converted so their colours look right on ordinary screens.
  - Uses the graphics card when it can; waits while you watch a video.
  - Each MP4 is checked (it opens, has the right length, its start and end play) before it counts.
- Windows: the FFmpeg video converter is now included. Linux: the .deb installs it.

## 0.24.0
- Faster "Add downloaded photos" and "Export favorites": on fast drives (SSD / NVMe) several
  files are copied at a time. LPT Pro starts with 2, adds more while that keeps making it
  faster, and stops when it doesn't. Hard drives, USB sticks, network drives and zip files
  stay at 2 at a time. HEIC to JPEG conversion is shared across the processor's cores.
  Every file is still verified, and nothing is ever overwritten. Copies from the iPhone
  are still one file at a time (the iPhone's file service is easily overloaded).
- New look for the Windows installer: dark, with the mascot, friendlier wording, and colour
  ticks on the "Checking this PC" page.

## 0.23.2
- While a video plays, tiles you scroll to still appear when they're quick to make (photos,
  and videos with a ready-made preview). Playback still comes first: nothing else that would
  decode a video runs until the video is paused or closed.

## 0.23.1
- Fixed: a video tile could show a picture from a different video (a late frame from the video
  made just before it). Album previews are made fresh once after updating.
- Videos with more than one sound track (newer iPhones add a "spatial audio" track that common
  players can't decode) now play the track that works, instead of playing silence. The log
  lists each video's sound tracks.

## 0.23.0
- Adding from a folder synced with iCloud for Windows (or a similar service): LPT Pro says how
  many files are fully on the PC and how many are previews still in iCloud, downloads those
  one by one as it copies them, and can "Free up space" on them afterwards (they stay in
  iCloud; files you keep on the PC aren't touched). The folder itself is only read.
- When the folder is synced, the "Done!" card warns not to delete files there in File
  Explorer (that can delete them from iCloud and the iPhone too) and explains Free up space.
- iCloud-only items are recognised in the backup even when the downloaded file has a
  different name (matched by exact size, file type and date taken), also after saving as JPEG.

## 0.22.1
- **Clear favorites** (Album mode, between Refresh and Export): removes all the stars after
  asking first. No photos are deleted, and exported copies stay.

## 0.22.0
- **Favorites** in Album mode: press F, click the ★ on a tile, or right-click → Add to
  favorites (works on a whole selection). Show → Favorites lists them. The list is kept in
  the backup folder; nothing is copied until you export.
- **Export favorites…**: copies the favorites into a separate folder (default "LPT Pro
  Favorites" in Pictures), organized by date or all in one folder, HEIC saved as JPEG by
  default. Shows the space needed first; exporting again only adds new favorites.
- The grid follows the viewer: a "you are here" outline and scrolling; the selection follows
  only when one item is selected, so a multi-selection is never lost.
- Click a blank area of the grid to deselect. Shift multi-select now works in Album mode too.
- No more "Connecting…" flicker: background checks for an iPhone don't change the screen.
- Viewer: F = favorite (Album mode); full screen is Tab (Esc to leave).
- Album right-click menu: Open, Add to / Remove from favorites, Show in folder.

## 0.21.0
- **Album mode** (iPhone | Album, top bar): browse the backup folder without the iPhone,
  by year and month, with the same viewer and video player. Right-click a photo for
  "Show in folder", which opens the file manager with that file selected. Previews are
  kept so later visits are instant.
- The connection to the iPhone is kept alive while nothing is happening, so it doesn't
  drop after sitting idle. The log notes when and why a connection ended.

## 0.20.1
- Library photos whose originals are stored on the iPhone outside the camera roll are now
  backed up (under their real names) instead of being counted as "only in iCloud".
- "Shared with You" photos from Messages are no longer counted as part of the library.
- Removed the "Include edit files (.AAE)" option (those files only mean something to Apple's
  Photos app).
- A plain explanation when the iPhone refuses to hand over a photo ("permission denied").

## 0.20.0
- **Add downloaded photos…** (next to Recheck): pick a folder or zip files, for example a
  download from iCloud, and LPT Pro copies them into the backup folder sorted by date,
  verified, skipping any already there. The source files are never changed. iCloud-only
  items that were added are marked ON PC.
- Photos saved as JPEG are still recognised by their original name.
- Fixed: the "Done!" card could fail to appear after an earlier one was closed.

## 0.19.1
- Privacy: with "Hide Recently Deleted" ticked, nothing is shown until LPT Pro knows which
  photos are deleted, so they never flash up on screen. The deleted list is read first.
- One "Show" choice replaces two checkboxes: Everything, On this iPhone, Only in iCloud,
  Not backed up yet (each with a count).
- iCloud previews are found in more places; items without a "date taken" use the date they
  were added to the library.

## 0.19.0
- Photos and videos that are only in iCloud now appear in the grid with the iPhone's own
  preview and their real name and date, tagged iCLOUD ONLY. "Hide iCloud only" hides them.
- Opening one shows the preview, clearly labelled as a preview.
- "Back up what's missing" first says how many are iCloud-only and will be skipped, with a
  "What can I do?" guide.
- Originals downloaded from icloud.com into the backup folder are recognised (same name and
  size) and marked ON PC.
- The show / hide choices moved to their own row, so the window fits smaller screens.

## 0.18.0
- Counts photos and videos that are in the iPhone's Photos library but only stored in
  iCloud ("Optimize iPhone Storage"), so the backup check never says "everything is backed
  up" while they're missing. An "Only in iCloud?" button explains how to get them.
- The log and `--check` now note where those items live on the iPhone (read-only).

## 0.17.1
- "Hide Recently Deleted" is always shown (ticked by default), also before an iPhone is connected.
- LPT Pro's own bookkeeping folders no longer appear in the folder list, and are hidden in
  File Explorer on Windows.

## 0.17.0
- Photos and videos in the iPhone's Recently Deleted album are recognised (read from the
  iPhone's Photos library, read-only).
- "Hide Recently Deleted" (on by default) keeps them out of the grid; a red DELETED tag
  marks them when shown.
- "Skip Recently Deleted" (on by default) leaves them out of "Back up what's missing" and
  the counts. Items you select yourself are always copied.

## 0.16.1
- New app icon.

## 0.16.0 – first public test release
- Copy photos and videos from an iPhone to a PC, verified, sorted by year and month.
- Backup check by file content; "Back up what's missing" with one button.
- HEIC → JPEG option, original dates kept, Live Photo pairs kept together.
- Fast previews from the iPhone's own thumbnails; built-in photo viewer and video player.
- Honest handling of photos that are only in iCloud.
- Plain-language Problems list; "Done!" card when a backup finishes.
- First-time setup help for Windows (Apple Devices) and Linux (usbmuxd).
- Windows installer for testers: checks for Apple's USB service and links to Apple Devices.
