// Nuntius Aurorae — shared components.
// Everything here is pure: given data, return content. Geometry (mm) comes
// from Python (nuntius/layout.py) so both sides agree on every width.

#import "styles.typ": styles

#let mm-of(x) = x * 1mm

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

#let paras(text-str) = {
  let parts = text-str.split("\n\n").map(p => p.trim()).filter(p => p != "")
  for (i, p) in parts.enumerate() {
    par(p)
  }
}

#let rule(st, weight: 0.4pt) = line(length: 100%, stroke: weight + st.ink)

#let small-caps-label(st, body, size: 6.8pt, tracking: 0.08em) = text(
  font: st.sans, size: size, weight: "semibold", tracking: tracking, upper(body),
)

#let section-header(st, title, aside: none) = block(width: 100%, spacing: 0pt, inset: (bottom: 2.2mm))[
  #rule(st, weight: 1.1pt)
  #v(0.4mm)
  #grid(
    columns: (1fr, auto),
    align: (left + bottom, right + bottom),
    text(font: st.head, size: 13pt, weight: "bold", title),
    if aside != none { text(font: st.sans, size: 7pt, aside) },
  )
  #v(-1.6mm)
  #rule(st, weight: 0.3pt)
]

// Columns separated by a thin vertical rule centred in the gutter.
#let ruled-columns(st, widths, cells, gutter: 5mm) = {
  let cols = ()
  let body = ()
  let lines = ()
  for (i, w) in widths.enumerate() {
    if i > 0 {
      cols += (gutter / 2, gutter / 2)
      body += ([], [])
      lines.push(grid.vline(x: cols.len() - 1, stroke: 0.35pt + st.ink))
    }
    cols.push(w)
    body.push(cells.at(i))
  }
  grid(columns: cols, ..lines, ..body)
}

// Fixed-height separator between stacked items; Python adds the same height.
#let separator(st, h, line-on: true) = block(height: h, width: 100%, spacing: 0pt, {
  if line-on { align(horizon, rule(st, weight: 0.35pt)) }
})

// ---------------------------------------------------------------------------
// Weather icons (simple line drawings, fine in black and white)
// ---------------------------------------------------------------------------

#let icon-svgs = (
  sun: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round'><circle cx='12' cy='12' r='4.2'/><path d='M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1'/></svg>",
  moon: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linejoin='round'><path d='M19 14.5A8 8 0 0 1 9.5 5a8 8 0 1 0 9.5 9.5z'/></svg>",
  partly: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'><circle cx='8.5' cy='8.5' r='3.2'/><path d='M8.5 1.8v1.6M1.8 8.5h1.6M3.8 3.8l1.1 1.1M13.2 3.8l-1.1 1.1'/><path d='M8 20h10a3.6 3.6 0 0 0 .4-7.2A5 5 0 0 0 9 13.4 3.3 3.3 0 0 0 8 20z' fill='white'/></svg>",
  partly-night: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linejoin='round'><path d='M12 7.5A5 5 0 0 1 5.5 2.3a5 5 0 1 0 6.5 5.2z'/><path d='M8 20h10a3.6 3.6 0 0 0 .4-7.2A5 5 0 0 0 9 13.4 3.3 3.3 0 0 0 8 20z' fill='white'/></svg>",
  cloud: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linejoin='round'><path d='M6.5 19h11a4.2 4.2 0 0 0 .5-8.4A6 6 0 0 0 6.6 11.4 3.8 3.8 0 0 0 6.5 19z'/></svg>",
  fog: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round'><path d='M4 8h16M2.5 12h19M4 16h16M6.5 20h11'/></svg>",
  drizzle: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'><path d='M6.5 15h11a4.2 4.2 0 0 0 .5-8.4A6 6 0 0 0 6.6 7.4 3.8 3.8 0 0 0 6.5 15z'/><path d='M9 18.5v1M13 18.5v1M17 18.5v1'/></svg>",
  rain: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'><path d='M6.5 14h11a4.2 4.2 0 0 0 .5-8.4A6 6 0 0 0 6.6 6.4 3.8 3.8 0 0 0 6.5 14z'/><path d='M8.5 17l-1 3M12.5 17l-1 3M16.5 17l-1 3'/></svg>",
  storm: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'><path d='M6.5 14h11a4.2 4.2 0 0 0 .5-8.4A6 6 0 0 0 6.6 6.4 3.8 3.8 0 0 0 6.5 14z'/><path d='M12.5 14.5l-2.5 4h3.5l-2 4'/></svg>",
  snow: "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='1.6' stroke-linecap='round'><path d='M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9'/></svg>",
)

#let wicon(name, size: 3.4mm) = box(
  baseline: 18%,
  image(bytes(icon-svgs.at(name, default: icon-svgs.cloud)), format: "svg", height: size),
)

// ---------------------------------------------------------------------------
// Masthead
// ---------------------------------------------------------------------------

