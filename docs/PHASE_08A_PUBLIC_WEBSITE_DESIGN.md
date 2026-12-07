# MUKYAKAZZE public website design specification

Proposed component and layout direction for [Phase 08A](PHASE_08A_PUBLIC_WEBSITE_SPECIFICATION.md). Brand, typography and public copy require owner review. Use synthetic content and original or rights-cleared placeholder artwork.

## Visual foundation

Use a warm paper background (`#FBF8EF`), white surfaces (`#FFFFFF`), ink (`#171715`), muted text (`#514F46`) and a yellow accent (`#FFD400`) drawn from the issue cover default. Pair ink text with yellow fills. Use a dark blue focus outline (`#143FA0`) with an offset and validate its contrast on every interactive surface. Use text and icons for cancellation, errors and availability. Verify actual component contrast at WCAG AA, including hover, focus and image overlays.

Set editorial display headings in Georgia and interface/body text in system sans initially. Body starts at 1rem with 1.5 line height, page headings scale from 2rem to 3.5rem, and paragraph measure is capped near 65 characters. Prefer system fonts until brand and licenses are approved. Use a 4/8/16/24/32/48 px spacing scale, fluid 16–32 px page gutters, and a 72 rem content width. Use 44 px touch targets where practical and never rely on hover.

## Page layouts

| View | Mobile-first arrangement | Wider viewport |
| --- | --- | --- |
| Header/footer | Wordmark, Events link, compact Menu disclosure for additional enabled sections, skip link and contact in footer | Visible primary navigation; current section marked with text and accessible state |
| Homepage | Masthead, Browse events link, next authorized events and optional current issue card | Two or three cards per row and an issue feature alongside the event introduction when present |
| Browse | Search and date/category controls above event list; applied filters and clear action | Filter row or rail next to two to three columns of cards |
| Calendar | Agenda grouped by Kampala date with previous/next month controls and a link to browse | Optional 7-column month summary with date links to the same agenda. Long event lists stay in the agenda. |
| Event detail | Title, date and time, venue/locality, price, cancellation if authorized, then media and approved description | Main content and concise logistics panel; action order matches reading order |
| Categories and directory | Linked categories guide discovery. Venue and organizer labels appear on details; approved directory entries use a simple list when enabled | Two-column list where useful |
| Magazine | Cover, issue title/date and approved synopsis, with explicit Read and Download links where available | Cover and synopsis side by side, followed by current authorized issues |
| About and Contact | Direct copy and organizational contact channel | Single readable text column |

Start with one column through narrow phones, two when cards can retain a minimum readable width around 16 rem, and three around 64 rem. Test 360 px and 320 CSS px reflow. Omit navigation links for disabled features. Use real headings and landmarks. Keep filter controls labeled; expose filter changes and result counts through a polite announcement on submissions. Keep focus visible and stable, return focus when closing a disclosure and preserve URL filters across back navigation.

## Component behaviors

- **Event card** shows a heading link, date and time, venue/locality, category and price when available. A 4:3 image slot is optional and uses a fixed aspect ratio to avoid layout shifts. Decorative images have empty alt text. Show a readable cancellation label if policy allows that record to remain visible.
- **Date and price** use human-readable Kampala dates and time. Show end date when the event spans midnight, and display Free, UGX amounts and Price unavailable as distinct labels. Use tabular numerals where helpful.
- **Search controls** are a navigable form with submit, clear and pagination links. Use the same controls for category and calendar browsing where relevant. A loading placeholder keeps layout stable and announces progress once.
- **Magazine card** uses a rights-cleared cover asset and identifies issue date, file type and file size when useful. Provide an accessible HTML equivalent or a reviewed accessible PDF. Grid previews and cover text have accessible names. Avoid embedding a document viewer as the only reading path.
- **Empty and error states** distinguish no upcoming events, no matches and temporary service failure. Offer clearing filters, changing dates or retrying as relevant. An inactive detail or file uses the generic unavailable page with a browse link. Temporary errors expose no stale content or operational details.
- **Metadata** shares the approved title and description, canonical URL and optional approved sharing image. Use public-only event structured data where accurate and omit optional fields with uncertain facts. Normalize or noindex filtered variants; list active canonical pages in the sitemap. Keep the loopback prototype unindexed.

## Prototype fixture review

Use invented examples such as “Paper Lantern Studio Session” at “Demo Courtyard” and “MUKYAKAZZE Demo Issue 01”. Review a normal listing, a long title, an image-free record, a free event, a priced event, an overnight occurrence, selected filters, no matches, unavailable detail and a simulated connectivity failure. Include synthetic withdrawn and private sentinel inputs in separate test fixtures and assert that they never enter rendered surfaces. Review mobile, wide desktop, 200% zoom, keyboard order, assistive technology announcements and perceived stability on slower connections. Use static local artwork for the first review and defer remote fonts, embeds and optional imagery.
