#let data = json("layout.json")
#let serif = ("Libertinus Serif", "Noto Serif SC", "SimSun")
#let sans = ("Noto Sans SC", "Microsoft YaHei")
#let ink = luma(10%)
#let secondary = luma(25%)

#set document(title: data.first().text, description: data.first().original)
#set text(font: serif, lang: "zh", region: "CN", size: 11.5pt, fill: ink)
#set par(justify: true, leading: 0.88em, spacing: 1.43em)
#set page(
  paper: "a4", columns: 1,
  margin: (x: 25mm, y: 24mm),
  footer-descent: 46%,
  footer: context align(center, text(size: 10.5pt, counter(page).display())),
)
#show heading: it => {
  let n = it.level - 1
  block(
    above: (22pt, 17pt, 14pt).at(n),
    below: (12pt, 10pt, 8.5pt).at(n),
    sticky: true, breakable: false,
    {
      set par(justify: false, leading: 0.58em)
      set text(font: sans, size: (16pt, 13.8pt, 11.9pt).at(n),
               weight: ("bold", "bold", "semibold").at(n), fill: black)
      it.body
    },
  )
}
// Only style literal text from JSON. Slice at existing UTF-8 boundaries when
// measuring a drop cap; never parse user content as markup.
#let fragment(run, s) = {
  let bold = run.at("bold", default: false)
  let italic = run.at("italic", default: false)
  let faces = if bold {("Libertinus Serif", "Microsoft YaHei", "Noto Sans SC", "SimHei")} else {serif}
  set text(font: faces, weight: if bold {"bold"} else {"regular"})
  if italic {
    // Han fonts commonly have no italic face. Shear individual Han glyphs
    // so that text stays searchable and long phrases can still wrap.
    show regex("[㐀-鿿]"): it => box(skew(ax: -10deg, origin: center + horizon, it))
    text(style: "italic", s)
  } else {text(s)}
}
#let inline(b, start: 0, stop: none) = {
  let end = if stop == none { b.text.len() } else { stop }
  if "runs" not in b {return b.text.slice(start, end)}
  let pos = 0
  for run in b.runs {
    let next = pos + run.text.len()
    if next > start and pos < end {
      fragment(run, run.text.slice(calc.max(start, pos) - pos, calc.min(end, next) - pos))
    }
    pos = next
  }
}
#let caption(b) = {
  let value = b.text
  set text(size: 10pt)
  set par(leading: 0.66em, justify: false)
  let parts = value.match(regex("^([图表] ?[A-Za-z0-9.一二三四五六七八九十附录-]+)[　 ：:]+(.*)$"))
  let body = if "runs" in b {inline(b)} else if parts == none {value} else {
    text(weight: "bold", parts.captures.first())
    h(0.7em)
    parts.captures.last()
  }
  layout(size => {
    if measure(body).width + 5pt <= size.width {align(center, body)} else {body}
  })
}
// Measure only the opening lines. A short paragraph or a symbol-led sentence stays intact.
#let opening(b) = layout(size => {
  let s = b.text
  let chars = s.clusters()
  let first = chars.first()
  let han = first.contains(regex("^[㐀-鿿]$"))
  let latin = s.contains(regex("^[A-Za-z][a-z]{2,}"))
  let marked = "runs" in b and (b.runs.first().at("bold", default: false) or b.runs.first().at("italic", default: false))
  if marked or not (han or latin) {
    par(inline(b))
  } else {
    let cap = text(
      font: serif, weight: if han {"semibold"} else {"regular"},
      size: if han {30pt} else {42pt},
      top-edge: "bounds", bottom-edge: "bounds", fill: black, upper(first),
    )
    let gap = 4pt
    let w = size.width - measure(cap).width - gap
    let rest = chars.slice(1).join()
    let one = measure(width: w, par("甲")).height
    let two = measure(width: w, par([甲#linebreak()乙])).height
    let height(t) = measure(width: w, par(inline(b, start: first.len(), stop: first.len() + t.len()))).height
    let pieces = rest.matches(regex("[A-Za-z0-9]+([.'][A-Za-z0-9]+)*\s*|.\s*"))
    let prefix(n) = pieces.slice(0,n).map(m => m.text).join()
    let lo = 0
    let hi = calc.min(170, pieces.len())
    while lo < hi {
      let mid = calc.ceil((lo + hi) / 2)
      if height(prefix(mid)) <= two + 1pt {lo = mid} else {hi = mid - 1}
    }
    while lo > 0 and lo < pieces.len() and (
      pieces.at(lo).text.contains(regex("^[，。！？：；、）】》”’％…,.?!;:)]")) or
      pieces.at(lo - 1).text.contains(regex("^[（【《“‘(]"))
    ) {lo -= 1}
    let lead = prefix(lo)
    let tail = pieces.slice(lo).map(m => m.text).join()
    if height(lead) < one + 2pt or lead + tail != rest or lo < 2 {
      par(inline(b))
    } else {
      let cut = first.len() + lead.len()
      block(width: 100%, breakable: false, above: 0pt, below: 0.88em, {
        grid(
          columns: (auto, 1fr), column-gutter: gap,
          align: (left + horizon, left + horizon),
          cap, par(inline(b, start: first.len(), stop: cut)),
        )
      })
      if tail != "" {block(above: 0.88em, par(inline(b, start: cut)))}
    }
  }
})
#let first-body = true
#for (idx, b) in data.enumerate() {
  let k = b.kind
  let s = b.text
  if k == "title" {
    block(above: 0pt, below: 9pt, sticky: true, breakable: false, {
      set par(justify: false, leading: 9pt)
      text(font: sans, weight: "bold", size: 22pt, fill: black, s)
      if b.original != "" and s != b.original {
        linebreak()
        text(size: 13pt, fill: secondary, b.original)
      }
    })
  } else if k == "meta" {
    block(above: 7pt, below: 11pt, {
      set par(justify: false, leading: 6pt)
      text(size: 10.7pt, fill: secondary, inline(b))
    })
  } else if k in ("abstract", "keywords") {
    block(above: if k == "abstract" {17pt} else {10pt}, below: 10pt, {
      set text(size: if k == "abstract" {11pt} else {10.5pt})
      set par(leading: 0.80em)
      text(font: sans, weight: "bold", fill: black, if k == "abstract" {"摘要"} else {"关键词"})
      h(0.9em)
      inline(b)
    })
  } else if k in ("h1", "h2", "h3") {
    heading(level: int(k.last()), s)
  } else if k == "p" {
    if first-body {
      if b.at("plain", default: false) {par(inline(b))} else {opening(b)}
      first-body = false
    } else if idx + 1 < data.len() and data.at(idx + 1).kind in ("eq", "code") and s.len() < 420 {
      block(sticky: true, breakable: false, below: 9pt, par(inline(b)))
    } else {par(inline(b))}
  } else if k in ("fig", "eq") {
    block(width: 100%, breakable: false, above: 13pt, below: 13pt, {
      align(center, image(b.file, width: b.width * 1%, alt: if s == "" {"公式"} else {s}))
      if s != "" {
        v(6pt)
        caption(b)
      }
    })
  } else if k == "table" {
    block(width: 100%, breakable: b.rows.len() > 10, above: 15pt, below: 15pt, {
      block(width: 100%, below: 7pt, sticky: true, caption(b))
      set text(size: 10.5pt)
      set par(justify: false, leading: 0.62em)
      let count = b.rows.first().len()
      table(
        columns: (1fr,) * count,
        align: center + horizon,
        inset: (x: 5pt, y: 5.5pt),
        stroke: none,
        table.hline(stroke: 0.8pt + black),
        table.header(..b.rows.first().map(v => text(weight: "bold", v))),
        table.hline(stroke: 0.4pt + black),
        ..b.rows.slice(1).flatten(),
        table.hline(stroke: 0.8pt + black),
      )
    })
  } else if k in ("ref", "note") {
    block(above: 6pt, below: 6pt, {
      set text(size: 10pt, fill: secondary)
      set par(justify: false, leading: 0.68em, hanging-indent: if k == "ref" {1.4em} else {0em})
      inline(b)
    })
  } else if k == "code" {
    block(width: 100%, inset: (x: 12pt), above: 10pt, below: 10pt, {
      set text(size: 9.5pt)
      set par(leading: 0.52em, justify: false)
      raw(s, block: true)
    })
  }
}
