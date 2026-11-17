-- Prototype of the LangSci writer filter for pandoc (reader: docx+styles). Experiment of 2026-11-17, see notes/pandoc_strategy.md.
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
  return (pandoc.write(pandoc.Pandoc(blocks), "latex", {wrap_text = "none"}):gsub("%s+$", ""))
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
function Underline(el) return wrap("\\uline{", el.content) end         -- ulem [normalem]; inside gb4e examples langsci-optional.sty has \ulp/\ule (per word)
function SmallCaps(el) return wrap("\\textsc{", el.content) end
function Superscript(el)                                                -- a footnote anchor is not superscript text
  if #el.content == 1 and el.content[1].t == "Note" then return el.content end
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
      local s = latex({b}):gsub("\n+", " ")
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

local function table_body(tbl)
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
local WORDS = {
  table = {"Table", "Tabelle", "Tabla", "Tableau", "Tabela", "Tabella", "Tabel", "Tab."},
  figure = {"Figure", "Figura", "Figuur", "Figur", "Abbildung", "Abb.", "Fig."},
}
local function keyword_caption(text)       -- kind, number, text without "Table N."
  for kind, words in pairs(WORDS) do
    for _, word in ipairs(words) do
      if text:sub(1, #word) == word then
        local number, rest = text:sub(#word + 1):match("^%s*(%d+)%s*[%.:]?%s*(.*)$")
        if number then return kind, number, rest end
      end
    end
  end
end

local function caption_of(b, kind)         -- the caption (number, text) of a block, if it is one of that kind
  if not b then return nil end
  if b.t == "Div" and action_of(b) == "caption" then
    local text = pandoc.utils.stringify(b.content)
    local k, number, rest = keyword_caption(text)
    if k == nil or k == kind then return number or "", rest or text end
    return nil
  end
  if b.t == "Para" or b.t == "Plain" then
    local k, number, rest = keyword_caption(pandoc.utils.stringify(b.content))
    if k == kind then return number, rest end
  end
end

local function float(env, prefix, body, number, text)
  local lines = {"\\begin{" .. env .. "}"}
  if env == "figure" then lines[#lines + 1] = body end
  if text then
    lines[#lines + 1] = "\\caption{" .. text .. "}"
    lines[#lines + 1] = "\\label{" .. prefix .. ":" .. KEY .. ":" .. (number or "") .. "}"
  end
  if env == "table" then lines[#lines + 1] = body end
  lines[#lines + 1] = "\\end{" .. env .. "}"
  return table.concat(lines, "\n")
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

local function styled(div)
  local action, level = action_of(div)
  if not action then return nil end
  local text = latex(div.content)
  if action == "drop" or action == "table-cell" or action == "table-head" or action == "reference" or action == "footnote" or action == "unknown" then return div.content end
  if action == "omit" or action == "comment" then return {} end
  if action == "section" or action == "unnumbered-section" then return pandoc.RawBlock("latex", section(level > 0 and level or 1, text)) end
  if action == "title" then return pandoc.RawBlock("latex", "%% title: " .. text) end
  if action == "author" or action == "affiliation" or action == "subtitle" then return pandoc.RawBlock("latex", "%% " .. action .. ": " .. text) end
  if action == "abstract" then return pandoc.RawBlock("latex", "\\begin{abstract}\n" .. text .. "\n\\end{abstract}") end
  if action == "quote" then return pandoc.RawBlock("latex", "\\begin{quote}\n" .. text .. "\n\\end{quote}") end
  if action == "verbatim" then return pandoc.RawBlock("latex", "\\begin{verbatim}\n" .. pandoc.utils.stringify(div.content) .. "\n\\end{verbatim}") end
  if action == "example-langinfo" then return pandoc.RawBlock("latex", "\\ea\\label{ex:" .. KEY .. ":}\n\\langinfo{}{}{" .. text .. "}\\\\") end
  if action == "example-source" then return pandoc.RawBlock("latex", "\\gll " .. text .. "\\\\") end
  if action == "example-gloss" then return pandoc.RawBlock("latex", "     " .. text .. "\\\\") end
  if action == "example-translation" or action == "example-subtranslation" then return pandoc.RawBlock("latex", "\\glt " .. text .. "\n\\z") end
  if action == "caption" then return div end   -- paired with its table or figure in Blocks, below
  return div.content
end

-- the Blocks pass: captions into floats, tables, images ---------------------------------------------------------------------------------
local figure_count = 0
local function images_of(b)                -- a paragraph that holds only images (and spaces): all of them
  if b.t ~= "Para" and b.t ~= "Plain" then return nil end
  local images = {}
  for _, x in ipairs(b.content) do
    if x.t == "Image" then images[#images + 1] = x elseif x.t ~= "Space" and x.t ~= "SoftBreak" then return nil end
  end
  if #images > 0 then return images end
end

function Blocks(blocks)
  local out, i = {}, 1
  while i <= #blocks do
    local b = blocks[i]
    local nxt = blocks[i + 1]
    if b.t == "Table" then
      local number, text = caption_of(out[#out], "table")
      if text then out[#out] = nil else number, text = caption_of(nxt, "table"); if text then i = i + 1 end end
      if not text and b.caption.long and #b.caption.long > 0 then number, text = "", pandoc.utils.stringify(b.caption.long) end
      out[#out + 1] = pandoc.RawBlock("latex", float("table", "tab", table_body(b), number, text))
    elseif images_of(b) then
      local images = images_of(b)
      local includes = {}
      for _, img in ipairs(images) do
        figure_count = figure_count + 1
        local ext = (img.src:match("%.([%w]+)$") or "png"):lower()
        local name = string.format("figures/%s-%d.%s", KEY, figure_count, ext)
        local width = #images == 1 and "\\textwidth" or string.format("%.2f\\textwidth", 0.95 / #images)
        includes[#includes + 1] = "\\includegraphics[width=" .. width .. "]{" .. name .. "}  % " .. img.src
      end
      local number, text = caption_of(nxt, "figure")
      if text then i = i + 1 else number, text = caption_of(out[#out], "figure"); if text then out[#out] = nil end end
      out[#out + 1] = pandoc.RawBlock("latex", float("figure", "fig", table.concat(includes, "\n"), number, text))
    elseif b.t == "Div" and action_of(b) == "caption" then
      out[#out + 1] = pandoc.RawBlock("latex", "%% NOTE: caption without a table or figure: " .. pandoc.utils.stringify(b.content))
    else
      out[#out + 1] = b
    end
    i = i + 1
  end
  return out
end

function Div(div)
  if div.attributes and div.attributes["custom-style"] then
    local r = styled(div)
    if r ~= nil and r ~= div then return r end
  end
end

function Header(h)
  return pandoc.RawBlock("latex", section(h.level, latex({pandoc.Plain(h.content)})))
end

function Span(span)
  if span.attributes and span.attributes["custom-style"] then return span_style(span) end
end

return {
  {Emph = Emph, Underline = Underline, SmallCaps = SmallCaps, Superscript = Superscript, Quoted = Quoted, Span = Span},
  {Div = Div, Header = Header, BulletList = BulletList, OrderedList = OrderedList},
  {Blocks = Blocks},
}
