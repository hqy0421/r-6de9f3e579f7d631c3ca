# BookMend

BookMend is a desktop bench for planning the repair of binding edges on a paper archive volume. It compares the surveyed clearance of the existing spine with a proposed assembly of paper guards and a full-length removable lining.

## Start

With Python 3.11+ and Tk 8.6, run `python -m bookmend` from the repository. The application ships with two synthetic survey samples and a small synthetic material catalog. No network, service or account is needed. The bench keeps the current trial in memory until the window closes or another sample is opened.

## Walk through a repair

1. Open **Estuary ledger**. Its 65–105 mm spine interval has only 160 µm before repair. Under normal tension it needs 200 µm of reserve. The default trial leaves 30 µm of slack where G06 and G19 overlap.
2. Select G06, change its stock to `strong`, and choose **Apply guard**. It still passes its local cutting check. The thicker guard turns part of the trial band red. Click the affected band to see the active layers and reserve. Export becomes unavailable.
3. Put `kozo` back and apply. Try `cross` to see how a rejected guard becomes an uncovered loss. To model a fresh clearance measurement, select a spine interval and apply its trial reading. The original column on the map retains the survey reading.
4. With an assemblable trial, export the SVG. Each group identifies a blank, its spine location and its material. The rectangle is at 1:1 scale and the arrow follows the fiber direction. Print at actual size and check the 20 mm scale line before cutting.

Spine positions run from the head to the tail in millimetres. A guard extends by the chosen lap at both ends of its measured loss and adds one lap to the missing edge depth. The bench requires a 3 mm minimum lap and a blank fully on the spine. It checks stock dimensions, grain direction, reversible rating and tension. A dry-fit band accumulates the material gauges wherever accepted blanks overlap. It passes when trial clearance covers that stack plus the tension reserve. Both the material ratings and the sizing rules are synthetic workshop rules.

## Segment diagnostic pattern

When a segment sits on its clearance limit, the bench plans two same-batch test stacks from an offcut pool: a **thin** group whose total gauge is strictly below the untouched `before_um` critical value and a **thick** group strictly above it, choosing the tightest reachable bracket. Every slip in a group must itself be at least as long as the segment span (default contact length `end - start` mm, boundary inclusive): a slip whose gauge suits the bracket but which is too short to contact the segment is listed as excluded and never enters a sum. If one side cannot be assembled, the achievable tier is kept and the missing side (`缺偏薄档` / `缺偏厚档`) is marked in the pane, the SVG and the HTML note.

The shipped pool is `samples/remnants.json` (id, gauge in µm, length and width in mm, batch and label); the pane can load another pool JSON. Open **Diagnostic pattern** on the workshop toolbar (or **More → Segment remnant pattern**), pick the segment — clicking the spine map selects the interval under the pointer — choose the batch and contact length, run **Find bracketing groups**, then export the 1:1 SVG 排查纸样 or the HTML note. The sheet carries the segment code (e.g. `S02` for the Estuary ledger 65–105 mm interval and its 160 µm critical clearance), draws each strip at its true length with a fiber arrow and a 20 mm scale check line, and enumerates the rejected short slips.

This pattern has no `Fit.ready` gate, unlike the formal cutting sheet: the segment-numbered paper pattern still exports while the formal blank is blocked by a trial conflict (for example after applying the `strong` G06 guard). The core API is `bookmend.fitting.blocks.plan_blocks` with `target_from_reading`, `load_remnants`, and `bookmend.handoff.pattern.make_pattern_svg` / `write_pattern_svg` / `pattern_report`; compatibility re-exports live in `bookmend.blocks`, `bookmend.remnants`, `bookmend.pattern`, `bookmend.fitting.*` alias modules and `bookmend.workshop.blocks.PatternPane`.

For the shipped S02 segment the pool yields thin **RM-09 (55 µm, 40 mm) + RM-05 (100 µm, 41 mm) = 155 µm (−5 µm)** and thick **RM-06 (45 µm, 45 mm) + RM-01 (120 µm, 46 mm) = 165 µm (+5 µm)**. RM-11 and RM-12 total the near-critical gauges on their own (155/165 µm) but are only 28/33 mm long, so the contact-length rule excludes them together with RM-13 and RM-14.

## Public tests

```bash
python3 -B -m unittest discover -s tests -p 'test_bench.py' -v
python3 -B -m unittest tests.test_pattern -v
xvfb-run -a -s '-screen 0 1280x850x24' python3 -B -m unittest discover -s tests -p 'test_desktop.py' -v
```

The desktop test uses the real Tk widgets and supplies an isolated path for the save dialog. On a system with a desktop display, run the second Python command directly. The full suite (bench, pattern planner/document, desktop and workshop panes) runs with `xvfb-run -a -s '-screen 0 1280x850x24' python3 -B -m unittest discover -s tests -v`.

## Workshop tools

Save a case to retain both the original survey and the current trial. Survey intake checks exact CSV readings and losses before opening a new trial. The inventory records material properties, supplier lots, sheet balances and their movements. Use the inventory button to make new material keys selectable in the current trial. Set BOOKMEND_INVENTORY to choose the inventory file.

Stock planning places the current rectangular blanks on entered supplies, without changing the chosen materials. The tray check is a separate physical staging estimate. The fit inspection lists intervals and part notes from the existing bench calculation and can print a working report.

The additional tools verify a measuring gauge against reference blocks, size a storage folder and its physical SVG folds, maintain a local envelope of actual repair photographs, and record a signed return checklist. These records are stored separately from the repair measurements.
