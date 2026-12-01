# User flows

## Flow 1: create a brand and chat

1. User opens the app. No brands yet: the page invites them to create one.
2. User clicks **New brand**, enters "Fitness Brand", optionally a description, clicks **Create brand**.
   UI calls `POST /brands`, adds it to the dropdown and selects it.
3. Chat is empty; starter prompts are shown. User types "I want a fitness brand".
4. UI calls `POST /chat`. A typing indicator shows. The reply appears with 2–3 names, a tagline + 2
   alternates and a target audience; the brand sheet fills in and the changed fields are highlighted.

## Flow 2: refine

1. User types "Make it more premium".
2. The server sends the current state, summary and recent turns of **this brand only** to the LLM.
3. The reply explains what changed. Tagline, audience and tone update; the fitness theme stays.
   Constraint "premium" is added to the state and will be honoured in later turns.

## Flow 3: switch brand

1. User clicks **New brand**, creates "Kids Toys Brand", chats "Wooden toys for toddlers, eco-friendly".
2. The reply and brand sheet are about toys only. Nothing mentions fitness or premium.

## Flow 4: return to the first brand

1. User picks "Fitness Brand" in the dropdown. UI calls `GET /brands/{id}/context?limit=100`.
2. The full recent history and the premium state come back exactly as left.
3. User continues: "Give me more name options". The answer still honours "premium".

## Flow 5: reload

1. User reloads the page. The last selected brand (stored in `localStorage`) is re-selected and its
   context loads from the DB.

## Flow 6: delete

1. User clicks **Delete** on the selected brand and confirms.
2. `DELETE /brands/{id}` removes the brand and its messages. The dropdown switches to another brand,
   whose context is unchanged.

## Error flow

- Groq rate-limited or down: the chat shows "The assistant is busy (rate limited). Try again in a moment."
  with a **Try again** button. The user's text is kept in the input; nothing is saved for the failed turn.
