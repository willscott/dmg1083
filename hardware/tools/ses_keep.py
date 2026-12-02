"""Keep only the given nets' routes in a Freerouting .ses (pre-pass filter). usage: ses_keep.py in out NET,NET"""
import sys

src, dst, keep = sys.argv[1], sys.argv[2], {"/" + n for n in sys.argv[3].split(",")} | set(sys.argv[3].split(","))
s = open(src).read()
out, i = [], 0
while True:
    j = s.find('(net ', i)
    if j < 0:
        out.append(s[i:])
        break
    rest = s[j + 5:]
    name = rest[1:rest.index('"', 1)] if rest.startswith('"') else rest.split()[0].rstrip(")")
    depth, k = 0, j
    while True:
        if s[k] == "(":
            depth += 1
        elif s[k] == ")":
            depth -= 1
            if depth == 0:
                break
        k += 1
    out.append(s[i:j])
    if name in keep:
        out.append(s[j:k + 1])
    i = k + 1
open(dst, "w").write("".join(out))
