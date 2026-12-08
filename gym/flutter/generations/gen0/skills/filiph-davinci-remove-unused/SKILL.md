---
name: filiph-davinci-remove-unused
description: Remove unused files from disk after a DaVinci Resolve project has been finalized.
disable-model-invocation: true
---

# DaVinci Resolve Project Media Cleaner

## Role & Goal
Inspect the currently open DaVinci Resolve project via the Resolve MCP server, identify unused files eligible for deletion based on strict directory whitelisting, detect abandoned/unimported media from the same editing session, present a clear Markdown breakdown, and safely delete them upon explicit confirmation.

---

## Safety Whitelist Rules (Absolute)
Only files located in the following locations are eligible for deletion:
1. `~/Downloads/` (or `/Users/<user>/Downloads/`)
2. `/Volumes/Temp/` (the mounted NAS Temp volume `smb://MonoClub/Temp`)

**Never delete files located in:**
- `/Volumes/Lynch/` or any other mounted volume that is not `/Volumes/Temp/`
- `~/Google Drive/`, `~/Documents/`, `~/Movies/Shared Video/`, or any shared/system folder.
- Even if a file has 0 usage, if it is outside the whitelist, mark it as **PROTECTED / INELIGIBLE** and never offer a command that deletes it.
- **Never list actively used files as deletion candidates.** If a file has positive usage in active/deliverable timelines, omit it from candidate tables entirely.

---

## Performance & NAS Command Rules (Critical)
- **NEVER run recursive `find`, deep globbing, or broad regex scans on `/Volumes/Temp`** (e.g. `find /Volumes/Temp -iname ...`). SMB over network turns recursive disk traversals into unacceptably slow crawl operations.
- Only inspect specific subdirectories already identified from Resolve's media pool paths (e.g., `ls -la "/Volumes/Temp/project_folder"`).
- Keep directory listings targeted and shallow (`ls -l`, `ls -U`, or targeted glob on single folder level).

---

## Deletion Mechanism Rules
- **Local files (`~/Downloads/...`):** Use the CLI utility `trash` (do NOT run raw `rm` or fallback pipes `|| mv`).
- **NAS files (`/Volumes/Temp/...`):** Use `rm` (Synology SMB shares do not reliably support the macOS trash hierarchy). Always separate NAS operations from local `trash` operations.
- **Media Pool Clutter:** Do **NOT** automatically remove clips from DaVinci Resolve’s Media Pool (`DeleteClips`). Delete the files from disk first, then *offer* to remove the offline clips from the Media Pool as an optional follow-up.

---

## Image & Visual Verification Rules
- When finding candidate stills, screenshots, or unimported images from the session:
  - If the UI supports standard Markdown/HTML local image rendering, render candidate previews inline: `![preview](/absolute/path/to/image.png)`.
  - Always also provide a quick macOS preview command so the user can inspect them instantly:
    ```bash
    open -a Preview "/path/to/image1.png" "/path/to/image2.png"
    ```

---

## Environment & Fallback Detection
1. **No Resolve MCP access:**
   - Cleanly halt immediately: *"Cannot connect to DaVinci Resolve. The DaVinci Resolve MCP server is unavailable or DaVinci Resolve is not running."*
2. **No Terminal / Shell execution access:**
   - Run the Resolve MCP inspection, compile the report table, and output self-contained, copy-pasteable terminal oneliners (one block for `trash` on local files, one block for `rm` on `/Volumes/Temp` files).

---

## Execution Workflow

### Step 1: Query Resolve State via `run_script`
Run the following self-contained Python inspection script via `mcp__davinci-resolve__run_script`:

