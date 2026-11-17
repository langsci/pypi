
# pylint: disable=anomalous-backslash-in-string,consider-using-f-string

yanks = (
            "\\begin{flushleft}",
            "\\end{flushleft}",
            "\\centering",
            "\\rmfamily",
            "\\raggedright",
            "\\par ",
            "\\tablehead{}",
            "\\textstylepagenumber",
            "\\textstyleCharChar",
            "\\textstyleInternetlink",
            "\\textstylefootnotereference",
            "\\textstyleFootnoteTextChar",
            "\\textstylepagenumber",
            "\\textstyleappleconvertedspace",
            "\\textstyleDefaultParagraphFont",
            "\\pagestyle{Standard}",
            "\\hline",
            "\\begin{center}",
            "\\end{center}",
            "\\begin{styleNormal}",
            "\\end{styleNormal}",
            "\\begin{styleStandard}",
            "\\end{styleStandard}",
            "\\begin{styleBodytextC}",
            "\\end{styleBodytextC}",
            "\\begin{styleBodyTextFirst}",
            "\\end{styleBodyTextFirst}",
            "\\begin{styleIllustration}",
            "\\end{styleIllustration}",
            "\\begin{styleTabelle}",
            "\\end{styleTabelle}",
            "\\begin{styleCaption}",
            "\\end{styleCaption}",
            "\\begin{styleAbbildung}",
            "\\end{styleAbbildung}",
            "\\begin{styleTextbody}",
            "\\end{styleTextbody}",
            "\\begin{styleLangSciBulletList}",
            "\\end{styleLangSciBulletList}",
            "\\begin{stylelsBulletList}",
            "\\end{stylelsBulletList}",
            "\\maketitle",
            "\\arraybslash",
            "\\textstyleAbsatzStandardschriftart{}",
            "\\textstyleAbsatzStandardschriftart",
            "[Warning: Image ignored] % Unhandled or unsupported graphics:",
            "%\\setcounter{listWWNumileveli}{0}\n",
            "%\\setcounter{listWWNumilevelii}{0}\n",
            "%\\setcounter{listWWNumiileveli}{0}\n",
            "%\\setcounter{listWWNumiilevelii}{0}\n",
            "%\\setcounter{listLangSciLanginfoiileveli}{0}\n",
            "%\\setcounter{listlsLanginfoiileveli}{0}\n",
            "\\setcounter{itemize}{0}",
            "\\setcounter{page}{1}",
            "\\mdseries ",
        )

