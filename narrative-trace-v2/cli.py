"""Headless demo/import path for CI and reproducibility."""
import argparse,json
from pathlib import Path
from ntrace.io import load_posts,report,export_zip
from ntrace.model import select, PLATFORMS
from ntrace.analysis import analyze

def main():
    p=argparse.ArgumentParser(); p.add_argument('--input',default='data/synthetic_demo.json'); p.add_argument('--topic',default='Acme Bank'); p.add_argument('--start',default='2026-11-01'); p.add_argument('--end',default='2026-11-07'); p.add_argument('--platforms',nargs='+',choices=PLATFORMS,default=list(PLATFORMS)); p.add_argument('--output',default='exports/demo_report.zip'); p.add_argument('--authorized-import',action='store_true'); a=p.parse_args()
    if Path(a.input).resolve()!=Path('data/synthetic_demo.json').resolve() and not a.authorized_import: p.error('Confirm permission with --authorized-import.')
    posts=select(load_posts(Path(a.input).read_text()),a.topic,a.start,a.end,a.platforms); res=analyze(posts); meta={'mode':'synthetic' if Path(a.input).resolve()==Path('data/synthetic_demo.json').resolve() else 'authorized import','topic':a.topic,'start':a.start,'end':a.end,'platforms':a.platforms}; out=Path(a.output); out.parent.mkdir(parents=True,exist_ok=True); out.write_bytes(export_zip(report(posts,res,meta))); print(f'{len(posts)} posts, {len(res["narratives"])} narratives, {len(res["groups"])} groups → {out}')
if __name__=='__main__': main()