#let ear(st, top, bottom) = box(
  width: 100%, stroke: 0.4pt + st.ink, inset: (x: 1.6mm, y: 1.4mm),
  align(center, {
    text(font: st.sans, size: 6.2pt, weight: "semibold", tracking: 0.06em, upper(top))
    linebreak()
    // bottom is a string, or a list of lines: each line after the first never
    // breaks inside (the weather's "18°–27°" stays whole on its own line)
    let lines = if type(bottom) == array { bottom } else { (bottom,) }
    text(font: st.body, size: 7.2pt, style: "italic", ligatures: false,
      lines.enumerate().map(((i, l)) => if i == 0 { [#l] } else { box[#l] }).join(linebreak()))
  }),
)

#let masthead(st, m) = block(width: 100%, spacing: 0pt, {
  grid(
    columns: (30mm, 1fr, 30mm),
    align: (left + horizon, center + horizon, right + horizon),
    column-gutter: 3mm,
    ear(st, m.at("left_ear_top", default: "No. " + str(m.number)), m.at("left_ear", default: m.weekday)),
    text(font: st.masthead, size: st.masthead-size, m.name),
    ear(st, m.at("right_ear_top", default: "Weather"), m.at("right_ear", default: "—")),
  )
  v(1.2mm)
  rule(st, weight: 1.4pt)
  v(-1.6mm)
  rule(st, weight: 0.4pt)
  v(0.4mm)
  grid(
    columns: (1fr, auto, 1fr),
    align: (left, center, right),
    text(font: st.sans, size: 7.2pt, weight: "semibold", tracking: 0.04em, upper(m.date_long)),
    {
      // privileged weekdays: the weekday on top, the commemoration below, in the same block
      set par(leading: 0.3em)
      text(font: st.body, size: 8.6pt, style: "italic", ligatures: false, m.at("liturgical_day", default: ""))
      let comm = m.at("liturgical_commemoration", default: "")
      if comm != "" {
        linebreak()
        text(font: st.body, size: 7.6pt, style: "italic", ligatures: false, "Commemoration of " + comm)
      }
    },
    text(font: st.sans, size: 7.2pt, m.city),
  )
  v(-1.0mm)
  rule(st, weight: 0.4pt)
  v(-1.6mm)
  rule(st, weight: 1.4pt)
})

#let brief(st, summary) = block(width: 100%, spacing: 0pt, inset: (y: 1.2mm), {
  set par(justify: true, leading: 0.45em)
  text(font: st.sans, size: 6.6pt, weight: "semibold", tracking: 0.06em, "NOTICE  ")
  text(font: st.body, size: 8.6pt, style: "italic", ligatures: false, summary)
  v(1mm)
  rule(st, weight: 0.4pt)
})

// ---------------------------------------------------------------------------
// Stories
// ---------------------------------------------------------------------------
// style: "lead" | "top" | "normal" | "cont"
// paras-limit: show only the first N paragraphs (used for the lead jump)
// paras-from: start at paragraph N (continuation on an inside page)

#let headline-size = (lead: 25pt, top: 15.5pt, normal: 12pt, cont: 11pt)

#let story(st, c, size, style: "normal", paras-limit: none, paras-from: none, jump: none,
            spread: none) = block(
  width: 100%, breakable: false, spacing: 0pt, {
    set par(justify: true, leading: st.leading, spacing: st.leading, first-line-indent: (amount: 0.9em, all: false))
    set text(font: st.body, size: st.body-size, hyphenate: true, lang: "en")
    if style == "cont" {
      text(font: st.sans, size: 6.2pt, weight: "semibold", tracking: 0.06em, "CONTINUED FROM PAGE 1")
      v(0.4mm)
    } else if c.at("kicker", default: none) != none or c.at("code", default: none) != none {
      let code = c.at("code", default: none)
      if code != none { text(font: st.sans, size: 6.2pt, weight: "bold", "No. " + code + "  ") }
      text(font: st.sans, size: 6.2pt, weight: "semibold", tracking: 0.08em, upper(c.at("kicker", default: "")))
      v(0.3mm)
    }
    {
      set par(justify: false, leading: 0.22em, first-line-indent: 0pt)
      text(font: st.head, size: headline-size.at(style), weight: st.head-weight, hyphenate: false, c.title)
    }
    if style in ("lead", "top") and c.at("deck", default: none) != none {
      v(1mm)
      set par(justify: false, leading: 0.32em, first-line-indent: 0pt)
      text(font: st.body, size: if style == "lead" { 11pt } else { 9.6pt }, style: "italic", ligatures: false, c.deck)
    }
    v(1.1mm)
    let body = c.body.at(size, default: none)
    if body == none { body = c.body.at("medium", default: none) }
    if body == none { body = c.body.short }
    let parts = body.split("\n\n").map(p => p.trim()).filter(p => p != "")
    if paras-from != none { parts = parts.slice(calc.min(paras-from, parts.len())) }
    if paras-limit != none { parts = parts.slice(0, calc.min(paras-limit, parts.len())) }
    let body-text = {
      if style == "lead" { set text(size: st.body-size + 0.8pt); for p in parts { par(p) } }
      else { for p in parts { par(p) } }
    }
    let srcs = c.at("sources", default: ())
    let foot = if jump != none {
      v(0.6mm)
      align(right, text(font: st.sans, size: 6.4pt, style: "italic", ligatures: false, weight: "semibold", jump))
    } else if srcs.len() > 0 {
      v(0.6mm)
      set par(justify: false, first-line-indent: 0pt, leading: 0.3em)
      let tags = c.at("tags", default: ())
      text(font: st.sans, size: 5.8pt, fill: st.ink-soft,
        "Sources: " + srcs.map(s => s.name).join(", ")
        + if tags.len() > 0 { "  ·  " + tags.slice(0, calc.min(4, tags.len())).map(t => "#" + t).join(" ") } else { "" })
    }
    if spread == none { body-text; foot } else {
      // The body flows across n balanced columns. Paragraph spacing equals the leading and
      // widow/orphan control is off, so the text sits on a uniform line grid: count its lines
      // and give each column ceil(lines / n) of them. Sources go below, full width.
      let (n, colw, gut) = spread
      set text(costs: (widow: 0%, orphan: 0%))
      context {
        let one = measure(block(width: colw, par[x])).height
        let pitch = measure(block(width: colw, par[x \ x])).height - one
        let total = measure(block(width: colw, body-text)).height
        let lines = calc.round((total - one) / pitch) + 1
        let per = calc.ceil(lines / n)
        v(1mm)
        block(height: one + (per - 1) * pitch + 0.5pt, width: 100%, spacing: 0pt, columns(n, gutter: gut, body-text))
        v(pitch - one)  // room for the last line's descenders
      }
      foot
    }
  },
)

