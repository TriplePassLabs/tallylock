# Text from a file, as a reader sees it (0.3)

`invisible.json` holds the characters that are never shown as they are, because a reader sees nothing, or sees text in another order. `escape` lists them as ranges of code points in hex, both ends included. Everything else is shown unchanged.

The list is the text rule of `docs/PROTOCOL.md` (controls, format characters, spaces other than U+0020, surrogates), every `Default_Ignorable_Code_Point` of Unicode, and the blank Braille pattern U+2800. It is fixed and does not depend on a Unicode version. It says how text is shown. It does not change which text a file may hold.

Each character is shown as `\u{` + its code point in upper case hex, at least 4 digits + `}`. `examples` has pairs. A place that needs other escapes too, such as Markdown, applies them after this one, and may write the escape in its own form, but the set of characters is this one.
