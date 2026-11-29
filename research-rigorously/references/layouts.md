# Layout picker

Pick ONE layout per page, from the claim shape. Record the choice in the lesson header. The Layout column lists the `layout` keys `scripts/lesson.py` and `scripts/render.py` accept.

| Claim shape                              | Layout (`layout` key)                                       | Data shape    | Mode                             |
| ---------------------------------------- | ----------------------------------------------------------- | ------------- | -------------------------------- |
| one mechanism                            | concept                                                     | text sections | learn, rules, answer, recommend  |
| items with the same attributes           | table                                                       | table         | learn, rules, recommend          |
| ordered procedure                        | steps                                                       | list          | rules                            |
| dated events                             | timeline                                                    | list          | learn                            |
| causal chain                             | cause-effect                                                | list          | learn                            |
| a thing's parts and how they connect     | diagram                                                     | diagram       | learn                            |
| conditions and outcomes                  | decision-tree                                               | diagram       | rules                            |
| terms                                    | glossary (entries auto-linked)                              | text sections | learn, rules                     |
| quick reference                          | cheat-sheet                                                 | list          | rules                            |
| question-shaped topic                    | qa, sparingly                                               | text sections | learn                            |
| any page                                 | layered wrapper: answer, detail, sources (frame, not a key) | none          | all                              |
| status-bearing claims                    | claim cards (verify renders it; not a key)                  | none          | verify                           |

Layered wrapper is the default frame. Direct explanation only; no narrative. Layout and mode choose structure only; neither is printed on the page.