// ---------------------------------------------------------------------------
// Weather
// ---------------------------------------------------------------------------

#let weather-block(st, c, size, width) = block(width: width, breakable: false, spacing: 0pt, {
  let d = c.data
  let step = (long: 1, medium: 2, short: 3).at(size)
  let hours = d.hourly.enumerate().filter(((i, _)) => calc.rem(i, step) == 0).map(((_, h)) => h)
  section-header(st, "Weather", aside: d.city + " · hour by hour until 10:00 tomorrow")
  set text(font: st.sans, size: 7pt)
  set par(justify: false, first-line-indent: 0pt)
  let today = d.daily.at(0).date
  let strips = (
    ("Today", hours.filter(h => h.date == today)),
    ("Tomorrow morning", hours.filter(h => h.date != today)),  // always shown
  ).filter(((_, hs)) => hs.len() > 0)
  let label-w = 9mm
  let ncells = calc.max(..strips.map(((_, hs)) => hs.len()))
  let cell-w = (width - label-w) / ncells
  // One row per strip, read left to right: hour, sky, temperature, chance of rain.
  let strip(title, hs) = {
    text(weight: "semibold", size: 6.4pt, tracking: 0.06em, upper(title))
    v(0.2mm)
    table(
      columns: (label-w,) + (cell-w,) * hs.len(),
      stroke: (x, y) => if y == 0 { (bottom: 0.3pt + st.ink) } else { none },
      inset: (x: 0pt, y: 0.8mm),
      align: (x, y) => if x == 0 { left + horizon } else { center + horizon },
      [], ..hs.map(h => text(weight: "semibold", h.time.slice(0, 2) + "h")),
      [], ..hs.map(h => wicon(h.icon, size: 3.6mm)),
      text(size: 5.8pt, fill: st.ink-soft, "°C"), ..hs.map(h => text(size: 8.2pt, weight: "semibold", str(h.temp) + "°")),
      text(size: 5.8pt, fill: st.ink-soft, "Rain"),
      ..hs.map(h => if h.precip != none { text(size: 6.4pt, fill: st.ink-soft, str(h.precip) + "%") } else { [] }),
    )
  }
  for (i, (title, hs)) in strips.enumerate() {
    if i > 0 { v(2mm) }
    strip(title, hs)
  }
  // Next days: one cell per day, also read left to right.
  v(2mm)
  text(weight: "semibold", size: 6.4pt, tracking: 0.06em, "NEXT 7 DAYS")
  v(0.2mm)
  let day-w = width / d.daily.len()
  table(
    columns: (day-w,) * d.daily.len(),
    stroke: (x, y) => (
      top: if y == 0 { 0.3pt + st.ink } else { none },
      left: if x > 0 { 0.3pt + st.ink } else { none },
    ),
    inset: (x: 1mm, y: 0.9mm),
    align: center + horizon,
    ..d.daily.map(x => text(weight: "semibold", x.weekday)),
    ..d.daily.map(x => wicon(x.icon, size: 4mm)),
    ..d.daily.map(x => text(size: 6.4pt, x.condition)),
    ..d.daily.map(x => text(size: 7.6pt, weight: "semibold", str(x.tmin) + "° / " + str(x.tmax) + "°")),
    ..d.daily.map(x => if x.precip != none { text(size: 6.4pt, fill: st.ink-soft, "Rain " + str(x.precip) + "%") } else { [] }),
  )
})

