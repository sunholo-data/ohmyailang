# python3 bench/edit_size.py REPO:SUFFIX ...
# How much must the model write per edit? Real past commits, both edit styles, no model.
import subprocess,json,difflib,statistics,os,sys
def git(r,*a): return subprocess.run(['git','-C',r,*a],capture_output=True,text=True,errors='replace').stdout
def measure(repo,pat,n):
    T,L,both=[],[],[]
    for c in git(repo,'log','--no-merges',f'-{n}','--format=%h','--diff-filter=M','--','*'+pat).split():
        for f in git(repo,'show','--format=','--name-only','--diff-filter=M',c,'--','*'+pat).split('\n'):
            if not f: continue
            a,b=git(repo,'show',f'{c}^:{f}'),git(repo,'show',f'{c}:{f}')
            if not a or not b or len(a)>300000: continue
            x,y=a.split('\n'),b.split('\n')
            ops=[o for o in difflib.SequenceMatcher(None,x,y,autojunk=False).get_opcodes() if o[0]!='equal'] if len(x)<4000 else []
            if len(ops)>25: continue
            for _,i,j,k,l in ops:
                lo,hi=i,j
                while True:   # grow by whole lines until unique, as the tool requires
                    old='\n'.join(x[lo:hi])
                    if hi>lo and old and a.count(old)==1: break
                    if lo==0 and hi==len(x): break
                    if lo>0: lo-=1
                    if hi<len(x) and not (a.count('\n'.join(x[lo:hi]))==1): hi+=1
                new='\n'.join(x[lo:i]+y[k:l]+x[j:hi])
                T.append(len(json.dumps({'path':f,'old':old,'new':new})))
                L.append(len(json.dumps({'path':f,'tag':'ab12','changes':[{'first':i+1,'last':j,'text':'\n'.join(y[k:l])}]})))
    p=lambda v,q:sorted(v)[int(q*(len(v)-1))]
    if T: print(f'{os.path.basename(repo)} {pat}: {len(T)} edits | text median {p(T,.5)} p90 {p(T,.9)} total {sum(T)} | lines median {p(L,.5)} p90 {p(L,.9)} total {sum(L)} | lines/text total {sum(L)/sum(T):.2f} | lines smaller in {sum(l<t for l,t in zip(L,T))/len(T):.0%}')
for arg in sys.argv[1:]:   # repo:suffix, for example ~/dev/ailang:.go
    repo,pat=arg.rsplit(':',1); measure(os.path.expanduser(repo),pat,60)
