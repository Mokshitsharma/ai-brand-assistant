# UI / UX design

## Concept

A brand strategist's desk. The left side is the conversation; the right side is the **brand sheet**,
a live spec card that shows what the assistant currently recommends. When a reply changes a field,
that field gets a short highlighter sweep, so the user sees exactly what the last message changed.
That highlight is the one memorable motion; everything else stays quiet.

## Layout

```
Desktop (>= 960 px)
+--------------------------------------------------------------+
| Brand Assistant   [ Brand dropdown v ] [New brand] [Delete]  |
+--------------------------------------+-----------------------+
| chat history                         | Brand sheet           |
|   user bubble (right)                |  swatch + big name    |
|   assistant reply (left, markdown)   |  name options         |
|                                      |  tagline + alternates |
|                                      |  audience / tone      |
| [ message box ............ ] [Send]  |  keywords / constraints|
+--------------------------------------+-----------------------+

Mobile (< 960 px): header, then a two-tab switch "Chat | Brand sheet".
```

Content is left-aligned. Chat column max width 760 px for readable line length.

## Colour tokens

| Token | Hex | Use |
|---|---|---|
| paper | `#F6F7F9` | page background (cool grey, not cream) |
| surface | `#FFFFFF` | chat area, brand sheet |
| ink | `#18202B` | body text |
| muted | `#5B6573` | secondary text |
| line | `#DDE1E7` | borders |
| ultramarine | `#3446E0` | primary actions, user bubbles, focus ring |
| marker | `#FFE58A` | highlight on fields that just changed |
| danger | `#B42318` | errors, delete |

Each brand also gets a swatch colour derived from its id, so brands are recognisable at a glance.

## Typography

- **Instrument Sans** for all UI and body text (16 px base, 1.55 line height).
- **Instrument Serif** only for the recommended brand name on the brand sheet (40 px), set like a
  wordmark. It is the only display type on the page.
- Sentence case everywhere. No all-caps labels.

## States

| State | Behaviour |
|---|---|
| No brands | Centered invitation: "Create your first brand" with the create form button. |
| Brand with no messages | Three starter prompts the user can click ("I want a fitness brand…"). |
| Loading | Send button disabled, typing indicator bubble, input kept. |
| Error | Inline error row in the chat with the server message and a "Try again" button. |
| Empty brand sheet | Fields show "Not set yet" in muted text. |

## Accessibility

- Visible focus ring (2 px ultramarine) on every control.
- `aria-live="polite"` on the chat log; the dialog uses `<dialog>` with a labelled form.
- Respects `prefers-reduced-motion` (highlight sweep and typing animation turn off).
- Contrast: ink on paper 15:1, white on ultramarine 6.6:1.
