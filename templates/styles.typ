// Font sets for print tests. Pick one with `layout.style` in config/newspaper.yaml.
// All fonts are free (SIL Open Font License) and live in fonts/.
// Emoji in any text (Agenda titles and notes, e-mail) fall back to Noto Color Emoji (fonts/NotoColorEmoji.ttf);
// the Python modules keep them, never strip them.

#let base = (
  ink: black,
  ink-soft: luma(35%),
  body-size: 8.9pt,
  leading: 0.5em,
  masthead-size: 40pt,
  head-weight: "bold",
)

#let styles = (
  // New York Times flavour: blackletter flag, Caslon text, Playfair headlines.
  classic: base + (
    masthead: "Chomsky",
    body: "Libre Caslon Text",
    head: "Playfair Display",
    sans: "Libre Franklin",
    body-size: 8.6pt,
  ),
  // Victorian broadsheet: Unifraktur flag, Old Standard everywhere.
  victorian: base + (
    masthead: "UnifrakturMaguntia",
    body: "Old Standard TT",
    head: "Old Standard TT",
    sans: "Libre Franklin",
    masthead-size: 38pt,
  ),
  // Modern classic: Chomsky flag, Old Standard text, Playfair headlines.
  telegraph: base + (
    masthead: "Chomsky",
    body: "Old Standard TT",
    head: "Playfair Display",
    sans: "Libre Franklin",
    head-weight: "black",
  ),
)
