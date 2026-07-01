---
type: Index
title: Clinical Trial Analytics — Evolution Knowledge Bundle
description: OKF-style knowledge bundle documenting what to preserve, what to rebuild, and how to roll this PoC out to a multi-user pharma org without losing governance.
tags: [okf, governance, modernization, pharma, rollout]
timestamp: 2026-06-22T00:00:00Z
---

# Evolution Knowledge Bundle

This bundle documents the workspace's governance design as **portable knowledge**, separate from
the implementation docs in [`dashboard/ARCHITECTURE.md`](../../../dashboard/ARCHITECTURE.md) and
[`docs/current/architecture-detailed-v1.md`](../architecture-detailed-v1.md). Those describe what
the system *is*. This bundle describes what must *survive* as the data and the org around it
change.

Structured per the [Open Knowledge Format](https://cloud.google.com/blog/products/data-analytics/how-the-open-knowledge-format-can-improve-data-sharing)
convention: a directory of markdown files with YAML frontmatter, cross-linked instead of nested.

## Concepts in this bundle

- [`patterns/`](patterns/index.md) — properties of the current design that must hold true no
  matter how much the data or user base grows. Breaking one of these re-opens the hallucination
  or governance-leak risk this PoC was built to close.
- [`gaps/`](gaps/index.md) — places where the current implementation is correct for a one-operator
  localhost demo but will not survive contact with multiple real users or real pharma data.
- [`rollout/`](rollout/index.md) — a phased plan for moving from today's sandbox to a controlled,
  multi-user pharma deployment, stating which patterns each phase must keep intact and which gaps
  it closes.

## How to use this bundle

Before adding a table, metric, tool, or user to this workspace, check:

1. Does the change still route through [tool-only-data-access](patterns/tool-only-data-access.md)?
2. Is the new field's exposure declared in [single-source-governance](patterns/single-source-governance.md)
   before anything else references it?
3. Does the change introduce or worsen a gap in [`gaps/`](gaps/index.md)? If so, which
   [rollout phase](rollout/controlled-rollout-plan.md) is the right place to close it — don't
   silently absorb multi-user risk into the sandbox phase.
