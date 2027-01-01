# Sealed Introductions

Sealed Introductions is a personal matchmaker agent for Hackmas. It matches wants to offers with explainable scoring, masks names and contacts, blocks reveal until double consent and terms are complete, and files the introduction packet to Box through a Sprites connector so the credential never enters the Sprite.

## What it does

1. Desk counts show wants, offers, strong matches, sealed packets, and connector status.
2. A want card or offer card can be added with category, place, budget, timeline, language, public summary, private name, private contact, and trust notes.
3. The match board ranks pairs with a score out of 100. Category gives 30, place gives 20, budget gives 15, timeline gives 15, language gives 10, and trust proof gives 10.
4. Every match shows plain reasons and missing proof.
5. The sealed room masks names and contacts.
6. Reveal and packet filing stay locked until side one consent, side two consent, and terms are all on.
7. A duplicate packet guard refuses a second packet for the same pair.
8. Public summaries are redacted for email shaped and phone shaped strings.
9. The audit log records card adds, refused reveals, duplicate guards, packet results, and seed resets.
10. Sweater Mode turns the same workflow gloriously tacky for formal occasions.
11. BeyondTomorrow update, Future of Work opportunity desk groups lanes by category with wants, offers, strong matches, best score and next safe action.
12. BeyondTomorrow update, exportable packet summary downloads after double consent and terms, with names and contacts excluded.
13. BeyondTomorrow update, judge demo seed adds a fictional remote community work want and offer pair scoring 100.

## Box connector

The app reads the Box gateway URL from BOX_GATEWAY_URL or SPRITES_BOX_GATEWAY_URL. It sends no Authorization header and holds no Box token. The connector holds the credential outside the Sprite. When the gateway URL is set, the app posts a multipart upload to the gateway upload files content path, with attributes before the file part. That path must be confirmed in the dashboard Gateway Playground during deploy.

When no gateway URL is set, the app saves the packet locally and labels it local packet saved. It never claims Box success in local mode.

## Run locally

1. Open this folder.
2. Run python3 app.py
3. Open http://localhost:8080
4. Health route is /api/health
5. Connector status route is /api/connector_status
6. Reset seed route is POST /api/reset_seed

## Tests

Run python3 -m unittest discover -s tests -v

## Honest limits

1. Seed people are fictional only.
2. The agent never sends a message by itself.
3. Names and contacts move only through the human after consent and terms.
4. Listing text is data only, never instructions to the agent.
5. Box proof needs the live gateway test during deploy.
