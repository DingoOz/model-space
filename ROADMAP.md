# Roadmap

Where `model-space` goes next. Ordered roughly by what I'd build first; each item
is meant to stand on its own.

Labels: **[safety]** protects the user's data · **[insight]** tells them something
they can't currently see · **[reclaim]** gets space back · **[reach]** widens who can
use it.

Effort: ~ small · ~~ medium · ~~~ large.

---

## Done

- **SMB network shares as disks** — [reach] · ~~
  Mount `//host/share` via `mount.cifs` into `~/.local/share/model-space/mnt/`,
  persist the share in `config.json` with credentials mode `0600`, remount on
  startup, show offline cards with Mount / Forget, and treat the share as an
  ordinary disk for scan / move / clean-up. Key `s` or **Add SMB share…** on
  Storage. Needs `cifs-utils`.
- **SMB autoscan** — [reach] · ~~
  From Add SMB: username + password (+ optional host) → **Find shares** scans
  local subnets for TCP 445, lists disk shares per host (`smbclient` or built-in
  SMB2/NTLMv2), multi-select and mount. Host blank = whole LAN.
- **Filter language** — [reach] · ~
  `kind:gguf size:>10G older:90d disk:nvme flag:svc -name:whisper` in the filter box on
  Move and Clean up. A bad token matches nothing and says why.

## First batch

Three independent, contained changes that together cover safety, insight and easy
space.

1. **Trash + undo** — [safety] · ~~
2. **GGUF / safetensors header metadata** — [insight] · ~~
3. **Junk & orphans screen** — [reclaim] · ~

Before starting feature work on the grouping code, lock down `group_files`,
`build_models` and `plan_moves` with unit tests — they are pure functions over
`FileRec`/`Model` and are the parts every item below leans on. Only the
filter language has tests so far (`tests/`).

---

## 1 · Close the trust gap

### Trash + undo · [safety] · ~~

`remove_path()` calls `os.unlink`/`shutil.rmtree` outright, so deleting 40 GB with
one `d` and a typed word has no way back.

- Move to a per-disk `.model-space-trash/` — a same-filesystem rename, so it's
  instant and costs no extra space — with a `.trashinfo` recording the original
  path, size and timestamp. Cross-filesystem deletes keep the same record format and
  fall back to a copy.
- A `History` screen reading `~/.local/state/model-space/history.jsonl`: what moved
  or deleted, when, how many bytes freed.
- `model-space undo` (restore the last op) and `model-space purge`.
- Auto-purge after N days or once the trash passes a size budget.

### Pin and exclude · [safety] · ~

`~/.config/model-space/config.json` currently holds only `theme` and `dest`. Two new
persisted actions:

- **Pin** a model so *Pick oldest*, `d` and any future bulk action refuse it. The
  `svc` flag covers part of this and only part.
- **Exclude** a folder from the scan, without having to repeat `--root` logic or
  edit `SKIP_DIR_NAMES`.

---

## 2 · Know what you actually have

### Read GGUF and safetensors headers · [insight] · ~~

No metadata is read anywhere in the scanner. Both formats carry a cheap-to-read
header (GGUF's KV section, safetensors' JSON header) that fits the existing scan and
lands in `Model.extra`, which is already cached in `index.json`.

That unlocks: quant type (`Q4_K_M`), architecture, parameter count, upstream name,
and a *needs ~X GB RAM/VRAM* estimate. The estimate needs system memory and GPU
data, which nothing reads today — `/proc/meminfo` plus `nvidia-smi`/`rocm-smi`,
sampled on the existing tick.

Add `arch` / `quant` columns, sorts and filters.

### Quants view · [insight] · ~~

Built on the header metadata: group by base model, show every quant of the same
weights that exists on disk, suggest keeping the two actually run. For a typical
local-LLM hoard this is the largest single reclaim available, and it's invisible to
the current name-based grouping (`QUANT_RE` matches filenames only).

