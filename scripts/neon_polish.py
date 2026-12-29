#!/usr/bin/env python3
"""여러 편의 글에서 AI 말투(D-15, D-16)와 관찰자 시점만 네온으로 고친다. 나머지 문장은 원문 그대로 둔다.

쓰는 법:
  python3 neon_polish.py <앞 폴더> <뒤 폴더> [글 이름 ...] --max 1500
    <앞 폴더>/<글 이름>.txt  고치기 전 글(한 편에 파일 하나, 한 문단)
    <뒤 폴더>/<글 이름>.json 결과(앞, 글, 바이트, 바뀐비율, 남은문제). 이미 통과한 글은 건너뛴다.
선택:
  --max 1500 | 행특=900,자율=1500   바이트 한도. 이름에 그 낱말이 들어간 글에 따로 적용
  --area 동아리활동                 글 종류
  --who "고등학교 동아리 지도교사"   글쓴이
  --names 이름.txt                  한 줄에 하나. 글에 이 말이 있으면 밖으로 보내지 않는다
  --no-names                        이름이 없는 것을 확인했을 때. --check가 아니면 --names나 이것 가운데 하나가 꼭 있어야 한다
  --fix 고칠것.json                 {글 이름: ["사실이 틀린 곳을 이렇게 고친다", ...]}
  --extra 표현.json                 {글 이름: ["읽으며 찾은 어색한 표현", ...]}
  --observe                         교사가 본 장면을 적은 문장이 없으면 한 문장만 그렇게 끝맺게 한다
  --check                           부르지 않고 앞 글의 금지어와 결과의 남은 문제만 보여 준다
도구는 결과를 원본 자리에 쓰지 않는다. 앞뒤를 polish_compare.py로 보고 나서 넣는다.
"""
import argparse,collections,concurrent.futures as cf,difflib,glob,json,os,re,shutil,subprocess,sys,tempfile,unicodedata as u
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from banned_metaphor import find_hits
by=lambda s:sum(3 if ord(c)>127 else 1 for c in s)
# 탐지기에 없지만 보고서와 생활기록부에서 함께 고치는 말
MORE={'들여다보다':'들여다','가려내다':r'가려내|가려낸|가려냄','느는, 늘고':r'(?<![가-힣])(?:느는|늘고)(?=\s)','재다':r'(?<![가-힣])(?:재어|잰|잼|재고|재는|재며|재도록|재기)(?=\s)'}
SOFT={'거르다':r'걸러|거르','좁히다':r'좁히|좁혀','풀어내다':r'풀어\s?(?:내|냄|낸)','아우르다':'아우르','배움':'배움','~라고 봄':r'다고 (?:보고|봄|본)'}
FEEL=r'깨달|깨닫|느낌|느끼|느꼈|알게 됨|생각하게 됨|실감|체감'
MARK=r'[·‘’“”]'
TOK=re.compile(r"\d[\d.,]*\d|\d|[A-Za-z][A-Za-z0-9-]*|'[^']+'"); toks=lambda t:collections.Counter(TOK.findall(t))
ratio=lambda a,b:1-difflib.SequenceMatcher(None,a,b,autojunk=False).ratio()
SEE=r'돋보|인상적|인상 깊|모습을 보임|우수함|뛰어남|탁월'
def banned(t): return [f'{h.family}: {h.context}' for h in find_hits(t) if not h.ambiguous]+[f'{k}: {t[max(0,m.start()-12):m.end()+10]}' for k,r in MORE.items() for m in re.finditer(r,t)]
def ask(pr,n=3):
    """네온은 가끔 답 없이 멈춘다. 150초에서 끊고 세 번까지 다시 부른다. 빈 폴더에서 불러 파일을 못 건드리게 한다."""
    err=''
    for _ in range(n):
        d=tempfile.mkdtemp(prefix='neon-')
        try: x=subprocess.run([shutil.which('agy') or os.path.expanduser('~/.gemini/bin/agy'),'--model','gemini-4-neon-high','--disable-slash-commands','--print-timeout','140s','-p',pr],cwd=d,capture_output=True,text=True,timeout=150)
        except subprocess.TimeoutExpired: continue
        finally: shutil.rmtree(d,ignore_errors=True)
        m=re.search(r'<글>(.*?)</글>',x.stdout,re.S)
        if m: return re.sub(r'\s*\n\s*',' ',m.group(1).strip())
        err=(x.stdout+x.stderr)[-200:]
        if re.search('quota|RESOURCE_EXHAUSTED',err,re.I): err='네온 한도: '+err[-120:]; break
    raise RuntimeError(err or '세 번 불러도 답이 없음')
