-- The LangSci writer filter for pandoc (reader: docx+styles, or odt). Part of the package (langsci.conversion.pandoc); prototype of 2026-11-17, see notes/pandoc_strategy.md.
--
-- Decisions of the maintainer (2026-11-17): small caps and underline are kept (underline as \uline of ulem, which langsci-optional.sty loads with [normalem]); colour is not
-- important (kept only in table cells; the pre-pass that would hand colours over is not part of this prototype); drop obvious cruft styles; captions go inside the float;
-- lean tables (tabularx, X columns); a nested one-cell table becomes `abc\newline def`; a table that is too long gets a note, no xltabular.
--
-- Style meanings are not decided here: proto_run.py classifies the styles of the document with langsci.conversion.styles and hands this filter a TSV
-- (style name <TAB> action <TAB> level) in $LSP_STYLE_TSV. Unknown styles are not in the file: they come out as plain paragraphs (and are reported by proto_run.py).

local KEY = os.getenv("LSP_KEY") or "key"
local LONG_TABLE = tonumber(os.getenv("LSP_LONG_TABLE") or "40")

-- the style table ------------------------------------------------------------------------------------------------------------------
local styles = {}
do
  local path = os.getenv("LSP_STYLE_TSV")
  local f = path and io.open(path, "r")
  if f then
    for line in f:lines() do
      local kind, name, action, level = line:match("^(.-)\t(.-)\t(.-)\t(.-)$")
      if kind then styles[kind .. "\t" .. name] = {action = action, level = tonumber(level) or 0} end
    end
    f:close()
  end
end
local function action_of(block, kind)
  local name = block.attributes and block.attributes["custom-style"]
  if not name then return nil end
  local s = styles[(kind or "paragraph") .. "\t" .. name]
  return s and s.action or "unknown", s and s.level or 0
end

-- helpers --------------------------------------------------------------------------------------------------------------------------
local function latex(content)
  local blocks = content
  if #content > 0 and pandoc.utils.type(content[1]) == "Inline" then blocks = {pandoc.Plain(content)} end
  local doc = pandoc.Pandoc(blocks):walk{Table = function(t) return pandoc.RawBlock("latex", table_body(t)) end}   -- a table in a list or a quote: the lean one
  return (pandoc.write(doc, "latex-smart", {wrap_text = "none"}):gsub("%s+$", ""))    -- latex-smart: Unicode quotes stay (the same as the main writer)
end

