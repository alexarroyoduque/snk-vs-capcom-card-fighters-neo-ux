# NEO-UX | SNK vs. Capcom - Card Fighters' Clash

Improved user experience for the Capcom version of SNK vs. Capcom - Card Fighters' Clash for Neo Geo Pocket Color.

<img src="assets/neo-interface.jpg" width="400px">


## How to apply the patch

You need a ROM of **SNK vs. Capcom - Card Fighters' Clash - Capcom Version (USA, Europe)**.

Then apply the [neo-interface.ips](./neo-interface.ips) patch using a tool such as [RomPatcherJS](https://www.marcrobledo.com/RomPatcher.js).

```
Database match: SNK vs. Capcom - Card Fighters' Clash - Capcom Version (USA, Europe)
Database: No-Intro: Neo Geo Pocket/Color (v. 20201106-204328)
File/ROM SHA-1: 2A95AB1FE62B6A9DC30A05131AD212BA2DE5C3CD
File/ROM CRC32: 80CE137B
```

## How does the original game work?

- Card details are not visible when browsing through cards:
  - Abilities are not shown.
  - Back-up information is not shown.
- Full card details can only be viewed after selecting a card.
- Gameplay feels less fluid due to repeatedly entering and exiting card detail screens.

## What does the patch change in the card hand screen?

- Available SP remains visible.
- You can browse through cards and view all their information on the same screen.
- Use **Up/Down** to browse the cards in your hand.
- Browsing refreshes the existing detail without the black close/reopen flash.
- Navigation arrows keep their colors throughout each card change.
- Back-up indicators:
  - **Green R:** The card it can combine with is already in your ring.
  - **Blue dot:** The card it can combine with is in your hand but has not yet been played onto the board.
  - These indicators eliminate the need to mentally keep track of possible combinations.

## What changes in the shop?

- Use **Up/Down** inside a card's detail to browse the available shop offers. Empty offers are skipped.
- **A/B** return to the native TRADE menu with the current offer selected.
- White arrows matching the Album indicate available offers above and below. An arrow is hidden when no offer remains in that direction.
- Cards not yet collected show a yellow **NEW** badge on red below their ID panel.
- Collected cards do not show the badge. It never appears in the Album.

## What changes after winning a card?

- First-time card rewards show the same **NEW** badge beside the awarded card.
- Duplicate rewards do not show the badge. Older save states use the first-copy count as a compatibility fallback.

## Development documentation (spanish)

[ROM generation](docs/generacion.md), [testing](docs/pruebas.md), and [design and maintenance](docs/desarrollo.md).