// ---------------------------------------------------------------------------
// Agenda
// ---------------------------------------------------------------------------

#let agenda-block(st, c, size, width) = block(width: width, breakable: false, spacing: 0pt, {
  let d = c.data
  section-header(st, "Agenda")   // no date: the masthead already has it
  set par(justify: false, first-line-indent: 0pt, leading: 0.38em)
  let ev-table(items, notes) = table(
    columns: (auto, 1fr),
    stroke: none,
    inset: (x: 0.8mm, y: 0.6mm),
    align: (right + top, left + top),
    ..items.map(e => (
      // the whole window first ("14:00–14:30"), then the title
      text(font: st.sans, size: 7pt, weight: "semibold",
        if e.time == none { "All day" }
        else if e.at("end", default: none) != none { e.time + "–" + e.end }
        else { e.time }),
      {
        text(font: st.body, size: 8.2pt, e.title)
        if e.at("prep", default: none) != none {
          linebreak()
          text(font: st.sans, size: 6.4pt, weight: "semibold", "▸ " + e.prep)
        }
        if notes and e.at("note", default: none) != none {
          linebreak()
          text(font: st.body, size: 7pt, style: "italic", ligatures: false, fill: st.ink-soft, e.note)
        }
      },
    )).flatten()
  )
  let label(t) = { v(0.8mm); text(font: st.sans, size: 6.4pt, weight: "semibold", tracking: 0.07em, upper(t)); v(0.2mm) }
  let inner = width - 5mm
  // Left: today (summary or events). Right: today's intentions, birthdays and holidays.
  // Bottom, full width: tomorrow.
  let today = {
    label("Today")
    if d.all_day.len() > 0 {
      text(font: st.body, size: 8pt, style: "italic", ligatures: false, "All day: " + d.all_day.map(e => e.title).join(" · "))
    }
    if d.at("plan", default: none) != none {
      let p = d.plan
      if p.headline != none {
        block(above: 1.8mm, below: 1.4mm,
          text(font: st.head, size: 10.5pt, weight: "bold", p.headline))
      }
      if p.steps.len() > 0 {
        table(
          columns: (auto, 1fr), stroke: none, inset: (x: 0.8mm, y: 0.7mm),
          align: (right + top, left + top),
          ..p.steps.map(s => (
            text(font: st.sans, size: 7pt, weight: "semibold", if s.time == none { "" } else { s.time }),
            text(font: st.body, size: 8.4pt, s.text),
          )).flatten()
        )
      }
    } else if d.at("summary", default: none) != none {
      set par(justify: true, leading: 0.45em)
      text(font: st.body, size: 8.6pt, d.summary)
    } else if d.today.len() == 0 { text(font: st.body, size: 8pt, style: "italic", ligatures: false, "Nothing out of the routine.") }
    else { ev-table(d.today, true) }
    if d.at("summary", default: none) == none and d.at("plan", default: none) == none and d.at("hidden_routine", default: 0) > 0 {
      v(0.4mm)
      text(font: st.sans, size: 6pt, fill: st.ink-soft, str(d.hidden_routine) + " routine items not shown.")
    }
  }
  let side-keys = (("observances", "Also today"), ("intentions", "Prayer intentions"),
                   ("birthdays", "Birthdays"), ("holidays", "Holidays"))
    .filter(((key, _)) => d.at(key, default: ()).len() > 0)
  if side-keys.len() > 0 {
    let side = {
      for (key, title) in side-keys {
        label(title)
        text(font: st.body, size: 8pt, d.at(key).join(" · "))
      }
    }
    // Variable divider: pick the split (left share 45-80 %) that makes the two
    // columns closest in height, i.e. the lowest taller column.
    context {
      let best = none
      for i in range(0, 8) {
        let f = 0.45 + i * 0.05
        let hl = measure(block(width: inner * f, today)).height
        let hr = measure(block(width: inner * (1 - f), side)).height
        let tall = calc.max(hl, hr)
        if best == none or tall < best.at(1) - 0.1pt { best = (f, tall) }
      }
      let f = best.at(0)
      ruled-columns(st, (inner * f, inner * (1 - f)), (today, side))
    }
  } else {
    today
  }
  v(1.2mm)
  rule(st, weight: 0.35pt)
  label("Tomorrow: prepare today")
  if d.tomorrow_all_day.len() > 0 {
    text(font: st.body, size: 7.6pt, style: "italic", ligatures: false, d.tomorrow_all_day.join(" · "))
  }
  if d.tomorrow.len() == 0 { text(font: st.body, size: 8pt, style: "italic", ligatures: false, "Nothing that needs preparing.") }
  else { ev-table(d.tomorrow, false) }
})

// ---------------------------------------------------------------------------
// Quote
// ---------------------------------------------------------------------------

