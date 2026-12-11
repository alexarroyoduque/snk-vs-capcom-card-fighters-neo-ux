# NEO-UX | SNK vs. Capcom - Card Fighters' Clash

Improved user experience for the Capcom version of SNK vs. Capcom - Card Fighters' Clash for Neo Geo Pocket Color.
- Navigate between cards in your hand to view their details
- See *back-up* markers on cards in your hand
- See a "NEW" badge on cards won in battle and in the shop
- Navigate between cards details in shop
- See *back-up* markers in the shop
- See *back-up* markers in your Album

<img src="assets/neo-interface.jpg" width="400px">


## How to apply the patch

You need a ROM of **SNK vs. Capcom - Card Fighters' Clash - Capcom Version (USA, Europe)**.

Then apply the [neo-ux.ips](./neo-ux.ips) patch using a tool such as [RomPatcherJS](https://www.marcrobledo.com/RomPatcher.js).

```
Database match: SNK vs. Capcom - Card Fighters' Clash - Capcom Version (USA, Europe)
Database: No-Intro: Neo Geo Pocket/Color (v. 20201106-204328)
File/ROM SHA-1: 2A95AB1FE62B6A9DC30A05131AD212BA2DE5C3CD
File/ROM CRC32: 80CE137B
```

## How does the original game work?

- Card details are not visible when navigate through your hand:
  - Abilities are not shown.
  - Back-up information is not shown.
- Full card details can only be viewed after selecting a card.
- Gameplay feels less fluid due to repeatedly opening and closing card detail screens.

## What does the patch change in the card hand screen?

- You can navigate between your cards and view all their information on the same screen.
- Use **Up/Down** to browse the cards in your hand.
- Navigation refreshes the existing detail without the black close/reopen.
- *Back-up* indicators:
  - **Green R:** The card it can *back-up* with is already in your ring.
  - **Blue dot:** The card it can *back-up* with is in your hand but has not yet been played onto the Ring.
  - These markers make it easier to keep track of possible combinations.
- Available SP remains visible.

## What changes in the shop?

- Use **Up/Down** inside a card's detail to navigate between the available shop offers.
- **A/B** return to the native TRADE menu with the current offer selected.
- White arrows matching the Album indicate available offers above and below. An arrow is hidden when no offer remains in that direction.
- Cards not yet collected show a **NEW** badge on red below their ID panel.
- *Back-up* markers: Card details show when you have a card in your Album or Deck that can *back-up* the displayed card.

## What changes after winning a card?

- First-time card rewards show the same **NEW** badge beside the awarded card.
- Duplicate rewards do not show the badge.

## Development documentation (spanish)

[ROM generation](docs/generacion.md), [testing](docs/pruebas.md), and [design and maintenance](docs/desarrollo.md).