explicitreplacements = (
            ("{\\textquoteleft}", "`"),
            ("{\\textgreater}", ">"),
            ("{\\textless}", "<"),
            ("{\\textquotedbl}", '"'),
            ("{\\textquotedblleft}", "``"),
            ("{\\textquoteright}", "'"),
            ("{\\textquotedblright}", "''"),
            ("{\\textquotesingle}", "'"),
            ("{\\textquotedouble}", '"'),
            ("\\par}", "}"),
            ("\\clearpage", "\n"),
            ("\\textstyleLangSciCategory", "\\textsc"),
            # (" }","} "),%causes problems with '\ '
            ("supertabular", "tabular"),
            ("\\mdseries", "\\bfseries"),
            (r"\~{}", "{\\textasciitilde}"),
            (
                """\\begin{listWWNumiileveli}
\\item
\\setcounter{listWWNumiilevelii}{0}
\\begin{listWWNumiilevelii}
\\item
\\begin{styleLangSciLanginfo}""",
                "\\begin{styleLangSciLanginfo}",
            ),  # MSi langsci
            (
                """\\begin{listWWNumiileveli}
\\item
\\setcounter{listWWNumiilevelii}{0}
\\begin{listWWNumiilevelii}
\\item
\\begin{stylelsLanginfo}""",
                "\\begin{stylelsLanginfo}",
            ),  # MSi ls
            (
                """\\begin{listWWNumiileveli}
\\item
\\begin{styleLangSciLanginfo}\n""",
                "\\ea\\label{ex:key:}\n%%1st subexample:\
 change \\ea\\label{...} to \\ea\\label{...}\\ea;\
 remove \\z  \n\
%%further subexamples: change \\ea to \\ex; remove \\z  \n%%\
last subexample: change \\z to \\z\\z \n\\langinfo{}{}{",
            ),  # MSii langsci
            (
                """\\begin{listWWNumiileveli}
\\item
\\begin{stylelsLanginfo}\n""",
                "\\ea\\label{ex:key:}\n\
%%\1st subexample: change \\ea\\label{...} to \\ea\\label{...}\\ea; remove \\z\n\
%%further subexamples: change \\ea to \\ex; remove \\z  \n\
%%last subexample: change \\z to \\z\\z \n\\langinfo{}{}{",
            ),  # MSii ls
            (
                """\\begin{listLangSciLanginfoiileveli}
\\item
\\begin{styleLangSciLanginfo}""",
                "\\begin{styleLangSciLanginfo}",
            ),  # OOi langsci
            (
                """\\begin{listlsLanginfoiileveli}
\\item
\\begin{stylelsLanginfo}""",
                "\\begin{stylelsLanginfo}",
            ),  # OOi ls
            (
                """\\begin{listLangSciLanginfoiilevelii}
\\item
\\begin{styleLangSciLanginfo}""",
                "\\begin{styleLangSciLanginfo}",
            ),  # OOii langsci
            (
                """\\begin{listlsLanginfoiilevelii}
\\item
\\begin{stylelsLanginfo}""",
                "\\begin{stylelsLanginfo}",
            ),  # OOii ls
            (
                """\\end{styleLangSciLanginfo}


\\end{listWWNumiilevelii}
\\end{listWWNumiileveli}""",
                "\\end{styleLangSciLanginfo}",
            ),  # langsci
            (
                """\\end{stylelsLanginfo}


\\end{listWWNumiilevelii}
\\end{listWWNumiileveli}""",
                "\\end{stylelsLanginfo}",
            ),  # ls
            (
                """\\end{styleLangSciLanginfo}

\\end{listWWNumiilevelii}
\\end{listWWNumiileveli}""",
                "\\end{styleLangSciLanginfo}",
            ),  # langsci
            (
                """\\end{stylelsLanginfo}

\\end{listWWNumiilevelii}
\\end{listWWNumiileveli}""",
                "\\end{stylelsLanginfo}",
            ),  # ls
            ("\\begin{styleLangSciLanginfo}\n", "\\ea\\label{ex:key:}\n\\langinfo{}{}{"),
            ("\\begin{stylelsLanginfo}\n", "\\ea\\label{ex:key:}\n\\langinfo{}{}{"),
            ("\\begin{listWWNumiilevelii}\n\\item \n\\ea\\label{ex:key:}\n", ""),
            ("\n\\end{styleLangSciLanginfo}\n", "}\\\\\n"),
            ("\\begin{styleLangSciExample}\n", "\n\\gll "),
            ("\\end{styleLangSciExample}\n", "\\\\"),
            ("\\begin{styleLangSciSourceline}\n", "\\gll "),
            ("\\end{styleLangSciSourceline}\n", "\\\\"),
            ("\n\\end{stylelsLanginfo}\n", "}\\\\\n"),
            ("\\begin{stylelsExample}\n", "\n\\gll "),
            ("\\end{stylelsExample}\n", "\\\\"),
            ("\\begin{stylelsSourceline}\n", "\\gll "),
            ("\\end{stylelsSourceline}\n", "\\\\"),
            ("\\end{listWWNumiileveli}\n\\gll", "\\gll"),
            ("\\begin{styleLangSciIMT}\n", "     "),
            ("\\end{styleLangSciIMT}\n", "\\\\"),
            ("\\begin{styleLangSciTranslation}\n", "\\glt "),
            ("\\end{styleLangSciTranslation}", "\\z"),
            ("\\begin{styleLangSciTranslationSubexample}\n", "\\glt "),
            ("\\end{styleLangSciTranslationSubexample}", r"\z"),
            ("\\begin{stylelsIMT}\n", "     "),
            ("\\end{stylelsIMT}\n", "\\\\"),
            ("\\begin{stylelsTranslation}\n", "\\glt "),
            ("\\end{stylelsTranslation}", r"\z"),
            ("\\begin{stylelsTranslationSubexample}\n", "\\glt "),
            ("\\end{stylelsTranslationSubexample}", r"\z"),
            (
                """\\setcounter{listWWNumiileveli}{0}
\\ea\\label{ex:key:}""",
                "",
            ),  # MS
            # ("""\\setcounter{listLangSciLanginfoiilevelii}{0}
            # \\ea\\label{ex:key:}""",""),#OO
            (
                """\\begin{listLangSciLanginfoiileveli}
\\item""",
                "\\ea\\label{ex:key:}",
            ),
            (
                """\\setcounter{listLangSciLanginfoiilevelii}{0}
\\ea\\label{ex:key:}""",
                "",
            ),
            ("\n\\end{listLangSciLanginfoiileveli}", ""),
            ("\n\\end{listLangSciLanginfoiilevelii}", ""),
            (
                """\\begin{listlsLanginfoiileveli}
\\item""",
                "\\ea\\label{ex:key:}",
            ),
            (
                """\\setcounter{listlsLanginfoiilevelii}{0}
\\ea\\label{ex:key:}""",
                "",
            ),
            ("\n\\end{listlsLanginfoiileveli}", ""),
            ("\n\\end{listlsLanginfoiilevelii}", ""),
            ("\n\\glt ~", ""),
            # end examples
            ("{styleQuote}", "{quote}"),
            ("{styleAbstract}", "{abstract}"),
            ("textstylelsCategory", "textsc"),
            ("textstylelsCategory", "textsc"),
            ("{styleConversationTranscript}", "{lstlisting}"),
            (r"\ ", " "),
            # (" }","} "),
            # ("\\setcounter","%\\setcounter"),
            ("\n\n\\item", "\\item"),
            ("\n\n\\end", "\\end"),
            ("[Warning: Draw object ignored]", "%%[Warning: Draw object ignored]\n"),
            (r"\=\i", r"{\=\i}"),
        )




authorchars_firstletter = "[A-ZÅÁÉÍÓÚÄËÏÖÜÀÈÌÒÙÂÊÎÔÛŐŰĆĆÇČÐĐŘŚŠŞŌǪØŽ]"
authorchars_furtherletters = (
    "[-a-záéíóúaèìòùâeîôûäëïöüőűðĺłŁøæœåćĆçÇčČĐđǧñńŘřŚśŠšŞşŽžA-Z]+"
)
authorchars = authorchars_firstletter + authorchars_furtherletters
yearchars = "[12][0-9]{3}[a-z]?"


bogus_styles = """styleStandard
styleDefault
styleBlockText
styleTextbody
styleTextbodyindent
styleParagrapheArticle
styleNormalWeb
styleNormali
styleNone
styleNessuno
styleHTMLPreformatted
styleFootnoteSymbol
styleDefault
styleBodyTexti
styleBodyTextii
styleBodyTextiii
styleBodyTextIndent
styleBodyTextIndentii
styleBodyTextIndentiii
""".split()
