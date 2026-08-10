# Product adversarial audit

This is a product-risk checklist, not a claim that every interaction is done.
The first column identifies the user job; the last column is the next
release-level risk to resolve.

| Page | User job | Current guardrail / improvement | Remaining risk |
| --- | --- | --- | --- |
| Chat | Ask with personal context and files | Conversation title derives from first question; rename/delete and PDF/TXT/MD attachments added | Attachments are session-scoped and need clearer source citations in answers |
| Agent Studio | Observe an expensive background run | Replayable event stream, status and approval flow | “Agent activity” can still look useful without a measurable learner outcome |
| Dashboard | Decide what to do now | Tasks, mastery and usage make state visible | A dense dashboard can distract from the single next action |
| Roadmap | Commit to a realistic goal | Plans, stages and acceptance criteria exist | Need capacity-aware deadlines and explicit trade-offs when scope changes |
| Tasks | Finish the next small unit | Overdue tasks surface; completion emits an audit event | Repeated deferral needs a reschedule / reason interaction, not shameful red counters |
| Quiz | Test understanding rather than recall | Scores feed adaptive loop and evidence ledger | Need answer uncertainty and “I do not know” as first-class signals |
| Revision | Remember over time | FSRS queue separates review from new learning | The queue needs a workload cap and a visible reason for each card |
| Feynman | Explain to expose gaps | Explanation flow supplies evidence | Feedback must show a concrete missing link, not only a numerical score |
| Materials | Bring trustworthy source material | Upload constraints and content hash dedupe | Need citation location, processing state and deletion/retention control |
| Skill graph | See prerequisites and weak points | Graph and mastery views provide structure | Graph edges should state confidence and evidence, otherwise they overclaim |
| Insights | Find patterns, not labels | Blindspot profile is evidence-backed | Sensitive conclusions require a confidence threshold and a dispute action |
| Export | Reuse personal learning data | CSV/Markdown/PDF routes exist | Export must disclose exactly what leaves the device and whether uploads are included |
| Settings | Control cost and providers | Token usage and provider configuration exist | Secrets need a clear storage/security boundary before public deployment |

## Non-negotiable interaction rules

1. Every AI suggestion must say what evidence it used or say that it is a
   hypothesis.
2. Destructive actions need a confirmation and a recoverability statement.
3. Empty states should offer one safe next action, not a full product tour.
4. Mobile actions must remain reachable with the keyboard open; side panels are
   drawers, never permanently competing columns.

## Release acceptance matrix

| Page | User task | Failure path | State / next action | Status |
| --- | --- | --- | --- | --- |
| Dashboard | Decide the next action | Tasks API fails | Error is contained; CTA falls back to target/settings | implemented |
| Tasks | Complete or reschedule work | Update fails | List reloads and error is actionable; postpone moves to tomorrow | implemented |
| Roadmap | Turn a stage task into today’s action | Duplicate click | Update is idempotent on the same task/date and refreshes the plan | implemented |
| Quiz | Recover from a wrong answer | Grading fails | Error stays visible; result links to Revision and Insights | implemented |
| Revision | Finish a due card | Review fails / queue empty | Retry state or empty state; success reloads the queue | implemented |
| Feynman | Close a concept gap | Evaluation fails | Error remains visible; result links to material and quiz follow-up | implemented |
| Materials | Trust and correct a source | Source is wrong | Confirmation precedes index removal; original record remains | implemented |
| Insights | Verify a blindspot | Evidence is insufficient | Evidence count and transfer probe are visible; empty state blocks overclaiming | implemented |
| Agent Studio | Understand system behavior | Stream disconnects | Reconnect/error state; UI labels the learning-loop stages over Worker names | implemented |
| Settings | Configure safely | Provider test fails | Error is shown; Web/private deployment boundary and masked key are visible | implemented |

Automated acceptance covers API states and production compilation. Browser-only
visual checks remain a release gate for the later Web deployment pass: widths
375/768/1024/1440, keyboard focus in drawers, and no horizontal overflow.