#let quote-block(st, c, width) = block(width: width, breakable: false, spacing: 0pt, {
  v(1.5mm)
  align(center, text(font: st.head, size: 10pt, "❦"))
  v(1mm)
  set par(justify: false, first-line-indent: 0pt, leading: 0.5em)
  align(center, block(width: 78%, {
    set text(lang: "pt")
    text(font: st.body, size: 9.6pt, style: "italic", ligatures: false, c.body.short.replace("\n\n", "\n"))
    v(1.4mm)
    text(font: st.sans, size: 6.6pt, tracking: 0.05em,
      upper(c.data.author) + " · " + c.data.work + ", " + str(c.data.number))
  }))
  v(1mm)
})

// ---------------------------------------------------------------------------
// Weight (weekly): daily dots, 7-day average, trend line, goal
// ---------------------------------------------------------------------------

#let day-num(s) = {
  let p = s.split("-").map(int)
  datetime(year: p.at(0), month: p.at(1), day: p.at(2)).ordinal() + p.at(0) * 366
}

#let fmt1(v) = if v == none { "—" } else {
  let r = calc.round(v, digits: 1)
  let s = str(r)
  if not s.contains(".") { s + ".0" } else { s }
}

#let signed(v, digits: 2) = if v == none { "—" } else {
  let r = calc.round(v, digits: digits)
  (if r > 0 { "+" } else if r < 0 { "−" } else { "±" }) + str(calc.abs(r))
}

#let weight-chart(st, d, w, h) = {
  let pts = d.points
  let avg = d.average
  // the axis runs from the first to the last weighing shown
  let first = pts.first().date
  let last = pts.last().date
  let x0 = day-num(first)
  let x1 = day-num(last)
  let short-date(s) = {
    let p = s.split("-").map(int)
    datetime(year: p.at(0), month: p.at(1), day: p.at(2)).display("[month repr:short] [day padding:none]")
  }
  let ys = pts.map(p => p.kg) + d.trend.map(p => p.kg)
  let target = d.at("goal_target", default: none)
  let lo = calc.min(..ys)
  let hi = calc.max(..ys)
  let show-target = target != none and target >= lo - 1.5 and target <= hi + 1.5
  if show-target { lo = calc.min(lo, target); hi = calc.max(hi, target) }
  let pad = calc.max((hi - lo) * 0.12, 0.2)
  lo -= pad
  hi += pad
  let lw = 8mm   // room for the kg labels
  let pw = w - lw
  let ph = h - 4mm
  let X(s) = lw + pw * (day-num(s) - x0) / calc.max(x1 - x0, 1)
  let Y(kg) = ph * (1 - (kg - lo) / (hi - lo))
  box(width: w, height: h, {
    // frame and horizontal guides with labels
    let step = if hi - lo > 6 { 2 } else if hi - lo > 2.5 { 1 } else { 0.5 }
    let g = calc.ceil(lo / step) * step
    while g <= hi {
      place(dx: lw, dy: Y(g), line(length: pw, stroke: 0.2pt + st.ink-soft))
      place(dx: 0pt, dy: Y(g) - 1.2mm, box(width: lw - 1mm, align(right, text(font: st.sans, size: 5.6pt, fill: st.ink-soft, str(g)))))
      g += step
    }
    place(dx: lw, dy: ph, line(length: pw, stroke: 0.4pt + st.ink))
    // week ticks (one per Monday-free week boundary from the start)
    let k = 0
    while k * 7 <= x1 - x0 {
      let dx = lw + pw * (k * 7) / calc.max(x1 - x0, 1)
      place(dx: dx, dy: ph, line(length: 1mm, angle: 90deg, stroke: 0.4pt + st.ink))
      k += 1
    }
    place(dx: lw, dy: ph + 1mm, text(font: st.sans, size: 5.6pt, fill: st.ink-soft, short-date(first)))
    place(dx: w - 9mm, dy: ph + 1mm, box(width: 9mm, align(right, text(font: st.sans, size: 5.6pt, fill: st.ink-soft, short-date(last)))))
    if show-target {
      place(dx: lw, dy: Y(target), line(length: pw, stroke: (paint: st.ink, thickness: 0.5pt, dash: "dotted")))
      place(dx: lw + 1mm, dy: Y(target) - 2.6mm, text(font: st.sans, size: 5.6pt, "goal " + fmt1(target)))
    }
    // trend line (dashed)
    let t0 = d.trend.at(0)
    let t1 = d.trend.last()
    place(line(start: (X(t0.date), Y(t0.kg)), end: (X(t1.date), Y(t1.kg)),
      stroke: (paint: st.ink, thickness: 0.6pt, dash: "dashed")))
    // 7-day average (solid)
    for i in range(1, avg.len()) {
      let a = avg.at(i - 1)
      let b = avg.at(i)
      place(line(start: (X(a.date), Y(a.kg)), end: (X(b.date), Y(b.kg)), stroke: 0.9pt + st.ink))
    }
    // daily weighings (dots)
    for p in pts {
      place(dx: X(p.date) - 0.45mm, dy: Y(p.kg) - 0.45mm, circle(radius: 0.45mm, fill: st.ink-soft, stroke: none))
    }
  })
}