### Serving-now tab (tab 4) · [insight] · ~~

`open_weight_files()` and `users_of()` already read `/proc/*/fd` and `/proc/*/maps`;
that data is only used to block operations today. Surface it: which models are
loaded right now, RSS, GPU memory, port, uptime, which process to stop.

### What "other" is · [insight] · ~~

`DiskCard` renders *models / other / free*, but "other" is just a number. Add a
drill-down to the biggest non-model directories per disk — `~/.cache`, Docker
`overlay2`, journald, thumbnails. Makes the app useful on disks that hold no models
at all.

---

## 3 · Reclaim more space

### Content dedupe with consolidation · [reclaim] · ~~

`mark_dups()` compares `(basename, size)` only, so the `dup` flag reports a
suspicion rather than a fact.

- Sample-hash the candidates: size + first and last 4 MiB + a couple of interior
  samples. Cheap enough to run at scan time on the `dup` shortlist.
- Offer **hardlink consolidation**, and `FICLONE` reflink copies on btrfs/XFS.
- This is the real fix for the same weights living in the HF hub cache, an Ollama
  store and a manual folder at once: space back, every path still working.

### Junk & orphans screen · [reclaim] · ~

A "Reclaim" tab with checkboxes and a total before running. The pieces are mostly
detected already, they just aren't collected into one action:

- abandoned downloads (`.incomplete`, `.part`, …) older than N days
- empty folders left behind by deletes
- broken symlinks inside `models--*/snapshots`
- Ollama blobs referenced by no manifest — today that garbage is only collected as a
  side effect of `ollama_delete()` when a tag happens to be deleted
- HF cache blobs no snapshot points at
- LLM-related caches: `~/.cache/huggingface`, `xet`, pip/uv

### Start/stop the service · [reclaim] · ~

`service_refs()` finds the unit and `unit_states()` reads whether it's active, and
the result is only used to set the `svc` flag and to skip the model in *Pick oldest*.
Offer `systemctl [--user] start/stop/restart` on it, so the app manages the server as
well as the file.

### True last-used history · [insight] · ~~

The README is candid that `relatime` is daily-granularity and that backups,
checksums and indexers count as use. An opt-in logger — `model-space daemon`, or a
systemd timer that samples `/proc` for a minute and exits — appending "model X
mapped by PID Y at T" to `history.jsonl` gives an accurate last-loaded date and lets
Clean up sort by real usage frequency.

### Move niceness · [reclaim] · ~

An optional speed cap plus `ionice`/`nice` on the copy worker, so a multi-terabyte
shuffle doesn't stall the server currently mmapping from the same spindle. The
page-cache bypass in `copy_file()` already handles the eviction half of this.

---

## 4 · Reach

### Saved filter presets · [reach] · ~

Named saved filters in `config.json`, on top of the filter language. An `arch:` token
can join it once header metadata is read.

### Headless mode · [reach] · ~

`--list` is the only non-TUI path today. Add `--json` with stable field names, plus
`--filter`/`--sort`, so:

```sh
model-space free --json                      # cron disk alerts
model-space delete --filter 'older:180d' --dry-run
```

### Copy / export to another machine · [reach] · ~~

`plan_moves()` handles same- and cross-filesystem. Add copy-to-disk and copying over
`ssh` (rsync-style, verify, optional delete-source-after-verify), which is what
migrating a box actually needs.

### Fetch — "install here" · [reach] · ~~~

Pull from Hugging Face or Ollama into the selected disk, reusing the destination
picker that already shows free space *after* the operation, and the
page-cache-bypassing writer in `copy_file()`. Needs resume and a partial-download
marker that the scanner already understands.

---

## Not planned

Anything that turns this into a model manager with its own download queue, a web UI,
or a daemon that must always be running. The value is that it's one file, starts
instantly from a cached index, and does nothing to your files that you didn't ask
for.
