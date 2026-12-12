// What a Goal is called to the person: the eight around the centre are pillars, the one in the middle is the main goal, any other is a goal inside a pillar.
export const isPillar = (node) => node?.type === "goal" && (node.goal_kind === "lasting" || node.goal_kind === "finishing");
export const goalWord = (node) => (isPillar(node) ? "Pillar" : "Goal");
export const goalWordLower = (node) => goalWord(node).toLowerCase();