#let weight-block(st, c, size, width) = block(width: width, breakable: false, spacing: 0pt, {
  let d = c.data
  section-header(st, "Weight", aside: "last " + str(d.window_weeks) + " weeks · " + str(d.count) + " weighings")
  let h = (long: 36mm, medium: 28mm, short: 22mm).at(size)
  let cw = width * 0.64
  grid(columns: (cw, 4mm, 1fr),
    weight-chart(st, d, cw, h),
    [],
    {
      set par(justify: false, first-line-indent: 0pt, leading: 0.4em)
      let cell(label, value) = {
        text(font: st.sans, size: 6pt, weight: "semibold", tracking: 0.06em, upper(label))
        linebreak()
        text(font: st.body, size: 9pt, value)
      }
      grid(columns: (1fr, 1fr), column-gutter: 2mm,
        cell("Trend", signed(d.slope_kg_week) + " ± " + str(calc.round(d.slope_std_kg_week, digits: 2)) + " kg/wk"),
        cell("Latest", fmt1(d.latest.kg) + " kg"),
      )
      v(1.2mm)
      // phase legend: kg/week for the current body weight; the current phase is marked
      let rng(b) = {
        if b.lo_kg == none { "< " + signed(b.hi_kg) }
        else if b.hi_kg == none { "≥ " + signed(b.lo_kg) }
        else { signed(b.lo_kg) + " to " + signed(b.hi_kg) }
      }
      table(
        columns: (3mm, 1fr, auto),
        stroke: (x, y) => if y == 0 { (bottom: 0.3pt + st.ink) } else { none },
        inset: (x: 0.6mm, y: 0.7mm),
        align: (center + horizon, left + horizon, right + horizon),
        [], text(font: st.sans, size: 5.8pt, weight: "semibold", tracking: 0.06em, "PHASE"),
        text(font: st.sans, size: 5.8pt, weight: "semibold", tracking: 0.06em, "KG / WEEK"),
        ..d.bands.enumerate().map(((i, b)) => {
          let here = i == d.band
          let w = if here { "bold" } else { "regular" }
          (
            text(font: st.sans, size: 6.6pt, weight: "bold", if here { "▶" } else { "" }),
            text(font: st.sans, size: 6.8pt, weight: w, b.label),
            text(font: st.sans, size: 6.8pt, weight: w, rng(b)),
          )
        }).flatten(),
      )
    },
  )
  v(0.6mm)
  text(font: st.sans, size: 5.8pt, fill: st.ink-soft, "Solid: 7-day average. Dashed: robust trend of the weighings of the last " + str(d.trend_days) + " days (recent days weigh more).")
})

// ---------------------------------------------------------------------------
// Exchange rates: US dollar (and any other currency configured) in reais (PTAX), once a week
// ---------------------------------------------------------------------------

// fixed number of decimals, e.g. fixed(5.3, 4) = "5.3000"
#let fixed(v, n) = {
  let s = str(calc.round(v, digits: n))
  if not s.contains(".") { s += "." }
  let dec = s.split(".").at(1).len()
  s + "0" * (n - dec)
}

#let fx-chart(st, cur, week-start, w, h) = {
  let hs = cur.history
  let vals = hs.map(p => p.sell)
  let lo = calc.min(..vals)
  let hi = calc.max(..vals)
  let pad = calc.max((hi - lo) * 0.1, 0.005)
  lo -= pad
  hi += pad
  let n = calc.max(hs.len() - 1, 1)
  let X(i) = w * i / n
  let Y(v) = h * (1 - (v - lo) / (hi - lo))
  box(width: w, height: h, {
    // the reported week is shaded
    let first = hs.position(p => p.date >= week-start)
    if first != none {
      let x0 = if first > 0 { (X(first - 1) + X(first)) / 2 } else { 0pt }
      place(dx: x0, rect(width: w - x0, height: h, fill: luma(92%), stroke: none))
    }
    place(dy: h, line(length: w, stroke: 0.3pt + st.ink))
    for i in range(1, hs.len()) {
      place(line(start: (X(i - 1), Y(vals.at(i - 1))), end: (X(i), Y(vals.at(i))), stroke: 0.8pt + st.ink))
    }
    place(dx: X(hs.len() - 1) - 0.6mm, dy: Y(vals.last()) - 0.6mm, circle(radius: 0.6mm, fill: st.ink, stroke: none))
  })
}

