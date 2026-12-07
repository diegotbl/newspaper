// Nuntius Aurorae — edition document.
// Two modes, chosen by Python through sys.inputs:
//   measure: emit the height of every requested piece as metadata <m>
//   render:  lay out the pages exactly as the plan says
#import "styles.typ": styles
#import "lib.typ": *

#let data = json(bytes(sys.inputs.at("data")))
#let st = styles.at(data.style)
#let geo = data.geo
#let W = geo.content_width * 1mm
#let COL = geo.col_width * 1mm
#let GUT = geo.gutter * 1mm
#let cands = data.candidates
#let meta = data.meta

#set page(
  paper: "a4",
  margin: (x: geo.margin_x * 1mm, top: geo.margin_top * 1mm, bottom: geo.margin_bottom * 1mm),
  header: context {
    let p = here().page()
    if data.mode == "render" and p > 1 {
      set text(font: st.sans, size: 6.6pt)
      grid(columns: (1fr, auto, 1fr), align: (left, center, right),
        text(font: st.masthead, size: 11pt, meta.name),
        upper(meta.date_long),
        "Page " + str(p))
      v(-1.4mm)
      rule(st, weight: 0.6pt)
    }
  },
  footer: context {
    if data.mode == "render" {
      set text(font: st.sans, size: 5.8pt, fill: st.ink-soft)
      let p = here().page()
      let n = counter(page).final().first()
      rule(st, weight: 0.3pt)
      v(-1.2mm)
      grid(columns: (1fr, auto), align: (left, right),
        if p == n and meta.at("errors", default: ()).len() > 0 {
          "Missing today: " + meta.errors.join("; ")
        } else { meta.name + " · No. " + str(meta.number) + " · printed for one reader" },
        "Page " + str(p) + " of " + str(n))
    }
  },
)
#set text(font: st.body, size: st.body-size, fill: st.ink, lang: "en")

#let width-of(w) = if w == "wide" { 2 * COL + GUT } else if w == "full" { W } else if w == "half" { (W - GUT) / 2 } else { COL }

#let render-item(it) = {
  let kind = it.kind
  if kind == "story" {
    story(st, cands.at(it.id), it.size, style: it.style,
      paras-limit: it.at("paras_limit", default: none),
      paras-from: it.at("paras_from", default: none),
      jump: it.at("jump", default: none),
      spread: if it.at("spread", default: false) { (3, COL, GUT) } else { none })
  } else if kind == "weather" {
    weather-block(st, cands.at(it.id), it.size, width-of(it.width))
  } else if kind == "agenda" {
    agenda-block(st, cands.at(it.id), it.size, width-of(it.width), date-label: meta.date_long)
  } else if kind == "weight" {
    weight-block(st, cands.at(it.id), it.size, width-of(it.width))
  } else if kind == "fx" {
    fx-block(st, cands.at(it.id), it.size, width-of(it.width))
  } else if kind == "study" {
    study-block(st, cands.at(it.id), it.size, width-of(it.width))
  } else if kind == "email" {
    email-block(st, cands.at(it.id), it.size, width-of(it.width))
  } else if kind == "votes" {
    votes-block(st, cands.at(it.id), it.size, width-of(it.width))
  } else if kind == "quote" {
    quote-block(st, cands.at(it.id), width-of(it.width))
  } else if kind == "masthead" {
    masthead(st, meta)
  } else if kind == "brief" {
    brief(st, meta.summary)
  } else if kind == "news-header" {
    section-header(st, it.title, aside: it.at("aside", default: none))
  }
}

// A column: items stacked with fixed separators (heights known to Python).
#let column-stack(items) = stack(dir: ttb, spacing: 0pt,
  ..items.enumerate().map(((i, it)) => {
    if i > 0 { separator(st, geo.story_gap * 1mm) }
    block(width: 100%, spacing: 0pt, render-item(it))
  }))

#if data.mode == "measure" {
  context {
    let out = ()
    for r in data.requests {
      let w = width-of(r.width)
      let h = measure(block(width: w, spacing: 0pt, render-item(r))).height
      out.push((key: r.key, h: h / 1mm))
    }
    [#metadata(out) <m>]
  }
} else {
  for (pi, pg) in data.plan.pages.enumerate() {
    if pi > 0 { pagebreak() }
    let blocks = pg.blocks
    stack(dir: ttb, spacing: 0pt, ..blocks.enumerate().map(((bi, b)) => {
      if bi > 0 and not b.at("_nogap", default: false) { block(height: geo.block_gap * 1mm, width: 100%, spacing: 0pt) }
      if b.type == "item" {
        render-item(b.item)
      } else if b.type == "columns" {
        // b.cols: list of columns; b.widths: list of "col" | "wide"
        let widths = b.cols.enumerate().map(((i, _)) => width-of(b.widths.at(i)))
        ruled-columns(st, widths, b.cols.map(col => {
          if col.at("sub", default: none) != none {
            // a column that holds a block on top and sub-columns below (lead template)
            stack(dir: ttb, spacing: 0pt,
              column-stack(col.top),
              separator(st, geo.story_gap * 1mm),
              ruled-columns(st, (COL, COL), col.sub.map(column-stack), gutter: GUT))
          } else { column-stack(col.items) }
        }), gutter: GUT)
      }
    }))
  }
}
