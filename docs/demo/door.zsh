# Lets the recorder answer HTTP requests, several at once and bit by bit: AILANG has no way to listen for them yet. It prints its port,
# and then a number for each request, whose first lines are in $1/NUMBER.head and the rest in $1/NUMBER.body. What is
# written to the pipe $1/NUMBER.reply is the answer, as it comes.
zmodload zsh/net/tcp
port=$((20000 + RANDOM))
until ztcp -l $port 2>/dev/null; do port=$((20000 + RANDOM)); done
listen=$REPLY n=0
print "port $port"
while ztcp -a $listen; do
  c=$REPLY n=$((n + 1))
  {
    size=0 head=
    while IFS= read -r -u $c line && line=${line%$'\r'} && [[ -n $line ]]; do
      head+=$line$'\n'
      [[ ${line:l} == content-length:* ]] && size=${line##*: }
    done
    if [[ -n $head ]]; then
      print -rn -- $head > $1/$n.head
      if ((size > 0)); then head -c $size <&$c; fi > $1/$n.body
      mkfifo $1/$n.reply
      print $n
      cat $1/$n.reply >&$c
    fi
  } &
  ztcp -c $c
done