#let fx-block(st, c, size, width) = block(width: width, breakable: false, spacing: 0pt, {
  let d = c.data
  let short-date(s) = {
    let p = s.split("-").map(int)
    datetime(year: p.at(0), month: p.at(1), day: p.at(2)).display("[month repr:short] [day padding:none]")
  }
  section-header(st, c.title, aside: "week of " + short-date(d.week_start) + " – " + short-date(d.week_end)
    + " · PTAX closing, selling rate")
  set par(justify: false, first-line-indent: 0pt, leading: 0.4em)
  let gut = 5mm
  let half = (width - gut * (d.currencies.len() - 1)) / d.currencies.len()
  let panel(cur) = {
    let chart-w = half * 0.38
    grid(columns: (1fr, 2mm, chart-w),
      {
        let lines = (
          text(font: st.sans, size: 6.2pt, weight: "semibold", tracking: 0.06em, upper(cur.name) + " · " + cur.code + "/BRL"),
          text(font: st.head, size: 17pt, weight: "bold", "R$ " + fixed(cur.close, 4)),
        )
        if cur.change != none {
          lines.push(text(font: st.sans, size: 7pt, weight: "semibold",
            signed(cur.change, digits: 4) + " (" + signed(cur.change_pct) + "%) on the week"))
        }
        lines.push(text(font: st.sans, size: 6.4pt, fill: st.ink-soft,
          "Week high " + fixed(cur.high, 4) + " · low " + fixed(cur.low, 4)))
        stack(dir: ttb, spacing: 2.2mm, ..lines)
      },
      [],
      {
        stack(dir: ttb, spacing: 1mm, v(1mm), fx-chart(st, cur, d.week_start, chart-w, 13mm),
          text(font: st.sans, size: 5.4pt, fill: st.ink-soft, "last " + str(d.weeks) + " weeks"))
      },
    )
    v(0.8mm)
    table(
      columns: (1fr,) * cur.days.len(),
      stroke: (x, y) => (top: if y == 0 { 0.3pt + st.ink } else { none },
                         left: if x > 0 { 0.3pt + st.ink-soft } else { none }),
      inset: (x: 0.6mm, y: 0.7mm),
      align: center + horizon,
      ..cur.days.map(x => text(font: st.sans, size: 6pt, weight: "semibold", x.weekday + " " + str(int(x.date.slice(8))))),
      ..cur.days.map(x => text(font: st.sans, size: 6.8pt, fixed(x.sell, 4))),
    )
  }
  grid(columns: (half,) * d.currencies.len(), column-gutter: gut, ..d.currencies.map(panel))
  v(0.6mm)
  text(font: st.sans, size: 5.8pt, fill: st.ink-soft,
    "Reais per unit. Change: last closing of the week against the closing before it"
    + (if d.currencies.at(0).prev_close_date != none { " (" + short-date(d.currencies.at(0).prev_close_date) + ")" } else { "" })
    + ". Shaded: the week shown. Data: " + d.source + ".")
})

// ---------------------------------------------------------------------------
// E-mail: messages that ask for an action
// ---------------------------------------------------------------------------

#let email-block(st, c, size, width) = block(width: width, breakable: false, spacing: 0pt, {
  let d = c.data
  section-header(st, "E-mail", aside: d.at("window", default: ""))
  let items = d.items
  let shown = items  // modules other than news are never cut
  set par(justify: false, first-line-indent: 0pt, leading: 0.36em)
  if shown.len() == 0 {
    text(font: st.body, size: 8pt, style: "italic", ligatures: false, "Nothing waiting for an answer.")
  } else {
    table(
      columns: (28mm, 1fr),
      stroke: (x, y) => if y > 0 { (top: 0.2pt + st.ink-soft) } else { none },
      inset: (x: 0.8mm, y: 0.8mm),
      align: (left + top, left + top),
      ..shown.map(e => (
        {
          text(font: st.sans, size: 7pt, weight: "semibold", e.from)
          if e.at("received", default: none) != none {
            linebreak()
            text(font: st.sans, size: 5.8pt, fill: st.ink-soft, e.received)
          }
        },
        {
          if e.at("priority", default: "normal") == "high" { text(font: st.sans, size: 6.4pt, weight: "bold", "URGENT  ") }
          text(font: st.body, size: 8.2pt, e.subject)
          linebreak()
          text(font: st.sans, size: 6.6pt, "▸ " + e.action)
          if e.at("due", default: none) != none { text(font: st.sans, size: 6.6pt, weight: "semibold", " · by " + e.due) }
        },
      )).flatten(),
    )
  }
  let more = items.len() - shown.len()
  let skipped = d.at("others", default: 0)
  if more > 0 or skipped > 0 {
    v(0.4mm)
    text(font: st.sans, size: 6pt, fill: st.ink-soft,
      (if more > 0 { "and " + str(more) + " more that need an answer. " } else { "" })
      + (if skipped > 0 { str(skipped) + " other new messages need nothing from you." } else { "" }))
  }
})

// ---------------------------------------------------------------------------
// Vote sheet: mark with a pen, photograph later
// ---------------------------------------------------------------------------

#let vote-box(st) = box(width: 3.2mm, height: 3.2mm, stroke: 0.6pt + st.ink, baseline: 0.6mm)

