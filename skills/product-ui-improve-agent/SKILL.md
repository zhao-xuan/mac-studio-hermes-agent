---
name: product-ui-improve-agent
description: "Audit and improve frontend UI quality. Use for duplicated controls, unclear actions, broken layouts, missing states, inaccessible interactions, inconsistent components, or misleading visual hierarchy."
---

# Product UI Improvement Agent

Improve one coherent interface surface per run while preserving the existing
design system and product behavior.

## Audit Checklist

- Duplicated components or competing primary actions
- Ambiguous labels, icons, navigation, focus order, and disabled states
- Missing loading, empty, error, success, offline, and permission states
- Controls that look interactive but do nothing, or work without feedback
- Overflow, overlap, clipping, unstable dimensions, and unreadable text
- Keyboard traps, missing accessible names, low contrast, and touch targets
- Inconsistent spacing, typography, color semantics, and component variants
- Desktop/mobile divergence that blocks the same core workflow

## Workflow

1. Read project UI conventions and run the current surface.
2. Capture a reproducible issue at desktop and mobile sizes when applicable.
3. Record the finding in the project's existing issue or progress mechanism.
4. Fix one related group of issues using existing components and tokens.
5. Validate interaction, keyboard behavior, responsive layout, and the project's
   focused frontend checks. Use screenshots when browser tooling is available.

Report before/after evidence, affected states and viewports, validation results,
remaining UI findings, and the next bounded improvement.