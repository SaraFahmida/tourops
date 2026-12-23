"""Read-only booking CSV audit. No network, no customer names, no automatic edits."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

FIELDS=("booking_id","guide_id","start_at","end_at","guests","capacity","status")
STATUS={"confirmed","pending","cancelled"}
ACTIVE={"confirmed","pending"}
MAX_ROWS=50000


def timestamp(value):
    # Require timezone offsets; naive times are ambiguous across offices.
    dt=datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timezone offset required")
    if "T" not in value and " " not in value:
        raise ValueError("time required")
    return dt.astimezone(timezone.utc)


def positive(value):
    if not value.isascii() or not value.isdecimal():
        raise ValueError("positive whole number required")
    n=int(value)
    if n <= 0:
        raise ValueError("positive whole number required")
    return n


def audit(path, buffer_minutes=0):
    if type(buffer_minutes) is not int or not 0<=buffer_minutes<=1440:
        raise ValueError("buffer_minutes must be 0 to 1440")
    from datetime import timedelta
    path=Path(path)
    with path.open("rb") as f:
        original=f.read(25_000_001)
    if len(original)>25_000_000:
        raise ValueError("file exceeds 25 MB")
    # Read the single immutable byte snapshot for consistent hashing and analysis.
    import io
    reader=csv.DictReader(io.StringIO(original.decode("utf-8-sig"),newline=""),strict=True)
    if reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("missing or duplicate CSV headers")
    if not set(FIELDS)<=set(reader.fieldnames):
        raise ValueError("missing required headers: "+", ".join(sorted(set(FIELDS)-set(reader.fieldnames))))
    issues=[]; by_id=defaultdict(list); valid=[]
    def issue(code,severity,rows,detail):
        issues.append({"code":code,"severity":severity,"records":sorted(rows),"detail":detail})
    count=0
    for idx,raw in enumerate(reader,1):
        if idx>MAX_ROWS: raise ValueError("row limit exceeded")
        count=idx
        if None in raw or any(raw.get(k) is None for k in FIELDS):
            issue("MALFORMED_ROW","error",[idx],"record has incorrect number of columns")
            continue
        v={k:raw[k].strip() for k in FIELDS}
        if any(v[k]!=raw[k] for k in FIELDS):
            issue("WHITESPACE","warning",[idx],"review trimming whitespace in required fields")
        status=v["status"].casefold()
        if status not in STATUS:
            issue("INVALID_STATUS","error",[idx],"status must be confirmed, pending or cancelled")
        elif status!=v["status"]:
            issue("STATUS_CASE","warning",[idx],"normalize status to lowercase")
        if not v["booking_id"]:
            issue("MISSING_BOOKING_ID","error",[idx],"booking identifier is required")
        else:
            by_id[v["booking_id"]].append((idx,v))
        if not v["guide_id"]:
            issue("MISSING_GUIDE","error" if status=="confirmed" else "warning",[idx],"guide has not been assigned")
        times={}
        for field in ("start_at","end_at"):
            try: times[field]=timestamp(v[field])
            except (ValueError,OverflowError):
                issue("INVALID_TIMESTAMP","error",[idx],field+" must include date, time and UTC offset")
        if len(times)==2 and times["end_at"]<=times["start_at"]:
            issue("INVALID_INTERVAL","error",[idx],"end must be after start")
        numbers={}
        for field in ("guests","capacity"):
            try: numbers[field]=positive(v[field])
            except ValueError:
                issue("INVALID_COUNT","error",[idx],field+" must be a positive whole number")
        if len(numbers)==2 and numbers["guests"]>numbers["capacity"] and status in ACTIVE:
            issue("OVER_CAPACITY","error",[idx],"guest count exceeds stated capacity")
        if v["booking_id"] and v["guide_id"] and status in ACTIVE and len(times)==2 and times["start_at"]<times["end_at"]:
            valid.append((idx,v["booking_id"],v["guide_id"],times["start_at"],times["end_at"],status))
    duplicate_rows=set()
    for bid,group in by_id.items():
        if len(group)<=1: continue
        # Duplicate exact required fields; additional columns deliberately ignored.
        canonical=[tuple(v[k] for k in FIELDS[:6])+(v["status"].casefold(),) for _,v in group]
        if len(set(canonical))==1:
            issue("DUPLICATE_BOOKING","error",[i for i,_ in group],"identical required fields repeated; verify before removing")
            duplicate_rows.update(i for i,_ in group[1:])
        else:
            issue("CONFLICTING_BOOKING_ID","error",[i for i,_ in group],"same identifier with differing fields; manual reconciliation required")
    grouped=defaultdict(list)
    for v in valid:
        if v[0] not in duplicate_rows: grouped[v[2]].append(v)
    comparisons=0
    for group in grouped.values():
        active=[]
        for cur in sorted(group,key=lambda x:(x[3],x[4],x[0])):
            active=[v for v in active if v[4]+timedelta(minutes=buffer_minutes)>cur[3]]
            for other in active:
                comparisons+=1
                if comparisons>100000:
                    raise ValueError("conflict density too high; split input by date or guide")
                if other[1]==cur[1]: continue
                if other[4]>cur[3]:
                    code="GUIDE_OVERLAP"
                    severity="error" if other[5]==cur[5]=="confirmed" else "warning"
                    detail="same guide allocated overlapping active bookings"
                else:
                    code="TURNAROUND_BUFFER"
                    severity="warning"
                    detail=f"same guide has less than {buffer_minutes} minutes between bookings"
                issue(code,severity,[other[0],cur[0]],detail)
            active.append(cur)
    issues.sort(key=lambda i:(0 if i["severity"]=="error" else 1,i["records"],i["code"],i["detail"]))
    counts=Counter(i["code"] for i in issues)
    error_records={r for i in issues if i["severity"]=="error" for r in i["records"]}
    warning_records={r for i in issues if i["severity"]=="warning" for r in i["records"]}
    return {"input_sha256":hashlib.sha256(original).hexdigest(),"records":count,"buffer_minutes":buffer_minutes,
            "error_records":len(error_records),"warning_only_records":len(warning_records-error_records),
            "clean_records":count-len(error_records|warning_records),"issue_counts":dict(sorted(counts.items())),
            "issues":issues}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path); p.add_argument("--buffer",type=int,default=0)
    p.add_argument("--json",type=Path); p.add_argument("--csv",type=Path)
    a=p.parse_args()
    try:
        destinations=[x.resolve() for x in (a.json,a.csv) if x]
        if a.input.resolve() in destinations or len(set(destinations))!=len(destinations):
            raise ValueError("output must be distinct from input and other output")
        result=audit(a.input,a.buffer)
        if a.json: a.json.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        else: print(json.dumps(result,indent=2))
        if a.csv:
            with a.csv.open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=["code","severity","records","detail"])
                w.writeheader()
                for i in result["issues"]: w.writerow({**i,"records":";".join(map(str,i["records"]))})
        return 1 if result["error_records"] else 0
    except (ValueError,UnicodeError,OSError,csv.Error,OverflowError) as e:
        print(f"error: {e}",file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())
