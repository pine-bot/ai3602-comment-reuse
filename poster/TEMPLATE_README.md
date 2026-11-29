# TU Delft beamer poster

This template can be used to make a poster following the [TU Delft corporate design](https://www.tudelft.nl/en/tu-delft-corporate-design) using the font family [Roboto Slab](https://fonts.google.com/specimen/Roboto+Slab) and [Arial](https://en.wikipedia.org/wiki/Arial) or alternatively using the LaTeX package '[Fourier](https://ctan.org/pkg/fourier)'.

## Fonts

The fonts can either be:

- Fourier; a more classic look:
  http://mirrors.ctan.org/fonts/fourier-GUT/doc/fourier-doc-en.pdf
- Arial combined with RobotoSlab
  This combination fits the TUD corporate style:
  https://www.tudelft.nl/huisstijl/

This can be set by either adding or removing the class option `fourier'.
Fourier has a more classic look, while the moderner look of Roboto fits the TU Delft style guide.

## Latexmk

`latexmk` is used by Overleaf to determine how the project is to be rendered.
Since we do not want to overrule the compiler set by the user, the line redefining
`pdflatex` is made a comment. An introduction to `latexmk`can be found here:
https://manpages.org/latexmk.

For further inspiration and more features:
- https://www.overleaf.com/learn/how-to/How_does_Overleaf_compile_my_project%3F

## Documentation and inspiration

- https://fonts.google.com/specimen/Roboto+Slab
- https://fonts.google.com/specimen/Roboto
- https://www.tudelft.nl/huisstijl/middelen/iconen

- https://www.overleaf.com/learn/latex/Posters
- https://www.overleaf.com/learn/latex/Beamer
- https://ctan.org/pkg/beamer
- https://latex-beamer.com/

- https://pgfplots.net/
- https://texample.net/tikz/examples/

See also the [README.md](https://gitlab.com/novanext/tudelft-dissertation/-/blob/master/README.md) of the [TU Delft dissertation](https://gitlab.com/novanext/tudelft-dissertation) by the same authors.

## Version management on Gitlab

The source files can be found on [Gitlab](https://gitlab.com/novanext/tudelft-poster).
It is designed to work with LuaLaTeX and PdfLaTeX (faster but less features and less fancy font support).
On the Gitlab site more information can be found on using LaTeX and this template outside of Overleaf.

This version was created from Git commit a34a539 on 2026-10-13.
