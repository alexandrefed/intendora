# ADR 0001: A cell is row and column of the 9x9

## Status

Accepted 24 Nov 2026, in the architecture (section 9.3, "DOM", and its rule B10). Confirmed by the review of step 6 on 28 Nov 2026, which found the page reading it another way. In force.

## Context

A square's place can be written two ways: as row and column of the whole 9x9, or as a block and a position inside that block. Both are natural, and both appear in the product: the projection sends cells, while a node's link to its parent stores a position from 1 to 8.

In step 6 the server sent cells as row and column, but the first browser test described them as block and position, and the page was built to that test. Every test passed, and 10 of the 17 placed squares were drawn in the wrong place: the eight related Goals did not ring the centre (review of step 6, finding 1).

## Decision

- A **cell** is `"<r>-<c>"`: row `r` and column `c` of the 9x9, both 1 to 9, row 1 at the top and column 1 at the left. The projection lists cells row by row.
- Each square's element id is `sq-<r>-<c>`, equal to its cell, with `role="gridcell"` and `data-node="<node id>"`.
- A **position** is where a node sits around its parent: 1 to 8, clockwise from the top-left of its block. It is stored on the link, never sent as a cell.
- Positions map to the reading order of a block (0 to 8, row by row, 4 the centre) through the one table `READING_INDEX` in `src/intendora/model.py`: `{1:0, 2:1, 3:2, 4:5, 5:8, 6:7, 7:6, 8:3}`.
- The one conversion from a block and a reading index to a cell is `cell_of(block, inner)` in `src/intendora/view.py`. No other code converts.
- The page parses a cell as row and column only. The block of a cell is `3*floor((r-1)/3) + floor((c-1)/3)`; its place inside the block is `3*((r-1)%3) + (c-1)%3`.

## Consequences

- Tests check where a square is drawn: its on-screen row and column, measured from layout offsets without transforms, must equal its cell (`tests/browser/test_square_positions.py`).
- A node can show in two cells (a related Goal is in the ring and at the centre of its own block). It then has two squares and two ids, so code and tests find a square by its cell, never by its node id.
- Patches repaint by element id, which depends on these ids being stable (architecture decision AD-10).
- The word "position" is never used for a cell, and "cell" never for a position (`docs/GLOSSARY.md`).

## Rejected

- **`<block>-<position>` as the cell.** It is what the first test wrote; it drew 10 of 17 squares in the wrong place, and the arrow keys followed the same wrong layout.
- **The node id as the square's id.** A related Goal shows twice, so ids would not be unique.
- **Storing cells on nodes.** A node's place follows from its link and position; storing a cell would let the two drift.