def check(t,o,lo,hi,fix=(),extra=(),observe=False):
    p=[]; n=by(t); free=' '.join(fix)
    if n>hi: p.append(f'지금 {n}바이트라 {n-hi}바이트 넘친다. 꾸미는 말과 겹치는 말부터 한글 {(n-hi)//3+4}자쯤 줄이고 사실은 남긴다.')
    if n<lo: p.append(f'지금 {n}바이트라 {lo-n}바이트 모자란다. 원문에 있던 내용이 빠졌으면 되살린다.')
    lost,new=toks(o)-toks(t),toks(t)-toks(o)
    lost=[x for x in lost if x not in free]; new=[x for x in new if x not in free]
    if lost: p.append('원문에 있던 숫자, 영문, 작은따옴표 안의 말이 빠지거나 바뀌었다. 그대로 되살린다: '+' / '.join(sorted(lost)))
    if new: p.append('원문에 없던 숫자나 영문, 따옴표가 들어갔다. 뺀다: '+' / '.join(sorted(new)))
    b=banned(t)
    if b: p.append('아직 남은 말이다. 문맥에 맞는 평범한 말로 고친다: '+' / '.join(b))
    b=[x for x in extra if x in t]
    if b: p.append('아직 남은 표현이다. 뜻을 살려 평범한 말로 고친다: '+' / '.join(b))
    b=sorted(set(re.findall(FEEL,t)))
    if b: p.append('학생이 속으로 느낀 것을 적은 말이다. 교사가 본 행동이나 말로 고친다: '+', '.join(b))
    b=sorted(set(re.findall(MARK,t))-set(re.findall(MARK,o)))
    if b: p.append('쓰지 않는 기호다: '+' '.join(b))
    for w in ('가능성','경향','계획'):
        if t.count(w)<o.count(w) and w not in free: p.append(f'원문의 「{w}」이 빠져 단정이 되었다. 되살린다.')
    if len(re.findall(r'[.] ',o))!=len(re.findall(r'[.] ',t)) and not fix: p.append('문장 수가 달라졌다. 문장을 합치거나 나누지 않는다.')
    bad=[s[-12:] for s in re.split(r'(?<=[가-힣])\.\s+',t.strip().rstrip('.')) if not('가'<=s[-1]<='힣' and (ord(s[-1])-44032)%28 in(16,10))]
    if bad: p.append('문장 끝이 「~함, ~임」 꼴이 아니다: '+' / '.join(bad))
    k=len(re.findall(SEE,t))
    if observe and not re.search(SEE,o) and k!=1: p.append(f'교사가 본 장면을 적은 끝맺음(돋보임, 인상적임)이 {k}번이다. 꼭 한 문장만 그렇게 끝맺는다.')
    if ratio(o,t)>(0.45 if fix else 0.3): p.append('원문을 너무 많이 바꿨다. 고칠 이유가 없는 문장은 원문 그대로 되돌린다.')
    return p