#let votes-block(st, c, size, width) = block(width: width, breakable: false, spacing: 0pt, {
  let d = c.data
  section-header(st, "Your Votes", aside: "Edition No. " + str(d.edition) + " · tick one box per story, photograph this page later")
  let rows = d.stories
  let half = calc.ceil(rows.len() / 2)
  let col(rs) = table(
    columns: (6mm, 1fr, 8mm, 8mm, 8mm),
    stroke: none,
    inset: (x: 0.6mm, y: 0.9mm),
    align: (right + horizon, left + horizon, center + horizon, center + horizon, center + horizon),
    text(font: st.sans, size: 5.8pt, weight: "semibold", "No."), [],
    text(font: st.sans, size: 5.8pt, weight: "semibold", "MORE"),
    text(font: st.sans, size: 5.8pt, weight: "semibold", "LESS"),
    text(font: st.sans, size: 5.8pt, weight: "semibold", "WEAK"),
    ..rs.map(r => (
      text(font: st.sans, size: 8pt, weight: "bold", r.code),
      text(font: st.body, size: 7.6pt, hyphenate: false, r.title),
      vote-box(st), vote-box(st), vote-box(st),
    )).flatten(),
  )
  ruled-columns(st, ((width - 5mm) / 2, (width - 5mm) / 2), (col(rows.slice(0, half)), col(rows.slice(half))))
  v(1.2mm)
  set text(font: st.sans, size: 6.8pt)
  grid(columns: (auto, 1fr), column-gutter: 1.5mm, row-gutter: 3.6mm,
    text(weight: "semibold", "MORE ABOUT"), align(bottom, line(length: 100%, stroke: 0.4pt + st.ink-soft)),
    text(weight: "semibold", "LESS ABOUT"), align(bottom, line(length: 100%, stroke: 0.4pt + st.ink-soft)),
  )
  if d.at("receipt", default: none) != none {
    v(1mm)
    text(font: st.sans, size: 5.8pt, style: "italic", ligatures: false, d.receipt)
  }
})

// ---------------------------------------------------------------------------
// The Study Desk: one short lesson (Tuesdays commodities, Thursdays data)
// ---------------------------------------------------------------------------

#let study-block(st, c, size, width) = block(width: width, breakable: false, spacing: 0pt, {
  let d = c.data
  let label(t) = text(font: st.sans, size: 6.2pt, weight: "semibold", tracking: 0.07em, upper(t))
  section-header(st, c.title, aside: d.track_label + " · Lesson " + str(d.lesson_no)
    + " · Tuesdays commodities, Thursdays data")
  set par(justify: true, first-line-indent: 0pt, leading: st.leading, spacing: st.leading + 0.4em)
  set text(font: st.body, size: st.body-size, hyphenate: true, lang: "en")
  let prev = d.at("previous", default: none)
  if prev != none {
    block(width: 100%, spacing: 0pt, {
      set par(justify: false, leading: 0.36em)
      set text(size: st.body-size - 0.6pt)
      label("Last lesson  ")
      text(style: "italic", ligatures: false, prev.question)
      [ ]
      text(font: st.sans, size: 6.4pt, weight: "semibold", "Answer: ")
      prev.answer
    })
    v(1.2mm)
    rule(st, weight: 0.3pt)
    v(1.4mm)
  }
  let gut = 5mm
  let right-w = (width - 2 * gut) / 3
  let left-w = width - gut - right-w
  let main = {
    label(d.track_label)
    v(0.2mm)
    {
      set par(justify: false, leading: 0.22em)
      text(font: st.head, size: 14pt, weight: st.head-weight, hyphenate: false, d.title)
    }
    v(1mm)
    par(d.concept)
    v(0.6mm)
    label("Worked example")
    v(0.2mm)
    par(d.example)
    if d.at("code", default: none) != none {
      v(0.4mm)
      block(width: 100%, inset: (x: 1.6mm, y: 1.2mm), stroke: (left: 0.8pt + st.ink), spacing: 0pt,
        {
          show raw: set text(font: "DejaVu Sans Mono", size: 6.8pt)
          set par(justify: false, leading: 0.45em)
          raw(d.code, block: true)
        })
    }
  }
  let side = {
    set par(justify: false)
    label("In the data")
    v(0.2mm)
    par(d.in_the_data)
    v(1.2mm)
    rule(st, weight: 0.3pt)
    v(0.8mm)
    label("Check yourself")
    v(0.2mm)
    text(style: "italic", ligatures: false, par(d.question))
    v(0.2mm)
    text(font: st.sans, size: 5.8pt, fill: st.ink-soft, "Answer in the next lesson.")
  }
  ruled-columns(st, (left-w, right-w), (main, side), gutter: gut)
  v(1mm)
  {
    set par(justify: false, leading: 0.3em)
    text(font: st.sans, size: 5.8pt, fill: st.ink-soft, "Sources: " + d.sources.map(s => s.name).join(", "))
  }
})
