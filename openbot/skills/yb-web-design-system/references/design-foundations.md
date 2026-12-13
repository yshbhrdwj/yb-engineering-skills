# Design foundations

Read once per Mode 4 task, not per page; outputs link the project design document rather than restating this file.

## Generic defaults

Signals to scrutinize, never bans: gradient-heavy backgrounds, glassmorphism, oversized rounded cards everywhere, repetitive three-column grids, purple SaaS dashboards, decorative icons, heavy shadows, giant headings with no hierarchy beneath them, purposeless empty space, and animation that delays the task. Each is acceptable only when it expresses the product's identity or serves its content. Ask of each choice: would this exact treatment fit a competitor in another industry? If yes, it is a default, not a decision.

## Hierarchy

Build hierarchy with as few signals as possible, in this order of cost: position and grouping, then size, then weight, then color, then decoration. Using all five at once flattens the result, because everything becomes loud. One dominant element per view; secondary information steps down one signal at a time. Space within a group must be visibly smaller than space between groups, roughly half or less, or the grouping reads as accidental.

## Optical corrections

Optical beats mathematical. The eye judges mass, not bounding boxes: a play triangle centered by its box looks left-heavy and needs nudging toward its point; round and pointed glyphs overshoot flat ones; text in a button with only lowercase and no descenders looks high when padding is symmetric; an icon beside text aligns to the cap height or x-height center, not the line box. Make such corrections once, in the component, with a comment explaining the optical reason.

Radii, border widths, and shadow levels belong to small sets; nested radii follow outer radius = inner radius + gap so curves stay concentric.
