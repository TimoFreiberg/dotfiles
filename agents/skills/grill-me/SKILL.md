---
name: grill-me
description: "Use when planning, designing, or developing an idea"
---

# Clarifying problems

Use this for a task that can be scoped in one conversation. For work as broad as designing an entire application, first identify a bounded part to discuss. If the brief and the available evidence already settle the task, proceed without an interview.

- **Which side has to change?** Planning here assumes the other system or an
  upstream dependency can't or shouldn't change. Ask: changing the other side
  may be cheaper.
- Look up missing code or environment facts yourself (or via `researcher` / a
  subagent) without blocking unrelated questions; only questions downstream of
  a pending lookup wait for it.

## Separate facts from decisions

Read the brief, relevant project guidance, and existing behavior before asking questions. For delegated research, use a research subagent when available. Give it a specific question, say where to look, and identify what is already known. If you can investigate directly, do so. Research can tell you what the product does now; it cannot tell you what the user wants it to do next.

For a small change, focus on correctness: rules, constraints, edge cases, and what people will see or experience. For example, when adding a booking field, check how existing bookings represent an unknown value before asking whether the new field is required for future bookings.

For a medium-sized change, establish the goal and what belongs in the work before resolving details. Ask about inclusion directly: “Should the first version let staff change existing bookings?” Then work through each included part as a bounded problem. Follow dependent questions within one topic before switching topics. Keep a short list of unfinished branches if you need it, not a task tracker for every conversation.

During planning, ask the user about unresolved choices that affect what people see or experience, even if you have a reasonable recommendation. Follow the user's instructions if they delegate those choices or direct you to proceed without questions. State consequential assumptions, and get any required authorization separately. Do not ask the user to settle facts you can verify, and do not treat a preference as authorization.

## Ask only when the answer matters

Use the host’s interactive question tool when available. Put your recommended answer first and mark it “(Recommended)” when offering options. Confirm the change’s boundary and stated assumptions before acting on unresolved consequential choices.

Before offering choices, check the decision. Are at least two reasonable, and would choosing between them materially change the work? **You may skip the tool call** if you discover that the alternatives were manufactured and no real decision remains. Do not use that permission to skip necessary approval or an unresolved user preference. If you need the user's input but there are no useful predefined choices, ask a focused free-text question rather than inventing options.

When two plausible interpretations of a behavior produce different observable outcomes, pose the smallest concrete distinguishing input with the candidate outcomes (“Under input X, should behavior be A or B?”) instead of an abstract prose question. Once the user chooses, preserve that case as a lasting regression or property test (or an acceptance criterion in the plan) where practical.

If you use the host’s question tool, put the complete briefing in the question or its context field: repeat the question, viable choices if any, relevant findings, constraints, and trade-offs. The panel may replace the conversation view. The preview does not substitute for the briefing. If the tool is unavailable, ask the focused question in conversation and wait when the answer is needed to proceed.

Stop when the decisions needed for the next step are settled. Carry forward the agreed scope, what success looks like, the governing rules, and any assumptions that still matter. Reopen a decision if later evidence changes its premises.