RULE='''너는 {who}의 학교생활기록부 글을 마지막으로 손보는 편집자다. 아래 [원문]은 「{area}」 글 한 편이다. 아래에 적은 것만 고치고, 나머지 문장은 토씨까지 원문 그대로 둔다. 고칠 곳이 없으면 원문을 그대로 낸다.

[1. AI 말투를 교사가 쓰는 말로]
AI는 평범한 말을 괜히 쉬운 토박이말이나 비유로 바꿔 쓴다. 그런 말을 교사가 실제로 쓰는 말로 되돌린다.
- 재다, 재어, 잰, 재보니 → 측정하다, 측정한
- 견주다, 견줘 보니 → 비교하다
- 가르다, 가른다 → 결정하다, 구분하다
- 짚다, 짚어 내다, 되짚다 → 문맥에 따라 지적하다, 언급하다, 설명하다, 분석하다, 확인하다, 다시 살펴보다
- 따지다, 따져 보다 → 검토하다, 분석하다
- (~에) 비추어 → ~와 연결해, ~에 적용해, ~을 바탕으로
- 엮다 → 연결하다, 함께 다루다 / 들여다보다 → 살펴보다 / 가려내다 → 찾아내다, 구분하다
- 까닭 → 이유, 원인 / 물음 → 질문, 의문 / 느는, 늘고 → 증가하는, 증가하고
- 「~하는 힘」(능력이라는 뜻) → 능력, 태도, 역량 / 거르다 → 여과하다
- 추상적인 뜻의 「길, 자리, 문, 문턱, 기대다, 건네다, 씨름, 새다, 발 딛다」 → 실제 대상이나 동사
- 이 밖에도 멋을 부린 비유, 사람이 아닌 것을 사람처럼 쓴 문장, 조사를 뺀 어색한 명사 나열이 있으면 평범한 말로 고친다.
표의 말을 그대로 끼우지 말고, 그 문장에서 실제로 무엇을 했는지에 맞는 말을 고른다. 글자 그대로의 뜻(빛을 비춤, 가장자리, 서열의 길이, 물체를 미는 힘)은 둔다. 「파고들다」, 「흔들리다」는 교사가 쓰는 말이니 둔다.
{hit}
[2. 교사가 지켜본 시점으로]
- 학생이 속으로 느끼거나 깨달은 것을 적은 말(느낌, 깨달음, 알게 됨, 생각하게 됨, ~임을 알고)은 교사가 볼 수 있는 행동, 말, 결과물(관심을 보임, 설명함, 정리함, 제시함, ~임을 확인하고)로 고친다. 원문에 없는 행동을 만들지는 않는다.
- 「의문을 갖고」, 「주목하여」, 「파악함」, 「확인함」, 「정리함」, 「이를 통해」, 「특히」, 「나아가」, 「돋보임」, 「인상적임」은 교사가 늘 쓰는 말이니 그대로 둔다. 여러 번 나와도 고치지 않는다.
- 「교사가 보기에」 같은 말이나 원문에 없는 장면을 덧붙이지 않는다.{observe}
{fix}
[지킬 것]
- 활동, 순서, 숫자, 단위, 날짜, 물질과 장치 이름, 영문, 작은따옴표 안의 말은 원문 그대로 둔다. 사실을 더하거나 빼지 않는다. 「가능성」, 「경향」, 「계획」을 단정으로 바꾸지 않는다.
- 길이는 {lo}~{hi}바이트다(한글 한 자 3바이트, 영문, 숫자, 띄어쓰기, 문장부호 1바이트). 원문은 {n}바이트다.
- 문장 수와 차례를 바꾸지 않는다. 문장은 「~함.」, 「~임.」 꼴로 끝내고 한 문단으로 쓴다. 가운데점과 둥근 따옴표를 쓰지 않는다. 연결어미 뒤에 쉼표를 새로 넣지 않는다.
- 파일을 읽거나 만들지 말고 답만 한다.

[원문]
{o}

[출력] 설명 없이 <글>과 </글> 사이에 본문만 쓴다.'''
OBS='\n- 이 글에는 교사가 눈여겨본 장면을 적은 문장이 없다. 학생이 스스로 판단하거나 제안하거나 해결한 문장 가운데 하나를 골라, 내용은 그대로 두고 앞에 「특히」를 붙이고 끝만 「~한 점이 돋보임.」, 「~하는 모습이 인상적임.」 가운데 하나로 바꾼다. 한 문장만 그렇게 한다.'
def main():
    P=argparse.ArgumentParser(); P.add_argument('src'); P.add_argument('out'); P.add_argument('keys',nargs='*')
    for a,d in (('--max','1500'),('--area','특기사항'),('--who','고등학교 교사'),('--names',None),('--fix',None),('--extra',None)): P.add_argument(a,default=d)
    P.add_argument('--jobs',type=int,default=12); P.add_argument('--observe',action='store_true'); P.add_argument('--check',action='store_true'); P.add_argument('--no-names',action='store_true'); A=P.parse_args()
    if not A.check and not A.names and not A.no_names:
        print('이 글은 외부 AI로 나갑니다. 학생 이름 명단을 --names로 주거나, 이름이 없는 것을 확인했으면 --no-names를 붙이세요',file=sys.stderr); sys.exit(2)
    os.makedirs(A.out,exist_ok=True); rd=lambda p:json.load(open(p)) if p else {}
    FIX,EXTRA=rd(A.fix),rd(A.extra); NAMES=[x.strip() for x in open(A.names) if x.strip()] if A.names else []
    lim=lambda k:next((int(v) for w,v in (x.split('=') for x in A.max.split(',') if '=' in x) if w in k),int(re.findall(r'(?:^|,)(\d+)(?:,|$)',A.max)[0]) if re.search(r'(?:^|,)\d+(?:,|$)',A.max) else 1500)
    K=A.keys or sorted(u.normalize('NFC',os.path.basename(p))[:-4] for p in glob.glob(A.src+'/*.txt'))
    def load(k): return open(f'{A.src}/{k}.txt').read().strip()
    if A.check:
        for k in K:
            o=load(k); p=f'{A.out}/{k}.json'; print(k,by(o),'앞:',banned(o)+re.findall(FEEL,o)); 
            if os.path.exists(p): j=json.load(open(p)); print('   뒤:',by(j['글']),check(j['글'],o,by(o)-90,lim(k),FIX.get(k,[]),EXTRA.get(k,[]),A.observe))
        return
    def one(k,rounds=4):
        p=f'{A.out}/{k}.json'; o=load(k)
        if os.path.exists(p):
            j=json.load(open(p))
            if not j['남은문제'] and j['앞']==o: return
        if [n for n in NAMES if n in o]: print(k,'이름이나 학번이 있어 보내지 않음',flush=True); return
        fix,extra,hi=FIX.get(k,[]),EXTRA.get(k,[]),lim(k); lo=by(o)-(200 if fix else 60)
        f=banned(o)+[x for x in SOFT if re.search(SOFT[x],o)]+[f'「{x}」' for x in extra]
        obs=A.observe and not re.search(SEE,o)
        pr=RULE.format(who=A.who,area=A.area,hit='이 글에 들어 있는 그런 말: '+' / '.join(f)+'. 문맥을 보고 고친다.\n' if f else '',observe=OBS if obs else '',fix='\n[3. 이 글에서 함께 고칠 곳]\n- '+'\n- '.join(fix)+'\n' if fix else '',lo=lo,hi=hi,n=by(o),o=o)
        try:
            t=ask(pr); log=[by(t)]; q=check(t,o,lo,hi,fix,extra,obs)
            for _ in range(rounds):
                if not q: break
                t=ask(pr+'\n\n[앞서 고친 글]\n'+t+'\n\n[고칠 것] 나머지는 그대로 두고 아래만 고쳐 전문을 다시 쓴다.\n- '+'\n- '.join(q)); q=check(t,o,lo,hi,fix,extra,obs); log.append(by(t))
        except BaseException as e: print(k,'실패',repr(e)[:160],flush=True); return
        json.dump({'앞':o,'글':t,'바이트':by(t),'거친길이':log,'바뀐비율':round(ratio(o,t)*100),'남은문제':q},open(p,'w'),ensure_ascii=False,indent=1); print(k,by(o),'→',log,f'{round(ratio(o,t)*100)}%',q,flush=True)
    with cf.ThreadPoolExecutor(A.jobs) as ex: list(ex.map(one,K))
    D={k:json.load(open(f'{A.out}/{k}.json')) for k in K if os.path.exists(f'{A.out}/{k}.json')}
    print('끝',len(D),'/',len(K),'편, 바뀐 글',sum(j['앞']!=j['글'] for j in D.values()),', 남은 문제',[k for k in D if D[k]['남은문제']])
if __name__=='__main__': main()
