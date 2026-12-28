"""Build docs/<name>.pdf and docs/<name>.docx from docs/<name>.md.

Usage:  python scripts/paper/build.py portfolio loadshed-paper ...
PDF: md2html.py, then Chrome (print.mjs). Word: the same HTML with figures as PNG, opened and saved by Word.
"""
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCS, HERE = ROOT / 'docs', ROOT / 'scripts' / 'paper'
CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
WORD = r'''
$ErrorActionPreference='Stop'; $w=New-Object -ComObject Word.Application; $w.Visible=$false; $w.DisplayAlerts=0
try { $d=$w.Documents.Open('%s',$false,$true); $d.PageSetup.PaperSize=7
$m=$w.CentimetersToPoints(2); $d.PageSetup.LeftMargin=$m; $d.PageSetup.RightMargin=$m; $d.PageSetup.TopMargin=$m; $d.PageSetup.BottomMargin=$m
$wide=$d.PageSetup.PageWidth-2*$m
foreach($s in @($d.InlineShapes | ? { $_.Type -in 3,4 })){ if($s.LinkFormat){ $s.LinkFormat.SavePictureWithDocument=$true; $s.LinkFormat.BreakLink() }; $r=$s.Height/$s.Width; $s.Width=$wide; $s.Height=$wide*$r }
foreach($t in @($d.Tables)){ $t.PreferredWidthType=2; $t.PreferredWidth=100; $t.Rows.AllowBreakAcrossPages=0; $t.Rows.Item(1).HeadingFormat=-1 }
$d.Sections.Item(1).Footers.Item(1).PageNumbers.Add(1) | Out-Null
$d.ActiveWindow.View.Type=3; $d.SaveAs2('%s',16); $d.Close($false) } finally { foreach($x in @($w.Documents)){ $x.Close($false) }; $w.Quit() }
'''


def png(svg):
    out = DOCS / f'_{svg.stem}.png'
    w, h = (int(float(v)) for v in re.search(r"width='([\d.]+)' height='([\d.]+)'", svg.read_text(encoding='utf8')).groups())
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=2.5', f'--user-data-dir={DOCS / "_chrome"}', f'--window-size={w},{h}', f'--screenshot={out}', svg.as_uri()], check=True, capture_output=True)
    return out.name


for name in sys.argv[1:]:
    page = DOCS / f'_{name}.html'
    subprocess.run([sys.executable, HERE / 'md2html.py', DOCS / f'{name}.md', page], check=True, capture_output=True)
    subprocess.run(['node', HERE / 'print.mjs', page, DOCS / f'{name}.pdf'], check=True, capture_output=True)
    html = page.read_text(encoding='utf8')
    html = re.sub(r'src="(figures/[^"]+\.svg)"', lambda m: f'src="{png(DOCS / m[1])}"', html)
    page.write_text(html, encoding='utf8')
    subprocess.run(['powershell', '-NoProfile', '-Command', WORD % (page, DOCS / f'{name}.docx')], check=True)
    print(name, *(f"{(DOCS / f'{name}.{e}').stat().st_size // 1024} kB {e}" for e in ('pdf', 'docx')))
for f in DOCS.glob('_*'):       # everything this script made for itself starts with an underscore
    shutil.rmtree(f, ignore_errors=True) if f.is_dir() else f.unlink()
