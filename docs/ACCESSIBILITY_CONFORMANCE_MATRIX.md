# Accessibility conformance review matrix

The review scope is the private admin application and its complete staff workflows. Apply [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/) levels A and AA. The table maps the observed source issues, targeted engineering checks and manual acceptance tasks. A browser scan covers only the DOM and states reached by its scenario. Review the [W3C ACT rule coverage](https://www.w3.org/WAI/standards-guidelines/act/rules/) when interpreting automated results.

| WCAG 2.2 criteria | Requirements and screens | Phase 07E coverage | Manual review and unresolved cases |
|---|---|---|---|
| 1.1.1 | FR-03, FR-06, FR-09. Posters, preview, cover, sponsor and control icons | Audit image names and decorative icons | Read meaningful alternatives for representative artwork, charts and exported artifacts |
| 1.2.1–1.2.5 | Pre-recorded and live media | Current admin screens provide images and documents | Review applicability for new audio or video content before adding it |
| 1.3.1–1.3.3 | FR-01–13. Forms, fieldsets, tables, labels and relationships | Add table captions, consistent named scrolling, heading levels and linked recurrence and export validation | Verify relationships via accessibility tree, reading order inside wide tables and instructions under data-rich states |
| 1.3.4–1.3.5 | FR-01, FR-03, FR-13. Orientation and input purpose | Responsive widths and sign-in autocomplete attributes | Device orientation, on-screen keyboard, password managers and assistive input purpose |
| 1.4.1–1.4.3 | FR-03–12. Status, data, warning and approval | Text labels distinguish statuses. Automated contrast checks on reached states | Category swatches, editable cover accents, image text, chart contrast and disabled controls compared against applicable exceptions |
| 1.4.4–1.4.5, 1.4.10–1.4.13 | FR-01–13. Resize, reflow, non-text contrast, spacing and hover/focus | Layout width and horizontal document overflow checks. Scroll regions preserve wide datasets | Browser zoom at 200% and 400%, text-only resize and spacing, forced colors, focus rings and hover or focus content |
| 2.1.1–2.1.2, 2.1.4 | FR-01–13. Keyboard access, no traps and shortcuts | Keyboard sign-in, skip, route focus, scroll, confirmation, cancel and focus return | Complete tasks with only keyboard, including date pickers, selectors, editor reordering, preview and external download dialogs |
| 2.2.1–2.2.2 | FR-01, FR-11. Timed sessions, codes and job polling | Error and retry guidance in authentication. Live render status | Review essential timing exceptions with the security owner. Verify expired challenges and polling interruptions with AT |
| 2.3.1 | FR-06, FR-09. Moving content | Review static UI and existing reduced-motion styling | Check applicability to future animated content and uploaded media |
| 2.4.1–2.4.7, 2.4.11 | FR-01–13. Skip, page titles, order, names, headings and focus visibility | First-tab skip, dynamic titles, labeled main region, route focus and visible outlines | Full tab order over real data, zoomed sticky sidebar, focus on state changes and visibility with alternate themes |
| 2.5.1–2.5.4, 2.5.7–2.5.8 | FR-01–13. Pointer, label in name, motion, dragging and target size | Native controls and text labels. Increased minimum button/input size | Touch target spacing for native checkboxes and inline controls, stylus and touch use, alternate navigation |
| 3.1.1–3.1.2 | FR-06, FR-13. Document and passage language | Automated document language check | Identify language changes in staff-authored content and accessible names |
| 3.2.1–3.2.4, 3.2.6 | FR-01–13. Predictability, navigation and help | Consistent workspace navigation and action names. Staff guide and escalation paths | Confirm behavior of affected filters and selectors on input, and help access across complete processes |
| 3.3.1–3.3.4, 3.3.7–3.3.8 | FR-01, FR-03–12. Errors, instructions, prevention, repeated entry and accessible authentication | Form feedback and linked date validation. Native paste/autofill. Named confirmations and existing reason/confirmation forms | Exercise backend validation across all fields, redacted errors, repeated entry exceptions, MFA, recovery and assistive password managers |
| 4.1.2–4.1.3 | FR-01–13. Name, role, value and status | Native dialog with name and description. Expanded/selected state and live messages | Screen-reader announcements for stacked changes, render polls, receipts, workbook import and recovery transitions |

## Manual acceptance

The first hosted pass scanned 19 states on each of Chromium, Firefox and WebKit with zero confirmed axe violations. Axe returned review items for ARIA attribute applicability, text contrast, visible label and accessible name agreement, and column headers with associated data cells. Recheck those rules on populated and empty states with the manual evidence below. [Initial browser evidence](https://github.com/jeresaf/mukyakazze/actions/runs/46636469488)

Use current supported Chrome and Firefox with NVDA on Windows and Safari with VoiceOver on macOS or iOS where available. Record OS, browser, AT version, input method, zoom, scenario, result, severity and reproducible evidence. Add target device and password manager combinations required by the staff audience. Exercise authentication and recovery, collection and verification, editorial issues, renderer and receipt operations, workbook feedback, media, administration and audit. Review exported PDF and PNG usability separately with the editorial owner and intended recipients.

Keep formal conformance and staff acceptance open until complete process review, remediation, documented rechecks and named approval. [Staff matrix](UAT_ACCEPTANCE_MATRIX.md) · [Acceptance form](STAFF_ACCEPTANCE_FORM.md)