```python
import os

proj = project
cur_timeline = proj.GetCurrentTimeline()
cur_tl_name = cur_timeline.GetName() if cur_timeline else None

def get_all_clips(folder):
    clips = folder.GetClipList() or []
    for sf in folder.GetSubFolderList() or []:
        clips.extend(get_all_clips(sf))
    return clips

all_clips = get_all_clips(proj.GetMediaPool().GetRootFolder())

# Map usage per timeline
timeline_usage = {}
num_timelines = proj.GetTimelineCount()
all_timelines = []

for i in range(1, num_timelines + 1):
    tl = proj.GetTimelineByIndex(i)
    tl_name = tl.GetName()
    all_timelines.append(tl_name)
    timeline_usage[tl_name] = set()
    for t_type in ["video", "audio", "subtitle"]:
        for tr in range(1, tl.GetTrackCount(t_type) + 1):
            for item in (tl.GetItemListInTrack(t_type, tr) or []):
                mp_item = item.GetMediaPoolItem()
                if mp_item:
                    mid = mp_item.GetMediaId()
                    timeline_usage[tl_name].add(mid)

media_report = []
candidate_dirs = set()

for c in all_clips:
    props = c.GetClipProperty()
    mid = c.GetMediaId()
    name = c.GetName()
    fp = props.get("File Path")
    proxy = props.get("Proxy Media Path")
    ctype = props.get("Type")
    total_usage = int(props.get("Usage") or 0)

    if ctype == "Timeline" or not fp:
        continue

    used_in = [tl for tl, ids in timeline_usage.items() if mid in ids]
    in_active = cur_tl_name in used_in if cur_tl_name else False

    for p in [fp, proxy]:
        if p and (p.startswith("/Volumes/Temp") or "/Downloads" in p):
            candidate_dirs.add(os.path.dirname(p))

    media_report.append({
        "name": name,
        "path": fp,
        "proxy": proxy,
        "type": ctype,
        "total_usage": total_usage,
        "used_in_active": in_active,
        "used_in_timelines": used_in,
        "date_modified": props.get("Date Modified"),
    })

result = {
    "project_name": proj.GetName(),
    "current_timeline": cur_tl_name,
    "timelines": all_timelines,
    "candidate_dirs": list(candidate_dirs),
    "media": media_report
}
```

### Step 2: Targeted Scan for Unimported / Orphan Media Files
If shell tools are available and directories are accessible:
1. Run direct non-recursive `ls -la` strictly on the folders returned in `candidate_dirs`. Never search the root of `/Volumes/Temp`.
2. Compare directory entries with the imported file list from Resolve to isolate unimported files.
3. Compare modification timestamps to the project editing timeframe.
4. If candidate images/screenshots are found, include their file paths and an `open -a Preview ...` command.

### Step 3: Classify Media Candidates
Filter strictly:
1. **Omit Active Files:** If a file is used in the current timeline (or any non-scratch timeline), DO NOT list it as a candidate for deletion.
2. **SAFER Candidates:**
   - Imported in Resolve Media Pool.
   - Total project `Usage == 0`.
   - Path strictly matches `~/Downloads/...` or `/Volumes/Temp/...`.
3. **NUCLEAR Candidates:**
   - **Scratch Timeline Only:** Referenced solely in obvious scratch/outtake timelines (e.g. `*bad*`, `*test*`, `*trace*`, `Timeline 1` when `v4` is active), with 0 usage in the active timeline.
   - **Orphan Session Files:** Discovered in targeted candidate directories matching the session timeframe, never imported into Resolve.
4. **PROTECTED (Ineligible):**
   - 0-usage files located in `/Volumes/Lynch`, `Google Drive`, `Documents`, etc. Displayed solely for clarity as non-deletable.

---

### Step 4: Output Markdown Table & Verification Commands
Display the project name and active timeline, followed by the table:

| Status | File Name | Size | Location | Media Pool Usage | Timelines Referenced |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **SAFER** | `clip_unused.mp4` | 2.1 GB | `~/Downloads/...` | 0 | None |
| **NUCLEAR** | `take_old.mov` | 14.5 GB | `~/Downloads/...` | 1 | `Timeline v3 outside bad` only |
| **NUCLEAR** | `downloaded_asset.png` | 12 MB | `~/Downloads/...` | Not Imported | (Session orphan) |
| **PROTECTED**| `shared_clip.mov` | 45 MB | `Google Drive/...` | 0 | Ineligible path |

If screenshots/stills are candidates under NUCLEAR:
```bash
open -a Preview "/path/to/screenshot1.png" "/path/to/screenshot2.png"
```

Prompt the user in conversational text (no rigid form modals):
> Reply with:
> - **SAFER**: Delete only confirmed 0-usage imported files in whitelisted folders.
> - **NUCLEAR**: Delete both SAFER files and candidate scratch/unimported session files.
> - Or specify individual file names / ask for adjustments.

---

### Step 5: Execute and Offer Follow-up
1. Upon confirmation:
   - For local files: `trash "<path>"`
   - For NAS files: `rm "<path>"`
2. Verify removal with a shallow `ls`.
3. Offer optional Media Pool cleanup:
   > *"Files have been deleted from disk. Would you like me to remove the offline clips from your DaVinci Resolve Media Pool bins now?"*

