"""Compile the checked-in v7 TeX with Python's standard library and XeLaTeX.

The generated files go into build/ by default. The published PDFs beside the
sources are not overwritten. No research data or API credentials are needed.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess


def main() -> None:
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xelatex', default='xelatex', help='XeLaTeX executable or full path')
    parser.add_argument('--lang', choices=['EN', 'ZH', 'both'], default='both')
    parser.add_argument('--out-dir', type=Path, default=Path('build'))
    args = parser.parse_args()
    executable = shutil.which(args.xelatex)
    if executable is None:
        parser.error('XeLaTeX was not found. Install TeX Live and use --xelatex if it is not on PATH.')
    output = args.out_dir if args.out_dir.is_absolute() else root / args.out_dir
    output.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    # Search this package first, then the TeX distribution's default trees.
    env['TEXINPUTS'] = str(root) + os.pathsep
    languages = ['EN', 'ZH'] if args.lang == 'both' else [args.lang]
    for language in languages:
        source = root / f'Poster_{language}_v7.tex'
        command = [executable, '-interaction=nonstopmode', '-halt-on-error',
                   '-file-line-error', '-no-shell-escape', '-recorder',
                   '-output-directory=' + str(output), str(source)]
        for pass_number in (1, 2):
            result = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=180)
            log = output / f'{source.stem}-pass{pass_number}.txt'
            log.write_bytes(result.stdout + result.stderr)
            print(f'{source.name}, pass {pass_number}: exit {result.returncode}', flush=True)
            if result.returncode:
                print((result.stdout + result.stderr).decode('utf-8', errors='replace')[-5000:])
                raise SystemExit(result.returncode)
        print(output / f'{source.stem}.pdf', flush=True)


if __name__ == '__main__':
    main()