local function wrap(open, content)
  local r = {pandoc.RawInline("latex", open)}
  for _, x in ipairs(content) do r[#r + 1] = x end
  r[#r + 1] = pandoc.RawInline("latex", "}")
  return r
end

local function span_style(span)    -- character styles: italic, bold, smallcaps, drop; unknown ones are ignored (and reported by proto_run.py)
  local action = action_of(span, "character")
  if action == "italic" then return wrap("\\textit{", span.content) end
  if action == "bold" then return wrap("\\textbf{", span.content) end
  if action == "smallcaps" then return wrap("\\textsc{", span.content) end
  return span.content
end


-- inline formatting ----------------------------------------------------------------------------------------------------------------
function Emph(el) return wrap("\\textit{", el.content) end            -- \textit, as the edited chapters have it (\emph is for emphasis)
local function ulem(command)                                           -- ulem [normalem]; pandoc's own \st (strike-through) needs the package soul, which the skeleton does not load
  return function(el)                                                   -- \uline and \sout stop at \textsubscript, \textsuperscript and \footnote (TeX errors): those are left out of them
    local out, run = pandoc.List(), pandoc.List()
    local function flush() if #run > 0 then out:extend(wrap(command, run)); run = pandoc.List() end end
    for _, x in ipairs(el.content) do
      if x.t == "Subscript" or x.t == "Superscript" then
        flush()
        x.content = pandoc.List(wrap(command, x.content))              -- the line goes inside the sub- or superscript
        out:insert(x)
      elseif x.t == "Note" then
        flush()
        out:insert(x)
      else
        run:insert(x)
      end
    end
    flush()
    return out
  end
end
Underline = ulem("\\uline{")                                            -- inside gb4e examples langsci-optional.sty has \ulp/\ule (per word)
Strikeout = ulem("\\sout{")
function SmallCaps(el) return wrap("\\textsc{", el.content) end
function Superscript(el)                                                -- a footnote anchor is not superscript text
  if #el.content == 1 and el.content[1].t == "Note" then return el.content end
end
function Note(el)                                                       -- Word starts a note with an empty note mark span and a space
  local first = el.content[1]
  if first and first.t == "Div" then first = first.content[1] end
  if first and (first.t == "Para" or first.t == "Plain") then
    local c = first.content
    while c[1] and ((c[1].t == "Span" and #c[1].content == 0) or c[1].t == "Space" or c[1].t == "SoftBreak") do c:remove(1) end
  end
  return el
end
function Quoted(el)                                                     -- Unicode quotes, as in the edited chapters
  local o, c = "“", "”"
  if el.quotetype == "SingleQuote" then o, c = "‘", "’" end
  local r = {pandoc.Str(o)}
  for _, x in ipairs(el.content) do r[#r + 1] = x end
  r[#r + 1] = pandoc.Str(c)
  return r
end

-- tables ---------------------------------------------------------------------------------------------------------------------------
local table_text

local function flat_table_text(tbl)       -- a nested table as text: cells of a row side by side, rows below each other (\newline)
  local lines = {}
  local function rows(list)
    for _, row in ipairs(list) do
      local cells = {}
      for _, cell in ipairs(row.cells) do cells[#cells + 1] = table_text(cell.contents) end
      lines[#lines + 1] = table.concat(cells, "\\quad ")
    end
  end
  rows(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do rows(body.body) end
  return table.concat(lines, "\\newline ")
end

function table_text(blocks)
  local parts = {}
  for _, b in ipairs(blocks) do
    if b.t == "Table" then parts[#parts + 1] = flat_table_text(b)
    else
      local s = latex({b}):gsub("\\\\\n", "\\newline "):gsub("\n+", " ")   -- a line break in a cell is \newline (a `\\` would end the row)
      parts[#parts + 1] = s
    end
  end
  return (table.concat(parts, "\\newline "))
end

local function has_nested(blocks)
  local found = false
  for _, b in ipairs(blocks) do if b.t == "Table" then found = true end end
  return found
end

function table_body(tbl)
  local ncols = #tbl.colspecs
  local rows, spans, nested = {}, false, false
  local function collect(list, kind)
    for _, row in ipairs(list) do
      local cells = {}
      for _, cell in ipairs(row.cells) do
        if cell.row_span > 1 then spans = true end
        if has_nested(cell.contents) then nested = true end
        local text = table_text(cell.contents)
        if cell.col_span > 1 then text = "\\multicolumn{" .. cell.col_span .. "}{c}{" .. text .. "}" end
        cells[#cells + 1] = text
      end
      rows[#rows + 1] = {kind = kind, text = table.concat(cells, " & ") .. " \\\\"}
    end
  end
  collect(tbl.head.rows, "head")
  for _, body in ipairs(tbl.bodies) do collect(body.body, "body") end
  collect(tbl.foot.rows, "body")
  local out = {}
  if #rows > LONG_TABLE then
    out[#out + 1] = "%% NOTE: this table has " .. #rows .. " rows and is too long for one page: it has to be split by hand."
  end
  if spans then out[#out + 1] = "%% NOTE: row spans were not converted: please check." end
  out[#out + 1] = "\\begin{tabularx}{\\textwidth}{" .. string.rep("X", ncols) .. "}"
  out[#out + 1] = "\\lsptoprule"
  local last = "head"
  for _, r in ipairs(rows) do
    if last == "head" and r.kind == "body" and #tbl.head.rows > 0 then out[#out + 1] = "\\midrule" end
    out[#out + 1] = r.text
    last = r.kind
  end
  out[#out + 1] = "\\lspbottomrule"
  out[#out + 1] = "\\end{tabularx}"
  return table.concat(out, "\n")
end

-- captions: "Table 3. Text" -> number 3 and the text; the caption goes INSIDE the float -------------------------------------------------------
-- A caption is a paragraph of the caption style, or any paragraph that starts with "Table N" / "Figure N" in one of the languages of the press.
-- The label ("Table 3.", "Figure 2:", "Table 3 -", also "Figure:" without a number) is cut off: LaTeX writes it by itself.
local WORDS = {
  table = {"Table", "Tabelle", "Tabla", "Tableau", "Tabela", "Tabella", "Tabel", "Tab."},
  figure = {"Figure", "Figura", "Figuur", "Figur", "Abbildung", "Abb.", "Fig."},
}
local function strip_dash(rest)             -- "Table 3 - Text": the dash after the number belongs to the label (a dash is a separator only before a space)
  for _, dash in ipairs({"\u{2013}", "\u{2014}", "-"}) do
    if rest:sub(1, #dash) == dash and rest:sub(#dash + 1):match("^%s") then return (rest:sub(#dash + 1):gsub("^%s+", "")) end
  end
  return rest
end
local function keyword_caption(text)       -- kind, number (nil: "Figure: text" has none), text without the label, whether a separator ("." or ":") followed the label
  for kind, words in pairs(WORDS) do
    for _, word in ipairs(words) do
      if text:sub(1, #word):lower() == word:lower() then
        local after = text:sub(#word + 1)
        local number, tail = after:match("^%s*(%d+%.%d+)(.*)$")          -- 4.1
        if not number then number, tail = after:match("^%s*(%d+)(.*)$") end
        if number then
          local separator, rest = tail:match("^%s*([%.:]?)%s*(.*)$")
          if separator == "" then rest = strip_dash(rest) end
          return kind, number, rest, separator ~= ""
        end
        local separator, rest = after:match("^%s*([%.:])%s*(.*)$")        -- "Figure: text": the separator is required, "Figures show" is text
        if separator then return kind, nil, rest, true end
      end
    end
  end
end

local PLACEHOLDER = os.getenv("LSP_PLACEHOLDER") or "please provide a caption"   -- the caption of a float whose document has none (or an empty one): the editor writes it
local FOOTNOTE_NOTE = os.getenv("LSP_FOOTNOTE_NOTE") or "%% footnote left out:"

local function is_opener(x) return x.t == "RawInline" and x.format == "latex" and x.text:sub(-1) == "{" end
local function is_closer(x) return x.t == "RawInline" and x.format == "latex" and x.text == "}" end

local function trim_spaces(inlines)           -- the same list without Space and SoftBreak at both ends
  local first, last = 1, #inlines
  while first <= last and (inlines[first].t == "Space" or inlines[first].t == "SoftBreak") do first = first + 1 end
  while last >= first and (inlines[last].t == "Space" or inlines[last].t == "SoftBreak") do last = last - 1 end
  local out = pandoc.List()
  for j = first, last do out:insert(inlines[j]) end
  return out
end

local function unwrap_emphasis(inlines)       -- a caption that is all italic or all bold is plain: the \textit{ / \textbf{ around all of it goes
  inlines = trim_spaces(inlines)
  while #inlines >= 2 and is_opener(inlines[1]) and (inlines[1].text == "\\textit{" or inlines[1].text == "\\textbf{") and is_closer(inlines[#inlines]) do
    local depth, whole = 0, true             -- the first brace has to be closed by the last one, not earlier
    for j = 1, #inlines do
      if is_opener(inlines[j]) then depth = depth + 1 elseif is_closer(inlines[j]) then depth = depth - 1 end
      if depth == 0 and j < #inlines then whole = false; break end
    end
    if not whole then break end
    local inner = pandoc.List()
    for j = 2, #inlines - 1 do inner:insert(inlines[j]) end
    inlines = trim_spaces(inner)
  end
  return inlines
end

-- The guidelines do not allow footnotes in captions or section titles (and TeX stops at one: "Paragraph ended before \caption@ydblarg was complete", or runs for ever in a title with a
-- \citet). The note is left out and its text follows the float or the title as a comment, so that nothing is lost; the report counts these comments (conversion/pandoc.py, FOOTNOTE_NOTE).
local function without_notes(blocks)           -- (the blocks without footnotes, one comment line for each note)
  local comments = {}
  local without = pandoc.Pandoc(blocks):walk{Note = function(note)
    comments[#comments + 1] = FOOTNOTE_NOTE .. " " .. (latex(note.content):gsub("%s+", " "):gsub("^ ", ""):gsub(" $", ""))
    return {}
  end}
  return without.blocks, comments
end

local function caption_latex(inlines)         -- the caption as LaTeX, or {text = , after = } if it had footnotes
  local blocks, comments = without_notes({pandoc.Plain(inlines)})
  local text = latex(blocks)
  if #comments == 0 then return text end
  return {text = text, after = table.concat(comments, "\n")}
end

local function caption_from(inlines, kind)   -- (number, caption as LaTeX, caption as plain text) of the inlines of a caption of that kind (or of no kind); "Figure 3:" alone has the placeholder
  inlines = unwrap_emphasis(inlines)
  local text = pandoc.utils.stringify(inlines)
  local k, number, rest = keyword_caption(text)
  if k ~= nil and k ~= kind then return nil end
  local body = inlines                       -- the caption keeps its italics and its footnotes: the label "Table 3." is cut off at the inline level
  if k ~= nil then
    local consumed, seen, i, depth = #text - #rest, 0, 0, 0
    while i < #inlines and seen < consumed do
      i = i + 1
      seen = seen + #pandoc.utils.stringify(inlines[i])
      if is_opener(inlines[i]) then depth = depth + 1 elseif is_closer(inlines[i]) then depth = depth - 1 end
    end
    while seen == consumed and depth > 0 and inlines[i + 1] and is_closer(inlines[i + 1]) do i = i + 1; depth = depth - 1 end   -- "**Figure 2.** text"
    if seen == consumed and depth == 0 then
      body = pandoc.List()
      for j = i + 1, #inlines do body:insert(inlines[j]) end
      body = unwrap_emphasis(body)           -- "Figure 2: *A map*"
    else
      body = nil                             -- the label ends inside a word or a format: plain text
    end
  end
  local plain = rest or text
  if not plain:match("%S") then
    if k == nil then return nil end
    return number, PLACEHOLDER, PLACEHOLDER
  end
  return number or "", body and caption_latex(body) or latex({pandoc.Str(plain)}), plain   -- a label that ends inside a word or a format: the text as it is, but with the TeX characters escaped
end

local function caption_of(b, kind)         -- the same for a block: only a div of the caption style is a caption
  if not (b and b.t == "Div" and action_of(b) == "caption") then return nil end
  return caption_from(pandoc.utils.blocks_to_inlines(b.content), kind)
end

local function float(env, prefix, body, number, caption)   -- every float has a caption (the placeholder if the document has none) and a label; a caption without a number has no label
  local text, after = caption, nil
  if type(caption) == "table" then text, after = caption.text, caption.after end
  local lines = {"\\begin{" .. env .. "}"}
  if env == "figure" then lines[#lines + 1] = body end
  lines[#lines + 1] = "\\caption{" .. (text or PLACEHOLDER) .. "}"
  if number and number ~= "" then lines[#lines + 1] = "\\label{" .. prefix .. ":" .. KEY .. ":" .. number .. "}" end
  if env == "table" then lines[#lines + 1] = body end
  lines[#lines + 1] = "\\end{" .. env .. "}"
  if after then lines[#lines + 1] = after end
  return table.concat(lines, "\n")
end

local function loose_caption(b)    -- a caption with no table or picture next to it (the picture is a drawing or a text box): a numbered one becomes a float with a note, so that its label exists and its text is kept; any other is the paragraph itself (it was a comment, and its text was lost)
  local kind = keyword_caption(pandoc.utils.stringify(b.content))
  if kind then
    local number, caption = caption_of(b, kind)
    if caption then
      local figure = kind == "figure"
      local note = figure and "%% drawing missing: there is no picture next to this caption" or "%% table missing: there is no table next to this caption"
      return pandoc.RawBlock("latex", float(figure and "figure" or "table", figure and "fig" or "tab", note, number, caption))
    end
  end
  return pandoc.Para(pandoc.utils.blocks_to_inlines(b.content))
end

-- lists -----------------------------------------------------------------------------------------------------------------------------
local function list_items(items)
  local out = {}
  for _, item in ipairs(items) do out[#out + 1] = "\\item " .. latex(item) end
  return table.concat(out, "\n")
end
function BulletList(l) return pandoc.RawBlock("latex", "\\begin{itemize}\n" .. list_items(l.content) .. "\n\\end{itemize}") end
function OrderedList(l) return pandoc.RawBlock("latex", "\\begin{enumerate}\n" .. list_items(l.content) .. "\n\\end{enumerate}") end

-- paragraph styles ------------------------------------------------------------------------------------------------------------------
local sections = {"section", "subsection", "subsubsection", "paragraph", "subparagraph"}
local function section(level, text)
  local num, title = text:match("^(%d[%d%.]*)%s+(.*)$")      -- an explicit number: kept as the label, not in the title
  local label = num and ("\\label{sec:" .. KEY .. ":" .. num:gsub("%.$", "") .. "}") or ""
  return "\\" .. (sections[level] or "paragraph") .. "{" .. (title or text) .. "}" .. label
end

local function titled(level, content)           -- a section title (blocks): the guidelines do not allow footnotes in it (it hangs TeX); they follow it as comments
  local blocks, comments = without_notes(content)
  return section(level, latex(blocks)) .. (#comments > 0 and "\n" .. table.concat(comments, "\n") or "")
end

local function styled(div)
  local action, level = action_of(div)
  if not action then return nil end
  local text = latex(div.content)
  if action == "drop" or action == "table-cell" or action == "table-head" or action == "reference" or action == "footnote" or action == "unknown" then return div.content end
  if action == "omit" or action == "comment" then return {} end
  if action == "section" or action == "unnumbered-section" then return pandoc.RawBlock("latex", titled(level > 0 and level or 1, div.content)) end
  if action == "title" then return pandoc.RawBlock("latex", "%% title: " .. text) end
  if action == "author" or action == "affiliation" or action == "subtitle" then return pandoc.RawBlock("latex", "%% " .. action .. ": " .. text) end
  if action == "abstract" then return pandoc.RawBlock("latex", "\\begin{abstract}\n" .. text .. "\n\\end{abstract}") end
  if action == "quote" then return pandoc.RawBlock("latex", "\\begin{quote}\n\n" .. text .. "\n\\end{quote}") end
  if action == "verbatim" then return pandoc.RawBlock("latex", "\\begin{verbatim}\n" .. pandoc.utils.stringify(div.content) .. "\n\\end{verbatim}") end
  if action == "caption" then return div end   -- paired with its table or figure in Blocks, below
  return div.content
end

-- pictures --------------------------------------------------------------------------------------------------------------------------
-- Every picture is numbered in the order of the document before anything else is done (figures/KEY-N.ext) and written to $LSP_FIGURES. A picture that is alone in a
-- paragraph of the document's top level goes into a figure float (with its caption); any other (in a table cell, a list, a line of text) is an \includegraphics in place.
local INCLUDABLE = {png = true, jpg = true, jpeg = true, pdf = true}
local FIGURES = os.getenv("LSP_FIGURES")        -- the directory the pictures are written to (they are read from the media of the document)
local CHARTS = os.getenv("LSP_CHARTS")           -- the directory of the pgfplots code of the charts of the document (chart-N.tex), if it has charts
local pictures, figure_srcs, figure_count = {}, {}, 0

local function save_media(src, name)
  if not FIGURES then return end
  local _, contents = pandoc.mediabag.lookup(src)
  local f = contents and io.open(FIGURES .. "/" .. name:match("[^/]+$"), "wb")
  if f then f:write(contents); f:close() end
end

local function images_of(b)                -- a paragraph that holds only images (and spaces): all of them
  if b.t ~= "Para" and b.t ~= "Plain" then return nil end
  local images = {}
  for _, x in ipairs(b.content) do
    if x.t == "Image" then images[#images + 1] = x elseif x.t ~= "Space" and x.t ~= "SoftBreak" then return nil end
  end
  if #images > 0 then return images end
end

local function flatten_wrappers(blocks)       -- a top-level div of a style without markup of its own (Word's "Captioned Figure" around a picture) is its content
  local out = {}
  for _, b in ipairs(blocks) do
    local action = b.t == "Div" and action_of(b)
    if (b.t == "Para" or b.t == "Plain") and #b.content == 0 then
      -- an empty paragraph makes no output, but it would separate a caption from its table
    elseif action == "drop" or action == "unknown" then
      for _, inner in ipairs(flatten_wrappers(b.content)) do out[#out + 1] = inner end
    else
      out[#out + 1] = b
    end
  end
  return out
end

-- A paragraph "Table 3. Text" / "Figure 2: Text" next to a table or a picture is its caption whatever its style is (authors use quote, body or unknown styles for it).
-- It is turned into a block of the caption style; the number and a separator are required, so that "Table 3 above shows..." stays text.
styles["paragraph\tlsp-caption"] = {action = "caption", level = 0}
local function numbered_caption(b, kind)
  if not (b and (b.t == "Para" or b.t == "Plain" or b.t == "Div" or b.t == "BlockQuote")) then return false end   -- pandoc reads the style Quote as a block quote
  if b.t == "Div" then
    local action = action_of(b)
    if action == nil then return false end                 -- a div without a style: something else
    if action ~= "drop" and action ~= "unknown" and action ~= "quote" and action ~= "table-head" and action ~= "table-cell" then return false end
  end
  local text = pandoc.utils.stringify(b.content)
  local k, _, _, separator = keyword_caption(text)
  return k == kind and separator
end

local function lift_pictures(inlines)           -- the images of a paragraph, and the other inlines (no space at their start)
  local pictures_part, rest = pandoc.List(), pandoc.List()
  for _, x in ipairs(inlines) do
    if x.t == "Image" then pictures_part:insert(x)
    elseif not (#rest == 0 and (x.t == "Space" or x.t == "SoftBreak" or x.t == "LineBreak")) then rest:insert(x) end
  end
  return pictures_part, rest
end

local function split_picture_captions(blocks)   -- a paragraph "<picture> Figure 3: text" or "Fig. <picture> 3: text" (the picture is anchored in its caption paragraph) is a picture and its caption
  local out = {}
  for _, b in ipairs(blocks) do
    local done = false
    if b.t == "Para" or b.t == "Plain" then
      local pictures_part, rest = lift_pictures(b.content)
      if #pictures_part > 0 and #rest > 0 and numbered_caption(pandoc.Para(rest), "figure") then
        out[#out + 1] = pandoc.Para(pictures_part)
        out[#out + 1] = pandoc.Div({pandoc.Plain(rest)}, pandoc.Attr("", {}, {["custom-style"] = "lsp-caption"}))
        done = true
      end
    elseif b.t == "Div" and action_of(b) == "caption" and #b.content == 1 and (b.content[1].t == "Para" or b.content[1].t == "Plain") then
      local pictures_part, rest = lift_pictures(b.content[1].content)   -- a paragraph of the caption style: no number needed
      if #pictures_part > 0 and #rest > 0 then
        out[#out + 1] = pandoc.Para(pictures_part)
        out[#out + 1] = pandoc.Div({pandoc.Plain(rest)}, b.attr)
        done = true
      end
    end
    if not done then out[#out + 1] = b end
  end
  return out
end

local function mark_captions(blocks)
  for i, b in ipairs(blocks) do
    local kind = b.t == "Table" and "table" or (images_of(b) and "figure")
    if kind then
      for _, j in ipairs({i - 1, i + 1}) do
        local c = blocks[j]
        if numbered_caption(c, kind) then
          local content = {pandoc.Plain((c.t == "Div" or c.t == "BlockQuote") and pandoc.utils.blocks_to_inlines(c.content) or c.content)}   -- as one paragraph: the quote filter would turn a block quote into raw text
          blocks[j] = pandoc.Div(content, pandoc.Attr("", {}, {["custom-style"] = "lsp-caption"}))
        end
      end
    end
  end
  return blocks
end

-- up to three words of a caption, as a file name part ("Map of Norway." -> map-of-norway); nil if the caption is longer or has no letters
local FOLD = {}
for from, to in pairs({a = "àáâãäåāăą", c = "çćč", d = "ďđ", e = "èéêëēėęě", g = "ğ", i = "ìíîïīį", l = "łľ", n = "ñńň", o = "òóôõöøōő", r = "řŕ", s = "śšşß", t = "ťţ", u = "ùúûüūůű", y = "ýÿ", z = "źżž"}) do
  for _, ch in utf8.codes(to) do FOLD[utf8.char(ch)] = from end
end
function slug_of(text)
  local words, word = {}, ""
  for _, cp in utf8.codes(pandoc.text.lower(text)) do
    local ch = utf8.char(cp)
    ch = FOLD[ch] or ch
    if ch:match("^[a-z0-9]$") then word = word .. ch
    elseif word ~= "" then words[#words + 1] = word; word = "" end
  end
  if word ~= "" then words[#words + 1] = word end
  if #words >= 1 and #words <= 3 then return table.concat(words, "-") end
end

local function flatten_captions(blocks)   -- a caption is one paragraph of inlines: Word indents it, pandoc reads that as a block quote, which the writer makes raw text (its words were lost); an empty one is no caption
  local out = {}
  for _, b in ipairs(blocks) do
    if b.t == "Div" and action_of(b) == "caption" then
      local inlines = pandoc.utils.blocks_to_inlines(b.content)
      if pandoc.utils.stringify(inlines):match("%S") then out[#out + 1] = pandoc.Div({pandoc.Plain(inlines)}, b.attr) end
    else
      out[#out + 1] = b
    end
  end
  return out
end

local function marker_inlines(s)          -- a marker of a chart (`LSPCHART3ENDLSP`, see langsci.conversion.charts), anywhere in the text, is a picture (src "lspchart:3")
  if not CHARTS or not s.text:find("LSPCHART%d+ENDLSP") then return nil end
  local out, rest = pandoc.List(), s.text
  while true do
    local before, n, after = rest:match("^(.-)LSPCHART(%d+)ENDLSP(.*)$")
    if not n then break end
    if before ~= "" then out:insert(pandoc.Str(before)) end
    out:insert(pandoc.Image({}, "lspchart:" .. n))
    rest = after
  end
  if rest ~= "" then out:insert(pandoc.Str(rest)) end
  return out
end

local lift_headings
function lift_headings(blocks)           -- a heading that Word numbers like a list item (the list level of the paragraph) is a list of one item; \item \section{} does not compile
  local out = {}
  for _, b in ipairs(blocks) do
    if b.t == "OrderedList" or b.t == "BulletList" then
      local keep = {}
      local function flush()
        if #keep > 0 then
          out[#out + 1] = b.t == "OrderedList" and pandoc.OrderedList(keep, b.listAttributes) or pandoc.BulletList(keep)
          keep = {}
        end
      end
      for _, item in ipairs(b.content) do
        item = lift_headings(item)                  -- a list inside the item: its headings are lifted first
        local first = item[1]
        local action = first and first.t == "Div" and action_of(first)
        if first and (first.t == "Header" or action == "section" or action == "unnumbered-section") then
          flush()
          for _, inner in ipairs(item) do out[#out + 1] = inner end
        else
          keep[#keep + 1] = item
        end
      end
      flush()
    else
      out[#out + 1] = b
    end
  end
  return out
end

local function strip_leading_breaks(inlines)  -- a paragraph that starts with a line break (also inside its first italic or bold part) makes TeX stop: "There's no line here to end"; a caption is not found
  while inlines[1] and (inlines[1].t == "LineBreak" or inlines[1].t == "SoftBreak" or inlines[1].t == "Space") do inlines:remove(1) end
  local first = inlines[1]
  if first and (first.t == "Emph" or first.t == "Strong" or first.t == "Span" or first.t == "Underline" or first.t == "SmallCaps") then strip_leading_breaks(first.content) end
end

local function without_leading_breaks(block) strip_leading_breaks(block.content); return block end

local function without_direction(el)         -- pandoc writes right-to-left text as \RL{...} (the package bidi), which the class does not load: the text stays, without the command
  if el.attributes["dir"] then
    el.attributes["dir"] = nil
    return el
  end
end

function register(doc)                     -- filter pass 0
  doc = doc:walk{Str = marker_inlines}      -- before the pictures are looked at: a paragraph that is only a chart is a picture of its own, the caption next to it is found
  doc = doc:walk{Span = without_direction, Div = without_direction, Para = without_leading_breaks, Plain = without_leading_breaks}
  doc.blocks = flatten_captions(mark_captions(split_picture_captions(flatten_wrappers(lift_headings(doc.blocks)))))
  doc = doc:walk{Table = function(tbl)       -- examples typed inside table cells are not allowed and not converted: their paragraphs stay plain text; an indented paragraph (a block quote for pandoc) is a paragraph
    return tbl:walk{
      Div = function(div)
        local action = action_of(div)
        if action and action:sub(1, 8) == "example-" then return div.content end
      end,
      BlockQuote = function(quote) return quote.content end,
    }
  end}
  local slugs, used = {}, {}              -- a picture with a short caption is named after it (figures/gregersen-map.png), any other by its number
  for i, b in ipairs(doc.blocks) do
    local images = images_of(b)
    if images and #images == 1 then
      local _, _, text = caption_of(doc.blocks[i + 1], "figure")
      if not text then _, _, text = caption_of(doc.blocks[i - 1], "figure") end
      local slug = text and slug_of(text)
      if slug then
        used[slug] = (used[slug] or 0) + 1
        slugs[images[1].src] = used[slug] == 1 and slug or (slug .. "-" .. used[slug])
      end
    end
  end
  doc:walk{Image = function(img)
    if img.src:match("^lspchart:") then       -- a chart (langsci.conversion.charts): no file, its pgfplots code is in $LSP_CHARTS/chart-N.tex
      local f = CHARTS and io.open(CHARTS .. "/chart-" .. img.src:sub(10) .. ".tex", "r")
      local code = f and f:read("a")
      if f then f:close() end
      pictures[img.src] = {chart = code and (code:gsub("%s+$", "")) or "%% chart missing"}
    elseif not pictures[img.src] then
      figure_count = figure_count + 1
      local ext = (img.src:match("%.([%w]+)$") or ""):lower()
      local name = string.format("figures/%s-%s.%s", KEY, slugs[img.src] or figure_count, ext)
      pictures[img.src] = {name = name, ext = ext}
      if INCLUDABLE[ext] then save_media(img.src, name) end
    end
  end}
  for _, b in ipairs(doc.blocks) do
    for _, img in ipairs(images_of(b) or {}) do figure_srcs[img.src] = true end
  end
  return doc
end

function Image(img)                        -- a picture in a cell, a list or a line of text
  local p = pictures[img.src]
  if figure_srcs[img.src] or not p then return nil end
  if p.chart then return pandoc.RawInline("latex", "\n" .. p.chart .. "\n") end
  if INCLUDABLE[p.ext] then return pandoc.RawInline("latex", "\\includegraphics[width=\\linewidth]{" .. p.name .. "}") end
  return pandoc.RawInline("latex", "\n%% drawing missing: " .. img.src .. "\n")   -- emf, wmf, ...: not converted (see notes/pandoc_strategy.md, section 12)
end

-- examples ------------------------------------------------------------------------------------------------------------------------
-- An example is a numbered list item (Word numbering) with the press's example styles, or a run of paragraphs of those styles (see notes/pandoc_strategy.md, section 6b):
--   ls_Langinfo (language info line, or the whole text of a one-line example), ls_Sourceline (\gll), ls_IMT (the gloss line), ls_Translation (\glt).
-- The Word numbering supplies the number (the label ex:KEY:N) and the sub-examples (an inner list: \ea ... \ex ... \z). The paragraphs that follow an empty numbered item
-- (Word puts the number on an empty ls_Langinfo paragraph) belong to that example. Examples inside tables are not converted (register() strips their styles).
local EXAMPLE = {["example-langinfo"] = "langinfo", ["example-source"] = "source", ["example-gloss"] = "gloss", ["example-translation"] = "translation",
  ["example-subtranslation"] = "translation", ["example-line"] = "text"}
local function ex_kind(b)
  if b and b.t == "Div" then
    local a = action_of(b)
    return a and EXAMPLE[a]
  end
end

local function has_example(blocks)
  local found = false
  pandoc.Pandoc({blocks}):walk{Div = function(d) if ex_kind(d) then found = true end end}
  return found
end

local function blank(x) return pandoc.utils.stringify(x):match("^%s*$") ~= nil end

-- gb4e aligns a \gll line and its gloss line word by word: a formatting command around several words (\textbf{a b}) breaks the columns, so every formatting
-- container of those two lines is split at the spaces (\textbf{a} \textbf{b}); italics are dropped from them (the old rule: no \textit in \gll lines).
local CONTAINERS = {Strong = true, SmallCaps = true, Underline = true, Subscript = true, Superscript = true, Strikeout = true, Span = true}
local split_inlines
local function split_container(el)
  local out, chunk = {}, {}
  local function flush()
    if #chunk > 0 then
      local c = el:clone()
      c.content = chunk
      out[#out + 1] = c
      chunk = {}
    end
  end
  for _, x in ipairs(split_inlines(el.content)) do
    if x.t == "Space" or x.t == "SoftBreak" then flush(); out[#out + 1] = pandoc.Space() else chunk[#chunk + 1] = x end
  end
  flush()
  return out
end
function split_inlines(inlines)
  local out = {}
  for _, x in ipairs(inlines) do
    if x.t == "Emph" or (x.t == "Span" and action_of(x, "character") == "italic") then
      for _, y in ipairs(split_inlines(x.content)) do out[#out + 1] = y end
    elseif CONTAINERS[x.t] then
      for _, y in ipairs(split_container(x)) do out[#out + 1] = y end
    else
      out[#out + 1] = x
    end
  end
  return out
end
function words_per_cell(doc)               -- filter pass 1, before the inline formatting is turned into LaTeX
  return doc:walk{Div = function(div)
    local kind = ex_kind(div)
    if kind == "source" or kind == "gloss" then
      return div:walk{Inlines = function(inlines) return split_inlines(inlines) end}
    end
  end}
end

local function analyze(blocks, parts, subs, depth)       -- the lines of an example (parts) and its sub-examples (subs: one list of parts each)
  for _, b in ipairs(blocks) do
    local kind = ex_kind(b)
    if kind then
      parts[#parts + 1] = {kind = kind, block = b}
    elseif b.t == "OrderedList" or b.t == "BulletList" then
      for _, item in ipairs(b.content) do
        if depth == 0 then
          local sub = {}
          analyze(item, sub, nil, 1)
          subs[#subs + 1] = sub
        else
          analyze(item, parts, nil, 1)
        end
      end
    elseif b.t == "Div" and (action_of(b) == "drop" or action_of(b) == "unknown") then
      analyze(b.content, parts, subs, depth)
    elseif not blank(b) then
      parts[#parts + 1] = {kind = "text", block = pandoc.Div({b})}
    end
  end
end

-- A footnote in a \gll line or its gloss line stops TeX (the alignment loops until the memory is full). The editors put \footnotemark there and the \footnotetext after the example (\z):
-- the same here; with several notes the marks are numbered one after the other and the texts are numbered back from the counter.
local pending_notes, note_total = {}, 0
local function part_text(p)
  local aligned = p.kind == "source" or p.kind == "gloss"
  local unquoted = p.block:walk{BlockQuote = function(quote) return quote.content end}   -- an indented paragraph is a block quote for pandoc; \begin{quote} in a line of an example is "not allowed in LR mode"
  local marked = unquoted:walk{Note = function(note)
    note_total = note_total + 1
    if not aligned then return nil end
    pending_notes[#pending_notes + 1] = {text = (latex(note.content):gsub("%s+", " "):gsub("^ ", ""):gsub(" $", "")), index = note_total}
    return pandoc.RawInline("latex", "\\footnotemark{}")
  end}
  return latex(marked.content)
end

local function render_parts(parts, more)       -- the lines of an example; `more`: sub-examples follow
  local lines, n = {}, #parts
  local i = 1
  while i <= n do
    local p = parts[i]
    local last = i == n and not more
    local text = part_text(p)
    if not text:match("%S") and not (p.kind == "source" and parts[i + 1] and parts[i + 1].kind == "gloss") then
      -- an empty paragraph in the example makes no line (a line of its own with only \\ is "There's no line here to end")
    elseif p.kind == "source" and parts[i + 1] and parts[i + 1].kind == "gloss" then
      lines[#lines + 1] = "\\gll " .. text .. "\\\\"
      lines[#lines + 1] = "     " .. part_text(parts[i + 1]) .. "\\\\"
      i = i + 1
    elseif p.kind == "source" then
      lines[#lines + 1] = text .. "\\\\"
    elseif p.kind == "gloss" then
      lines[#lines + 1] = "     " .. text .. "\\\\"
    elseif p.kind == "translation" then
      lines[#lines + 1] = "\\glt " .. text .. (last and "" or "\\\\")
    elseif text ~= "" then                     -- ls_Langinfo, or an unstyled paragraph in the example
      lines[#lines + 1] = "{" .. text .. "}" .. (last and "" or "\\\\")   -- the line "Language (Family; source)" as it is typed: \langinfo is deprecated and not written any more
    end
    i = i + 1
  end
  return lines
end

local ex_count = 0
local SUBLIST = {LowerAlpha = true, UpperAlpha = true, LowerRoman = true, UpperRoman = true}
local function build(number, parts, subs)
  ex_count = number
  pending_notes, note_total = {}, 0
  local out = {"\\ea\\label{ex:" .. KEY .. ":" .. number .. "}"}
  local more = #subs > 0
  for _, l in ipairs(render_parts(parts, more)) do out[#out + 1] = l end
  for k, sub in ipairs(subs) do
    local lines = render_parts(sub, false)
    lines[1] = (k == 1 and "\\ea " or "\\ex ") .. (lines[1] or "")
    for _, l in ipairs(lines) do out[#out + 1] = l end
  end
  if more then out[#out + 1] = "\\z" end
  out[#out + 1] = "\\z"
  for _, note in ipairs(pending_notes) do
    local back = note_total - note.index        -- notes that come after this one in the example (a \footnote in the translation): the counter has passed them
    local option = back > 0 and ("[\\numexpr\\value{footnote}-" .. back .. "\\relax]") or ""
    out[#out + 1] = "\\footnotetext" .. option .. "{" .. note.text .. "}"
  end
  return pandoc.RawBlock("latex", table.concat(out, "\n"))
end

local function all_empty(l)
  for _, item in ipairs(l.content) do if not blank(item) then return false end end
  return #l.content > 0
end

function build_examples(doc)               -- filter pass 3: examples from numbered lists and runs of example paragraphs (top level of the document)
  local blocks, out, i = doc.blocks, {}, 1
  local function following(parts, stop_at_langinfo)   -- the example paragraphs that follow at the top level
    while ex_kind(blocks[i + 1]) do
      if stop_at_langinfo and #parts > 0 and ex_kind(blocks[i + 1]) == "langinfo" then break end
      parts[#parts + 1] = {kind = ex_kind(blocks[i + 1]), block = blocks[i + 1]}
      i = i + 1
    end
  end
  local function is_example_list(j)
    local b = blocks[j]
    return b and b.t == "OrderedList" and (has_example(b) or (all_empty(b) and ex_kind(blocks[j + 1]) ~= nil))
  end
  while i <= #blocks do
    local b = blocks[i]
    if is_example_list(i) then
      local number = b.start or ex_count + 1
      for k, item in ipairs(b.content) do
        local parts, subs = {}, {}
        analyze(item, parts, subs, 0)
        if k == #b.content and #subs == 0 then
          following(parts, false)
          -- Word may give the sub-examples (a., b.) as lists of their own that follow the numbered item
          while not SUBLIST[b.style] and is_example_list(i + 1) and SUBLIST[blocks[i + 1].style] do
            i = i + 1
            local sb = blocks[i]
            for k2, item2 in ipairs(sb.content) do
              local sub = {}
              analyze(item2, sub, nil, 1)
              if k2 == #sb.content then following(sub, false) end
              subs[#subs + 1] = sub
            end
          end
        end
        out[#out + 1] = build(number + k - 1, parts, subs)
      end
    elseif ex_kind(b) then
      local parts = {{kind = ex_kind(b), block = b}}
      following(parts, true)
      out[#out + 1] = build(ex_count + 1, parts, {})
    else
      out[#out + 1] = b
    end
    i = i + 1
  end
  doc.blocks = out
  return doc
end

-- the top level: captions into floats, tables, pictures ----------------------------------------------------------------------------------
function top_level(doc)
  local blocks = doc.blocks
  local used, counter = {table = {}, figure = {}}, {table = 0, figure = 0}   -- the numbers of the captions of the document; a float without a caption gets the next free one
  for _, blk in ipairs(blocks) do
    if blk.t == "Div" and action_of(blk) == "caption" then
      local k, number = keyword_caption(pandoc.utils.stringify(blk.content))
      if k and number then used[k][number] = true end
    end
  end
  local function captionless(kind)
    repeat counter[kind] = counter[kind] + 1 until not used[kind][tostring(counter[kind])]
    return tostring(counter[kind]), PLACEHOLDER
  end
  local out, i, pending, just_set = {}, 1, nil, false
  while i <= #blocks do
    local b = blocks[i]
    local nxt = blocks[i + 1]
    if b.t == "Table" then
      local number, text = caption_of(pending, "table")
      if text then pending = nil else number, text = caption_of(nxt, "table"); if text then i = i + 1 end end
      if not text and b.caption.long and #b.caption.long > 0 then number, text = caption_from(pandoc.utils.blocks_to_inlines(b.caption.long), "table") end   -- a caption that the reader found: the same label cut and escaping as any caption
      if text then      -- a table without a caption is no float: a bare tabularx, as the old route and the editors have it (32% of the tables of the edited chapters)
        out[#out + 1] = pandoc.RawBlock("latex", float("table", "tab", table_body(b), number, text))
      else
        out[#out + 1] = pandoc.RawBlock("latex", table_body(b))
      end
    elseif images_of(b) then
      local images = images_of(b)
      local includes = {}
      for _, img in ipairs(images) do
        local p = pictures[img.src]
        local width = #images == 1 and "\\textwidth" or string.format("%.2f\\textwidth", 0.95 / #images)
        if p.chart then
          includes[#includes + 1] = p.chart
        elseif INCLUDABLE[p.ext] then
          includes[#includes + 1] = "\\includegraphics[width=" .. width .. "]{" .. p.name .. "}  % " .. img.src
        else
          includes[#includes + 1] = "%% drawing missing: " .. img.src
        end
      end
      local number, text = caption_of(pending, "figure")
      if text then pending = nil else number, text = caption_of(nxt, "figure"); if text then i = i + 1 end end
      if not text then number, text = captionless("figure") end
      out[#out + 1] = pandoc.RawBlock("latex", float("figure", "fig", table.concat(includes, "\n"), number, text))
    elseif b.t == "Div" and action_of(b) == "caption" and nxt and (nxt.t == "Table" or images_of(nxt)) and not (pending or (blocks[i - 1] and (blocks[i - 1].t == "Table" or images_of(blocks[i - 1])))) then
      pending, just_set = b, true                         -- the caption of the table or picture that follows (a caption below the previous one is that one's)
    elseif b.t == "Div" and action_of(b) == "caption" then
      out[#out + 1] = loose_caption(b)
    else
      out[#out + 1] = b
    end
    if pending and not just_set then                       -- a caption before a table or picture of another kind
      out[#out + 1] = loose_caption(pending)
      pending = nil
    end
    just_set = false
    i = i + 1
  end
  doc.blocks = out
  return doc
end

function BlockQuote(q)                                                  -- a blank line after \begin{quote}: the shared layer's patterns on "Table N:" paragraphs expect paragraphs between blank lines
  return pandoc.RawBlock("latex", "\\begin{quote}\n\n" .. latex(q.content) .. "\n\\end{quote}")
end

function Div(div)
  if div.attributes and div.attributes["custom-style"] then
    local r = styled(div)
    if r ~= nil and r ~= div then return r end
  end
end

function Header(h)
  return pandoc.RawBlock("latex", titled(h.level, {pandoc.Plain(h.content)}))
end

function Span(span)
  if span.attributes and span.attributes["custom-style"] then return span_style(span) end
end

return {
  {Pandoc = register},
  {Pandoc = words_per_cell},
  {Emph = Emph, Underline = Underline, Strikeout = Strikeout, SmallCaps = SmallCaps, Superscript = Superscript, Quoted = Quoted, Span = Span, Note = Note, Image = Image},
  {Pandoc = build_examples},
  {Div = Div, Header = Header, BlockQuote = BlockQuote, BulletList = BulletList, OrderedList = OrderedList},
  {Pandoc = top_level},
  {Table = function(t) return pandoc.RawBlock("latex", table_body(t)) end},   -- the tables that are not at the top level (what is left after the floats)
}
