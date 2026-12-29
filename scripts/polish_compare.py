#!/usr/bin/env python3
"""neon_polish.py 결과에서 고친 문장만 모아 앞뒤 대조 화면(HTML 한 장)을 만든다.
python3 polish_compare.py <뒤 폴더> <나올 파일.html> [--names 이름.json] [--title 제목]
  이름.json: {글 이름: 화면에 보일 이름}. 실명이 든 화면은 그 컴퓨터에만 두고 올리지 않는다."""
import argparse,difflib,glob,html,json,os,re,unicodedata as u
def diff(a,b):
    A,B=a.split(' '),b.split(' '); L,R=[],[]
    for op,i,j,k,l in difflib.SequenceMatcher(None,A,B,autojunk=False).get_opcodes():
        x,y=html.escape(' '.join(A[i:j])),html.escape(' '.join(B[k:l]))
        if op=='equal': L.append(x); R.append(y)
        else:
            if x: L.append(f'<del>{x}</del>')
            if y: R.append(f'<ins>{y}</ins>')
    return ' '.join(L),' '.join(R)
cut=lambda t:re.split(r'(?<=\.) (?=\S)',t.strip())
def pairs(a,b):
    """문장 수가 같으면 하나씩, 다르면 달라진 덩어리끼리 짝을 짓는다."""
    A,B=cut(a),cut(b)
    if len(A)==len(B): return [(x,y) for x,y in zip(A,B) if x!=y]
    return [(' '.join(A[i:j]),' '.join(B[k:l])) for op,i,j,k,l in difflib.SequenceMatcher(None,A,B,autojunk=False).get_opcodes() if op!='equal']
CSS='''body{margin:0;font:16px/1.75 "Apple SD Gothic Neo","Malgun Gothic",sans-serif;color:#1c2126;background:#fff;word-break:keep-all;overflow-wrap:anywhere}
nav{position:sticky;top:0;background:#fff;border-bottom:1px solid #d7dce1;padding:10px 24px;display:flex;flex-wrap:wrap;gap:4px 14px;z-index:1}nav a{color:#24507a;text-decoration:none;font-size:15px;padding:6px 0}
main{max-width:1240px;margin:0 auto;padding:16px 24px 80px}h1{font-size:26px;margin:16px 0 4px}article{scroll-margin-top:110px;padding:28px 0;border-top:1px solid #d7dce1}h2{font-size:22px;margin:0 0 8px}h2 small{font-size:15px;font-weight:400;color:#5b6670;margin-left:8px}
.p{display:grid;grid-template-columns:1fr 1fr;gap:32px;padding:10px 0}.p p{margin:0}del{background:#fbe4e1;text-decoration:none}ins{background:#dff1e3;text-decoration:none}details{margin-top:10px}summary{cursor:pointer;color:#24507a;padding:6px 0}
@media(max-width:800px){nav{position:static}article{scroll-margin-top:0}.p{grid-template-columns:1fr;gap:12px}main,nav{padding-left:16px;padding-right:16px}}'''
def main():
    P=argparse.ArgumentParser(); P.add_argument('src'); P.add_argument('out'); P.add_argument('--names'); P.add_argument('--title',default='윤문 앞뒤 대조'); A=P.parse_args()
    J={u.normalize('NFC',os.path.basename(p))[:-5]:json.load(open(p)) for p in sorted(glob.glob(A.src+'/*.json'))}; N=json.load(open(A.names)) if A.names else {}
    body=nav=''; n=0
    for k,j in J.items():
        q=pairs(j['앞'],j['글']); n+=len(q); name=html.escape(N.get(k,k)); nav+=f'<a href="#k{k}">{name}</a>'
        rows=''.join('<div class="p"><p>{}</p><p>{}</p></div>'.format(*diff(x,y)) for x,y in q) or '<p>고친 문장이 없습니다.</p>'
        body+=f'<article id="k{k}"><h2>{name}<small>{j["바이트"]:,}바이트</small></h2>{rows}<details><summary>고친 글 전문 보기</summary><p>{html.escape(j["글"])}</p></details></article>'
    t=html.escape(A.title)
    open(A.out,'w').write(f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{t}</title><style>{CSS}</style><nav>{nav}</nav><main><h1>{t}</h1><p>고친 문장만 모았습니다. 붉은 바탕이 고치기 전의 말, 초록 바탕이 고친 말입니다.</p>{body}</main></html>')
    print(len(J),'편, 고친 문장',n,'→',A.out)
if __name__=='__main__': main()
