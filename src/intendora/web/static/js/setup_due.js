// The one rule for "the setup questions are shown in place of the grid": the setup is not complete, the server names a next part, and the grid
// holds one goal or none. main.js decides the page with it; keep.js asks it again to know whether the setup's own entry is drawn.
export function isSetupDue(setup, goalsOnGrid) {
  const state = setup || {};
  return !state.complete && state.next_session != null && goalsOnGrid <= 1;
}
