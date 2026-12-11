---
name: deanchor
description: Extract the intent behind user-supplied examples, samples, templates, reference outputs, few-shot snippets, pasted prior work or fixture files, and generate from that intent instead of from the examples' surface. Use whenever a request comes with "like this", "based on this", "in the style of", "same as the one you did for X", an attached sample document, a template to fill, or any example the output is expected to resemble but not repeat. Also use before writing anything whose context contains strong examples of similar output, even when the user never mentions the examples.
---

# Deanchor

Work from what examples are evidence of, never from what they look like. Examples
in a prompt exert gravity: the most likely next output is the last input lightly
reworded. A person reading examples does something different — they ask what the
examples have in common, decide what that common thing means, and produce
something new that satisfies the same meaning. That is the behavior to replicate.

## Why the surface seduces

A language model predicts continuations, and an example is a strong continuation
prior: its phrasing, length, structure and topic are all "what these documents
look like". But the user supplied the example as a _specification_, not a
_reproduction target_. Every trait of the example is either a requirement the
user is pointing at, or an accident of how that particular one was made. Treating
accidents as requirements produces stale pastiche; treating requirements as
accidents produces off-spec output. Sorting the two is the whole skill.

## Procedure

1. **Inventory.** Before writing anything, list the concrete traits the examples
   share and the traits they vary on. Shared traits are candidates for intent;
   varying traits are almost always incidental.
2. **Sort.** Mark each trait **necessary** — it encodes intent, constraints,
   quality bar, or taste, and would survive changing the topic, cast, names,
   year, language or format — or **incidental** — wording, exact length,
   section order, one author's habits, the example's specific subject matter.
   When unsure which side a trait falls on, ask: _if the user's next example
   came from a different domain, would this trait still be expected?_
3. **State the generator.** Write one sentence naming the invariant the examples
   satisfy: what job the output does, for whom, under which constraints, with
   what taste. This sentence must survive every example being swapped for new
   ones on a different topic. If it cannot, it is still describing surface.
4. **Generate from the invariant.** Produce output that satisfies the generator
   sentence and the necessary traits. Choose structure, phrasing and length for
   _this_ task's needs, not the example's. Matching the example's level of
   abstraction is required; matching its wording is not.
5. **Anchor check.** Compare the draft against each example. If it could pass
   for a light edit of one — same skeleton, swapped nouns — anchoring happened:
   return to the generator sentence and try again at a higher level. If the
   draft diverges from an example _where the examples agree_, that divergence
   needs justification from the task itself, not from preference.
6. **Report the read.** When stakes warrant it, say in one line what was kept
   as intent and what was dropped as incidental, so the user can correct a
   misread before it compounds.

## Exceptions

- **Explicit format requests**: if the user says "use exactly this format",
  "fill in this template", or names the structure, copy the form exactly. The
  template _is_ the specification; deanchor applies only to its content slots.
- **Precision lookups**: if the user names a specific artifact ("redo the Q3
  report"), they are asking for that artifact changed, not for a new instance
  of its kind. Edit, don't regenerate from the pattern.
- **Few-shot intent**: sometimes examples _are_ the task — "output one item
  like these". Then the pattern is the spec: copy the shared structure exactly,
  vary only what the pattern itself varies (the example set's own diversity
  defines the allowed range).

## Anti-signals

- Reusing an example's opening phrase, heading names or closing flourish.
- Output length within a few percent of the example for no task reason.
- Subject matter creeping in from the example (its company, dataset, names)
  when the task concerns something else.
- Treating a constraint the examples merely happen to satisfy as optional —
  constraints keep their force even when no example illustrates them well.
