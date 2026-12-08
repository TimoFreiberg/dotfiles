---
name: grill-me
description: "Use when planning, designing, or developing an idea"
---

Use `polytoken:clarifying-problems` as the base workflow, with these additions:

- **Which side has to change?** Planning here assumes the other system or an
  upstream dependency can't or shouldn't change. Ask: changing the other side
  may be cheaper.
- Look up missing code or environment facts yourself (or via `researcher` / a
  subagent) without blocking unrelated questions; only questions downstream of
  a pending lookup wait for it.
- Ask interview questions via `ask_user_question` (don't ask them as plain
  prose and end the turn), putting your recommended answer first with
  `(Recommended)` when offering options. Don't skip confirming the change's
  boundary and stated assumptions, and don't act on unresolved consequential
  choices until the operator confirms shared understanding.
