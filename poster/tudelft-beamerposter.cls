\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{tudelft-beamerposter}[2026/10/12 v26.2 TU Delft poster class]

\DeclareKeys[tudelft-beamerposter] {
  fourier.if = @fourier,
}

% all other options are passed on to beamer
\DeclareUnknownKeyHandler[tudelft-beamerposter]
  {\PassOptionsToClass{\CurrentOption}{beamer}}

\PassOptionsToClass{\CurrentOption}{beamer}

\ProcessKeyOptions[tudelft-beamerposter]

\LoadClass{beamer}
\usepackage{ifluatex}

\usepackage[absolute,overlay]{textpos}
\setlength{\TPHorizModule}{\paperwidth}
\setlength{\TPVertModule}{\paperheight}
\usepackage{tikz}

\usepackage{mathtools}
\usepackage{siunitx}
%\usepackage{MnSymbol,wasysym}
\usepackage{qrcode}

\unless\ifluatex\RequirePackage[utf8]{inputenc}\fi

% BIB SETTINGS
\usepackage[
    backend=biber,
    giveninits=true,
    maxnames=30,
    maxcitenames=2,
    uniquename=init,
    url=false,
]{biblatex}
\setlength\bibitemsep{0.3ex} % space between entries in the reference list
\renewcommand{\bibfont}{\normalfont\scriptsize}

\RequirePackage{tudelft-fonts}
\if@fourier
  \newcommand{\titlefont}{\scshape}
\else
  \newcommand{\titlefont}{\robotoslab}
\fi
\usepackage{tudelft-colors}
\usepackage{tudelft-poster}
\usepackage{tudelft-logo}
\usepackage{hyperref}
% \usepackage{cleveref}

\usepackage{ragged2e}
\setbeamercolor{caption}{fg=black}
\setbeamertemplate{caption}[numbered]
\setlength{\parskip}{0.5\baselineskip}
\justifying

\edef\namebold{\bfdefault}
\edef\namesansserif{\sfdefault}
\edef\nameit{\itdefault}

\usepackage{multicol}
\colorlet{primary}{tud Blue}

\if@fourier
  \usefonttheme{serif}
  \let\robotoslab\bfseries
\fi

% \setbeamerfont{structure}{series=\robotoslab}
\setbeamercolor{structure}{fg=primary}
\setbeamertemplate{navigation symbols}{}

\newcommand{\grid}{%
  \begin{abstikz}[font=\small, opacity=0.5]
    \foreach \x in {0.005,0.01,...,1} {
      \draw[gray, very thin] (\x, 0) -- ++(0, 1);}
    \foreach \y in {0.01,0.02,...,1} {
      \draw[gray, very thin] (0, \y) -- ++(1, 0);}
    \foreach \x in {0.00001,0.05002,...,1} {
      \draw[thick] (\x, 0) -- ++(0, 1);
      \node[anchor=south west, rotate=90] at (\x\paperwidth-0.5ex, \paperheight-3.5ex) {\x};}
    \foreach \y in {0.00001,0.05002,...,1} {
      \draw[thick] (0, \y) -- ++(1, 0);
      \node[anchor=south west] at (\paperwidth-3.5ex, \y\paperheight-0.5ex) {\y};
      \node[anchor=south west] at (\paperwidth-3.5ex, \y\paperheight-0.5ex) {\y};}
  \end{abstikz}%
}
